import csv
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from io import StringIO

import pandas as pd
import pytest

from config import DEMO_END, DEMO_START
from services.billing import SIMULATED, billing_csv, compare_months, parse_cost_pages, select_month, synthetic_rows, totals, trend


@pytest.fixture
def costs():
    return pd.DataFrame({
        "date": pd.to_datetime(["2026-06-01", "2026-06-01", "2026-06-03", "2026-07-01"]),
        "service": ["EC2", "S3", "EC2", "S3"],
        "region": ["us-east-1", "us-west-2", "us-east-1", "us-east-1"],
        "cost_cents": [1234, 66, 150, 2900],
        "data_source": [SIMULATED] * 4,
    })


def test_simulation_consistency():
    left, right = synthetic_rows(), synthetic_rows()
    pd.testing.assert_frame_equal(left, right)
    assert not left.duplicated(["date", "resource_id"]).any()
    assert set(left["data_source"]) == {SIMULATED}
    assert set(left["department"]) == {"Development", "E-commerce", "Analytics", "Customer Services", "IT Operations"}
    assert len(left) == (DEMO_END - DEMO_START).days * 16
    for row in left.itertuples():
        expected = (Decimal(row.usage_quantity) * Decimal(row.rate_usd) * 100).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
        assert row.cost_cents == expected
    monthly = trend(left, DEMO_START, DEMO_END, "M")
    assert monthly["cost_cents"].is_monotonic_increasing
    assert monthly["cost_cents"].iloc[-1] > 500_000


def test_daily_and_monthly_aggregation(costs):
    daily = trend(costs, date(2026, 6, 1), date(2026, 6, 4), "D")
    monthly = trend(costs, date(2026, 6, 1), date(2026, 9, 1), "M")
    assert daily["cost_cents"].tolist() == [1300, 0, 150]
    assert monthly["cost_cents"].tolist() == [1450, 2900, 0]


def test_service_and_region_totals(costs):
    june = select_month(costs, pd.Period("2026-06", freq="M"))
    assert totals(june, "service").to_records(index=False).tolist() == [("EC2", 1384), ("S3", 66)]
    assert totals(costs, "region").to_records(index=False).tolist() == [("us-east-1", 4284), ("us-west-2", 66)]


def test_period_comparison_and_zero_baseline(costs):
    june, july, august = (pd.Period(f"2026-{month}", freq="M") for month in ("06", "07", "08"))
    assert compare_months(costs, june, july) == {
        "baseline_cents": 1450, "selected_cents": 2900, "change_cents": 1450, "change_pct": 100.0,
    }
    assert compare_months(costs, august, july)["change_pct"] is None
    assert compare_months(costs, july, july)["change_pct"] == 0


def test_csv_export_preserves_provenance_dates_and_amounts(costs):
    exported = list(csv.DictReader(StringIO(billing_csv(costs).decode("utf-8"))))
    assert [row["cost_usd"] for row in exported] == ["12.34", "0.66", "1.50", "29.00"]
    assert exported[0]["date"] == "2026-06-01"
    assert exported[0]["data_source"] == SIMULATED
    assert sum(Decimal(row["cost_usd"]) for row in exported) == Decimal("43.50")
    assert "cost_cents" not in exported[0]


def cost_response(amount="1.235", unit="USD"):
    return {"ResultsByTime": [{
        "TimePeriod": {"Start": "2026-06-01", "End": "2026-06-02"},
        "Groups": [{"Keys": ["EC2", "us-east-1"], "Metrics": {
            "UnblendedCost": {"Amount": amount, "Unit": unit},
        }}],
    }]}


def test_cost_api_rounding_and_subcent_fallback():
    start, end = date(2026, 6, 1), date(2026, 6, 2)
    rows = parse_cost_pages([cost_response()], start, end)
    assert rows[0]["cost_cents"] == 124
    assert rows[0]["department"] == "Unallocated"
    assert parse_cost_pages([cost_response("0.0000000037")], start, end) == []


def test_cost_api_accepts_floci_utc_midnight_timestamps():
    response = cost_response()
    response["ResultsByTime"][0]["TimePeriod"] = {
        "Start": "2026-06-01T00:00:00Z", "End": "2026-06-02T00:00:00Z",
    }
    assert len(parse_cost_pages([response], date(2026, 6, 1), date(2026, 6, 2))) == 1


def test_cost_api_rejects_unsupported_units_and_incomplete_history():
    start, end = date(2026, 6, 1), date(2026, 6, 2)
    with pytest.raises(ValueError, match="USD"):
        parse_cost_pages([cost_response(unit="EUR")], start, end)
    with pytest.raises(ValueError, match="incomplete"):
        parse_cost_pages([cost_response()], start, date(2026, 6, 3))
