"""Evidence-driven recommendations and conflict-aware scenario projections."""

import json
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_CEILING
from pathlib import Path

import pandas as pd

from config import DEMO_END, DEMO_MONTHLY_BUDGET_USD, DEMO_REDUCTION_PCT, ROOT
from services.billing import SIMULATED
from services.estimate import COMMITMENT_FRACTION, usd

ZERO = Decimal(0)
ONE = Decimal(1)
MONTH = pd.Period(DEMO_END, "M") - 1
EVIDENCE_PATH = ROOT / "data/optimization/november_2026.json"
POTENTIAL = "Potential Savings — Not Yet Realized"
REQUIRED_TAGS = ("Department", "Project", "Environment", "Owner", "CostCenter")


@dataclass(frozen=True)
class Rules:
    utilization_days: int = 28
    resized_peak_pct: Decimal = Decimal("70")
    idle_cpu_pct: Decimal = Decimal("5")
    idle_memory_pct: Decimal = Decimal("20")
    idle_network_mbps: Decimal = Decimal("2")
    stable_months: int = 6
    peak_to_median: Decimal = Decimal("2")
    access_window_days: int = 90
    ia_minimum_days: int = 30
    ia_minimum_kib: int = 128
    ia_max_retrieval_fraction: Decimal = Decimal("0.05")
    ia_storage_rate: Decimal = Decimal("0.0125")
    ia_retrieval_rate: Decimal = Decimal("0.01")
    ia_get_per_thousand: Decimal = Decimal("0.001")
    ia_transition_per_thousand: Decimal = Decimal("0.01")
    transition_months: int = 12


@dataclass(frozen=True)
class Scope:
    resource_id: str
    service: str
    department: str
    region: str
    configuration: str
    cost: Decimal
    quantity: Decimal
    unit: str
    rate: Decimal


def billing_scopes(month: pd.DataFrame) -> dict[str, Scope]:
    scopes = {}
    if month.empty or set(month["data_source"]) != {SIMULATED} or set(month["currency"]) != {"USD"}:
        raise ValueError("Optimization requires simulated USD billing records.")
    if set(month["date"].dt.to_period("M")) != {MONTH}:
        raise ValueError(f"Optimization evidence applies to {MONTH}.")
    attributes = ("service", "department", "region", "configuration", "usage_unit", "rate_usd")
    for resource_id, group in month.groupby("resource_id"):
        if not resource_id or group[list(attributes)].isna().any().any() or group[list(attributes)].nunique().ne(1).any():
            raise ValueError(f"Billing scope {resource_id!r} is ambiguous.")
        service, department, region, config, unit, rate_text = (group[name].iloc[0] for name in attributes)
        cost = Decimal(int(group["cost_cents"].sum())) / 100
        rate = Decimal(rate_text)
        quantity = sum(map(Decimal, group["usage_quantity"]), ZERO)
        if cost < 0 or quantity < 0 or rate < 0:
            raise ValueError(f"Billing scope {resource_id!r} has a negative baseline.")
        scopes[resource_id] = Scope(resource_id, service, department, region, config, cost, quantity, unit, rate)
    return scopes


@dataclass(frozen=True)
class Finding:
    category: str
    issue: str
    evidence: str
    action: str
    assumptions: str
    risk: str
    fraction: Decimal = ZERO
    fixed_cost: Decimal = ZERO
    confidence: str = "Moderate · synthetic evidence"

    def saving(self, amount: Decimal) -> Decimal:
        return max(ZERO, min(amount, amount * self.fraction - self.fixed_cost))


@dataclass(frozen=True)
class Recommendation:
    id: str
    scope: Scope
    finding: Finding
    source: str
    status: str = "Proposed · validation pending"

    @property
    def savings(self) -> Decimal:
        return self.finding.saving(self.scope.cost)

    @property
    def optimized_cost(self) -> Decimal:
        return self.scope.cost - self.savings

    @property
    def savings_pct(self) -> Decimal | None:
        return 100 * self.savings / self.scope.cost if self.scope.cost and self.savings else None

    @property
    def priority(self) -> str:
        if self.savings >= 200:
            return "High"
        return "Medium" if self.savings >= 50 else "Low"


