from decimal import Decimal

import pytest

from services.estimate import usd
from services.floci_client import AVAILABLE, EMPTY, ApiResult
from services.pricing import API_SOURCE
from services.scaling import DEFAULT_HOURS, DEFAULT_LCU, compare_scaling


def offline(*_):
    return ApiResult(EMPTY, "No emulator records")


def run(**edits):
    inputs = {"configuration": "m5.large", "region": "us-east-1", "fixed": 8, "minimum": 2, "maximum": 8,
              "hours": DEFAULT_HOURS, "lcu": DEFAULT_LCU, "include_alb": True, "lookup": offline}
    return compare_scaling(**(inputs | edits))


def test_default_hours_fixed_scaled_and_balancer_costs():
    result = run()
    assert [band.required for band in result.bands] == [2, 3, 5, 8]
    assert result.fixed_instance_hours == 5840
    assert result.scaled_instance_hours == 2300
    assert result.average == Decimal(2300) / 730
    assert result.peak == 8
    assert result.lcu_hours == 1224
    assert result.alb == (Decimal("16.4250"), Decimal("9.7920"))
    assert result.total(scaled=False) == Decimal("586.857")
    assert result.total(scaled=True) == Decimal("247.017")
    assert usd(result.total(scaled=True) * 12) == Decimal("2964.20")
    assert result.savings == Decimal("339.840")
    assert result.unmet_hours(scaled=True) == result.unmet_hours(scaled=False) == 0
    without_alb = run(include_alb=False)
    assert without_alb.alb == (0, 0)
    assert without_alb.total(scaled=True) == Decimal("220.80")
    assert without_alb.savings == result.savings


def test_capacity_floor_ceiling_zero_hour_bands_and_negative_delta():
    all_low = run(minimum=3, maximum=5, hours=(730, 0, 0, 0))
    assert all_low.peak == all_low.average == 3
    assert [band.scaled for band in all_low.bands] == [3, 3, 5, 5]
    assert all_low.unmet_hours(scaled=True) == 0
    capped = run(fixed=4, minimum=2, maximum=4)
    assert capped.unmet_hours(scaled=True) == capped.unmet_hours(scaled=False) == 160
    more_expensive = run(fixed=8, minimum=9, maximum=9)
    assert more_expensive.savings == Decimal("-70.080")
    assert more_expensive.peak == more_expensive.average == 9


@pytest.mark.parametrize("edits, message", [
    ({"hours": (300, 200, 100, 100)}, "must total"),
    ({"hours": (730, -1, 0, 1)}, "whole number"),
    ({"hours": (730, 0, 0)}, "four"),
    ({"minimum": 9, "maximum": 8}, "minimum"),
    ({"lcu": (Decimal("NaN"), *DEFAULT_LCU[1:])}, "must be finite"),
])
def test_validate_inputs(edits, message):
    with pytest.raises(ValueError, match=message):
        run(**edits)


def test_shared_price_lookup_uses_matching_ec2_and_alb_components():
    common = {"region": "us-east-1", "currency": "USD", "pricing_model": "OnDemand",
              "tier_start": "0", "tier_end": "Inf", "sku": "example"}

    def prices(service, region):
        if service == "EC2":
            attrs = {"regionCode": region, "instanceType": "m5.large", "operatingSystem": "Linux",
                     "tenancy": "Shared", "preInstalledSw": "NA", "capacitystatus": "Used", "usagetype": "BoxUsage:m5.large"}
            return ApiResult(AVAILABLE, "", [{**common, "attributes": attrs, "unit": "Hrs", "rate": "0.100"}])
        attrs = {"regionCode": region, "productType": "Load Balancer-Application", "operation": "LoadBalancing:Application"}
        return ApiResult(AVAILABLE, "", [
            {**common, "attributes": attrs, "unit": "Hrs", "rate": "0.03"},
            {**common, "attributes": attrs, "unit": "LCU-Hrs", "rate": "0.01"},
        ])

    result = run(lookup=prices)
    assert all(rate.source == API_SOURCE for rate in (result.ec2, result.alb_hourly, result.alb_usage))
    assert result.alb == (Decimal("21.9"), Decimal("12.24"))
    assert result.savings == Decimal("354")
