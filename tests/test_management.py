from decimal import Decimal

import pandas as pd
import pytest

from services.allocation import (
    ALLOCATION_DIMENSIONS, FLOCI_TAGS, allocate, allocation_totals, read_sample_tags, review_tags,
)
from services.billing import RETRIEVED, select_month, synthetic_rows
from services.budgets import (
    DEFAULT_PLAN, FLOCI_PLAN, LOCAL_PLAN, BudgetStore, compare_budgets, floci_limits, status, usd_to_cents,
)
from services.estimate import usd
from services.optimization import MONTH, billing_scopes, evaluate, read_evidence
from services.reporting import build_history, make_report
from services.utilization import assess_rightsizing, read_profiles, samples, summarize, utilization_review


@pytest.fixture(scope="module")
def historical():
    return synthetic_rows()


@pytest.mark.parametrize(("cents", "expected"), [
    (4999, "Below 50%"), (5000, "Normal"), (7999, "Normal"), (8000, "Warning"),
    (9999, "Warning"), (10000, "Budget reached"), (10001, "Budget exceeded"),
])
def test_thresholds(cents, expected):
    assert status(cents, 10000) == expected


@pytest.mark.parametrize("value", ["0", "-1.00", "2.001", "NaN", "1e99999999", "100000000.01", "bad"])
def test_invalid_budget_amount(value):
    with pytest.raises(ValueError, match="Enter a USD budget"):
        usd_to_cents(value)


def test_budget_create_edit_persist_and_keep_periods_isolated(tmp_path):
    path = tmp_path / "budgets.sqlite3"
    store = BudgetStore(path)
    store.save(MONTH, "Analytics", "1600.25")
    store.save(MONTH - 1, "Analytics", "1400")
    store.save(MONTH, "Analytics", "1650.25")
    assert BudgetStore(path).limits() == {("2026-10", "Analytics"): 140000, ("2026-11", "Analytics"): 165025}


def test_budget_reconciliation_and_sources(historical):
    sample = {
        "BudgetType": "COST", "TimeUnit": "MONTHLY",
        "BudgetLimit": {"Unit": "USD", "Amount": "1550"},
        "TimePeriod": {"Start": "2026-10-01", "End": "2026-12-01"},
        "CostFilters": {"TagKeyValue": ["user:Department$Analytics"]},
    }
    assert floci_limits([sample], MONTH) == {"Analytics": 155000}
    assert floci_limits([sample, sample], MONTH) == {}
    assert floci_limits([sample], MONTH + 1) == {}
    default = compare_budgets(historical, MONTH, {}, [])
    assert sum(row.limit for row in default) == 700000
    assert sum(row.spent for row in default) == 589056
    assert {row.department: row.status for row in default} == {
        "Development": "Normal", "E-commerce": "Warning", "Analytics": "Budget exceeded",
        "Customer Services": "Below 50%", "IT Operations": "Warning",
    }
    analytics = next(row for row in default if row.department == "Analytics")
    assert (analytics.source, analytics.remaining, analytics.overspend, analytics.utilization) == (
        DEFAULT_PLAN, 0, 3570, Decimal("102.38"),
    )
    emulated = compare_budgets(historical, MONTH, {}, [sample])[2]
    saved = compare_budgets(historical, MONTH, {(str(MONTH), "Analytics"): 160000}, [sample])[2]
    assert (emulated.source, emulated.limit) == (FLOCI_PLAN, 155000)
    assert (saved.source, saved.limit) == (LOCAL_PLAN, 160000)
    no_department = historical.assign(department="Unallocated", data_source=RETRIEVED)
    assert all(row.spent is None and row.status == "Spending unavailable"
               for row in compare_budgets(no_department, MONTH, {}, []))


def test_utilization_stats_and_rightsizing_share_phase_three_evidence(historical):
    scopes = billing_scopes(select_month(historical, MONTH))
    evidence = read_evidence()
    results = utilization_review(scopes, evidence)
    assert results["analytics-ec2"][3].status == "High CPU demand"
    assert results["dev-ec2"][3].status == "Idle subset review"
    _, _, series, assessment = results["shop-ec2"]
    pd.testing.assert_frame_equal(series, utilization_review(scopes, evidence)["shop-ec2"][2])
    summary = summarize(series).set_index("Metric")
    assert list(summary["Samples"]) == [30, 30, 30]
    assert list(summary["p95"]) == [24, 31, 18]
    assert list(summary["Peak"]) == [34, 42, 27]
    assert summary.loc["CPU (%)", "Average"] == pytest.approx(series["CPU (%)"].sum() / 30)
    rec = next(item for item in evaluate(scopes, evidence) if item.id == "rightsizing:shop-ec2")
    assert assessment.recommendation == rec and usd(rec.savings) == Decimal("324.98")


