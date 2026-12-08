from decimal import Decimal

import pytest

from services.estimate import estimate
from services.floci_client import EMPTY, ApiResult
from services.workloads import PRESETS, plan


def test_workload_presets_capacity_and_monthly_cost():
    workloads = [plan(name, count, "us-east-1") for name, count in PRESETS.items()]
    assert [job.name for job in workloads] == ["Low", "Medium", "High"]
    assert [(job.resources[0].count, job.resources[1].count) for job in workloads] == [(1, 1), (2, 1), (4, 2)]
    high = workloads[-1].resources
    assert high[2].storage_gb == 275
    assert high[3].requests == 1_500_000
    assert (high[4].read_units, high[4].write_units) == (15_000_000, 3_000_000)
    totals = [
        sum(row.monthly for row in estimate(workload.resources, lambda *_: ApiResult(EMPTY, "Offline")))
        for workload in workloads
    ]
    assert totals == [Decimal("130.53"), Decimal("203.92"), Decimal("402.71")]


def test_capacity_boundaries_and_zero_usage():
    zero = plan("Idle", 0, "ca-central-1").resources
    assert (zero[0].count, zero[1].count, zero[2].storage_gb) == (1, 1, 200)
    assert zero[3].requests == zero[4].read_units == zero[4].write_units == 0
    edge = plan("Edge", 4_000_001, "ca-central-1").resources
    assert edge[0].count == 2
    assert edge[3].requests == 400_001
    assert edge[4].write_units == 800_001
    assert all(resource.region == "ca-central-1" for resource in edge)
    with pytest.raises(ValueError, match="whole number"):
        plan("Invalid", -1, "us-east-1")
