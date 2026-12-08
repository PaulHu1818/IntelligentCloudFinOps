"""Resource inputs, price selection and financial calculations for Phase 2."""

import json
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import cache
from typing import Callable, Mapping

from config import REGIONS, ROOT
from services.floci_client import AVAILABLE, ApiResult
from services.pricing import API_SOURCE

MONTH_HOURS = 730
ON_DEMAND = "On-Demand"
COMMITMENT = "1-year commitment (illustrative)"
SPOT = "Spot (illustrative)"
ASSUMED = "Assumed Phase 2 catalog"
STORAGE_TIER_LIMIT = 51200


@dataclass(frozen=True)
class Component:
    key: str
    label: str
    unit: str
    api_unit: str
    api_attributes: Mapping[str, str]


@dataclass(frozen=True)
class Configuration:
    service: str
    label: str
    components: tuple[Component, ...]
    assumptions: str
    hourly: bool = False


EC2_KEYS = ("t3.micro", "m5.large", "c5.large")
CONFIGURATIONS = {
    key: Configuration(
        "EC2", f"{key}, Linux, shared tenancy",
        (Component(key, "Compute", "instance-hour", "Hrs", {
            "instanceType": key, "operatingSystem": "Linux", "tenancy": "Shared", "preInstalledSw": "NA",
            "capacitystatus": "Used", "usagetype": f"BoxUsage:{key}",
        }),),
        "Compute only. Excludes EBS, transfers, CPU credits and software surcharges.", hourly=True,
    )
    for key in EC2_KEYS
}
CONFIGURATIONS.update({
    "s3-standard": Configuration(
        "S3", "S3 Standard",
        (Component("s3-storage", "Storage", "GB-month", "GB-Mo", {"usagetype": "TimedStorage-Standard"}),),
        "Average stored GB in one month. First 51,200 GB-month per region only. Excludes requests and transfer.",
    ),
    "lambda-x86": Configuration(
        "Lambda", "Lambda x86, standard invocations",
        (
            Component("lambda-request", "Requests", "request", "Requests", {"group": "AWS-Lambda-Requests"}),
            Component("lambda-duration", "Duration", "GB-second", "Lambda-GB-Second", {
                "group": "AWS-Lambda-Duration", "processorArchitecture": "x86_64",
            }),
        ),
        "Duration uses billed milliseconds and allocated memory. Assumes base-tier rates. "
        "Excludes free tier, provisioned concurrency, additional storage and transfer.",
    ),
    "dynamodb-standard": Configuration(
        "DynamoDB", "DynamoDB Standard, on-demand",
        (
            Component("ddb-read", "Reads", "read request unit", "ReadRequestUnits", {
                "group": "DDB-ReadUnits", "usagetype": "ReadRequestUnits",
            }),
            Component("ddb-write", "Writes", "write request unit", "WriteRequestUnits", {
                "group": "DDB-WriteUnits", "usagetype": "WriteRequestUnits",
            }),
        ),
        "Enter billable units after accounting for item size, consistency and transaction mode. "
        "Excludes storage, backup, global replication and free tier.",
    ),
    "db.t3.medium": Configuration(
        "RDS", "db.t3.medium, PostgreSQL, Single-AZ",
        (Component("db.t3.medium", "Database compute", "instance-hour", "Hrs", {
            "instanceType": "db.t3.medium", "databaseEngine": "PostgreSQL", "deploymentOption": "Single-AZ",
        }),),
        "Database compute only. Excludes storage, I/O, backups and transfers.", hourly=True,
    ),
})


def require_integer(value: int, label: str, low: int, high: int) -> None:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be a whole number from {low:,} to {high:,}.")


@dataclass(frozen=True)
class Resource:
    configuration: str
    region: str
    count: int = 1
    hours: int = MONTH_HOURS
    storage_gb: int = 0
    requests: int = 0
    memory_mb: int = 512
    duration_ms: int = 200
    read_units: int = 0
    write_units: int = 0

    def __post_init__(self) -> None:
        if self.configuration not in CONFIGURATIONS or self.region not in REGIONS:
            raise ValueError("Choose a supported configuration and region.")
        require_integer(self.count, "Instance count", 1, 10000)
        require_integer(self.hours, "Hours per instance", 0, MONTH_HOURS)
        require_integer(self.storage_gb, "Average storage GB", 0, STORAGE_TIER_LIMIT)
        require_integer(self.requests, "Monthly Lambda requests", 0, 1_000_000_000)
        require_integer(self.memory_mb, "Lambda memory MB", 128, 10240)
        require_integer(self.duration_ms, "Lambda billed duration", 1, 900_000)
        require_integer(self.read_units, "Monthly read request units", 0, 1_000_000_000)
        require_integer(self.write_units, "Monthly write request units", 0, 1_000_000_000)

    @property
    def spec(self) -> Configuration:
        return CONFIGURATIONS[self.configuration]

    def quantities(self) -> tuple[Decimal, ...]:
        if self.spec.hourly:
            return (Decimal(self.count * self.hours),)
        if self.spec.service == "S3":
            return (Decimal(self.storage_gb),)
        if self.spec.service == "Lambda":
            usage = Decimal(self.requests) * self.memory_mb / 1024 * self.duration_ms / 1000
            return (Decimal(self.requests), usage)
        return (Decimal(self.read_units), Decimal(self.write_units))


