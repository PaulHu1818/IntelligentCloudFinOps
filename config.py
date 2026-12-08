"""Settings for the local emulator and the reproducible project scenario."""

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
REGIONS = ("us-east-1", "us-west-2", "ca-central-1")
SERVICES = {"EC2": "AmazonEC2", "Lambda": "AWSLambda", "S3": "AmazonS3", "RDS": "AmazonRDS"}
ESTIMATE_SERVICE_CODES = {**SERVICES, "DynamoDB": "AmazonDynamoDB", "ELB": "AWSELB"}
DEMO_START = date(2026, 6, 1)
DEMO_END = date(2026, 12, 1)
DEMO_MONTHLY_BUDGET_USD = 5000
DEMO_REDUCTION_PCT = 15


@dataclass(frozen=True)
class FlociSettings:
    endpoint: str = "http://localhost:4566"
    region: str = "us-east-1"
    account_id: str = "000000000000"

    def __post_init__(self) -> None:
        url = urlsplit(self.endpoint)
        if (
            url.scheme != "http"
            or url.hostname not in {"localhost", "127.0.0.1", "::1"}
            or url.username or url.password or url.query or url.fragment
            or url.path not in {"", "/"}
            or not url.port
        ):
            raise ValueError("FLOCI_ENDPOINT must be a loopback HTTP URL with a port.")
        if len(self.account_id) != 12 or not self.account_id.isascii() or not self.account_id.isdecimal():
            raise ValueError("FLOCI_ACCOUNT_ID must contain 12 digits.")
        if not self.region:
            raise ValueError("FLOCI_REGION is required.")

    @classmethod
    def from_env(cls) -> "FlociSettings":
        return cls(
            endpoint=os.getenv("FLOCI_ENDPOINT", cls.endpoint),
            region=os.getenv("FLOCI_REGION", cls.region),
            account_id=os.getenv("FLOCI_ACCOUNT_ID", cls.account_id),
        )
