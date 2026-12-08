"""Consistent USD billing rows for Home, Cost Explorer and CSV exports."""

import json
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import pandas as pd

from config import DEMO_END, DEMO_START, ROOT, FlociSettings
from services.floci_client import ApiResult, client, cost_params, observe, pages

SIMULATED = "Simulated Billing Dataset"
RETRIEVED = "Floci Cost Explorer API (emulated billing)"
SCENARIO_PATH = ROOT / "data/billing/scenario.json"
SCENARIO_ASSUMPTIONS = (
    "Illustrative on-demand usage charges. Excludes tax, credits, discounts and any usage outside the fixture."
)


def cents(amount: Decimal) -> int:
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def synthetic_rows() -> pd.DataFrame:
    scenario = json.loads(SCENARIO_PATH.read_text(encoding="utf-8"))
    rows = []
    start = pd.Period(DEMO_START, freq="M")
    end = pd.Period(DEMO_END - timedelta(days=1), freq="M")
    for index, month in enumerate(pd.period_range(start, end, freq="M")):
        dates = pd.date_range(month.start_time, periods=month.days_in_month)
        weights = [Decimal("0.8") if day.weekday() >= 5 else Decimal("1") for day in dates]
        weight_total = sum(weights)
        growth = 1 + Decimal(scenario["monthly_growth_percent"] * index) / 100
        for resource, department, service, region, configuration, unit, usage, rate in scenario["lines"]:
            unit_rate = Decimal(rate)
            for day, weight in zip(dates, weights):
                quantity = (Decimal(usage) * growth * weight / weight_total).quantize(
                    Decimal("0.000001"), rounding=ROUND_HALF_UP
                )
                rows.append({
                    "date": day, "service": service, "region": region, "department": department,
                    "resource_id": resource, "configuration": configuration,
                    "usage_quantity": str(quantity), "usage_unit": unit, "rate_usd": rate,
                    "cost_cents": cents(quantity * unit_rate), "currency": scenario["currency"],
                    "pricing_model": "Illustrative on-demand", "pricing_source": "Local billing scenario",
                    "data_source": SIMULATED, "assumptions": SCENARIO_ASSUMPTIONS,
                })
    return pd.DataFrame(rows)


def parse_cost_pages(responses, start: date, end: date) -> list[dict]:
    """Read daily service/region groups and reject incomplete coverage."""
    days = set()
    groups_seen = set()
    rows = []
    for response in responses:
        definitions = response.get("GroupDefinitions", [])
        if definitions and [group.get("Key") for group in definitions] != ["SERVICE", "REGION"]:
            raise ValueError("Cost Explorer returned unexpected grouping dimensions.")
        for result in response.get("ResultsByTime", []):
            period = result.get("TimePeriod", {})
            try:
                day = date.fromisoformat(period.get("Start", "").removesuffix("T00:00:00Z"))
                end_day = date.fromisoformat(period.get("End", "").removesuffix("T00:00:00Z"))
            except (AttributeError, ValueError) as exc:
                raise ValueError("Cost Explorer returned an invalid daily period.") from exc
            if not start <= day < end or end_day != day + timedelta(days=1):
                raise ValueError("Cost Explorer returned dates outside the daily request.")
            days.add(day)
            for group in result.get("Groups", []):
                keys = group.get("Keys", [])
                metric = group.get("Metrics", {}).get("UnblendedCost", {})
                try:
                    amount = Decimal(metric.get("Amount", ""))
                except (TypeError, InvalidOperation) as exc:
                    raise ValueError("Cost Explorer returned an invalid UnblendedCost amount.") from exc
                if len(keys) != 2 or not keys[0] or metric.get("Unit") != "USD" or not amount.is_finite():
                    raise ValueError("Cost Explorer requires service/region groups and finite USD costs.")
                identity = (day, *keys)
                if identity in groups_seen:
                    raise ValueError("Cost Explorer repeated a daily service/region group.")
                groups_seen.add(identity)
                rows.append({
                    "date": pd.Timestamp(day), "service": keys[0],
                    "region": keys[1] or "Unspecified", "department": "Unallocated",
                    "resource_id": "", "configuration": "", "usage_quantity": "", "usage_unit": "",
                    "rate_usd": "", "cost_cents": cents(amount), "currency": "USD",
                    "pricing_model": "Reported unblended cost", "pricing_source": "Floci UnblendedCost",
                    "data_source": RETRIEVED, "assumptions": "Emulated cost. Department and usage details unavailable.",
                })
    if not rows or not any(row["cost_cents"] for row in rows):
        return []
    if len(days) != (end - start).days:
        raise ValueError("Cost Explorer returned incomplete daily coverage for the reporting window.")
    return rows


def fetch_costs(settings: FlociSettings, start: date, end: date) -> ApiResult:
    def load():
        if start >= end:
            raise ValueError("Cost Explorer requires a reporting period with start before end.")
        operation = client("ce", settings).get_cost_and_usage
        return parse_cost_pages(pages(operation, "NextPageToken", **cost_params(start, end)), start, end)

    return observe(load)


def select_month(rows: pd.DataFrame, month: pd.Period) -> pd.DataFrame:
    return rows[rows["date"].dt.to_period("M") == month]


def totals(rows: pd.DataFrame, group: str) -> pd.DataFrame:
    amounts = rows.groupby(group, as_index=False)["cost_cents"].sum()
    return amounts.sort_values("cost_cents", ascending=False, kind="stable", ignore_index=True)


def trend(rows: pd.DataFrame, start: date, end: date, frequency: str) -> pd.DataFrame:
    periods = pd.period_range(start, end - timedelta(days=1), freq=frequency)
    grouped = rows.groupby(rows["date"].dt.to_period(frequency))["cost_cents"].sum()
    amounts = grouped.reindex(periods, fill_value=0)
    return pd.DataFrame({"date": periods.to_timestamp(), "cost_cents": amounts.to_numpy()})


def compare_months(rows: pd.DataFrame, baseline: pd.Period, selected: pd.Period) -> dict:
    baseline_cents = int(select_month(rows, baseline)["cost_cents"].sum())
    selected_cents = int(select_month(rows, selected)["cost_cents"].sum())
    change_cents = selected_cents - baseline_cents
    return {
        "baseline_cents": baseline_cents, "selected_cents": selected_cents, "change_cents": change_cents,
        "change_pct": 100 * change_cents / abs(baseline_cents) if baseline_cents else None,
    }


def billing_csv(rows: pd.DataFrame) -> bytes:
    exported = rows.assign(cost_usd=rows["cost_cents"].map(lambda value: f"{Decimal(int(value)) / 100:.2f}"))
    return exported.drop(columns="cost_cents").to_csv(index=False, date_format="%Y-%m-%d").encode("utf-8")
