"""M07 — Seasonal Demand Calendar Service.

Computes strictly observational seasonal demand patterns (weekday distributions,
12x7 monthly heatmaps, seasonal index ratios & recurring surges, multi-year
monthly overlays, and two-window period comparisons) from gross positive sales
(`transaction_type == 'standard'` and `status == 'completed'`) via `analytics_repository`.
"""

import calendar
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple

import pandas as pd

from app.repositories.analytics_repository import (
    AnalyticsRepositoryProtocol,
    FIXED_POINT_SCALE,
    analytics_repository,
)
from app.schemas.analytics import (
    CurrencyCode,
    DataSpanMetadata,
    SingleSourceOrigin,
    SourceOriginFilter,
)
from app.schemas.seasonality import (
    CoverageWarning,
    HeatmapCell,
    MonthlyDemandPoint,
    PeriodWindowSummary,
    SeasonalityCompareResponse,
    SeasonalityDayOfWeekResponse,
    SeasonalityHeatmapResponse,
    SeasonalityMonthlyResponse,
    SourceCompareBlock,
    SourceDayOfWeekBlock,
    SourceHeatmapBlock,
    SourceMonthlyBlock,
    WeekdayDemandPoint,
    YearlyOverlayPoint,
    YearlyOverlaySeries,
)

DEFAULT_SURGE_THRESHOLD = Decimal("1.25")
SPARSE_SPAN_DAYS_THRESHOLD = 30
SPARSE_OBSERVED_DAYS_THRESHOLD = 7

_WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTH_NAMES = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)

_QTY_4 = Decimal("0.0001")
_MONEY_2 = Decimal("0.01")
_PCT_2 = Decimal("0.01")
_IDX_4 = Decimal("0.0001")
_ZERO_QTY = Decimal("0.0000")
_ZERO_MONEY = Decimal("0.00")


class SeasonalityValidationError(ValueError):
    """Raised when M07 query parameters fail validation (HTTP 422)."""


def _scaled_to_qty(scaled: int) -> Decimal:
    return (Decimal(int(scaled)) / Decimal(FIXED_POINT_SCALE)).quantize(_QTY_4, rounding=ROUND_HALF_UP)


def _scaled_to_money(scaled: int) -> Decimal:
    return (Decimal(int(scaled)) / Decimal(FIXED_POINT_SCALE)).quantize(_MONEY_2, rounding=ROUND_HALF_UP)


def _safe_div(num: Decimal, den: int, quant: Decimal) -> Decimal:
    if den <= 0:
        return Decimal("0").quantize(quant)
    return (num / Decimal(den)).quantize(quant, rounding=ROUND_HALF_UP)


def _safe_pct(num: Decimal, den: Decimal) -> Optional[Decimal]:
    if den == Decimal("0"):
        return None
    return ((num / den) * Decimal("100")).quantize(_PCT_2, rounding=ROUND_HALF_UP)


def _safe_delta_pct(current: Decimal, previous: Decimal) -> Optional[Decimal]:
    if previous == Decimal("0"):
        return None
    return (((current - previous) / previous) * Decimal("100")).quantize(_PCT_2, rounding=ROUND_HALF_UP)


def _source_meta(source: SingleSourceOrigin) -> Tuple[CurrencyCode, str]:
    if source == "uci_historical":
        return "GBP", "UCI Historical Dataset (2009-2011, GBP)"
    return "INR", "Live Operational Store (INR)"


