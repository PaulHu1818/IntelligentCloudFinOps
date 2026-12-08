"""Run with python -m scripts.diagnose_floci from the project directory."""

import argparse
import json
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from config import DEMO_END, DEMO_START, ROOT, FlociSettings
from services.floci_client import client, cost_params, observe, pricing_params


def diagnose(settings: FlociSettings, start, end) -> list[dict]:
    probes = (
        ("pricing", "get_products", pricing_params("AmazonEC2", settings.region), "PriceList"),
        ("ce", "get_cost_and_usage", cost_params(start, end), "ResultsByTime"),
        ("budgets", "describe_budgets", {"AccountId": settings.account_id}, "Budgets"),
        ("ec2", "describe_instances", {}, "Reservations"),
        ("s3", "list_buckets", {}, "Buckets"),
        ("cloudwatch", "list_metrics", {}, "Metrics"),
    )
    results = []
    for service, operation, params, result_key in probes:
        evidence = {}

        def probe():
            response = getattr(client(service, settings), operation)(**params)
            records = response.get(result_key, [])
            evidence["http_status"] = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if service == "ce":
                evidence["daily_periods_returned"] = len(records)
                records = [
                    Decimal(group["Metrics"]["UnblendedCost"]["Amount"])
                    for day in records for group in day.get("Groups", [])
                ]
                evidence.update(
                    groups_returned=len(records),
                    nonzero_groups=sum(amount != 0 for amount in records),
                    unrounded_total_usd=str(sum(records)),
                )
                records = [amount for amount in records if abs(amount) >= Decimal("0.005")]
            return {"record_count": len(records)} if records else None

        result = observe(probe)
        results.append({
            "service": service,
            "operation": operation,
            "status": result.status,
            "detail": result.detail,
            "record_count": result.data["record_count"] if result.data else 0,
            **evidence,
        })
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo-window", action="store_true", help="Probe the fixed six-month scenario window.")
    parser.add_argument("--output", type=Path, help="Optionally write JSON within the project.")
    args = parser.parse_args()
    settings = FlociSettings.from_env()
    now = datetime.now(ZoneInfo("America/Toronto"))
    start, end = (DEMO_START, DEMO_END) if args.demo_window else (now.date() - timedelta(days=7), now.date())
    report = {
        "checked_at": now.isoformat(timespec="seconds"),
        "endpoint": settings.endpoint,
        "region": settings.region,
        "cost_window": {"start": str(start), "end_exclusive": str(end)},
        "operations": diagnose(settings, start, end),
    }
    output = json.dumps(report, indent=2)
    print(output)
    if args.output:
        destination = args.output.resolve()
        if not destination.is_relative_to(ROOT):
            parser.error("--output must be inside the project directory")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(output + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
