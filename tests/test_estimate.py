from decimal import Decimal

import pytest

from services.estimate import (
    ASSUMED, COMMITMENT, ON_DEMAND, SPOT, Resource, compare_models, estimate, savings_pct,
)
from services.floci_client import AVAILABLE, EMPTY, ApiResult
from services.pricing import API_SOURCE, normalize_products

REGION = "us-east-1"


def no_prices(service, region):
    return ApiResult(EMPTY, "Offline test catalog")


def test_cost_formulas_for_all_five_services():
    rows = estimate((
        Resource("m5.large", REGION, count=3),
        Resource("s3-standard", REGION, storage_gb=500),
        Resource("lambda-x86", REGION, requests=2_000_000, memory_mb=512, duration_ms=200),
        Resource("dynamodb-standard", REGION, read_units=1_000_000, write_units=1_000_000),
        Resource("db.t3.medium", REGION),
    ), no_prices)
    assert [row.quantity for row in rows] == [
        2190, 500, 2_000_000, 200_000, 1_000_000, 1_000_000, 730,
    ]
    assert [str(row.monthly) for row in rows] == ["210.24", "11.50", "0.40", "3.33", "0.13", "0.63", "54.75"]
    assert sum(row.monthly for row in rows) == Decimal("280.98")
    assert sum(row.annual for row in rows) == Decimal("3371.76")
    assert rows[0].active_hour == Decimal("0.288")
    assert rows[0].average_day == Decimal("6.91")
    assert rows[-1].active_hour == Decimal("0.075")
    assert rows[-1].average_day == Decimal("1.80")
    assert all(row.active_hour is None and row.average_day is None for row in rows[1:-1])
    assert all(row.model == ON_DEMAND and row.rate.source == ASSUMED for row in rows)


def test_pricing_models_compare_same_work_and_show_commitment_underuse():
    standard, = estimate((Resource("t3.micro", REGION, count=5),), no_prices)
    comparable = compare_models(standard)
    assert [row.model for row in comparable] == [ON_DEMAND, COMMITMENT, SPOT]
    assert [str(row.monthly) for row in comparable] == ["36.50", "25.55", "14.60"]
    assert [str(row.annual) for row in comparable] == ["438.00", "306.60", "175.20"]
    assert savings_pct(standard.monthly, comparable[1].monthly) == Decimal("30.00")
    assert savings_pct(standard.monthly, comparable[2].monthly) == Decimal("60.00")
    scheduled, = estimate((Resource("t3.micro", REGION, count=5, hours=100),), no_prices)
    _, commitment, spot = compare_models(scheduled)
    assert scheduled.active_hour == Decimal("0.0500")
    assert scheduled.average_day == Decimal("0.16")
    assert (scheduled.quantity, commitment.quantity, spot.quantity) == (500, 3650, 500)
    assert savings_pct(scheduled.monthly, commitment.monthly) == Decimal("-411.00")
    assert savings_pct(Decimal(0), commitment.monthly) is None
    storage, = estimate((Resource("s3-standard", REGION, storage_gb=1),), no_prices)
    with pytest.raises(ValueError, match="EC2"):
        compare_models(storage)


def fixture_offer(attributes, unit="Hrs", end="Inf", rate="0.0104000000"):
    return {"product": {"sku": "fixture", "attributes": attributes}, "terms": {"OnDemand": {"term": {
        "priceDimensions": {"rate": {"unit": unit, "beginRange": "0", "endRange": end, "pricePerUnit": {"USD": rate}}},
    }}}}


def test_select_exact_floci_rate_ignoring_wrong_products():
    attrs = {
        "regionCode": REGION, "instanceType": "t3.micro", "operatingSystem": "Linux", "tenancy": "Shared",
        "preInstalledSw": "NA", "capacitystatus": "Used", "usagetype": "BoxUsage:t3.micro",
    }
    good = fixture_offer(attrs)
    wrong_offers = [
        fixture_offer({**attrs, "operatingSystem": "Windows"}),
        fixture_offer(attrs, unit="Quantity"),
        fixture_offer({**attrs, "regionCode": "us-west-2"}),
        fixture_offer(attrs, end="100"),
    ]
    resources = (Resource("t3.micro", REGION), Resource("t3.micro", "us-west-2"))
    calls = []

    def lookup(service, region):
        calls.append((service, region))
        offers = [good, *wrong_offers] if region == REGION else [good]
        rows = normalize_products(offers, service, region, include_attributes=True)
        return ApiResult(AVAILABLE, "", rows)

    retrieved, fallback = estimate(resources, lookup)
    assert (retrieved.rate.source, retrieved.monthly) == (API_SOURCE, Decimal("7.59"))
    assert (fallback.rate.source, fallback.monthly) == (ASSUMED, Decimal("8.03"))
    assert calls == [("EC2", REGION), ("EC2", "us-west-2")]
    duplicates = normalize_products([good, good], "EC2", REGION, include_attributes=True)
    ambiguous, = estimate(resources[:1], lambda *_: ApiResult(AVAILABLE, "", duplicates))
    assert ambiguous.rate.source == ASSUMED


def test_storage_tier_checks_total_across_resources():
    resources = (Resource("s3-standard", REGION, storage_gb=600),
                 Resource("s3-standard", REGION, storage_gb=400))
    offer = fixture_offer({"regionCode": REGION, "usagetype": "TimedStorage-Standard"}, "GB-Mo", "999", "0.024")
    rows = normalize_products([offer], "S3", REGION, include_attributes=True)
    calls = []

    def lookup(*key):
        calls.append(key)
        return ApiResult(AVAILABLE, "", rows)

    charges = estimate(resources, lookup)
    assert [row.rate.source for row in charges] == [ASSUMED, ASSUMED]
    assert calls == [("S3", REGION)]
    with pytest.raises(ValueError, match="51,200"):
        estimate((Resource("s3-standard", REGION, storage_gb=51200), resources[0]), lookup)


@pytest.mark.parametrize("kwargs", [
    {"count": 0}, {"hours": 731}, {"storage_gb": -1}, {"requests": 1.5},
    {"memory_mb": 64}, {"duration_ms": 0}, {"read_units": -1}, {"write_units": True},
])
def test_reject_invalid_resource_usage(kwargs):
    with pytest.raises(ValueError):
        Resource("t3.micro", REGION, **kwargs)
