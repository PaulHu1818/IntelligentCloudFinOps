"""Utilization summaries and corroboration of Phase 3 rightsizing findings."""

import json
from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

from config import ROOT, FlociSettings
from services.floci_client import ApiResult, client, observe, pages
from services.optimization import MONTH, Recommendation, Scope, evaluate, measures

METRICS = ("CPU (%)", "Memory (%)", "Network")
MAX_CANDIDATE_PEAK = Decimal("80")
HIGH_CPU = 70


def read_cloudwatch_catalog(settings: FlociSettings) -> ApiResult:
    def load():
        operation = client("cloudwatch", settings).list_metrics
        return {
            label: sum(len(page.get("Metrics", [])) for page in pages(
                operation, "NextToken", Namespace=namespace, MetricName=name,
            ))
            for label, namespace, name in (
                ("CPU", "AWS/EC2", "CPUUtilization"),
                ("Memory", "CWAgent", "mem_used_percent"),
            )
        }

    return observe(load)


def read_profiles() -> dict:
    return json.loads((ROOT / "data/utilization/profiles.json").read_text(encoding="utf-8"))


def samples(resource: str, profile: dict, observations: dict) -> pd.DataFrame:
    """Make 30 reproducible daily samples with the supplied p95 and maximum."""
    if "rightsizing" in observations:
        reference = observations["rightsizing"]
        percentiles = (reference["cpu_p95"], reference["memory_p95"], reference["network_p95_pct"])
    elif "idle" in observations:
        reference = observations["idle"]
        percentiles = (reference["cpu_p95"], reference["memory_p95"], reference["network_p95_mbps"])
    else:
        percentiles = tuple(profile[f"{field}_p95"] for field in ("cpu", "memory", "network"))
    days = profile["days"]
    timestamps = pd.date_range(MONTH.start_time, periods=days, freq="D")
    metrics = {"Date": timestamps}
    for offset, (label, percentile, field) in enumerate(zip(METRICS, percentiles, ("cpu", "memory", "network"), strict=True)):
        peak = profile[f"{field}_peak"]
        if days != MONTH.days_in_month or not 0 <= percentile <= peak <= 100:
            raise ValueError(f"Invalid utilization profile for {resource}.")
        values = [round(percentile * (0.40 + rank / 50), 2) for rank in range(27)] + [percentile, percentile, peak]
        metrics[label] = [values[(day * 7 + offset * 3) % days] for day in range(days)]
    return pd.DataFrame(metrics)


def summarize(rows: pd.DataFrame) -> pd.DataFrame:
    observations = rows[list(METRICS)]
    return pd.DataFrame({
        "Samples": observations.count(),
        "Average": observations.mean(),
        "Peak": observations.max(),
        "p95": observations.quantile(0.95),
    }).rename_axis("Metric").reset_index()


@dataclass(frozen=True)
class Assessment:
    status: str
    explanation: str
    recommendation: Recommendation | None = None


def assess_rightsizing(
    scope: Scope, profile: dict, rows: pd.DataFrame, evidence: dict, recommendations: list[Recommendation],
) -> Assessment:
    summary = summarize(rows).set_index("Metric")
    if (len(rows) != MONTH.days_in_month or rows["Date"].nunique() != len(rows) or
            rows["Date"].min() != MONTH.start_time or rows["Date"].max() != MONTH.end_time.normalize() or
            not summary["Samples"].eq(len(rows)).all()
            or not rows[list(METRICS)].ge(0).all().all() or not rows[list(METRICS)].le(100).all().all()):
        return Assessment("Insufficient evidence", "The expected November CPU, memory, and network coverage is incomplete.")
    if summary.loc["CPU (%)", "p95"] >= HIGH_CPU:
        return Assessment("High CPU demand", "Keep capacity while investigating workload peaks and memory headroom.")
    observations = evidence.get("resources", {}).get(scope.resource_id, {})
    if "idle" in observations and "rightsizing" not in observations:
        return Assessment(
            "Idle subset review",
            "Low CPU belongs to the reviewed idle subset. See the existing idle-compute finding in Cost Optimizer.",
        )
    existing = next((rec for rec in recommendations if rec.scope == scope and rec.finding.category == "Rightsizing"), None)
    if not existing:
        return Assessment("Insufficient evidence", "There is no eligible rightsizing finding for this billed scope.")
    data = observations.get("rightsizing", {})
    capacities = measures(data, "candidate_cpu_capacity_pct", "candidate_memory_capacity_pct",
                          "candidate_network_capacity_pct")
    references = measures(data, "cpu_p95", "memory_p95", "network_p95_pct")
    if (not capacities or not references or not profile.get("candidate") or
            profile.get("availability_replay_passed") is not True or profile.get("storage_io_reviewed") is not True):
        return Assessment("Insufficient evidence", "Candidate configuration, availability replay and storage review are required.")
    for label, capacity, reference in zip(METRICS, capacities, references, strict=True):
        peak = Decimal(str(summary.loc[label, "Peak"]))
        p95 = Decimal(str(summary.loc[label, "p95"]))
        if p95 != reference or not capacity or peak * 100 > MAX_CANDIDATE_PEAK * capacity:
            return Assessment("Candidate withheld", "Utilization disagrees with the shared evidence or exceeds candidate peak headroom.")
    return Assessment("Investigate rightsizing", "Synthetic p95 evidence matches Cost Optimizer and modeled peaks fit candidate limits.", existing)


def utilization_review(scopes: dict[str, Scope], evidence: dict) -> dict:
    document = read_profiles()
    recommendations = evaluate(scopes, evidence)
    result = {}
    for resource, profile in document["profiles"].items():
        scope = scopes.get(resource)
        if scope is None or scope.service != "EC2":
            continue
        series = samples(resource, profile, evidence["resources"].get(resource, {})) if (
            resource in evidence["resources"] or "cpu_p95" in profile
        ) else None
        result[resource] = (
            scope, profile, series,
            assess_rightsizing(scope, profile, series, evidence, recommendations) if series is not None else
            Assessment("Insufficient evidence", "A utilization profile and matching evidence are required."),
        )
    return result
