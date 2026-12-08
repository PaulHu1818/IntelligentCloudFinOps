"""Deterministic monthly e-commerce sizing assumptions for the simulator."""

from dataclasses import dataclass

from services.estimate import Resource, require_integer

PRESETS = {"Low": 2_000_000, "Medium": 8_000_000, "High": 15_000_000}
MAX_REQUESTS = 100_000_000
WEB_REQUESTS_PER_INSTANCE = 4_000_000
DB_REQUESTS_PER_INSTANCE = 10_000_000
BASE_STORAGE_GB = 200
REQUESTS_PER_STORAGE_GB = 200_000


@dataclass(frozen=True)
class Workload:
    name: str
    requests: int
    resources: tuple[Resource, ...]


def required_units(requests: int, unit_capacity: int) -> int:
    return (requests + unit_capacity - 1) // unit_capacity


def plan(name: str, requests: int, region: str) -> Workload:
    require_integer(requests, "Monthly site requests", 0, MAX_REQUESTS)
    web = max(1, required_units(requests, WEB_REQUESTS_PER_INSTANCE))
    database = max(1, required_units(requests, DB_REQUESTS_PER_INSTANCE))
    storage = BASE_STORAGE_GB + required_units(requests, REQUESTS_PER_STORAGE_GB)
    return Workload(name, requests, (
        Resource("m5.large", region, count=web),
        Resource("db.t3.medium", region, count=database),
        Resource("s3-standard", region, storage_gb=storage),
        Resource("lambda-x86", region, requests=required_units(requests, 10)),
        Resource("dynamodb-standard", region, read_units=requests, write_units=required_units(requests, 5)),
    ))
