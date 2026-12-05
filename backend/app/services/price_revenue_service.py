"""Business Logic Service for M13 — Price & Revenue Intelligence.

Implements read-only observational analytics (EXCL-04) across M13-01 through M13-08
with strict GBP (uci_historical) vs. INR (operational) separation, Decimal monetary
precision, and zero double-counting or double-subtraction across Transactions,
Invoices, Returns, CreditNotes, and Refunds.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.finance import CreditNote, InvoiceItem
from app.models.monitoring import AnomalyEvent
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.returns import Return, ReturnItem
from app.models.transaction import Transaction, TransactionItem
from app.repositories.analytics_repository import (
    AnalyticsRepositoryProtocol,
    FIXED_POINT_SCALE,
    analytics_repository,
    quantize_money,
    quantize_qty,
)
from app.schemas.intelligence import (
    ComparativePriceRow,
    CorrelationScatterPoint,
    CurrencyCodeLiteral,
    GranularityLiteral,
    M13FilterContext,
    PriceAnomalyIndicator,
    PriceBandBucket,
    PriceCorrelationResponse,
    PriceDistributionResponse,
    PriceDistributionSummary,
    PriceHistoryPoint,
    RevenueContributionResponse,
    RevenueContributionSummary,
    RevenueTrendPoint,
    SkuRevenueRow,
    SourceOriginLiteral,
)

ZERO_MONEY = Decimal("0.00")
ZERO_QTY = Decimal("0.0000")
DECIMAL_SCALE_DIVISOR = Decimal(FIXED_POINT_SCALE)

# Documented M13-08 read-only anomaly indicator thresholds
CATALOG_PRICE_DEVIATION_THRESHOLD = Decimal("0.25")  # 25% deviation vs positive catalog baseline
LOW_REVENUE_BULK_MIN_QTY = Decimal("50.0000")
LOW_REVENUE_BULK_PRICE_RATIO = Decimal("0.25")  # unit_price < 25% of SKU median price (or <= 0)
M15_RELEVANT_ANOMALY_TYPES = ("procurement_variance", "return_surge", "demand_spike")

MAX_HISTORY_POINTS = 200
MAX_SCATTER_POINTS = 250
MAX_ANOMALY_INDICATORS = 100


class IntelligenceValidationError(ValueError):
    """Raised when M13 filter parameters violate validation rules (HTTP 422)."""


@dataclass(frozen=True)
class _NormalizedLine:
    """Unified internal sale/return/cancellation line item for M13 calculations."""

    observation_date: date
    transaction_type: str  # standard | cancellation | return
    product_id: Optional[int]
    stock_code: str
    description: str
    category_id: Optional[int]
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    catalog_unit_price: Optional[Decimal] = None


def _currency_for_source(source_origin: SourceOriginLiteral) -> CurrencyCodeLiteral:
    return "INR" if source_origin == "operational" else "GBP"


def _validate_filters(
    start_date: Optional[date],
    end_date: Optional[date],
    min_price: Optional[Decimal],
    max_price: Optional[Decimal],
) -> None:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise IntelligenceValidationError("start_date cannot be greater than end_date.")
    if min_price is not None and min_price < ZERO_MONEY:
        raise IntelligenceValidationError("min_price cannot be negative.")
    if max_price is not None and max_price < ZERO_MONEY:
        raise IntelligenceValidationError("max_price cannot be negative.")
    if min_price is not None and max_price is not None and min_price > max_price:
        raise IntelligenceValidationError("min_price cannot be greater than max_price.")


def _period_key(dt: date, granularity: GranularityLiteral) -> str:
    if granularity == "day":
        return dt.isoformat()
    if granularity == "week":
        iso_year, iso_week, _ = dt.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    return f"{dt.year:04d}-{dt.month:02d}"


def _build_price_bands(prices: List[Decimal], num_bands: int = 5) -> List[PriceBandBucket]:
    if not prices:
        return []
    min_p = min(prices)
    max_p = max(prices)
    if min_p == max_p:
        return [
            PriceBandBucket(
                band_label=f"{quantize_money(min_p)}",
                band_min=quantize_money(min_p),
                band_max=quantize_money(max_p),
                line_count=len(prices),
                total_units=ZERO_QTY,
            )
        ]

    step = (max_p - min_p) / Decimal(num_bands)
    buckets: List[Tuple[Decimal, Decimal]] = []
    for i in range(num_bands):
        b_min = min_p + step * Decimal(i)
        b_max = max_p if i == num_bands - 1 else min_p + step * Decimal(i + 1)
        buckets.append((quantize_money(b_min), quantize_money(b_max)))

    counts = [0] * num_bands
    for p in prices:
        placed = False
        for idx, (b_min, b_max) in enumerate(buckets):
            if idx == num_bands - 1:
                if p >= b_min:
                    counts[idx] += 1
                    placed = True
                    break
            elif b_min <= p < b_max:
                counts[idx] += 1
                placed = True
                break
        if not placed:
            counts[-1] += 1

    return [
        PriceBandBucket(
            band_label=f"{b_min} - {b_max}",
            band_min=b_min,
            band_max=b_max,
            line_count=counts[i],
            total_units=ZERO_QTY,
        )
        for i, (b_min, b_max) in enumerate(buckets)
    ]


class PriceRevenueService:
    """Service implementing M13 — Price & Revenue Intelligence."""

    def __init__(self, repo: AnalyticsRepositoryProtocol = analytics_repository) -> None:
        self._repo = repo

    def _load_operational_lines(
        self,
        db: Session,
        category_id: Optional[int],
        stock_code: Optional[str],
        start_date: Optional[date],
        end_date: Optional[date],
    ) -> List[_NormalizedLine]:
        stmt = (
            select(
                Transaction.transaction_date,
                Transaction.transaction_type,
                TransactionItem.product_id,
                TransactionItem.base_uom_quantity,
                TransactionItem.unit_price,
                TransactionItem.line_total,
                Product.stock_code,
                Product.description,
                Product.category_id,
                Product.current_unit_price,
            )
            .join(Transaction, TransactionItem.transaction_id == Transaction.id)
            .join(Product, TransactionItem.product_id == Product.id)
            .outerjoin(Category, Product.category_id == Category.id)
            .where(Transaction.source_origin == "operational")
        )
        if category_id is not None:
            stmt = stmt.where(Product.category_id == category_id)
        if stock_code:
            stmt = stmt.where(Product.stock_code == stock_code.strip())
        if start_date is not None:
            stmt = stmt.where(Transaction.transaction_date >= datetime.combine(start_date, datetime.min.time()))
        if end_date is not None:
            stmt = stmt.where(Transaction.transaction_date <= datetime.combine(end_date, datetime.max.time()))

        rows = db.execute(stmt).all()
        lines: List[_NormalizedLine] = []
        for r in rows:
            obs_date = r.transaction_date.date() if isinstance(r.transaction_date, datetime) else r.transaction_date
            lines.append(
                _NormalizedLine(
                    observation_date=obs_date,
                    transaction_type=r.transaction_type,
                    product_id=int(r.product_id),
                    stock_code=r.stock_code,
                    description=r.description,
                    category_id=int(r.category_id) if r.category_id is not None else None,
                    quantity=Decimal(str(r.base_uom_quantity)),
                    unit_price=Decimal(str(r.unit_price)),
                    line_total=Decimal(str(r.line_total)),
                    catalog_unit_price=Decimal(str(r.current_unit_price))
                    if r.current_unit_price is not None
                    else None,
                )
            )
        return lines

    def _load_uci_lines(
        self,
        category_id: Optional[int],
        stock_code: Optional[str],
        start_date: Optional[date],
        end_date: Optional[date],
    ) -> List[_NormalizedLine]:
        if category_id is not None:
            # UCI dataset has no category_id mapping
            return []

        df = self._repo.get_uci_dataframe()
        if df.empty:
            return []

        mask = pd.Series(True, index=df.index)
        if stock_code:
            norm_code = stock_code.strip().upper()
            mask &= df["stock_code"].astype(str).str.strip().str.upper() == norm_code
        if start_date is not None:
            mask &= df["transaction_date"] >= start_date
        if end_date is not None:
            mask &= df["transaction_date"] <= end_date

        filtered = df[mask]
        if filtered.empty:
            return []

        lines: List[_NormalizedLine] = []
        for row in filtered.itertuples(index=False):
            qty = Decimal(int(row.qty_scaled)) / DECIMAL_SCALE_DIVISOR
            amt = Decimal(int(row.amount_scaled)) / DECIMAL_SCALE_DIVISOR
            unit_price = (amt / qty) if qty != ZERO_QTY else ZERO_MONEY
            lines.append(
                _NormalizedLine(
                    observation_date=row.transaction_date,
                    transaction_type=row.transaction_type,
                    product_id=None,
                    stock_code=str(row.stock_code),
                    description=str(row.description),
                    category_id=None,
                    quantity=quantize_qty(qty),
                    unit_price=quantize_money(abs(unit_price)),
                    line_total=quantize_money(amt),
                    catalog_unit_price=None,
                )
            )
        return lines

    def _load_lines(
        self,
        db: Session,
        source_origin: SourceOriginLiteral,
        category_id: Optional[int],
        stock_code: Optional[str],
        start_date: Optional[date],
        end_date: Optional[date],
    ) -> List[_NormalizedLine]:
        if source_origin == "operational":
            return self._load_operational_lines(db, category_id, stock_code, start_date, end_date)
        return self._load_uci_lines(category_id, stock_code, start_date, end_date)

    def _split_valid_and_invalid_standard_sales(
        self,
        lines: Sequence[_NormalizedLine],
        min_price: Optional[Decimal],
        max_price: Optional[Decimal],
    ) -> Tuple[List[_NormalizedLine], int, List[_NormalizedLine]]:
        """Return (valid_filtered_sales, excluded_invalid_price_count, all_standard_sales_in_range)."""
        valid: List[_NormalizedLine] = []
        all_standard: List[_NormalizedLine] = []
        excluded_invalid = 0

        for line in lines:
            if line.transaction_type != "standard" or line.quantity <= ZERO_QTY:
                continue
            all_standard.append(line)
            if line.unit_price <= ZERO_MONEY:
                excluded_invalid += 1
                continue
            if min_price is not None and line.unit_price < min_price:
                continue
            if max_price is not None and line.unit_price > max_price:
                continue
            valid.append(line)

        return valid, excluded_invalid, all_standard

    def _latest_po_costs(self, db: Session, product_ids: Set[int]) -> Dict[int, Decimal]:
        if not product_ids:
            return {}
        stmt = (
            select(
                PurchaseOrderItem.product_id,
                PurchaseOrderItem.unit_cost,
                PurchaseOrder.order_date,
                PurchaseOrderItem.id,
            )
            .join(PurchaseOrder, PurchaseOrderItem.purchase_order_id == PurchaseOrder.id)
            .where(
                PurchaseOrderItem.product_id.in_(product_ids),
                PurchaseOrder.order_status.notin_(("cancelled", "rejected")),
            )
            .order_by(PurchaseOrder.order_date.desc(), PurchaseOrderItem.id.desc())
        )
        costs: Dict[int, Decimal] = {}
        for row in db.execute(stmt).all():
            pid = int(row.product_id)
            if pid not in costs:
                costs[pid] = quantize_money(Decimal(str(row.unit_cost)))
        return costs

    def _compute_anomaly_indicators(
        self,
        db: Session,
        source_origin: SourceOriginLiteral,
        all_standard_sales: Sequence[_NormalizedLine],
    ) -> List[PriceAnomalyIndicator]:
        indicators: List[PriceAnomalyIndicator] = []

        # Compute per-SKU median price for low-revenue bulk detection
        sku_prices: Dict[str, List[Decimal]] = defaultdict(list)
        product_ids: Set[int] = set()
        for line in all_standard_sales:
            if line.unit_price > ZERO_MONEY:
                sku_prices[line.stock_code].append(line.unit_price)
            if line.product_id is not None:
                product_ids.add(line.product_id)

        sku_medians: Dict[str, Decimal] = {
            code: Decimal(str(np.median([float(p) for p in plist])))
            for code, plist in sku_prices.items()
            if plist
        }

        for line in all_standard_sales:
            # 1. Catalog price deviation (> 25% when catalog baseline is positive)
            if line.catalog_unit_price is not None and line.catalog_unit_price > ZERO_MONEY and line.unit_price > ZERO_MONEY:
                diff_ratio = abs(line.unit_price - line.catalog_unit_price) / line.catalog_unit_price
                if diff_ratio > CATALOG_PRICE_DEVIATION_THRESHOLD:
                    pct = quantize_money(diff_ratio * Decimal("100"))
                    indicators.append(
                        PriceAnomalyIndicator(
                            indicator_type="catalog_price_deviation",
                            severity="HIGH" if diff_ratio >= Decimal("0.50") else "MEDIUM",
                            stock_code=line.stock_code,
                            description=line.description,
                            observation_date=line.observation_date,
                            observed_unit_price=quantize_money(line.unit_price),
                            baseline_unit_price=quantize_money(line.catalog_unit_price),
                            deviation_pct=pct,
                            quantity=quantize_qty(line.quantity),
                            threshold_rule=">25% deviation from positive catalog current_unit_price",
                            read_only=True,
                        )
                    )

            # 2. Low-revenue bulk entry
            median_p = sku_medians.get(line.stock_code)
            is_low_bulk = line.quantity >= LOW_REVENUE_BULK_MIN_QTY and (
                line.unit_price <= ZERO_MONEY
                or (median_p is not None and median_p > ZERO_MONEY and line.unit_price < median_p * LOW_REVENUE_BULK_PRICE_RATIO)
            )
            if is_low_bulk:
                indicators.append(
                    PriceAnomalyIndicator(
                        indicator_type="low_revenue_bulk",
                        severity="MEDIUM",
                        stock_code=line.stock_code,
                        description=line.description,
                        observation_date=line.observation_date,
                        observed_unit_price=quantize_money(line.unit_price),
                        baseline_unit_price=quantize_money(median_p) if median_p is not None else None,
                        deviation_pct=None,
                        quantity=quantize_qty(line.quantity),
                        threshold_rule="quantity >= 50 with unit_price <= 0 or < 25% of SKU median price",
                        read_only=True,
                    )
                )

        # 3. Read-only M15 AnomalyEvent context (operational only; never creates/modifies alerts)
        if source_origin == "operational" and product_ids:
            ae_stmt = (
                select(AnomalyEvent, Product.stock_code, Product.description)
                .join(Product, AnomalyEvent.product_id == Product.id)
                .where(
                    AnomalyEvent.product_id.in_(product_ids),
                    AnomalyEvent.anomaly_type.in_(M15_RELEVANT_ANOMALY_TYPES),
                )
                .order_by(AnomalyEvent.detection_date.desc(), AnomalyEvent.id.desc())
                .limit(25)
            )
            for ae, s_code, desc in db.execute(ae_stmt).all():
                indicators.append(
                    PriceAnomalyIndicator(
                        indicator_type="m15_anomaly_context",
                        severity=ae.severity,
                        stock_code=s_code,
                        description=desc,
                        observation_date=ae.detection_date,
                        observed_unit_price=quantize_money(Decimal(str(ae.observed_value))),
                        baseline_unit_price=quantize_money(Decimal(str(ae.expected_baseline)))
                        if ae.expected_baseline is not None
                        else None,
                        deviation_pct=None,
                        quantity=None,
                        threshold_rule=f"Read-only M15 {ae.anomaly_type} context ({ae.detection_method})",
                        m15_anomaly_type=ae.anomaly_type,
                        read_only=True,
                    )
                )

        return indicators[:MAX_ANOMALY_INDICATORS]

    def get_price_distribution(
        self,
        db: Session,
        source_origin: SourceOriginLiteral = "operational",
        category_id: Optional[int] = None,
        stock_code: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        min_price: Optional[Decimal] = None,
        max_price: Optional[Decimal] = None,
    ) -> PriceDistributionResponse:
        _validate_filters(start_date, end_date, min_price, max_price)
        currency = _currency_for_source(source_origin)
        filters = M13FilterContext(
            source_origin=source_origin,
            currency_code=currency,
            category_id=category_id,
            stock_code=stock_code.strip() if stock_code else None,
            start_date=start_date,
            end_date=end_date,
            min_price=min_price,
            max_price=max_price,
        )

        lines = self._load_lines(db, source_origin, category_id, stock_code, start_date, end_date)
        valid_sales, excluded_invalid, all_standard = self._split_valid_and_invalid_standard_sales(
            lines, min_price, max_price
        )
        anomalies = self._compute_anomaly_indicators(db, source_origin, all_standard)

        if not valid_sales:
            return PriceDistributionResponse(
                filters=filters,
                has_data=False,
                empty_state_reason=f"No valid positive-price sales records found for source '{source_origin}'.",
                distribution=PriceDistributionSummary(
                    sample_count=0,
                    excluded_invalid_price_count=excluded_invalid,
                ),
                price_bands=[],
                price_history=[],
                anomaly_indicators=anomalies,
            )

        prices = [s.unit_price for s in valid_sales]
        arr = np.array([float(p) for p in prices], dtype=np.float64)
        q25, q50, q75 = np.percentile(arr, [25, 50, 75])
        mean_val = sum(prices, ZERO_MONEY) / Decimal(len(prices))

        bands = _build_price_bands(prices)
        # Populate band total_units accurately
        if bands:
            updated_bands: List[PriceBandBucket] = []
            for idx, b in enumerate(bands):
                if idx == len(bands) - 1:
                    units = sum(
                        (s.quantity for s in valid_sales if s.unit_price >= b.band_min),
                        ZERO_QTY,
                    )
                else:
                    units = sum(
                        (s.quantity for s in valid_sales if b.band_min <= s.unit_price < b.band_max),
                        ZERO_QTY,
                    )
                updated_bands.append(
                    PriceBandBucket(
                        band_label=b.band_label,
                        band_min=b.band_min,
                        band_max=b.band_max,
                        line_count=b.line_count,
                        total_units=quantize_qty(units),
                    )
                )
            bands = updated_bands

        sorted_history = sorted(valid_sales, key=lambda x: (x.observation_date, x.stock_code), reverse=True)
        history_points = [
            PriceHistoryPoint(
                observation_date=s.observation_date,
                stock_code=s.stock_code,
                description=s.description,
                realized_unit_price=quantize_money(s.unit_price),
                quantity=quantize_qty(s.quantity),
                catalog_unit_price=quantize_money(s.catalog_unit_price)
                if s.catalog_unit_price is not None
                else None,
            )
            for s in sorted_history[:MAX_HISTORY_POINTS]
        ]

        return PriceDistributionResponse(
            filters=filters,
            has_data=True,
            distribution=PriceDistributionSummary(
                sample_count=len(prices),
                excluded_invalid_price_count=excluded_invalid,
                min_price=quantize_money(min(prices)),
                p25_price=quantize_money(Decimal(str(q25))),
                median_price=quantize_money(Decimal(str(q50))),
                mean_price=quantize_money(mean_val),
                p75_price=quantize_money(Decimal(str(q75))),
                max_price=quantize_money(max(prices)),
            ),
            price_bands=bands,
            price_history=history_points,
            anomaly_indicators=anomalies,
        )

    def get_price_correlation(
        self,
        db: Session,
        source_origin: SourceOriginLiteral = "operational",
        category_id: Optional[int] = None,
        stock_code: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        min_price: Optional[Decimal] = None,
        max_price: Optional[Decimal] = None,
    ) -> PriceCorrelationResponse:
        _validate_filters(start_date, end_date, min_price, max_price)
        currency = _currency_for_source(source_origin)
        filters = M13FilterContext(
            source_origin=source_origin,
            currency_code=currency,
            category_id=category_id,
            stock_code=stock_code.strip() if stock_code else None,
            start_date=start_date,
            end_date=end_date,
            min_price=min_price,
            max_price=max_price,
        )

        lines = self._load_lines(db, source_origin, category_id, stock_code, start_date, end_date)
        valid_sales, _, all_standard = self._split_valid_and_invalid_standard_sales(
            lines, min_price, max_price
        )
        anomalies = self._compute_anomaly_indicators(db, source_origin, all_standard)

        if not valid_sales:
            return PriceCorrelationResponse(
                filters=filters,
                has_data=False,
                empty_state_reason=f"No valid positive-price sales records found for source '{source_origin}'.",
                sample_count=0,
                pearson_r=None,
                correlation_status="insufficient_data",
                scatter_sample=[],
                comparative_pricing=[],
                anomaly_indicators=anomalies,
            )

        pearson_r: Optional[Decimal] = None
        if len(valid_sales) < 2:
            corr_status = "insufficient_data"
        else:
            p_arr = np.array([float(s.unit_price) for s in valid_sales], dtype=np.float64)
            q_arr = np.array([float(s.quantity) for s in valid_sales], dtype=np.float64)
            if float(np.std(p_arr)) == 0.0 or float(np.std(q_arr)) == 0.0:
                corr_status = "zero_variance"
            else:
                r_val = float(np.corrcoef(p_arr, q_arr)[0, 1])
                if math.isnan(r_val) or math.isinf(r_val):
                    corr_status = "zero_variance"
                else:
                    corr_status = "computed"
                    pearson_r = Decimal(str(r_val)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

        scatter = [
            CorrelationScatterPoint(
                stock_code=s.stock_code,
                unit_price=quantize_money(s.unit_price),
                quantity=quantize_qty(s.quantity),
                observation_date=s.observation_date,
            )
            for s in valid_sales[:MAX_SCATTER_POINTS]
        ]

        # M13-07 Comparative Price Analysis
        product_ids = {s.product_id for s in valid_sales if s.product_id is not None}
        po_costs = self._latest_po_costs(db, product_ids) if source_origin == "operational" else {}

        by_sku: Dict[str, List[_NormalizedLine]] = defaultdict(list)
        for s in valid_sales:
            by_sku[s.stock_code].append(s)

        comparative_rows: List[ComparativePriceRow] = []
        for code, sku_lines in sorted(by_sku.items()):
            first = sku_lines[0]
            total_units = sum((x.quantity for x in sku_lines), ZERO_QTY)
            total_rev = sum((x.line_total for x in sku_lines), ZERO_MONEY)
            avg_realized = quantize_money(total_rev / total_units) if total_units > ZERO_QTY else None
            catalog_p = quantize_money(first.catalog_unit_price) if first.catalog_unit_price is not None else None
            po_cost = po_costs.get(first.product_id) if first.product_id is not None else None

            diff_pct: Optional[Decimal] = None
            if avg_realized is not None and catalog_p is not None and catalog_p > ZERO_MONEY:
                diff_pct = quantize_money(((avg_realized - catalog_p) / catalog_p) * Decimal("100"))

            margin_pct: Optional[Decimal] = None
            if avg_realized is not None and avg_realized > ZERO_MONEY and po_cost is not None:
                margin_pct = quantize_money(((avg_realized - po_cost) / avg_realized) * Decimal("100"))

            comparative_rows.append(
                ComparativePriceRow(
                    stock_code=code,
                    description=first.description,
                    catalog_unit_price=catalog_p,
                    avg_realized_unit_price=avg_realized,
                    latest_po_unit_cost=po_cost,
                    realized_vs_catalog_diff_pct=diff_pct,
                    realized_margin_vs_po_pct=margin_pct,
                    total_units_sold=quantize_qty(total_units),
                    observation_count=len(sku_lines),
                )
            )

        return PriceCorrelationResponse(
            filters=filters,
            has_data=True,
            sample_count=len(valid_sales),
            pearson_r=pearson_r,
            correlation_status=corr_status,  # type: ignore[arg-type]
            scatter_sample=scatter,
            comparative_pricing=comparative_rows,
            anomaly_indicators=anomalies,
        )

    def _operational_reconciliation(
        self,
        db: Session,
        category_id: Optional[int],
        stock_code: Optional[str],
        start_date: Optional[date],
        end_date: Optional[date],
    ) -> Tuple[
        Dict[str, Decimal],
        Set[str],
        Decimal,
        List[Tuple[date, Decimal]],
    ]:
        """Return (sku_return_deductions, unallocated_affected_stock_codes, unallocated_cn_total, return_events_by_date).

        Safeguards:
        - Only completed Returns (return_status == 'completed') deduct from revenue.
        - CreditNotes linked to a Return (return_id IS NOT NULL) are NOT subtracted again.
        - Invoice-level CreditNotes with return_id IS NULL are never arbitrarily allocated across SKUs;
          affected SKUs are marked partially_reconciled (net_revenue=None) and the aggregate amount
          is reported in unallocated_cn_total.
        - Refund.amount is never subtracted (cash disbursement only).
        """
        ret_stmt = (
            select(
                Return.id.label("return_id"),
                Return.created_at,
                Return.total_refund_amount,
                ReturnItem.line_refund,
                Product.stock_code,
            )
            .join(ReturnItem, ReturnItem.return_id == Return.id)
            .join(Product, ReturnItem.product_id == Product.id)
            .where(Return.return_status == "completed")
        )
        if category_id is not None:
            ret_stmt = ret_stmt.where(Product.category_id == category_id)
        if stock_code:
            ret_stmt = ret_stmt.where(Product.stock_code == stock_code.strip())
        if start_date is not None:
            ret_stmt = ret_stmt.where(Return.created_at >= datetime.combine(start_date, datetime.min.time()))
        if end_date is not None:
            ret_stmt = ret_stmt.where(Return.created_at <= datetime.combine(end_date, datetime.max.time()))

        sku_deductions: Dict[str, Decimal] = defaultdict(lambda: ZERO_MONEY)
        return_events_by_date: List[Tuple[date, Decimal]] = []

        for row in db.execute(ret_stmt).all():
            amt = quantize_money(Decimal(str(row.line_refund)))
            sku_deductions[row.stock_code] += amt
            ret_date = row.created_at.date() if isinstance(row.created_at, datetime) else row.created_at
            return_events_by_date.append((ret_date, amt))

        # Inspect CreditNotes with return_id IS NULL (invoice-level only; no SKU allocation)
        cn_stmt = select(CreditNote).where(CreditNote.return_id.is_(None))
        if start_date is not None:
            cn_stmt = cn_stmt.where(CreditNote.created_at >= datetime.combine(start_date, datetime.min.time()))
        if end_date is not None:
            cn_stmt = cn_stmt.where(CreditNote.created_at <= datetime.combine(end_date, datetime.max.time()))

        unallocated_cns = db.execute(cn_stmt).scalars().all()
        unallocated_cn_total = ZERO_MONEY
        affected_stock_codes: Set[str] = set()

        if unallocated_cns:
            cn_invoice_ids = {cn.invoice_id for cn in unallocated_cns}
            inv_items_stmt = (
                select(InvoiceItem.invoice_id, Product.stock_code, Product.category_id)
                .join(Product, InvoiceItem.product_id == Product.id)
                .where(InvoiceItem.invoice_id.in_(cn_invoice_ids))
            )
            invoice_skus: Dict[int, Set[str]] = defaultdict(set)
            for inv_id, s_code, cat_id in db.execute(inv_items_stmt).all():
                if category_id is not None and cat_id != category_id:
                    continue
                if stock_code and s_code != stock_code.strip():
                    continue
                invoice_skus[int(inv_id)].add(s_code)

            for cn in unallocated_cns:
                matching_skus = invoice_skus.get(int(cn.invoice_id), set())
                # Include in aggregate if no SKU/category filter, or if invoice contains filtered SKUs
                if (category_id is None and not stock_code) or matching_skus:
                    cn_amt = quantize_money(Decimal(str(cn.amount)))
                    unallocated_cn_total += cn_amt
                    cn_date = cn.created_at.date() if isinstance(cn.created_at, datetime) else cn.created_at
                    return_events_by_date.append((cn_date, cn_amt))
                    affected_stock_codes.update(matching_skus)

        return sku_deductions, affected_stock_codes, quantize_money(unallocated_cn_total), return_events_by_date

    def get_revenue_contribution(
        self,
        db: Session,
        source_origin: SourceOriginLiteral = "operational",
        category_id: Optional[int] = None,
        stock_code: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        min_price: Optional[Decimal] = None,
        max_price: Optional[Decimal] = None,
        granularity: GranularityLiteral = "month",
        limit: int = 50,
    ) -> RevenueContributionResponse:
        _validate_filters(start_date, end_date, min_price, max_price)
        currency = _currency_for_source(source_origin)
        filters = M13FilterContext(
            source_origin=source_origin,
            currency_code=currency,
            category_id=category_id,
            stock_code=stock_code.strip() if stock_code else None,
            start_date=start_date,
            end_date=end_date,
            min_price=min_price,
            max_price=max_price,
        )

        lines = self._load_lines(db, source_origin, category_id, stock_code, start_date, end_date)
        valid_sales, _, _ = self._split_valid_and_invalid_standard_sales(lines, min_price, max_price)

        # Cancellations and UCI returns across all filtered lines
        cancellation_lines = [l for l in lines if l.transaction_type == "cancellation"]
        uci_return_lines = [l for l in lines if l.transaction_type == "return"]

        if source_origin == "operational":
            (
                sku_return_deductions,
                unallocated_skus,
                unallocated_cn_total,
                op_return_events,
            ) = self._operational_reconciliation(db, category_id, stock_code, start_date, end_date)
        else:
            sku_return_deductions = defaultdict(lambda: ZERO_MONEY)
            for l in uci_return_lines:
                sku_return_deductions[l.stock_code] += abs(l.line_total)
            unallocated_skus = set()
            unallocated_cn_total = ZERO_MONEY
            op_return_events = [(l.observation_date, abs(l.line_total)) for l in uci_return_lines]

        if not valid_sales and not cancellation_lines and not op_return_events:
            return RevenueContributionResponse(
                filters=filters,
                granularity=granularity,
                has_data=False,
                empty_state_reason=f"No revenue records found for source '{source_origin}'.",
                summary=RevenueContributionSummary(
                    total_gross_revenue=ZERO_MONEY,
                    total_allocated_return_deductions=ZERO_MONEY,
                    total_unallocated_credit_notes=ZERO_MONEY,
                    total_cancellation_amount=ZERO_MONEY,
                    total_net_revenue=ZERO_MONEY,
                    sku_count=0,
                ),
                sku_revenues=[],
                revenue_trend=[],
            )

        # Group valid sales by SKU
        sku_sales: Dict[str, List[_NormalizedLine]] = defaultdict(list)
        for s in valid_sales:
            sku_sales[s.stock_code].append(s)

        product_ids = {s.product_id for s in valid_sales if s.product_id is not None}
        po_costs = self._latest_po_costs(db, product_ids) if source_origin == "operational" else {}

        total_gross = sum((s.line_total for s in valid_sales), ZERO_MONEY)
        total_allocated_deductions = ZERO_MONEY

        sku_unsorted: List[Tuple[Decimal, SkuRevenueRow]] = []
        for code, slines in sku_sales.items():
            gross = quantize_money(sum((x.line_total for x in slines), ZERO_MONEY))
            units = quantize_qty(sum((x.quantity for x in slines), ZERO_QTY))
            deduction = quantize_money(sku_return_deductions.get(code, ZERO_MONEY))
            total_allocated_deductions += deduction

            if code in unallocated_skus:
                net_rev: Optional[Decimal] = None
                net_status = "partially_reconciled"
            else:
                net_rev = quantize_money(gross - deduction)
                net_status = "reconciled"

            avg_price = quantize_money(gross / units) if units > ZERO_QTY else None
            first = slines[0]
            po_cost = po_costs.get(first.product_id) if first.product_id is not None else None
            share_pct = (
                quantize_money((gross / total_gross) * Decimal("100"))
                if total_gross > ZERO_MONEY
                else ZERO_MONEY
            )
            sku_unsorted.append(
                (
                    gross,
                    SkuRevenueRow(
                        stock_code=code,
                        description=first.description,
                        gross_revenue=gross,
                        return_deduction=deduction,
                        net_revenue=net_rev,
                        net_revenue_status=net_status,  # type: ignore[arg-type]
                        units_sold=units,
                        avg_realized_unit_price=avg_price,
                        latest_po_unit_cost=po_cost,
                        revenue_share_pct=share_pct,
                        cumulative_pareto_pct=ZERO_MONEY,
                    ),
                )
            )

        sku_unsorted.sort(key=lambda pair: (-pair[0], pair[1].stock_code))
        running_pareto = ZERO_MONEY
        sku_rows: List[SkuRevenueRow] = []
        for _, row in sku_unsorted:
            running_pareto += row.revenue_share_pct
            if len(sku_rows) < limit:
                sku_rows.append(
                    row.model_copy(update={"cumulative_pareto_pct": min(Decimal("100.00"), quantize_money(running_pareto))})
                )

        # Revenue Trend (M13-04)
        trend_gross: Dict[str, Decimal] = defaultdict(lambda: ZERO_MONEY)
        trend_units: Dict[str, Decimal] = defaultdict(lambda: ZERO_QTY)
        trend_returns: Dict[str, Decimal] = defaultdict(lambda: ZERO_MONEY)
        trend_cancels: Dict[str, Decimal] = defaultdict(lambda: ZERO_MONEY)

        for s in valid_sales:
            pk = _period_key(s.observation_date, granularity)
            trend_gross[pk] += s.line_total
            trend_units[pk] += s.quantity

        for r_date, r_amt in op_return_events:
            pk = _period_key(r_date, granularity)
            trend_returns[pk] += r_amt

        for c in cancellation_lines:
            pk = _period_key(c.observation_date, granularity)
            trend_cancels[pk] += abs(c.line_total)

        all_periods = sorted(set(trend_gross) | set(trend_returns) | set(trend_cancels))
        trend_points = [
            RevenueTrendPoint(
                period=pk,
                gross_revenue=quantize_money(trend_gross[pk]),
                return_amount=quantize_money(trend_returns[pk]),
                cancellation_amount=quantize_money(trend_cancels[pk]),
                net_revenue=quantize_money(trend_gross[pk] - trend_returns[pk]),
                units_sold=quantize_qty(trend_units[pk]),
            )
            for pk in all_periods
        ]

        total_cancellations = quantize_money(sum((abs(c.line_total) for c in cancellation_lines), ZERO_MONEY))
        total_net = quantize_money(total_gross - total_allocated_deductions - unallocated_cn_total)

        return RevenueContributionResponse(
            filters=filters,
            granularity=granularity,
            has_data=True,
            summary=RevenueContributionSummary(
                total_gross_revenue=quantize_money(total_gross),
                total_allocated_return_deductions=quantize_money(total_allocated_deductions),
                total_unallocated_credit_notes=quantize_money(unallocated_cn_total),
                total_cancellation_amount=total_cancellations,
                total_net_revenue=total_net,
                sku_count=len(sku_unsorted),
            ),
            sku_revenues=sku_rows,
            revenue_trend=trend_points,
        )


price_revenue_service = PriceRevenueService()
