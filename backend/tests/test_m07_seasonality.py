"""Focused tests for M07 — Seasonal Demand Calendar backend."""

from datetime import date
from decimal import Decimal
from typing import Optional
import pandas as pd
import pytest
from fastapi import Header
from fastapi.testclient import TestClient

from app.core.provenance import RequestProvenance, normalize_workspace_header
from app.db.session import get_db
from app.main import app
from tests.demo_user_helpers import LegacyAuthorizedTestClient, make_demo_user_db_override
from app.repositories.analytics_repository import FIXED_POINT_SCALE
from app.services.seasonality_service import SeasonalityService, seasonality_service


class _SyntheticAnalyticsRepo:
    """Deterministic in-memory AnalyticsRepositoryProtocol stub for M07 tests."""

    def __init__(self, uci_df: pd.DataFrame, op_df: pd.DataFrame) -> None:
        self._uci_df = uci_df
        self._op_df = op_df

    def get_uci_dataframe(self) -> pd.DataFrame:
        return self._uci_df

    def get_operational_dataframe(self) -> pd.DataFrame:
        return self._op_df

    def get_operational_catalog(self):
        return []


def _make_row(
    *,
    invoice_number: str,
    tx_date: date,
    tx_type: str = "standard",
    status: str = "completed",
    stock_code: str = "SKU-A",
    category_id: int | None = 1,
    qty: Decimal = Decimal("10.0000"),
    amount: Decimal = Decimal("100.00"),
    currency: str = "GBP",
) -> dict:
    return {
        "invoice_number": invoice_number,
        "transaction_date": tx_date,
        "country": "United Kingdom" if currency == "GBP" else "India",
        "transaction_type": tx_type,
        "product_id": 1 if stock_code == "SKU-A" else 2,
        "stock_code": stock_code,
        "description": f"Desc {stock_code}",
        "category_id": category_id,
        "category_name": f"Cat {category_id}" if category_id else None,
        "qty_scaled": int(qty * FIXED_POINT_SCALE),
        "amount_scaled": int(amount * FIXED_POINT_SCALE),
        "currency_code": currency,
        "status": status,
    }


def _build_synthetic_repo() -> _SyntheticAnalyticsRepo:
    uci_rows = [
        # 2010-01-04 is Monday, 2010-01-05 is Tuesday
        _make_row(invoice_number="INV-1", tx_date=date(2010, 1, 4), stock_code="SKU-A", category_id=1, qty=Decimal("10"), amount=Decimal("100")),
        _make_row(invoice_number="INV-2", tx_date=date(2010, 1, 5), stock_code="SKU-B", category_id=2, qty=Decimal("20"), amount=Decimal("200")),
        # Excluded streams: cancellation, return, exceptional, reversed
        _make_row(invoice_number="C-1", tx_date=date(2010, 1, 4), tx_type="cancellation", status="cancelled", qty=Decimal("50"), amount=Decimal("500")),
        _make_row(invoice_number="RET-1", tx_date=date(2010, 1, 4), tx_type="return", qty=Decimal("30"), amount=Decimal("300")),
        _make_row(invoice_number="EXC-1", tx_date=date(2010, 1, 4), tx_type="exceptional", qty=Decimal("40"), amount=Decimal("0")),
        # 2011-01-03 (Monday) & 2011-12-05 (Monday, partial Dec)
        _make_row(invoice_number="INV-3", tx_date=date(2011, 1, 3), stock_code="SKU-A", category_id=1, qty=Decimal("15"), amount=Decimal("150")),
        _make_row(invoice_number="INV-4", tx_date=date(2011, 12, 5), stock_code="SKU-A", category_id=1, qty=Decimal("60"), amount=Decimal("600")),
    ]
    op_rows = [
        _make_row(invoice_number="OP-1", tx_date=date(2026, 11, 2), stock_code="SKU-A", category_id=1, qty=Decimal("5"), amount=Decimal("500"), currency="INR"),
    ]
    return _SyntheticAnalyticsRepo(pd.DataFrame(uci_rows), pd.DataFrame(op_rows))


def test_m07_day_of_week_stream_isolation_zero_days_and_shares() -> None:
    svc = SeasonalityService(repository=_build_synthetic_repo())
    # 2010-01-04 (Mon) to 2010-01-10 (Sun): exact 7-day week (1 occurrence per weekday)
    res = svc.get_day_of_week(
        source_origin="uci_historical",
        start_date=date(2010, 1, 4),
        end_date=date(2010, 1, 10),
    )
    assert len(res.sources) == 1
    blk = res.sources[0]
    assert blk.currency == "GBP"
    # Only INV-1 (10) + INV-2 (20) = 30; cancellations/returns/exceptional excluded
    assert blk.total_gross_units == Decimal("30.0000")
    assert blk.total_gross_revenue == Decimal("300.00")
    assert len(blk.weekdays) == 7
    mon, tue, wed = blk.weekdays[0], blk.weekdays[1], blk.weekdays[2]
    assert mon.weekday_name == "Mon"
    assert mon.calendar_day_count == 1
    assert mon.zero_demand_days == 0
    assert mon.average_daily_units == Decimal("10.0000")
    assert mon.share_pct == Decimal("33.33")
    assert tue.share_pct == Decimal("66.67")
    assert wed.gross_units == Decimal("0.0000")
    assert wed.zero_demand_days == 1
    assert blk.coverage.is_sparse is True


