"""Compare fixed EC2 capacity and bounded demand-based capacity at full precision."""

from dataclasses import dataclass
from decimal import Decimal

from config import REGIONS
from services.estimate import (
    CONFIGURATIONS, EC2_KEYS, MONTH_HOURS, Component, Rate, component_rate, require_integer, unit_cost,
)

LOAD_LEVELS = ("Low", "Medium", "High", "Very High")
REQUIRED_INSTANCES = (2, 3, 5, 8)
DEFAULT_HOURS = (330, 240, 120, 40)
DEFAULT_LCU = (Decimal("0.8"), Decimal("1.5"), Decimal("3"), Decimal("6"))
ALB_HOURLY = dict(zip(REGIONS, map(Decimal, ("0.0225", "0.0240", "0.0250")), strict=True))
ALB_LCU = Decimal("0.008")
ALB_COMPONENTS = (
    Component("alb-hour", "ALB Fixed", "ALB-hour", "Hrs",
              {"productType": "Load Balancer-Application", "operation": "LoadBalancing:Application"}),
    Component("alb-lcu", "ALB Usage", "LCU-hour", "LCU-Hrs",
              {"productType": "Load Balancer-Application", "operation": "LoadBalancing:Application"}),
)


@dataclass(frozen=True)
class Band:
    label: str
    hours: int
    required: int
    average_lcu: Decimal
    scaled: int


@dataclass(frozen=True)
class Scaling:
    bands: tuple[Band, ...]
    fixed: int
    ec2: Rate
    alb_hourly: Rate | None
    alb_usage: Rate | None

    @property
    def fixed_instance_hours(self) -> int:
        return self.fixed * MONTH_HOURS

    @property
    def scaled_instance_hours(self) -> int:
        return sum(band.scaled * band.hours for band in self.bands)

    @property
    def peak(self) -> int:
        return max(band.scaled for band in self.bands if band.hours)

    @property
    def average(self) -> Decimal:
        return Decimal(self.scaled_instance_hours) / MONTH_HOURS

    @property
    def lcu_hours(self) -> Decimal:
        return sum((band.average_lcu * band.hours for band in self.bands), Decimal(0))

    def alb_charges(self, band: Band) -> tuple[Decimal, Decimal]:
        fixed = unit_cost(band.hours, self.alb_hourly.amount) if self.alb_hourly else Decimal(0)
        usage = unit_cost(band.average_lcu * band.hours, self.alb_usage.amount) if self.alb_usage else Decimal(0)
        return fixed, usage

    @property
    def alb(self) -> tuple[Decimal, Decimal]:
        fixed, usage = zip(*(self.alb_charges(band) for band in self.bands), strict=True)
        return sum(fixed), sum(usage)

    def total(self, *, scaled: bool) -> Decimal:
        hours = self.scaled_instance_hours if scaled else self.fixed_instance_hours
        return unit_cost(hours, self.ec2.amount) + sum(self.alb)

    def unmet_hours(self, *, scaled: bool) -> int:
        return sum(band.hours for band in self.bands if (band.scaled if scaled else self.fixed) < band.required)

    @property
    def savings(self) -> Decimal:
        return self.total(scaled=False) - self.total(scaled=True)


def compare_scaling(
    configuration: str, region: str, fixed: int, minimum: int, maximum: int,
    hours: tuple[int, ...], lcu: tuple[Decimal, ...], include_alb: bool, lookup,
) -> Scaling:
    if configuration not in EC2_KEYS or region not in REGIONS:
        raise ValueError("Choose an available EC2 configuration and region.")
    for count, label in ((fixed, "Fixed fleet"), (minimum, "Minimum fleet"), (maximum, "Maximum fleet")):
        require_integer(count, label, 1, 10_000)
    if minimum > maximum:
        raise ValueError("Auto Scaling minimum cannot exceed the maximum.")
    if len(hours) != len(LOAD_LEVELS) or len(lcu) != len(LOAD_LEVELS):
        raise ValueError("Enter hours and LCU demand for all four workload levels.")
    for value in hours:
        require_integer(value, "Demand hours", 0, MONTH_HOURS)
    if sum(hours) != MONTH_HOURS:
        raise ValueError(f"Demand hours must total {MONTH_HOURS}. Current total is {sum(hours)}.")
    if any(not amount.is_finite() or not 0 <= amount <= 100_000 for amount in lcu):
        raise ValueError("Average LCU per hour must be finite and between 0 and 100,000.")
    bands = tuple(
        Band(label, duration, required, units, max(minimum, min(maximum, required)))
        for label, duration, required, units in zip(LOAD_LEVELS, hours, REQUIRED_INSTANCES, lcu, strict=True)
    )
    ec2_hours = max(fixed * MONTH_HOURS, sum(band.scaled * band.hours for band in bands))
    ec2 = component_rate(CONFIGURATIONS[configuration].components[0], region, lookup("EC2", region), Decimal(ec2_hours))
    if not include_alb:
        return Scaling(bands, fixed, ec2, None, None)
    offers = lookup("ELB", region)
    total_lcu_hours = sum((band.average_lcu * band.hours for band in bands), Decimal(0))
    rates = [
        component_rate(component, region, offers, quantity, assumption=Rate(amount, "Illustrative ALB regional rate",
                       "Assumes a standard public Application Load Balancer with no LCU reservations."))
        for component, quantity, amount in zip(
            ALB_COMPONENTS, (Decimal(MONTH_HOURS), total_lcu_hours), (ALB_HOURLY[region], ALB_LCU), strict=True,
        )
    ]
    return Scaling(bands, fixed, ec2, *rates)
