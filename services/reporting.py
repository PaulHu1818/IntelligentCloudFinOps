"""Shared management report data and CSV export."""

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from io import StringIO

from config import DEMO_END, DEMO_START
from services.billing import SIMULATED, select_month, totals, trend
from services.estimate import usd
from services.floci_client import AVAILABLE, ApiResult
from services.optimization import (
    MONTH, POTENTIAL, ZERO, Decision, Projection, Recommendation, assess, billing_scopes, combine, evaluate, gap_display,
    read_evidence,
)
from services.pricing import API_SOURCE

PERIOD = str(MONTH)
HISTORY = f"{DEMO_START:%Y-%m} through {PERIOD}"
ASSUMPTIONS = (
    "Historical simulated billing uses the full company fixture. Infrastructure, Scaling, and Storage What-If estimates are separate.",
    "Projected spending and annualized figures repeat the modeled November month. They are hypothetical and do not forecast growth.",
    "Selected actions require implementation approval, performance and recovery validation, and measured follow-up.",
    "Illustrative discounts and storage rates can differ from actual AWS charges. Floci snapshot pricing is reference only.",
)


@dataclass(frozen=True)
class History:
    baseline: Decimal
    monthly: tuple[tuple[str, Decimal], ...]
    breakdowns: dict[str, tuple[tuple[str, Decimal], ...]]
    scopes: dict
    recommendations: list[Recommendation]


def build_history(rows) -> History:
    month = select_month(rows, MONTH)
    scopes = billing_scopes(month)
    breakdowns = {}
    for group in ("service", "region", "department"):
        breakdowns[group] = tuple((key, Decimal(int(cents)) / 100)
                                  for key, cents in totals(month, group).itertuples(index=False, name=None))
    monthly = tuple(
        (period.strftime("%Y-%m"), Decimal(int(cents)) / 100)
        for period, cents in trend(rows, DEMO_START, DEMO_END, "M").itertuples(index=False, name=None)
    )
    return History(
        sum((scope.cost for scope in scopes.values()), ZERO), monthly, breakdowns, scopes,
        evaluate(scopes, read_evidence()),
    )


@dataclass(frozen=True)
class Report:
    history: History
    projection: Projection
    decisions: dict[str, Decision]
    created: date
    prices: tuple[dict, ...]
    pricing_status: str

    @property
    def individual_total(self) -> Decimal:
        return sum((item.savings for item in self.history.recommendations if item.id in self.decisions), ZERO)

    @property
    def stem(self) -> str:
        return f"finops-management-{PERIOD}-created-{self.created.isoformat()}"


def make_report(history: History, selected_ids: set[str], created: date, pricing: ApiResult | None = None) -> Report:
    by_id = {rec.id: rec for rec in history.recommendations}
    if set(selected_ids) - by_id.keys():
        raise ValueError("The selection contains an unknown recommendation.")
    decisions = {item.recommendation.id: item for item in combine(
        history.scopes, [rec for rec in history.recommendations if rec.id in selected_ids],
    )}
    potential = sum((item.applied for item in decisions.values()), ZERO)
    prices = tuple(row for row in pricing.data if row.get("data_source") == API_SOURCE) if (
        pricing and pricing.status == AVAILABLE
    ) else ()
    if prices:
        price_status = "Retrieved EC2 price dimensions from the Floci snapshot in us-east-1."
    elif pricing:
        price_status = f"No retrieved price rows included. {pricing.status}. {pricing.detail}"
    else:
        price_status = "Floci pricing reference was not requested."
    return Report(history, assess(history.baseline, potential), decisions, created, prices, price_status)


def estimate_rows(report: Report):
    p = report.projection
    return (
        ("Historical spending", p.baseline, SIMULATED),
        ("Baseline annual run rate", p.baseline * 12, "Hypothetical annualization"),
        ("Demonstration monthly budget", p.budget, "Scenario budget"),
        ("Historical budget variance", p.baseline - p.budget, "Historical spending minus scenario budget"),
        ("Budget utilization (%)", 100 * p.baseline / p.budget, "Historical spending divided by scenario budget"),
        ("Selected standalone savings (before overlap)", report.individual_total, POTENTIAL),
        ("Combined monthly potential savings", p.savings, POTENTIAL),
        ("Annualized potential savings", p.savings * 12, POTENTIAL),
        ("Projected monthly spending", p.projected, "Hypothetical after selected actions"),
        ("Projected savings (%)", p.savings_pct, POTENTIAL),
    )


