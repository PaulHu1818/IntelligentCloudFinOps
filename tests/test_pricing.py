import json

import pytest

from services import pricing
from services.pricing import API_SOURCE, SAMPLE_SOURCE, normalize_products, sample_prices, save_snapshot


@pytest.fixture
def price_offer():
    return {
        "product": {"sku": "abc", "attributes": {"regionCode": "us-east-1", "storageClass": "Standard"}},
        "terms": {"OnDemand": {"term": {"effectiveDate": "2026-01-01", "priceDimensions": {
            "request-rate": {"pricePerUnit": {"USD": "0.00000020"}, "unit": "Requests", "beginRange": "0"},
            "invalid-rate": {"pricePerUnit": {"USD": "NaN"}, "unit": "Requests"},
        }}}},
    }


def test_pricing_normalization_and_decimal_precision(price_offer):
    rows = normalize_products([json.dumps(price_offer), "{", {"product": {}}], "Lambda", "us-east-1")
    assert len(rows) == 1
    assert rows[0] | {
        "rate": "0.00000020", "unit": "Requests", "tier_start": "0", "configuration": "Standard",
        "pricing_model": "OnDemand", "service": "Lambda", "region": "us-east-1", "data_source": API_SOURCE,
    } == rows[0]
    assert normalize_products([price_offer], "Lambda", "ca-central-1") == []


def test_sample_prices_respect_selection_and_provenance():
    result = sample_prices("RDS", "ca-central-1")
    assert len(result) == 1
    assert result[0]["rate"] == "0.090"
    assert result[0]["data_source"] == SAMPLE_SOURCE
    assert not sample_prices("RDS", "ap-south-1")


def test_only_retrieved_prices_are_saved(tmp_path, monkeypatch, price_offer):
    monkeypatch.setattr(pricing, "ROOT", tmp_path)
    retrieved = normalize_products([price_offer], "Lambda", "us-east-1")
    path = save_snapshot(retrieved, "Lambda", "us-east-1")
    assert json.loads(path.read_text())["rates"] == retrieved
    with pytest.raises(ValueError):
        save_snapshot([{**retrieved[0], "data_source": SAMPLE_SOURCE}], "Lambda", "us-east-1")
    assert list(path.parent.iterdir()) == [path]