class SeasonalityService:
    """Read-only seasonal demand calendar calculations."""

    def __init__(self, repository: AnalyticsRepositoryProtocol = analytics_repository) -> None:
        self._repo = repository

    @staticmethod
    def validate_date_range(start_date: Optional[date], end_date: Optional[date]) -> None:
        if start_date is not None and end_date is not None and start_date > end_date:
            raise SeasonalityValidationError(
                f"Invalid date range: start_date ({start_date.isoformat()}) cannot be after end_date ({end_date.isoformat()})."
            )

    @staticmethod
    def _selected_sources(source_origin: SourceOriginFilter) -> List[SingleSourceOrigin]:
        if source_origin == "all":
            return ["uci_historical", "operational"]
        return [source_origin]

    def _get_positive_df(
        self,
        source: SingleSourceOrigin,
        start_date: Optional[date],
        end_date: Optional[date],
        stock_code: Optional[str],
        category_id: Optional[int],
    ) -> pd.DataFrame:
        df = (
            self._repo.get_uci_dataframe()
            if source == "uci_historical"
            else self._repo.get_operational_dataframe()
        )
        if df.empty:
            return df

        mask = (df["transaction_type"] == "standard") & (df["status"] == "completed")
        if start_date is not None:
            mask &= df["transaction_date"] >= start_date
        if end_date is not None:
            mask &= df["transaction_date"] <= end_date
        if stock_code is not None and stock_code.strip():
            code = stock_code.strip().upper()
            mask &= df["stock_code"].astype(str).str.upper() == code
        if category_id is not None:
            mask &= df["category_id"] == category_id

        return df.loc[mask]

    @staticmethod
    def _build_data_span(df: pd.DataFrame, source: SingleSourceOrigin) -> DataSpanMetadata:
        if df.empty:
            return DataSpanMetadata(
                start_date=None,
                end_date=None,
                record_count=0,
                has_data=False,
                empty_state_reason=(
                    "No operational sales records match the selected filters."
                    if source == "operational"
                    else "No historical UCI gross positive sales match the selected filters."
                ),
            )
        min_d = df["transaction_date"].min()
        max_d = df["transaction_date"].max()
        return DataSpanMetadata(
            start_date=min_d.isoformat() if isinstance(min_d, date) else str(min_d),
            end_date=max_d.isoformat() if isinstance(max_d, date) else str(max_d),
            record_count=int(len(df)),
            has_data=True,
            empty_state_reason=None,
        )

    @staticmethod
    def _resolve_span_bounds(
        df: pd.DataFrame,
        start_date: Optional[date],
        end_date: Optional[date],
    ) -> Optional[Tuple[date, date]]:
        if start_date is not None and end_date is not None:
            return start_date, end_date
        if df.empty:
            return None
        s = start_date if start_date is not None else df["transaction_date"].min()
        e = end_date if end_date is not None else df["transaction_date"].max()
        if s > e:
            return None
        return s, e

    @staticmethod
    def _build_coverage_warning(
        df: pd.DataFrame,
        span: Optional[Tuple[date, date]],
        stock_code: Optional[str],
    ) -> CoverageWarning:
        if span is None or df.empty:
            return CoverageWarning(
                is_sparse=True,
                observed_days=0,
                span_days=0 if span is None else (span[1] - span[0]).days + 1,
                warning_message="No gross positive sales observed in the selected span.",
            )
        span_days = (span[1] - span[0]).days + 1
        observed_days = int(df["transaction_date"].nunique())
        is_sparse = span_days < SPARSE_SPAN_DAYS_THRESHOLD or observed_days < SPARSE_OBSERVED_DAYS_THRESHOLD
        msg: Optional[str] = None
        if is_sparse:
            target = f"SKU '{stock_code.strip()}'" if stock_code and stock_code.strip() else "selection"
            msg = (
                f"Sparse coverage for {target}: {observed_days} active sales day(s) "
                f"across {span_days} calendar day(s)."
            )
        return CoverageWarning(
            is_sparse=is_sparse,
            observed_days=observed_days,
            span_days=span_days,
            warning_message=msg,
        )

    @staticmethod
    def _calendar_weekday_counts(span_start: date, span_end: date) -> Dict[int, int]:
        counts = {w: 0 for w in range(7)}
        total_days = (span_end - span_start).days + 1
        full_weeks, rem = divmod(total_days, 7)
        for w in range(7):
            counts[w] = full_weeks
        start_wd = span_start.weekday()
        for offset in range(rem):
            counts[(start_wd + offset) % 7] += 1
        return counts

    @staticmethod
    def _calendar_month_weekday_and_partial(
        span_start: date, span_end: date
    ) -> Tuple[Dict[Tuple[int, int], int], Dict[int, int], Dict[Tuple[int, int], int], Dict[int, bool]]:
        """Return exact calendar counts for (month, weekday), month, (year, month), and partial-month flags."""
        mw_counts: Dict[Tuple[int, int], int] = {(m, w): 0 for m in range(1, 13) for w in range(7)}
        m_counts: Dict[int, int] = {m: 0 for m in range(1, 13)}
        ym_counts: Dict[Tuple[int, int], int] = {}
        partial_months: Dict[int, bool] = {m: False for m in range(1, 13)}

        cur = span_start
        while cur <= span_end:
            m = cur.month
            w = cur.weekday()
            ym = (cur.year, m)
            mw_counts[(m, w)] += 1
            m_counts[m] += 1
            ym_counts[ym] = ym_counts.get(ym, 0) + 1
            cur += timedelta(days=1)

        for (y, m), days_present in ym_counts.items():
            full_days = calendar.monthrange(y, m)[1]
            if days_present < full_days:
                partial_months[m] = True

        return mw_counts, m_counts, ym_counts, partial_months

    def get_day_of_week(
        self,
        *,
        source_origin: SourceOriginFilter = "all",
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        stock_code: Optional[str] = None,
        category_id: Optional[int] = None,
    ) -> SeasonalityDayOfWeekResponse:
        self.validate_date_range(start_date, end_date)
        sources: List[SourceDayOfWeekBlock] = []

        for src in self._selected_sources(source_origin):
            currency, label = _source_meta(src)
            df = self._get_positive_df(src, start_date, end_date, stock_code, category_id)
            data_span = self._build_data_span(df, src)
            span = self._resolve_span_bounds(df, start_date, end_date)
            coverage = self._build_coverage_warning(df, span, stock_code)

            wd_counts = self._calendar_weekday_counts(span[0], span[1]) if span else {w: 0 for w in range(7)}
            qty_by_wd: Dict[int, int] = {w: 0 for w in range(7)}
            rev_by_wd: Dict[int, int] = {w: 0 for w in range(7)}
            active_days_by_wd: Dict[int, int] = {w: 0 for w in range(7)}

            if not df.empty:
                work = df[["transaction_date", "qty_scaled", "amount_scaled"]].copy()
                dt = pd.to_datetime(work["transaction_date"])
                work["wd"] = dt.dt.weekday
                grouped = work.groupby("wd", as_index=False).agg(
                    qty_sum=("qty_scaled", "sum"),
                    rev_sum=("amount_scaled", "sum"),
                    active_days=("transaction_date", "nunique"),
                )
                for row in grouped.itertuples(index=False):
                    w = int(row.wd)
                    qty_by_wd[w] = int(row.qty_sum)
                    rev_by_wd[w] = int(row.rev_sum)
                    active_days_by_wd[w] = int(row.active_days)

            total_qty = _scaled_to_qty(sum(qty_by_wd.values()))
            total_rev = _scaled_to_money(sum(rev_by_wd.values()))

            weekdays: List[WeekdayDemandPoint] = []
            for w in range(7):
                g_qty = _scaled_to_qty(qty_by_wd[w])
                g_rev = _scaled_to_money(rev_by_wd[w])
                cal_days = wd_counts[w]
                zero_days = max(0, cal_days - active_days_by_wd[w])
                weekdays.append(
                    WeekdayDemandPoint(
                        weekday_index=w,
                        weekday_name=_WEEKDAY_NAMES[w],
                        gross_units=g_qty,
                        gross_revenue=g_rev,
                        calendar_day_count=cal_days,
                        zero_demand_days=zero_days,
                        average_daily_units=_safe_div(g_qty, cal_days, _QTY_4),
                        average_daily_revenue=_safe_div(g_rev, cal_days, _MONEY_2),
                        share_pct=_safe_pct(g_qty, total_qty),
                    )
                )

            sources.append(
                SourceDayOfWeekBlock(
                    source_origin=src,
                    currency=currency,
                    label=label,
                    data_span=data_span,
                    total_gross_units=total_qty,
                    total_gross_revenue=total_rev,
                    coverage=coverage,
                    weekdays=weekdays,
                )
            )

        return SeasonalityDayOfWeekResponse(sources=sources)

    def get_heatmap(
        self,
        *,
        source_origin: SourceOriginFilter = "all",
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        stock_code: Optional[str] = None,
        category_id: Optional[int] = None,
    ) -> SeasonalityHeatmapResponse:
        self.validate_date_range(start_date, end_date)
        sources: List[SourceHeatmapBlock] = []

        for src in self._selected_sources(source_origin):
            currency, label = _source_meta(src)
            df = self._get_positive_df(src, start_date, end_date, stock_code, category_id)
            data_span = self._build_data_span(df, src)
            span = self._resolve_span_bounds(df, start_date, end_date)

            if span is not None:
                mw_counts, _, _, partial_months = self._calendar_month_weekday_and_partial(span[0], span[1])
            else:
                mw_counts = {(m, w): 0 for m in range(1, 13) for w in range(7)}
                partial_months = {m: False for m in range(1, 13)}

            qty_by_mw: Dict[Tuple[int, int], int] = {}
            rev_by_mw: Dict[Tuple[int, int], int] = {}

            if not df.empty:
                work = df[["transaction_date", "qty_scaled", "amount_scaled"]].copy()
                dt = pd.to_datetime(work["transaction_date"])
                work["m"] = dt.dt.month
                work["wd"] = dt.dt.weekday
                grouped = work.groupby(["m", "wd"], as_index=False).agg(
                    qty_sum=("qty_scaled", "sum"),
                    rev_sum=("amount_scaled", "sum"),
                )
                for row in grouped.itertuples(index=False):
                    key = (int(row.m), int(row.wd))
                    qty_by_mw[key] = int(row.qty_sum)
                    rev_by_mw[key] = int(row.rev_sum)

            total_qty = _scaled_to_qty(sum(qty_by_mw.values()))
            total_rev = _scaled_to_money(sum(rev_by_mw.values()))

            cells: List[HeatmapCell] = []
            for m in range(1, 13):
                for w in range(7):
                    key = (m, w)
                    g_qty = _scaled_to_qty(qty_by_mw.get(key, 0))
                    g_rev = _scaled_to_money(rev_by_mw.get(key, 0))
                    cal_days = mw_counts[key]
                    cells.append(
                        HeatmapCell(
                            month=m,
                            month_name=_MONTH_NAMES[m - 1],
                            weekday_index=w,
                            weekday_name=_WEEKDAY_NAMES[w],
                            gross_units=g_qty,
                            gross_revenue=g_rev,
                            calendar_day_count=cal_days,
                            average_daily_units=_safe_div(g_qty, cal_days, _QTY_4),
                            is_partial_month=partial_months[m],
                        )
                    )

            sources.append(
                SourceHeatmapBlock(
                    source_origin=src,
                    currency=currency,
                    label=label,
                    data_span=data_span,
                    total_gross_units=total_qty,
                    total_gross_revenue=total_rev,
                    partial_months=[m for m in range(1, 13) if partial_months[m]],
                    cells=cells,
                )
            )

        return SeasonalityHeatmapResponse(sources=sources)

    def get_monthly(
        self,
        *,
        source_origin: SourceOriginFilter = "all",
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        stock_code: Optional[str] = None,
        category_id: Optional[int] = None,
        surge_threshold: Decimal = DEFAULT_SURGE_THRESHOLD,
    ) -> SeasonalityMonthlyResponse:
        self.validate_date_range(start_date, end_date)
        sources: List[SourceMonthlyBlock] = []

        for src in self._selected_sources(source_origin):
            currency, label = _source_meta(src)
            df = self._get_positive_df(src, start_date, end_date, stock_code, category_id)
            data_span = self._build_data_span(df, src)
            span = self._resolve_span_bounds(df, start_date, end_date)
            coverage = self._build_coverage_warning(df, span, stock_code)

            if span is not None:
                _, m_counts, ym_counts, partial_months = self._calendar_month_weekday_and_partial(span[0], span[1])
                total_span_days = (span[1] - span[0]).days + 1
            else:
                m_counts = {m: 0 for m in range(1, 13)}
                ym_counts = {}
                partial_months = {m: False for m in range(1, 13)}
                total_span_days = 0

            qty_by_m: Dict[int, int] = {}
            rev_by_m: Dict[int, int] = {}
            qty_by_ym: Dict[Tuple[int, int], int] = {}
            rev_by_ym: Dict[Tuple[int, int], int] = {}

            if not df.empty:
                work = df[["transaction_date", "qty_scaled", "amount_scaled"]].copy()
                dt = pd.to_datetime(work["transaction_date"])
                work["y"] = dt.dt.year
                work["m"] = dt.dt.month
                g_m = work.groupby("m", as_index=False).agg(
                    qty_sum=("qty_scaled", "sum"),
                    rev_sum=("amount_scaled", "sum"),
                )
                for row in g_m.itertuples(index=False):
                    qty_by_m[int(row.m)] = int(row.qty_sum)
                    rev_by_m[int(row.m)] = int(row.rev_sum)

                g_ym = work.groupby(["y", "m"], as_index=False).agg(
                    qty_sum=("qty_scaled", "sum"),
                    rev_sum=("amount_scaled", "sum"),
                )
                for row in g_ym.itertuples(index=False):
                    key = (int(row.y), int(row.m))
                    qty_by_ym[key] = int(row.qty_sum)
                    rev_by_ym[key] = int(row.rev_sum)

            total_qty = _scaled_to_qty(sum(qty_by_m.values()))
            overall_daily_avg = _safe_div(total_qty, total_span_days, _QTY_4)

            months: List[MonthlyDemandPoint] = []
            for m in range(1, 13):
                g_qty = _scaled_to_qty(qty_by_m.get(m, 0))
                g_rev = _scaled_to_money(rev_by_m.get(m, 0))
                cal_days = m_counts[m]
                avg_daily = _safe_div(g_qty, cal_days, _QTY_4)
                if overall_daily_avg > Decimal("0") and cal_days > 0:
                    idx = (avg_daily / overall_daily_avg).quantize(_IDX_4, rounding=ROUND_HALF_UP)
                    is_surge = idx >= surge_threshold
                else:
                    idx = None
                    is_surge = False
                months.append(
                    MonthlyDemandPoint(
                        month=m,
                        month_name=_MONTH_NAMES[m - 1],
                        gross_units=g_qty,
                        gross_revenue=g_rev,
                        calendar_day_count=cal_days,
                        average_daily_units=avg_daily,
                        seasonal_index=idx,
                        is_surge=is_surge,
                        is_partial_month=partial_months[m],
                    )
                )

            years = sorted({y for (y, _) in ym_counts.keys()})
            yearly_overlays: List[YearlyOverlaySeries] = []
            for y in years:
                pts: List[YearlyOverlayPoint] = []
                for m in range(1, 13):
                    cal_days = ym_counts.get((y, m), 0)
                    is_avail = cal_days > 0
                    if is_avail:
                        y_qty = _scaled_to_qty(qty_by_ym.get((y, m), 0))
                        y_rev = _scaled_to_money(rev_by_ym.get((y, m), 0))
                        y_avg = _safe_div(y_qty, cal_days, _QTY_4)
                        is_part = cal_days < calendar.monthrange(y, m)[1]
                    else:
                        y_qty = None
                        y_rev = None
                        y_avg = None
                        is_part = False
                    pts.append(
                        YearlyOverlayPoint(
                            month=m,
                            month_name=_MONTH_NAMES[m - 1],
                            gross_units=y_qty,
                            gross_revenue=y_rev,
                            average_daily_units=y_avg,
                            calendar_day_count=cal_days,
                            is_available=is_avail,
                            is_partial_month=is_part,
                        )
                    )
                yearly_overlays.append(YearlyOverlaySeries(year=y, points=pts))

            sources.append(
                SourceMonthlyBlock(
                    source_origin=src,
                    currency=currency,
                    label=label,
                    data_span=data_span,
                    surge_threshold=surge_threshold,
                    overall_daily_average=overall_daily_avg,
                    coverage=coverage,
                    months=months,
                    yearly_overlays=yearly_overlays,
                )
            )

        return SeasonalityMonthlyResponse(sources=sources)

    def get_compare(
        self,
        *,
        period_a_start: date,
        period_a_end: date,
        period_b_start: date,
        period_b_end: date,
        source_origin: SourceOriginFilter = "all",
        stock_code: Optional[str] = None,
        category_id: Optional[int] = None,
    ) -> SeasonalityCompareResponse:
        self.validate_date_range(period_a_start, period_a_end)
        self.validate_date_range(period_b_start, period_b_end)

        sources: List[SourceCompareBlock] = []
        days_a = (period_a_end - period_a_start).days + 1
        days_b = (period_b_end - period_b_start).days + 1

        for src in self._selected_sources(source_origin):
            currency, label = _source_meta(src)
            df_a = self._get_positive_df(src, period_a_start, period_a_end, stock_code, category_id)
            df_b = self._get_positive_df(src, period_b_start, period_b_end, stock_code, category_id)

            qty_a = _scaled_to_qty(int(df_a["qty_scaled"].sum())) if not df_a.empty else _ZERO_QTY
            rev_a = _scaled_to_money(int(df_a["amount_scaled"].sum())) if not df_a.empty else _ZERO_MONEY
            vel_a = _safe_div(qty_a, days_a, _QTY_4)

            qty_b = _scaled_to_qty(int(df_b["qty_scaled"].sum())) if not df_b.empty else _ZERO_QTY
            rev_b = _scaled_to_money(int(df_b["amount_scaled"].sum())) if not df_b.empty else _ZERO_MONEY
            vel_b = _safe_div(qty_b, days_b, _QTY_4)

            sources.append(
                SourceCompareBlock(
                    source_origin=src,
                    currency=currency,
                    label=label,
                    period_a=PeriodWindowSummary(
                        start_date=period_a_start.isoformat(),
                        end_date=period_a_end.isoformat(),
                        calendar_days=days_a,
                        gross_units=qty_a,
                        gross_revenue=rev_a,
                        average_daily_units=vel_a,
                    ),
                    period_b=PeriodWindowSummary(
                        start_date=period_b_start.isoformat(),
                        end_date=period_b_end.isoformat(),
                        calendar_days=days_b,
                        gross_units=qty_b,
                        gross_revenue=rev_b,
                        average_daily_units=vel_b,
                    ),
                    units_delta=(qty_b - qty_a).quantize(_QTY_4),
                    units_delta_pct=_safe_delta_pct(qty_b, qty_a),
                    revenue_delta=(rev_b - rev_a).quantize(_MONEY_2),
                    revenue_delta_pct=_safe_delta_pct(rev_b, rev_a),
                    daily_velocity_delta=(vel_b - vel_a).quantize(_QTY_4),
                    daily_velocity_delta_pct=_safe_delta_pct(vel_b, vel_a),
                )
            )

        return SeasonalityCompareResponse(sources=sources)


seasonality_service = SeasonalityService()
