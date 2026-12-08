"""Boto3 client construction and observable emulator API outcomes."""

from dataclasses import dataclass
from typing import Any, Callable

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, EndpointConnectionError

from config import FlociSettings

AVAILABLE = "Available"
EMPTY = "No meaningful data"
UNSUPPORTED = "Unsupported"
UNAVAILABLE = "Endpoint unavailable"
ERROR = "Configuration or API error"


@dataclass(frozen=True)
class ApiResult:
    status: str
    detail: str
    data: Any = None


def client(service: str, settings: FlociSettings):
    return boto3.client(
        service,
        endpoint_url=settings.endpoint,
        region_name=settings.region,
        aws_access_key_id="test",
        aws_secret_access_key="test",
        config=Config(
            connect_timeout=2,
            read_timeout=4,
            retries={"total_max_attempts": 1},
            proxies={},
        ),
    )


def observe(operation: Callable[[], Any]) -> ApiResult:
    try:
        data = operation()
    except EndpointConnectionError as exc:
        return ApiResult(UNAVAILABLE, str(exc))
    except ClientError as exc:
        error = exc.response.get("Error", {})
        code = str(error.get("Code", "UnknownError"))
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        unsupported = code.lower() in {
            "unknownoperation", "unknownoperationexception", "unsupportedoperation",
            "unsupportedoperationexception", "notimplemented", "notimplementedexception",
            "invalidaction", "invalidactionexception",
        } or status == 501
        return ApiResult(UNSUPPORTED if unsupported else ERROR, f"{code}: {error.get('Message', '')}")
    except (BotoCoreError, ValueError) as exc:
        return ApiResult(ERROR, str(exc))
    if not data:
        return ApiResult(EMPTY, "The operation returned no usable records.")
    return ApiResult(AVAILABLE, "The operation returned records.", data)


def pages(operation: Callable, token_key: str, **params):
    """Follow the operation's continuation token and reject repeated tokens."""
    seen = set()
    while True:
        response = operation(**params)
        yield response
        token = response.get(token_key)
        if not token:
            return
        if token in seen:
            raise ValueError(f"The emulator repeated {token_key}.")
        seen.add(token)
        params[token_key] = token


def pricing_params(service_code: str, region: str) -> dict:
    return {
        "ServiceCode": service_code,
        "Filters": [{"Type": "TERM_MATCH", "Field": "regionCode", "Value": region}],
        "MaxResults": 100,
    }


def cost_params(start, end) -> dict:
    return {
        "TimePeriod": {"Start": start.isoformat(), "End": end.isoformat()},
        "Granularity": "DAILY",
        "Metrics": ["UnblendedCost"],
        "GroupBy": [{"Type": "DIMENSION", "Key": key} for key in ("SERVICE", "REGION")],
    }