def recommendation_rows(report: Report) -> list[dict]:
    rows = []
    for rec in report.history.recommendations:
        decision = report.decisions.get(rec.id)
        scope, finding = rec.scope, rec.finding
        rows.append({
            "id": rec.id,
            "item": finding.issue,
            "category": finding.category,
            "service": scope.service,
            "resource": scope.resource_id,
            "department": scope.department,
            "region": scope.region,
            "configuration": scope.configuration,
            "unit": scope.unit,
            "billed_quantity": format(scope.quantity, "f"),
            "baseline_usd": format(usd(scope.cost), "f"),
            "optimized_usd": format(usd(rec.optimized_cost), "f"),
            "standalone_usd": format(usd(rec.savings), "f"),
            "standalone_pct": format(usd(rec.savings_pct), "f") if rec.savings_pct is not None else "",
            "combined_contribution_usd": format(usd(decision.applied), "f") if decision else "0.00",
            "selection": "Selected" if decision else "Not selected",
            "decision": decision.note if decision else "Not included in this scenario.",
            "priority": rec.priority,
            "confidence": finding.confidence,
            "status": rec.status,
            "evidence": finding.evidence,
            "action": finding.action,
            "assumptions": finding.assumptions,
            "risk": finding.risk,
            "source": rec.source,
            "interpretation": POTENTIAL,
        })
    return rows


CSV_FIELDS = (
    "section", "item", "period", "created_on", "source", "interpretation", "amount_usd", "percentage",
    "id", "category", "service", "resource", "department", "region", "configuration", "unit", "billed_quantity",
    "unit_rate", "currency", "pricing_model", "baseline_usd", "optimized_usd", "standalone_usd", "standalone_pct",
    "combined_contribution_usd", "required_usd", "remaining_usd", "target_result", "selection", "decision",
    "priority", "confidence", "status", "evidence", "action", "assumptions", "risk",
)


def report_csv(report: Report, *, recommendations_only: bool = False) -> bytes:
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=CSV_FIELDS)
    writer.writeheader()

    def row(section: str, **fields) -> None:
        writer.writerow({"section": section, "period": PERIOD, "created_on": report.created.isoformat(),
                         "currency": "USD", **fields})

    for label, value, interpretation in estimate_rows(report):
        field = "percentage" if label.endswith("(%)") else "amount_usd"
        row("summary", item=label, interpretation=interpretation, **{field: format(usd(value), "f")})
    for target in (report.projection.target_a, report.projection.target_b):
        row("target", item=target.label, required_usd=gap_display(target.required), remaining_usd=gap_display(target.remaining),
            target_result="Modeled met" if target.met else "Modeled shortfall", interpretation="Hypothetical target")
    if not recommendations_only:
        for month, amount in report.history.monthly:
            row("monthly_history", item=month, period=month, amount_usd=usd(amount), source=SIMULATED)
        for group, breakdown in report.history.breakdowns.items():
            for item, amount in breakdown:
                row(group, item=item, amount_usd=usd(amount), source=SIMULATED)
        for service, amount in report.history.breakdowns["service"][:5]:
            row("top_driver", item=service, amount_usd=usd(amount), source=SIMULATED)
        row("pricing_status", item=report.pricing_status, source=API_SOURCE, interpretation="Reference pricing only")
        for price in report.prices:
            row("floci_price", item=price["sku"], source=price["data_source"], interpretation="Reference pricing only",
                service=price["service"], region=price["region"], configuration=price["configuration"],
                unit=price["unit"], unit_rate=price["rate"], currency=price["currency"], pricing_model=price["pricing_model"])
        for assumption in ASSUMPTIONS:
            row("assumption", item=assumption)
    for data in recommendation_rows(report):
        row("recommendation", **data)
    return output.getvalue().encode("utf-8")