def test_m07_heatmap_84_cells_reconciliation_and_partial_months() -> None:
    svc = SeasonalityService(repository=_build_synthetic_repo())
    res = svc.get_heatmap(
        source_origin="uci_historical",
        start_date=date(2011, 1, 1),
        end_date=date(2011, 12, 9),
    )
    blk = res.sources[0]
    assert len(blk.cells) == 84
    cell_sum = sum((c.gross_units for c in blk.cells), Decimal("0.0000"))
    assert cell_sum == blk.total_gross_units
    assert blk.total_gross_units == Decimal("75.0000")
    assert 12 in blk.partial_months
    assert 1 not in blk.partial_months


def test_m07_monthly_surges_overlays_and_zero_baseline() -> None:
    svc = SeasonalityService(repository=_build_synthetic_repo())
    res = svc.get_monthly(
        source_origin="uci_historical",
        start_date=date(2011, 1, 1),
        end_date=date(2011, 12, 9),
    )
    blk = res.sources[0]
    # Dec 2011 has 60 units in 9 days -> avg 6.6667/day vs overall 75/343 = 0.2187/day -> surge!
    dec = blk.months[11]
    assert dec.month == 12
    assert dec.is_partial_month is True
    assert dec.is_surge is True
    assert dec.seasonal_index is not None and dec.seasonal_index >= Decimal("1.25")
    assert len(blk.yearly_overlays) == 1
    assert blk.yearly_overlays[0].year == 2011
    assert len(blk.yearly_overlays[0].points) == 12

    # Zero-baseline SKU returns null seasonal_index without division by zero
    empty_res = svc.get_monthly(source_origin="uci_historical", stock_code="NON-EXISTENT")
    assert empty_res.sources[0].overall_daily_average == Decimal("0.0000")
    assert all(m.seasonal_index is None for m in empty_res.sources[0].months)


def test_m07_sku_category_filtering_and_source_separation() -> None:
    svc = SeasonalityService(repository=_build_synthetic_repo())
    res = svc.get_day_of_week(source_origin="all", stock_code="SKU-A", category_id=1)
    assert len(res.sources) == 2
    uci_blk, op_blk = res.sources[0], res.sources[1]
    assert uci_blk.currency == "GBP"
    assert op_blk.currency == "INR"
    assert uci_blk.total_gross_units == Decimal("85.0000")
    assert op_blk.total_gross_units == Decimal("5.0000")


def _synthetic_provenance(
    x_nexora_workspace: Optional[str] = Header(default="store_manager", alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
    x_nexora_operator: Optional[str] = Header(default=None, alias="X-NEXORA-Operator-Ref"),
) -> RequestProvenance:
    ws = normalize_workspace_header(x_nexora_workspace) or "store_manager"
    return RequestProvenance(
        selected_workspace=ws,
        action_source="API",
        operator_ref=x_nexora_operator,
        correlation_id=(x_correlation_id or "test-corr"),
        demo_user_key="demo_store_manager",
    )


def test_m07_compare_and_http_422_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _build_synthetic_repo()
    monkeypatch.setattr(seasonality_service, "_repo", repo)
    app.dependency_overrides[get_db] = make_demo_user_db_override()
    try:
        with LegacyAuthorizedTestClient(app) as client:
            # Invalid date range -> 422
            bad = client.get(
                "/api/v1/intelligence/seasonality/day-of-week",
                params={"start_date": "2011-05-10", "end_date": "2011-05-01"},
            )
            assert bad.status_code == 422
            # Period comparison: Period A (empty, 0 baseline) vs Period B (2010-01-04..2010-01-10)
            cmp_resp = client.get(
                "/api/v1/intelligence/seasonality/compare",
                params={
                    "period_a_start": "2009-01-01",
                    "period_a_end": "2009-01-07",
                    "period_b_start": "2010-01-04",
                    "period_b_end": "2010-01-10",
                    "source_origin": "uci_historical",
                },
            )
            assert cmp_resp.status_code == 200
            body = cmp_resp.json()
            assert "do not guarantee" in body["disclaimer"].lower()
            blk = body["sources"][0]
            assert Decimal(blk["units_delta"]) == Decimal("30.0000")
            assert blk["units_delta_pct"] is None
    finally:
        app.dependency_overrides.clear()
