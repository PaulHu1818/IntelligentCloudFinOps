from copy import deepcopy
from dataclasses import replace
from decimal import Decimal

import pytest

from services.billing import synthetic_rows
from services.estimate import usd
from services.optimization import Rules, assess, combine, evaluate, gap_display, read_evidence
from services.reporting import build_history


@pytest.fixture(scope="module")
def history():
    return build_history(synthetic_rows())


def test_eight_evidence_backed_recommendations_rank_and_scope(history):
    rows = history.recommendations
    assert len(rows) == 8
    assert len({r.finding.category for r in rows}) == len({r.id for r in rows}) == 8
    assert [r.savings for r in rows] == sorted((r.savings for r in rows), reverse=True)
    assert [r.priority for r in rows] == ["High"] * 3 + ["Medium"] * 2 + ["Low"] * 3
    assert all(0 <= r.savings <= r.scope.cost and r.source and r.finding.evidence for r in rows)
    assert rows[-1].finding.category == "Cost allocation tags"
    assert rows[-1].savings == 0 and rows[-1].savings_pct is None


@pytest.mark.parametrize(("resource", "rule", "field", "value"), [
    ("shop-ec2", "rightsizing", "memory_p95", None),
    ("shop-ec2", "rightsizing", "network_p95_pct", 99),
    ("shop-ec2", "rightsizing", "peak_replay_passed", False),
    ("dev-ec2", "idle", "jobs_seen", 1),
    ("dev-ec2", "idle", "idle_hours", 10000),
    ("shop-ec2", "commitment", "stable_months", 2),
    ("shop-ec2", "scaling", "capacity_replay_passed", False),
    ("analytics-s3", "storage_cleanup", "retention_review_clear", False),
    ("shop-s3", "storage_class", "minimum_object_kib", 64),
    ("shop-s3", "storage_class", "minimum_remaining_days", 29),
    ("shop-s3", "storage_class", "retrieval_gb_month", 200),
    ("ops-backup", "backup", "proposed_days", 20),
    ("ops-backup", "backup", "retention_independent_chains", False),
    ("support-dynamodb", "tags", "present", ["Department", "Project", "Environment", "Owner", "CostCenter"]),
])
def test_rule_withholds_recommendation_without_eligible_evidence(history, resource, rule, field, value):
    evidence = deepcopy(read_evidence())
    metrics = evidence["resources"][resource][rule]
    if value is None:
        metrics.pop(field)
    else:
        metrics[field] = value
    results = evaluate(history.scopes, evidence)
    assert f"{rule}:{resource}" not in {result.id for result in results}
    assert len(results) == 7


def test_configurable_policy_and_unbilled_resource(history):
    evidence = read_evidence()
    evidence["resources"]["unbilled"] = evidence["resources"]["shop-ec2"]
    results = evaluate(history.scopes, evidence, Rules(utilization_days=31))
    assert all(rec.scope.resource_id != "unbilled" for rec in results)
    assert not {"Rightsizing", "Idle compute", "Peak-demand scaling"} & {rec.finding.category for rec in results}


def test_individual_financial_formulas_and_storage_fees(history):
    rows = {r.finding.category: r for r in history.recommendations}
    assert usd(rows["Rightsizing"].savings) == Decimal("324.98")
    assert rows["Rightsizing"].optimized_cost == Decimal("1299.936")
    assert usd(rows["Commitment"].savings) == Decimal("359.98")
    assert usd(rows["Storage cleanup"].savings) == Decimal("28.80")
    assert usd(rows["Backup retention"].savings) == Decimal("83.19")
    lifecycle = rows["Storage lifecycle"]
    assert usd(lifecycle.savings) == Decimal("39.64")
    assert usd(lifecycle.finding.fixed_cost) == Decimal("0.63")
    assert lifecycle.finding.saving(Decimal("0.01")) == 0
    expensive = replace(Rules(), ia_retrieval_rate=Decimal("20"))
    assert "Storage lifecycle" not in {
        rec.finding.category for rec in evaluate(history.scopes, read_evidence(), expensive)
    }


def test_scope_reconciliation_and_duplicate_detection(history):
    rec = history.recommendations[0]
    with pytest.raises(ValueError, match="Duplicate"):
        combine(history.scopes, [rec, rec])
    with pytest.raises(ValueError, match="Duplicate"):
        combine(history.scopes, [rec, replace(rec, id="new-id-same-action")])
    with pytest.raises(ValueError, match="billed scope"):
        combine(history.scopes, [replace(rec, scope=replace(rec.scope, cost=Decimal("99999")))])
    with pytest.raises(ValueError, match="savings model"):
        combine(history.scopes, [replace(rec, finding=replace(rec.finding, fraction=Decimal("1.5")))])


def test_overlap_sequence_and_selection(history):
    decisions = {item.recommendation.finding.category: item for item in combine(history.scopes, history.recommendations)}
    resize = decisions["Rightsizing"]
    commitment = decisions["Commitment"]
    scaling = decisions["Peak-demand scaling"]
    assert commitment.applied == commitment.recommendation.finding.saving(resize.recommendation.optimized_cost)
    assert commitment.applied < commitment.recommendation.savings
    assert scaling.applied == 0 and "overlaps" in scaling.note
    assert decisions["Cost allocation tags"].applied == 0
    assert usd(sum(row.applied for row in decisions.values())) == Decimal("899.62")
    assert combine(history.scopes, list(reversed(history.recommendations))) == list(decisions.values())
    alternative = combine(history.scopes, [resize.recommendation, scaling.recommendation])
    assert usd(sum(row.applied for row in alternative)) == Decimal("564.97")
    assert combine(history.scopes, []) == []


def test_targets_are_assessed_separately_before_display_rounding():
    baseline = Decimal("5890.56")
    a = assess(baseline, Decimal("883.58"))
    assert a.target_a.required == Decimal("883.584")
    assert not a.target_a.met and gap_display(a.target_a.remaining) == Decimal("0.01")
    assert not a.target_b.met
    a_only = assess(baseline, Decimal("885"))
    assert a_only.target_a.met and not a_only.target_b.met
    assert a_only.target_b.remaining == Decimal("5.56")
    both = assess(baseline, Decimal("890.56"))
    assert both.target_a.met and both.target_b.met and both.projected == 5000
    assert assess(Decimal("5000"), Decimal(0)).target_b.met
    with pytest.raises(ValueError, match="nonnegative"):
        assess(baseline, baseline + 1)