def validate_resources(resources: tuple[Resource, ...]) -> None:
    if not resources:
        raise ValueError("Add at least one resource to the scenario.")
    storage = defaultdict(int)
    for resource in resources:
        if resource.spec.service == "S3":
            storage[resource.region] += resource.storage_gb
            if storage[resource.region] > STORAGE_TIER_LIMIT:
                raise ValueError(f"S3 Standard is limited to {STORAGE_TIER_LIMIT:,} GB-month in {resource.region}.")


def usd(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def unit_cost(quantity: Decimal | int, rate: Decimal) -> Decimal:
    return quantity * rate


@cache
def assumed_rates() -> dict:
    return json.loads((ROOT / "data/pricing/estimate_rates.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Rate:
    amount: Decimal
    source: str
    detail: str


def component_rate(
    component: Component, region: str, result: ApiResult, quantity: Decimal, *, assumption: Rate | None = None,
) -> Rate:
    matches = []
    if result.status == AVAILABLE:
        for row in result.data:
            attrs = row.get("attributes", {})
            if (
                attrs.get("regionCode") != region or row["region"] != region
                or row["pricing_model"] != "OnDemand" or row["currency"] != "USD"
                or row["unit"] != component.api_unit
                or any(attrs.get(key) != value for key, value in component.api_attributes.items())
            ):
                continue
            try:
                if Decimal(row["tier_start"]) == 0 and Decimal(row["tier_end"]) >= quantity:
                    matches.append(row)
            except InvalidOperation:
                continue
    if len(matches) == 1:
        row = matches[0]
        return Rate(Decimal(row["rate"]), API_SOURCE, f"{row['sku']} · tier {row['tier_start']}–{row['tier_end']}")
    if result.status == AVAILABLE:
        reason = "No unique matching USD On-Demand configuration, unit and covering tier in Floci."
    else:
        reason = f"{result.status}. {result.detail}"
    if assumption is not None:
        return Rate(assumption.amount, assumption.source, f"{reason} {assumption.detail}")
    return Rate(Decimal(assumed_rates()[region][component.key]), ASSUMED, reason)


@dataclass(frozen=True)
class Charge:
    resource: Resource
    component: Component
    rate: Rate
    model: str
    quantity: Decimal

    @property
    def monthly(self) -> Decimal:
        return usd(unit_cost(self.quantity, self.rate.amount))

    @property
    def annual(self) -> Decimal:
        return self.monthly * 12

    @property
    def active_hour(self) -> Decimal | None:
        return self.resource.count * self.rate.amount if self.resource.spec.hourly else None

    @property
    def average_day(self) -> Decimal | None:
        return usd(self.monthly * 24 / MONTH_HOURS) if self.resource.spec.hourly else None


def estimate(resources: tuple[Resource, ...], lookup: Callable[[str, str], ApiResult]) -> list[Charge]:
    validate_resources(resources)
    catalog = {}
    charges = []
    storage = defaultdict(int)
    for resource in resources:
        if resource.spec.service == "S3":
            storage[resource.region] += resource.storage_gb
    for resource in resources:
        key = (resource.spec.service, resource.region)
        if key not in catalog:
            catalog[key] = lookup(*key)
        for component, quantity in zip(resource.spec.components, resource.quantities(), strict=True):
            tier_quantity = Decimal(storage[resource.region]) if resource.spec.service == "S3" else quantity
            rate = component_rate(component, resource.region, catalog[key], tier_quantity)
            charges.append(Charge(resource, component, rate, ON_DEMAND, quantity))
    return charges


COMMITMENT_FRACTION = Decimal("0.70")
SPOT_FRACTION = Decimal("0.40")
MODEL_CONDITIONS = {
    ON_DEMAND: "Pay for the same active EC2 instance-hours. No term commitment or Spot reclamation.",
    COMMITMENT: "Assume one year, no upfront payment, full fleet paid for 730 hours/month even when idle. "
    "Best suited to predictable eligible EC2 usage. Underuse can cost more than On-Demand.",
    SPOT: "Assume the full workload runs at a fixed fraction of On-Demand. Use only for interruption-tolerant "
    "workloads. Capacity can be reclaimed, and prices vary. Excludes retries and fallback capacity.",
}


def compare_models(on_demand: Charge) -> tuple[Charge, Charge, Charge]:
    resource = on_demand.resource
    if resource.spec.service != "EC2" or on_demand.model != ON_DEMAND:
        raise ValueError("Model comparison requires an On-Demand EC2 estimate.")
    baseline = on_demand.rate
    commitment = Rate(
        baseline.amount * COMMITMENT_FRACTION, "Assumed rate from On-Demand",
        f"70% of {baseline.source}, at USD {baseline.amount:f} per instance-hour. {baseline.detail}",
    )
    spot = Rate(
        baseline.amount * SPOT_FRACTION, "Assumed rate from On-Demand",
        f"40% of {baseline.source}, at USD {baseline.amount:f} per instance-hour. {baseline.detail}",
    )
    return (
        on_demand,
        Charge(resource, on_demand.component, commitment, COMMITMENT, Decimal(resource.count * MONTH_HOURS)),
        Charge(resource, on_demand.component, spot, SPOT, on_demand.quantity),
    )


def savings_pct(baseline: Decimal, alternative: Decimal) -> Decimal | None:
    return usd(100 * (baseline - alternative) / baseline) if baseline else None
