"""Tag snapshots and cost allocation that preserves every billed cent."""

import json

import pandas as pd

from config import ROOT, FlociSettings
from services.billing import SIMULATED
from services.floci_client import ApiResult, client, observe, pages
from services.optimization import REQUIRED_TAGS

ALLOCATION_DIMENSIONS = ("Department", "Project", "Environment")
FLOCI_TAGS = "Floci Resource Groups Tagging API (emulated)"
UNAVAILABLE_TAGS = "No matching tag inventory record"


def read_sample_tags() -> tuple[str, dict[str, dict]]:
    document = json.loads((ROOT / "data/allocation/sample_tags.json").read_text(encoding="utf-8"))
    resources = {
        key: {tag: value for tag, value in document["profiles"].get(spec.get("profile"), {}).items()
              if tag not in spec.get("omit", [])}
        for key, spec in document["resources"].items()
    }
    return document["source"], resources


def read_floci_tags(settings: FlociSettings) -> ApiResult:
    def load():
        operation = client("resourcegroupstaggingapi", settings).get_resources
        return {item["ResourceARN"]: {tag["Key"]: tag["Value"] for tag in item.get("Tags", [])}
                for page in pages(operation, "PaginationToken")
                for item in page.get("ResourceTagMappingList", []) if item.get("ResourceARN")}

    return observe(load)


def review_tags(tags: dict[str, str]) -> tuple[str, dict[str, str], tuple[str, ...]]:
    values = {tag: value.strip() for tag, value in tags.items() if isinstance(value, str) and value.strip()}
    missing = tuple(tag for tag in REQUIRED_TAGS if tag not in values)
    return ("Untagged" if not values else "Incomplete" if missing else "Complete"), values, missing


def allocate(rows: pd.DataFrame, floci_tags: dict[str, dict], sample: tuple[str, dict[str, dict]]) -> pd.DataFrame:
    sample_source, sample_tags = sample
    result = []
    keys = ["resource_id", "service", "region", "data_source"]
    for (resource, service, region, billing_source), group in rows.groupby(keys, dropna=False, sort=True):
        tags, tag_source = {}, UNAVAILABLE_TAGS
        if isinstance(resource, str) and resource.startswith("arn:") and resource in floci_tags:
            tags, tag_source = floci_tags[resource], FLOCI_TAGS
        elif billing_source == SIMULATED and resource in sample_tags:
            tags, tag_source = sample_tags[resource], sample_source
        tag_status, values, missing = review_tags(tags)
        if tag_source == UNAVAILABLE_TAGS:
            tag_status = "No tag evidence"
        record = {
            "resource_id": resource if isinstance(resource, str) and resource else "Unknown billed resource",
            "service": service, "region": region, "billing_source": billing_source, "tag_source": tag_source,
            "tag_status": tag_status, "missing_tags": ", ".join(missing), "cost_cents": int(group["cost_cents"].sum()),
            **{tag: values.get(tag, "") for tag in REQUIRED_TAGS},
        }
        for dimension in ALLOCATION_DIMENSIONS:
            label = dimension.lower()
            record[f"{label}_allocated"] = dimension in values
            record[f"by_{label}"] = values.get(dimension) or (
                tag_status if tag_status in {"Untagged", "No tag evidence"} else f"Unallocated (missing {dimension})"
            )
        result.append(record)
    return pd.DataFrame(result)


def allocation_totals(resources: pd.DataFrame, dimension: str) -> pd.DataFrame:
    if dimension not in ALLOCATION_DIMENSIONS:
        raise ValueError("Choose Department, Project, or Environment.")
    label = dimension.lower()
    amount = resources.groupby([f"by_{label}", f"{label}_allocated"], as_index=False)["cost_cents"].sum()
    return amount.rename(columns={f"by_{label}": "allocation", f"{label}_allocated": "allocated"}).sort_values(
        "cost_cents", ascending=False, kind="stable", ignore_index=True,
    )