def test_rightsizing_withheld_without_peak_and_safety_evidence(historical):
    scopes = billing_scopes(select_month(historical, MONTH))
    evidence = read_evidence()
    recommendations = evaluate(scopes, evidence)
    scope = scopes["shop-ec2"]
    profile = read_profiles()["profiles"]["shop-ec2"]
    metrics = samples(scope.resource_id, profile, evidence["resources"][scope.resource_id])
    assert assess_rightsizing(scope, profile, metrics.iloc[:-1], evidence, recommendations).recommendation is None
    for flag in ("storage_io_reviewed", "availability_replay_passed"):
        result = assess_rightsizing(scope, {**profile, flag: False}, metrics, evidence, recommendations)
        assert result.status == "Insufficient evidence"
    peak = metrics.copy()
    peak.loc[peak["Memory (%)"].idxmax(), "Memory (%)"] = 90
    result = assess_rightsizing(scope, profile, peak, evidence, recommendations)
    assert result.status == "Candidate withheld" and result.recommendation is None


def test_allocation_reconciles_all_dimensions_and_matches_phase_three_tags(historical):
    period = select_month(historical, MONTH)
    tagged = allocate(period, {}, read_sample_tags())
    assert len(tagged) == 16
    assert tagged.groupby("tag_status")["cost_cents"].sum().to_dict() == {
        "Complete": 567705, "Incomplete": 16245, "Untagged": 5106,
    }
    for name, unallocated in zip(ALLOCATION_DIMENSIONS, [5106, 15168, 11289], strict=True):
        buckets = allocation_totals(tagged, name)
        assert buckets["cost_cents"].sum() == period["cost_cents"].sum() == 589056
        assert buckets.loc[~buckets["allocated"], "cost_cents"].sum() == unallocated
    support = tagged.set_index("resource_id").loc["support-dynamodb"]
    assert support["missing_tags"] == "Project, Owner, CostCenter"
    present = read_evidence()["resources"]["support-dynamodb"]["tags"]["present"]
    assert set(present) == {key for key in ("Department", "Project", "Environment", "Owner", "CostCenter") if support[key]}
    assert review_tags({"Owner": "   "})[0] == "Untagged"
    assert review_tags({"Department": " Dev "})[0:2] == ("Incomplete", {"Department": "Dev"})


def test_allocation_matches_only_exact_arn_and_keeps_unidentified_cost(historical):
    arn = "arn:aws:ec2:us-east-1:000000000000:instance/i-0123456789"
    rows = historical.head(2).copy()
    rows["resource_id"] = [arn, ""]
    rows["data_source"] = RETRIEVED
    tags = allocate(rows, {arn: {"Department": "Untagged"}, "unrelated": {"Department": "Other"}}, read_sample_tags())
    assert set(tags["tag_status"]) == {"Incomplete", "No tag evidence"}
    assert tags.loc[tags["resource_id"].eq(arn), "tag_source"].item() == FLOCI_TAGS
    grouped = allocation_totals(tags, "Department")
    assert grouped.loc[grouped["allocated"], "allocation"].item() == "Untagged"
    assert grouped["cost_cents"].sum() == rows["cost_cents"].sum()


def test_cross_module_historical_balance_and_original_portfolio(historical):
    history = build_history(historical)
    allocated = allocate(select_month(historical, MONTH), {}, read_sample_tags())
    budgets = compare_budgets(historical, MONTH, {}, [])
    portfolio = make_report(history, {item.id for item in history.recommendations}, MONTH.start_time.date())
    assert Decimal(sum(row.spent for row in budgets)) / 100 == Decimal(int(allocated.cost_cents.sum())) / 100
    assert history.baseline == Decimal("5890.56")
    assert portfolio.projection.budget == Decimal(5000) and sum(row.limit for row in budgets) == 700000
    assert usd(portfolio.projection.savings) == Decimal("899.62")