def measures(evidence: dict, *keys: str) -> tuple[Decimal, ...] | None:
    try:
        values = tuple(Decimal(str(evidence[key])) for key in keys)
    except (KeyError, TypeError, InvalidOperation):
        return None
    return values if all(value.is_finite() and value >= 0 for value in values) else None


def confirmed(data: dict, *keys: str) -> bool:
    return all(data.get(key) is True for key in keys)


def rightsizing(scope: Scope, data: dict, rules: Rules) -> Finding | None:
    values = measures(data, "days", "cpu_p95", "memory_p95", "network_p95_pct",
                      "candidate_cpu_capacity_pct", "candidate_memory_capacity_pct",
                      "candidate_network_capacity_pct", "candidate_rate_usd")
    if values is None or not confirmed(data, "peak_replay_passed"):
        return None
    days, cpu, memory, network, new_cpu, new_memory, new_network, rate = values
    if days < rules.utilization_days or not 0 < rate < scope.rate:
        return None
    pairs = ((cpu, new_cpu), (memory, new_memory), (network, new_network))
    if any(not 0 < capacity <= 100 or peak * 100 > rules.resized_peak_pct * capacity for peak, capacity in pairs):
        return None
    return Finding(
        "Rightsizing", "The fleet appears oversized against modeled peak demand.",
        f"{days:f} days. p95 CPU {cpu:f}%, memory {memory:f}%, network {network:f}%. "
        f"Candidate capacities are {new_cpu:f}%, {new_memory:f}% and {new_network:f}% of current. "
        "Synthetic peak replay passed.",
        "Pilot the smaller EC2 configuration and retain rollback capacity.",
        f"Same fleet hours. Effective rate falls from USD {scope.rate:f} to USD {rate:f} per instance-hour.",
        "Verify tail latency, burst credits, memory, network and failover during representative peaks.",
        ONE - rate / scope.rate,
    )


def idle(scope: Scope, data: dict, rules: Rules) -> Finding | None:
    values = measures(data, "days", "idle_hours", "cpu_p95", "memory_p95", "network_p95_mbps", "jobs_seen")
    if values is None or not confirmed(data, "dependency_review_clear"):
        return None
    days, hours, cpu, memory, network, jobs = values
    if (days < rules.utilization_days or not 0 < hours <= scope.quantity or jobs
            or cpu > rules.idle_cpu_pct or memory > rules.idle_memory_pct or network > rules.idle_network_mbps):
        return None
    return Finding(
        "Idle compute", "A subset of development instance-hours appears unused.",
        f"{days:f} days. {hours:f} billable idle hours with p95 CPU {cpu:f}%, memory {memory:f}%, "
        f"network {network:f} Mbps, no observed jobs and a clear synthetic dependency review.",
        "Confirm owners and stop the idle instances in a reversible pilot.",
        "Only observed idle compute hours are removed. Storage and other charges continue.",
        "Confirm low-frequency jobs, access patterns, and restart and recovery procedures.",
        hours / scope.quantity,
    )


def commitment(scope: Scope, data: dict, rules: Rules) -> Finding | None:
    values = measures(data, "stable_months", "stable_hours", "expected_term_months")
    if values is None or not confirmed(data, "eligible"):
        return None
    months, hours, term = values
    if months < rules.stable_months or term < 12 or not 0 < hours <= scope.quantity:
        return None
    return Finding(
        "Commitment", "A stable EC2 floor may qualify for a term discount.",
        f"{months:f} months of synthetic history indicate {hours:f} eligible hours per month "
        f"with {term:f} months of expected demand.",
        "Request an eligible one-year no-upfront quote for the stable floor.",
        f"Assumed {100 * (ONE - COMMITMENT_FRACTION):g}% discount on stable eligible hours. "
        "Models full use of the committed floor throughout the term.",
        "Underuse, configuration changes or ineligible rates can erase savings.",
        hours / scope.quantity * (ONE - COMMITMENT_FRACTION),
        confidence="Conditional · synthetic demand and illustrative discount",
    )


