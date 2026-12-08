import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from config import FlociSettings
from services.floci_client import EMPTY, ERROR, UNAVAILABLE, UNSUPPORTED, client, observe, pages


def test_floci_client_configuration(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "ignored")
    monkeypatch.setenv("FLOCI_ENDPOINT", "http://127.0.0.1:4566")
    monkeypatch.setenv("FLOCI_REGION", "us-west-2")
    settings = FlociSettings.from_env()
    sdk = client("pricing", settings)
    assert sdk.meta.endpoint_url == "http://127.0.0.1:4566"
    assert sdk.meta.region_name == "us-west-2"
    assert sdk.meta.config.proxies == {}
    credentials = sdk._request_signer._credentials
    assert (credentials.access_key, credentials.secret_key) == ("test", "test")


@pytest.mark.parametrize("endpoint", ["https://pricing.us-east-1.amazonaws.com", "http://localhost.evil:4566"])
def test_configuration_rejects_remote_endpoints(endpoint):
    with pytest.raises(ValueError, match="loopback"):
        FlociSettings(endpoint=endpoint)


@pytest.mark.parametrize(("exception", "expected"), [
    (EndpointConnectionError(endpoint_url="http://localhost:4566"), UNAVAILABLE),
    (ClientError({"Error": {"Code": "UnknownOperationException"}}, "GetProducts"), UNSUPPORTED),
    (ClientError({"Error": {"Code": "AccessDeniedException"}}, "GetProducts"), ERROR),
])
def test_observe_distinguishes_api_failures(exception, expected):
    def fail():
        raise exception

    result = observe(fail)
    assert result.status == expected
    assert result.detail


def test_successful_empty_api_response():
    assert observe(list).status == EMPTY


def test_pagination_and_repeated_token():
    def operation(**kwargs):
        return {"NextToken": "one"} if not kwargs else {"Items": [1]}

    assert list(pages(operation, "NextToken")) == [{"NextToken": "one"}, {"Items": [1]}]
    with pytest.raises(ValueError, match="repeated"):
        list(pages(lambda **kwargs: {"NextToken": "one"}, "NextToken"))
