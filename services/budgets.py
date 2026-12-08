"""Monthly departmental budget plans and historical spending comparisons."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal, DecimalException
from pathlib import Path

import pandas as pd

from config import ROOT, FlociSettings
from services.billing import select_month, totals
from services.floci_client import ApiResult, client, observe, pages

DEFAULT_BUDGETS = {
    "Development": 100_000,
    "E-commerce": 300_000,
    "Analytics": 150_000,
    "Customer Services": 80_000,
    "IT Operations": 70_000,
}
DEFAULT_PLAN = "Simulated departmental budget plan"
LOCAL_PLAN = "Saved departmental plan (local SQLite)"
FLOCI_PLAN = "Floci AWS Budgets (emulated)"
BUDGET_DB = ROOT / "data/local/budgets.sqlite3"


def usd_to_cents(value) -> int:
    try:
        amount = Decimal(str(value))
        if (not amount.is_finite() or not Decimal("0.01") <= amount <= 100_000_000
                or amount != amount.quantize(Decimal("0.01"))):
            raise ValueError
    except (DecimalException, ValueError):
        raise ValueError("Enter a USD budget from 0.01 to 100,000,000 with at most two decimal places.") from None
    return int(amount * 100)


class BudgetStore:
    def __init__(self, path: Path = BUDGET_DB):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS monthly_budgets (
                    month TEXT NOT NULL,
                    department TEXT NOT NULL,
                    limit_cents INTEGER NOT NULL CHECK(limit_cents > 0),
                    PRIMARY KEY (month, department)
                )
            """)

    def save(self, month: pd.Period, department: str, amount) -> None:
        if month.freqstr != "M" or department not in DEFAULT_BUDGETS:
            raise ValueError("Choose a month and a department from the plan.")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                INSERT INTO monthly_budgets VALUES (?, ?, ?)
                ON CONFLICT(month, department) DO UPDATE SET limit_cents = excluded.limit_cents
            """, (str(month), department, usd_to_cents(amount)))

    def limits(self) -> dict[tuple[str, str], int]:
        with closing(sqlite3.connect(self.path)) as db:
            return {(month, department): limit for month, department, limit
                    in db.execute("SELECT month, department, limit_cents FROM monthly_budgets")}


def read_floci_budgets(settings: FlociSettings) -> ApiResult:
    def load():
        operation = client("budgets", settings).describe_budgets
        return [budget for page in pages(operation, "NextToken", AccountId=settings.account_id)
                for budget in page.get("Budgets", [])]

    return observe(load)


def floci_limits(records: list[dict], month: pd.Period) -> dict[str, int]:
    candidates: dict[str, list[int]] = {}
    start = month.start_time.tz_localize("UTC")
    end = (month + 1).start_time.tz_localize("UTC")
    for record in records:
        limit = record.get("BudgetLimit", {})
        filters = record.get("CostFilters") or {}
        keys = filters.get("TagKeyValue", [])
        if (record.get("BudgetType") != "COST" or record.get("TimeUnit") != "MONTHLY"
                or limit.get("Unit") != "USD" or set(filters) != {"TagKeyValue"}
                or len(keys) != 1 or record.get("FilterExpression")):
            continue
        department = keys[0].removeprefix("user:Department$")
        if department == keys[0] or department not in DEFAULT_BUDGETS:
            continue
        window = record.get("TimePeriod", {})
        try:
            first = pd.to_datetime(window.get("Start"), utc=True)
            last = pd.to_datetime(window.get("End"), utc=True)
            if first is None or last is None or not (first <= start and last >= end):
                continue
            cents = usd_to_cents(limit.get("Amount"))
        except (TypeError, ValueError):
            continue
        candidates.setdefault(department, []).append(cents)
    return {department: values[0] for department, values in candidates.items() if len(values) == 1}


def status(spent: int, limit: int) -> str:
    if spent > limit:
        return "Budget exceeded"
    if spent == limit:
        return "Budget reached"
    if spent * 100 >= limit * 80:
        return "Warning"
    if spent * 100 >= limit * 50:
        return "Normal"
    return "Below 50%"


@dataclass(frozen=True)
class Budget:
    month: str
    department: str
    limit: int
    spent: int | None
    source: str

    @property
    def utilization(self) -> Decimal | None:
        return Decimal(self.spent) * 100 / self.limit if self.spent is not None else None

    @property
    def status(self) -> str:
        return status(self.spent, self.limit) if self.spent is not None else "Spending unavailable"

    @property
    def remaining(self) -> int | None:
        return max(0, self.limit - self.spent) if self.spent is not None else None

    @property
    def overspend(self) -> int | None:
        return max(0, self.spent - self.limit) if self.spent is not None else None


def compare_budgets(
    billing: pd.DataFrame, month: pd.Period, local: dict[tuple[str, str], int], emulated: list[dict],
) -> list[Budget]:
    costs = totals(select_month(billing, month), "department").set_index("department")["cost_cents"]
    department_data = not costs.empty and all(key in DEFAULT_BUDGETS for key in costs.index)
    emulator = floci_limits(emulated, month)
    results = []
    for department, default in DEFAULT_BUDGETS.items():
        key = (str(month), department)
        limit, source = default, DEFAULT_PLAN
        if key in local:
            limit, source = local[key], LOCAL_PLAN
        elif department in emulator:
            limit, source = emulator[department], FLOCI_PLAN
        spent = int(costs.get(department, 0)) if department_data else None
        results.append(Budget(str(month), department, limit, spent, source))
    return results