def scaling(scope: Scope, data: dict, rules: Rules) -> Finding | None:
    values = measures(data, "days", "peak_to_median", "modeled_hours_avoided", "minimum_instances")
    if values is None or not confirmed(data, "capacity_replay_passed"):
        return None
    days, peak, hours, minimum = values
    if days < rules.utilization_days or peak < rules.peak_to_median or minimum < 1 or not 0 < hours < scope.quantity:
        return None
    return Finding(
        "Peak-demand scaling", "Fixed capacity is billed during lower-demand periods.",
        f"{days:f} days. The synthetic peak is {peak:f} times median demand. Capacity replay modeled "
        f"{hours:f} avoided instance-hours while retaining at least {minimum:f} web instances.",
        "Pilot demand-based scaling with the modeled minimum capacity.",
        "Only EC2 compute hours change. Existing load balancer charges are retained. Assumes same effective rate.",
        "Check warm-up, failover capacity, load balancer traffic charges, and request latency.",
        hours / scope.quantity,
        confidence="Conditional · synthetic capacity replay",
    )


def storage_cleanup(scope: Scope, data: dict, rules: Rules) -> Finding | None:
    values = measures(data, "duplicate_gb_month")
    if values is None or not confirmed(data, "checksum_verified", "source_copy_retained", "retention_review_clear"):
        return None
    quantity, = values
    if not 0 < quantity <= scope.quantity:
        return None
    return Finding(
        "Storage cleanup", "Duplicate analytics data occupies paid S3 storage.",
        f"{quantity:f} GB-month of duplicates with matching checksums, a retained source copy and a clear synthetic retention review.",
        "Confirm references and remove only the reviewed duplicate copies.",
        "Proportional storage charge reduction. Assumes verified duplicates are removed for the full month.",
        "Check versioning, legal holds, downstream references and recovery before removal.",
        quantity / scope.quantity,
    )


def storage_class(scope: Scope, data: dict, rules: Rules) -> Finding | None:
    values = measures(data, "eligible_gb_month", "object_count", "minimum_object_kib", "minimum_age_days",
                      "minimum_remaining_days", "retrieval_gb_month", "get_requests_month", "access_window_days")
    if values is None:
        return None
    quantity, objects, size, age, remaining, retrieved, requests, window = values
    if (not 0 < quantity <= scope.quantity or objects < 1 or size < rules.ia_minimum_kib
            or min(age, remaining) < rules.ia_minimum_days or window < rules.access_window_days
            or retrieved > quantity * rules.ia_max_retrieval_fraction or scope.rate <= rules.ia_storage_rate):
        return None
    fees = (retrieved * rules.ia_retrieval_rate + requests / 1000 * rules.ia_get_per_thousand
            + objects / 1000 * rules.ia_transition_per_thousand / rules.transition_months)
    return Finding(
        "Storage lifecycle", "Infrequently accessed product media remains in S3 Standard.",
        f"{quantity:f} GB-month across {objects:f} objects, minimum {size:f} KiB, age {age:f} days, "
        f"expected remaining {remaining:f} days. {window:f}-day access inventory implies {retrieved:f} GB "
        f"and {requests:f} GETs per month.",
        "Pilot Standard-IA for the reviewed eligible objects and monitor retrieval.",
        f"USD {rules.ia_storage_rate:f}/GB-month storage, USD {rules.ia_retrieval_rate:f}/GB retrieved, "
        f"USD {rules.ia_get_per_thousand:f}/1,000 GETs and USD {rules.ia_transition_per_thousand:f}/1,000 transitions. "
        f"Transition fees spread over {rules.transition_months} months. Minimum {rules.ia_minimum_days} days "
        f"and {rules.ia_minimum_kib} KiB. Excludes transfer and request spikes.",
        "Early deletion and increased reads can reduce savings. Confirm retention and consumption before transition.",
        quantity / scope.quantity * (ONE - rules.ia_storage_rate / scope.rate), fees,
        "Conditional · synthetic access inventory and assumed rates",
    )


