from dataclasses import replace
from decimal import Decimal

import pytest

from services.estimate import usd
from services.floci_client import EMPTY, ApiResult
from services.storage import Cohort, backup_retention, lifecycle_cost, load_storage_example, preferred_class, storage_tiers


def tiers():
    return storage_tiers("us-east-1", 1500, lambda *_: ApiResult(EMPTY, "Offline"))


def test_default_cohorts_and_total_cost():
    _, examples, _ = load_storage_example()
    current, selected = [], []
    for example in examples:
        priced = tuple(lifecycle_cost(example, tier) for tier in tiers())
        current.append(priced[0].monthly)
        selected.append(preferred_class(priced))
    assert [cost.tier.name for cost in selected] == [
        "Standard", "Standard", "Glacier Instant Retrieval", "Glacier Instant Retrieval", "Standard-IA",
    ]
    assert usd(sum(current)) == Decimal("34.86")
    assert usd(sum(cost.monthly for cost in selected)) == Decimal("17.25")
    assert usd(sum(current) - sum(cost.monthly for cost in selected)) == Decimal("17.61")


def test_retrieval_gets_and_transition_lifetime():
    _, defaults, _ = load_storage_example()
    cohort = defaults[2]
    standard, ia, glacier = tiers()
    old = lifecycle_cost(cohort, standard)
    result = lifecycle_cost(cohort, glacier)
    assert old.monthly == Decimal("11.5012")
    assert result.storage == 2
    assert result.requests == Decimal("0.03")
    assert result.retrieval == Decimal("0.60")
    assert result.transition == Decimal("0.10")
    assert result.transition_monthly == Decimal("0.10") / 9
    assert not result.blockers
    reads = replace(cohort, retrieved_gb=5000)
    priced = tuple(lifecycle_cost(reads, tier) for tier in (standard, ia, glacier))
    assert preferred_class(priced).tier.name == "Standard"


def test_duration_age_and_small_object_floor():
    _, ia, glacier = tiers()
    small = Cohort("Small", 1, 16384, 10, 30, 10, 0, "Rare")
    result = lifecycle_cost(small, glacier)
    assert result.billed_gb == 2
    assert result.storage == Decimal("0.008")
    assert result.early_deletion_monthly == Decimal("0.016")
    assert len(result.blockers) == 2
    assert len(lifecycle_cost(small, glacier, override_small=True).blockers) == 1
    assert "Needs at least 30 days" in lifecycle_cost(small, ia).blockers[0]
    boundary = replace(small, age=30, remaining=90, objects=8192)
    assert not lifecycle_cost(boundary, glacier).blockers


def retention(**edits):
    args = {"volume": 600, "eligible": 400, "current": 35, "proposed": 21, "required": 21,
            "rate": Decimal("0.052"), "legal_hold": False, "immutable": False,
            "chain_independent": True, "restore_verified": True}
    return backup_retention(**(args | edits))


def test_backup_retention_proportional_only_on_eligible_volume():
    model = retention()
    assert model.current_cost == Decimal("31.20")
    assert model.optimized_gb == Decimal(440)
    assert model.optimized_cost == Decimal("22.88")
    assert model.savings == Decimal("8.32")
    assert retention(proposed=35).savings == 0
    assert retention(eligible=0).savings == 0
    assert retention(current=20, proposed=20).blockers


@pytest.mark.parametrize("edits, message", [
    ({"legal_hold": True}, "legal hold"),
    ({"immutable": True}, "Vault Lock"),
    ({"chain_independent": False}, "incremental"),
    ({"proposed": 20}, "recovery"),
    ({"restore_verified": False}, "restore tests"),
])
def test_backup_guard_blocks_savings(edits, message):
    model = retention(**edits)
    assert model.savings == 0
    assert any(message in text for text in model.blockers)


@pytest.mark.parametrize("edits", [{"proposed": 36}, {"eligible": 601}, {"rate": Decimal("NaN")}])
def test_backup_invalid_values(edits):
    with pytest.raises(ValueError):
        retention(**edits)
