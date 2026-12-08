"""Retrieve and normalize price list dimensions without rounding unit rates."""

import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile

from config import ESTIMATE_SERVICE_CODES, REGIONS, ROOT, SERVICES, FlociSettings
from services.floci_client import EMPTY, ERROR, ApiResult, client, observe, pages, pricing_params

API_SOURCE = "Floci Pricing API (emulator snapshot)"
SAMPLE_SOURCE = "Assumed Sample Rates"
ATTRIBUTES = (
    "instanceType", "operatingSystem", "tenancy", "databaseEngine", "deploymentOption",
    "storageClass", "volumeType", "group", "usagetype", "operation",
)


def normalize_products(products: list, service: str, region: str, *, include_attributes: bool = False) -> list[dict]:
    rows = []
    for item in products:
        try:
            offer = json.loads(item) if isinstance(item, str) else item
            product = offer["product"]
            attrs = product.get("attributes", {})
            if attrs.get("regionCode") not in {None, region}:
                continue
            configuration = ", ".join(str(attrs[key]) for key in ATTRIBUTES if attrs.get(key))
            for model, terms in offer.get("terms", {}).items():
                for term_code, term in terms.items():
                    for rate_code, dim in term.get("priceDimensions", {}).items():
                        unit = dim.get("unit")
                        for currency, value in dim.get("pricePerUnit", {}).items():
                            try:
                                rate = Decimal(value)
                            except (InvalidOperation, TypeError):
                                continue
                            if not unit or not rate.is_finite() or rate < 0:
                                continue
                            row = {
                                "service": service, "region": region, "sku": product["sku"],
                                "configuration": configuration or product.get("productFamily", "Unspecified"),
                                "pricing_model": model, "term_code": term_code, "rate_code": rate_code,
                                "term_attributes": json.dumps(term.get("termAttributes", {}), sort_keys=True),
                                "unit": unit, "rate": format(rate, "f"), "currency": currency,
                                "tier_start": dim.get("beginRange", ""), "tier_end": dim.get("endRange", ""),
                                "effective_date": term.get("effectiveDate", offer.get("publicationDate", "")),
                                "description": dim.get("description", ""),
                                "assumptions": "Rate applies to the returned configuration and price dimension.",
                                "data_source": API_SOURCE,
                            }
                            if include_attributes:
                                row["attributes"] = dict(attrs)
                            rows.append(row)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return rows


def fetch_prices(
    settings: FlociSettings, service: str, region: str, *, include_attributes: bool = False
) -> ApiResult:
    def load():
        if service not in ESTIMATE_SERVICE_CODES or region not in REGIONS:
            raise ValueError("Choose a supported pricing service and region.")
        operation = client("pricing", settings).get_products
        params = pricing_params(ESTIMATE_SERVICE_CODES[service], region)
        products = [item for page in pages(operation, "NextToken", **params) for item in page.get("PriceList", [])]
        return normalize_products(products, service, region, include_attributes=include_attributes)

    result = observe(load)
    code = ESTIMATE_SERVICE_CODES.get(service)
    if result.status == ERROR and result.detail == f"InvalidParameterException: Invalid ServiceCode: {code}":
        return ApiResult(EMPTY, f"The emulator catalog did not recognize {code}.")
    return result


def sample_prices(service: str, region: str) -> list[dict]:
    samples = json.loads((ROOT / "data/pricing/sample_rates.json").read_text(encoding="utf-8"))
    return [
        {
            "service": service, "region": region, "sku": "", "configuration": row["configuration"],
            "pricing_model": "Illustrative on-demand", "term_code": "", "rate_code": "", "term_attributes": "{}",
            "unit": row["unit"], "rate": row["rates"][region], "currency": "USD",
            "tier_start": "", "tier_end": "", "effective_date": "", "description": "",
            "assumptions": row["assumptions"], "data_source": SAMPLE_SOURCE,
        }
        for row in samples if row["service"] == service and region in row["rates"]
    ]


def save_snapshot(rows: list[dict], service: str, region: str) -> Path:
    if not rows or service not in SERVICES or region not in REGIONS or any(
        row.get("data_source") != API_SOURCE or row.get("service") != service or row.get("region") != region
        for row in rows
    ):
        raise ValueError("A snapshot requires retrieved rates for the selected service and region.")
    directory = ROOT / "data/pricing/retrieved"
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{service.lower()}-{region}.json"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as temporary:
        temp_path = Path(temporary.name)
        try:
            json.dump({"saved_at_utc": datetime.now(timezone.utc).isoformat(), "rates": rows}, temporary, indent=2)
            temporary.write("\n")
        except BaseException:
            temporary.close()
            temp_path.unlink(missing_ok=True)
            raise
    try:
        temp_path.replace(destination)
    finally:
        temp_path.unlink(missing_ok=True)
    return destination