def backup(scope: Scope, data: dict, rules: Rules) -> Finding | None:
    values = measures(data, "warm_retention_days", "proposed_days", "required_days", "eligible_gb_month")
    if values is None or not confirmed(data, "no_legal_hold", "restore_test_passed", "retention_independent_chains"):
        return None
    current, proposed, minimum, quantity = values
    if not 0 < minimum <= proposed < current or not 0 < quantity <= scope.quantity:
        return None
    return Finding(
        "Backup retention", "Verified warm backups are kept past the modeled recovery requirement.",
        f"{quantity:f} eligible warm GB-month. Current retention {current:f} days and required {minimum:f} days. "
        "Synthetic review shows a passed restore test, independent retention chains and no legal hold.",
        f"Pilot {proposed:f}-day warm retention for eligible recovery points.",
        "Storage for eligible chains scales linearly with retention at steady state. "
        "Excludes locked points and shared incremental chains.",
        "Confirm recovery objectives, retention policies, legal holds, and observed restore outcomes before applying.",
        quantity / scope.quantity * (current - proposed) / current,
        confidence="Conditional · synthetic retention and restore evidence",
    )


def tags(scope: Scope, data: dict, rules: Rules) -> Finding | None:
    present = data.get("present")
    if not isinstance(present, list) or not all(isinstance(tag, str) for tag in present):
        return None
    missing = [tag for tag in REQUIRED_TAGS if tag not in present]
    if not missing:
        return None
    return Finding(
        "Cost allocation tags", "Required allocation tags are missing.",
        f"Synthetic tag inventory lacks {', '.join(missing)}.",
        "Confirm the owning teams and add the missing allocation tags.",
        "Cost visibility improvement. No direct savings mechanism is modeled.",
        "Validate tag values with resource owners before using them for chargeback.",
    )


RULES = (
    ("rightsizing", "EC2", "instance-hours", rightsizing),
    ("idle", "EC2", "instance-hours", idle),
    ("commitment", "EC2", "instance-hours", commitment),
    ("scaling", "EC2", "instance-hours", scaling),
    ("storage_cleanup", "S3", "GB-month", storage_cleanup),
    ("storage_class", "S3", "GB-month", storage_class),
    ("backup", "AWS Backup", "GB-month", backup),
    ("tags", None, None, tags),
)


def evaluate(scopes: dict[str, Scope], evidence: dict, settings: Rules = Rules()) -> list[Recommendation]:
    if evidence.get("month") != str(MONTH) or not evidence.get("source"):
        raise ValueError("Optimization evidence must identify the billing month and its source.")
    recommendations = []
    for resource_id, observations in evidence["resources"].items():
        scope = scopes.get(resource_id)
        if scope is None:
            continue
        for key, service, unit, rule in RULES:
            if key not in observations or (service and (scope.service, scope.unit) != (service, unit)):
                continue
            finding = rule(scope, observations[key], settings)
            if finding and (finding.saving(scope.cost) or key == "tags"):
                recommendations.append(Recommendation(
                    f"{key}:{resource_id}", scope, finding, f"{SIMULATED} + {evidence['source']}",
                ))
    return sorted(recommendations, key=lambda rec: (-rec.savings, rec.id))


