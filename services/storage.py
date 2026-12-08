"""Model monthly-equivalent S3 lifecycle costs and guarded backup retention."""

import json
from dataclasses import dataclass
from decimal import Decimal

from config import ROOT
from services.estimate import CONFIGURATIONS, STORAGE_TIER_LIMIT, Component, Rate, component_rate, require_integer, unit_cost
from services.optimization import Rules

MONTH_DAYS = 30
ZERO = Decimal(0)
KIB_PER_GIB = 1024 ** 2
DEFAULT_RULES = Rules()


@dataclass(frozen=True)
class Tier:
    name: str
    price: Rate
    get_per_thousand: Decimal
    retrieval_per_gb: Decimal
    transition_per_thousand: Decimal
    minimum_age: int
    minimum_days: int
    minimum_kib: int


@dataclass(frozen=True)
class Cohort:
    name: str
    gb: int
    objects: int
    age: int
    remaining: int
    gets: int
    retrieved_gb: int
    access: str

    def __post_init__(self):
        require_integer(self.gb, "Stored GB", 1, STORAGE_TIER_LIMIT)
        require_integer(self.objects, "Object count", 1, 1_000_000_000)
        require_integer(self.age, "Object age", 0, 36500)
        require_integer(self.remaining, "Remaining life", 1, 36500)
        require_integer(self.gets, "Monthly GET requests", 0, 1_000_000_000)
        require_integer(self.retrieved_gb, "Monthly retrieved GB", 0, 1_000_000_000)
        if self.retrieved_gb and not self.gets:
            raise ValueError("Retrieved GB requires at least one GET request.")

    @property
    def average_kib(self) -> Decimal:
        return Decimal(self.gb) * KIB_PER_GIB / self.objects


@dataclass(frozen=True)
class StorageCost:
    tier: Tier
    billed_gb: Decimal
    storage: Decimal
    requests: Decimal
    retrieval: Decimal
    transition: Decimal
    transition_monthly: Decimal
    early_deletion_monthly: Decimal
    blockers: tuple[str, ...] = ()

    @property
    def monthly(self) -> Decimal:
        return self.storage + self.requests + self.retrieval + self.transition_monthly + self.early_deletion_monthly


def load_storage_example() -> tuple[str, tuple[Cohort, ...], dict]:
    document = json.loads((ROOT / "data/storage/sample_workloads.json").read_text(encoding="utf-8"))
    return document["source"], tuple(Cohort(**item) for item in document["objects"]), document["warm_backup"]


def storage_tiers(region: str, total_gb: int, lookup) -> tuple[Tier, ...]:
    require_integer(total_gb, "S3 Standard tier total GB", 1, STORAGE_TIER_LIMIT)
    offers = lookup("S3", region)
    standard = component_rate(CONFIGURATIONS["s3-standard"].components[0], region, offers, Decimal(total_gb))
    assumptions = (
        ("Standard-IA", "TimedStorage-SIA", DEFAULT_RULES.ia_storage_rate, DEFAULT_RULES.ia_get_per_thousand,
         DEFAULT_RULES.ia_retrieval_rate, DEFAULT_RULES.ia_transition_per_thousand,
         30, DEFAULT_RULES.ia_minimum_days, DEFAULT_RULES.ia_minimum_kib),
        ("Glacier Instant Retrieval", "TimedStorage-GIR", Decimal("0.004"), Decimal("0.01"),
         Decimal("0.03"), Decimal("0.02"), 0, 90, 128),
    )
    tiers = [Tier("Standard", standard, Decimal("0.0004"), ZERO, ZERO, 0, 0, 0)]
    for name, usage, amount, get, retrieval, transition, age, duration, minimum_kib in assumptions:
        component = Component(usage, name, "GB-month", "GB-Mo", {"usagetype": usage})
        rate = component_rate(component, region, offers, Decimal(total_gb), assumption=Rate(
            amount, "Illustrative lifecycle storage rate", "Illustrative rate used across the three selectable regions."
        ))
        tiers.append(Tier(name, rate, get, retrieval, transition, age, duration, minimum_kib))
    return tuple(tiers)


def lifecycle_cost(
    cohort: Cohort, tier: Tier, *, horizon_months: int = DEFAULT_RULES.transition_months, override_small: bool = False,
) -> StorageCost:
    require_integer(horizon_months, "Transition horizon", 1, 120)
    size_floor = Decimal(cohort.objects) * tier.minimum_kib / KIB_PER_GIB
    billed = max(Decimal(cohort.gb), size_floor)
    storage = unit_cost(billed, tier.price.amount)
    retrieval = unit_cost(cohort.retrieved_gb, tier.retrieval_per_gb)
    requests = unit_cost(Decimal(cohort.gets) / 1000, tier.get_per_thousand)
    transition = unit_cost(Decimal(cohort.objects) / 1000, tier.transition_per_thousand)
    months = min(Decimal(horizon_months), Decimal(cohort.remaining) / MONTH_DAYS)
    shorter_by = max(0, tier.minimum_days - cohort.remaining)
    # Normalize a prorated short-retention charge over the cohort's expected active lifetime.
    early = storage * shorter_by / cohort.remaining
    blockers = []
    if cohort.age < tier.minimum_age:
        blockers.append(f"Needs at least {tier.minimum_age} days in Standard before transition.")
    if shorter_by:
        blockers.append(f"Remaining lifetime is below the {tier.minimum_days}-day minimum.")
    if cohort.average_kib < tier.minimum_kib and not override_small:
        blockers.append(f"The modeled objects are below the default {tier.minimum_kib} KiB transition filter.")
    return StorageCost(tier, billed, storage, requests, retrieval, transition, transition / months, early, tuple(blockers))


def preferred_class(costs: tuple[StorageCost, ...]) -> StorageCost:
    return min((cost for cost in costs if not cost.blockers), key=lambda cost: cost.monthly)


@dataclass(frozen=True)
class Retention:
    current_cost: Decimal
    optimized_cost: Decimal
    optimized_gb: Decimal
    blockers: tuple[str, ...]

    @property
    def savings(self) -> Decimal:
        return self.current_cost - self.optimized_cost


def backup_retention(
    volume: int, eligible: int, current: int, proposed: int, required: int, rate: Decimal, *,
    legal_hold: bool, immutable: bool, chain_independent: bool, restore_verified: bool,
) -> Retention:
    require_integer(volume, "Current warm backup GB", 1, 10_000_000)
    require_integer(eligible, "Eligible warm backup GB", 0, volume)
    for days in (current, proposed, required):
        require_integer(days, "Retention", 1, 36500)
    if proposed > current:
        raise ValueError("Proposed retention must be no longer than current retention in this reduction model.")
    if not rate.is_finite() or not 0 <= rate <= 1000:
        raise ValueError("Warm backup storage rate must be finite and from USD 0 to 1,000.")
    blockers = []
    if proposed < required:
        blockers.append(f"Proposed retention falls below the {required}-day recovery or compliance requirement.")
    if proposed < current:
        if legal_hold:
            blockers.append("A legal hold prevents this retention reduction.")
        if immutable:
            blockers.append("Immutable recovery points or Vault Lock prevent this retention reduction.")
        if not chain_independent:
            blockers.append("Shared incremental backup chains require verification of reclaimable storage.")
        if not restore_verified:
            blockers.append("Recovery and restore tests must be verified before modeling a reduction.")
    optimized = Decimal(volume)
    if not blockers:
        optimized -= Decimal(eligible) * (current - proposed) / current
    return Retention(unit_cost(volume, rate), unit_cost(optimized, rate), optimized, tuple(blockers))