def read_evidence(path: Path = EVIDENCE_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Decision:
    recommendation: Recommendation
    applied: Decimal
    note: str


CAPACITY = {"Idle compute", "Commitment", "Peak-demand scaling"}
STORAGE = {"Storage cleanup", "Storage lifecycle"}
CATEGORY_SERVICES = {
    **dict.fromkeys(CAPACITY | {"Rightsizing"}, "EC2"),
    **dict.fromkeys(STORAGE, "S3"),
    "Backup retention": "AWS Backup",
    "Cost allocation tags": None,
}


def combine(scopes: dict[str, Scope], selected: list[Recommendation]) -> list[Decision]:
    grouped = defaultdict(list)
    seen = set()
    seen_categories = set()
    for rec in selected:
        scope = scopes.get(rec.scope.resource_id)
        category_key = (rec.scope.resource_id, rec.finding.category)
        if rec.id in seen or category_key in seen_categories:
            raise ValueError(f"Duplicate recommendation: {rec.id}.")
        if scope != rec.scope:
            raise ValueError(f"Recommendation {rec.id} does not match its billed scope.")
        category = rec.finding.category
        if category not in CATEGORY_SERVICES or CATEGORY_SERVICES[category] not in {None, scope.service}:
            raise ValueError(f"Recommendation {rec.id} has an invalid category for its scope.")
        if (not rec.finding.fraction.is_finite() or not rec.finding.fixed_cost.is_finite()
                or not ZERO <= rec.finding.fraction <= ONE or rec.finding.fixed_cost < ZERO):
            raise ValueError(f"Recommendation {rec.id} has an invalid savings model.")
        seen.add(rec.id)
        seen_categories.add(category_key)
        grouped[scope.resource_id].append(rec)

    results = []
    for resource_id, group in sorted(grouped.items()):
        remaining = scopes[resource_id].cost
        for rec in group:
            if rec.finding.category == "Rightsizing":
                saved = rec.finding.saving(remaining)
                results.append(Decision(rec, saved, "Applied first to lower the eligible compute rate."))
                remaining -= saved
        for exclusive in (CAPACITY, STORAGE, {"Backup retention"}):
            alternatives = [rec for rec in group if rec.finding.category in exclusive]
            if not alternatives:
                continue
            base = remaining
            alternatives.sort(key=lambda rec: (-rec.finding.saving(base), rec.id))
            winner, *overlaps = alternatives
            saved = winner.finding.saving(base)
            note = "Applied to the billed scope."
            if base < winner.scope.cost:
                note = f"Applied to the adjusted USD {usd(base):,.2f} scope after rightsizing."
            results.append(Decision(winner, saved, note))
            remaining -= saved
            for rec in overlaps:
                results.append(Decision(rec, ZERO, f"Excluded: overlaps with {winner.id} on the same billed scope."))
        for rec in group:
            if rec.finding.category == "Cost allocation tags":
                results.append(Decision(rec, ZERO, "Governance recommendation with no direct savings."))
    return results


@dataclass(frozen=True)
class Target:
    label: str
    required: Decimal
    remaining: Decimal

    @property
    def met(self) -> bool:
        return self.remaining == ZERO


@dataclass(frozen=True)
class Projection:
    baseline: Decimal
    budget: Decimal
    savings: Decimal
    target_a: Target
    target_b: Target

    @property
    def projected(self) -> Decimal:
        return self.baseline - self.savings

    @property
    def savings_pct(self) -> Decimal:
        return 100 * self.savings / self.baseline if self.baseline else ZERO


def assess(baseline: Decimal, savings: Decimal) -> Projection:
    if not baseline.is_finite() or not savings.is_finite() or not ZERO <= savings <= baseline:
        raise ValueError("Combined savings must fit within the nonnegative billing baseline.")
    budget = Decimal(DEMO_MONTHLY_BUDGET_USD)
    a = baseline * Decimal(DEMO_REDUCTION_PCT) / 100
    b = max(ZERO, baseline - budget)
    return Projection(
        baseline, budget, savings,
        Target(f"Target A · {DEMO_REDUCTION_PCT}% reduction", a, max(ZERO, a - savings)),
        Target(f"Target B · USD {budget:,.0f} monthly budget", b, max(ZERO, b - savings)),
    )


def gap_display(value: Decimal) -> Decimal:
    """Show the next whole cent required without rounding target comparisons."""
    return value.quantize(Decimal("0.01"), rounding=ROUND_CEILING)
