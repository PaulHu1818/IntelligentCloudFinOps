import pytest

from services.estimate import Resource
from services.scenarios import ScenarioStore


def test_save_edit_duplicate_and_reopen(tmp_path):
    path = tmp_path / "data/scenarios.sqlite3"
    store = ScenarioStore(path)
    original = store.save("  Storefront  ", (Resource("m5.large", "us-east-1", count=3, hours=620),))
    copy = store.duplicate(original, "Storefront copy")
    assert copy.id != original.id and copy.resources == original.resources
    revised = store.save("Storefront revised", (Resource("s3-standard", "ca-central-1", storage_gb=123),), original)
    assert revised.id == original.id and revised.revision == original.revision + 1
    assert ScenarioStore(path).list() == [copy, revised]


def test_invalid_or_stale_writes_do_not_change_saved_scenario(tmp_path):
    store = ScenarioStore(tmp_path / "scenarios.sqlite3")
    resources = (Resource("lambda-x86", "us-east-1", requests=50),)
    original = store.save("Main", resources)
    with pytest.raises(ValueError, match="name already exists"):
        store.duplicate(original, "main")
    with pytest.raises(ValueError, match="at least one resource"):
        store.save("Empty", ())
    with pytest.raises(ValueError, match="scenario name"):
        store.save(" ", resources)
    updated = store.save("New name", resources, original)
    with pytest.raises(ValueError, match="changed in another session"):
        store.save("Stale", resources, original)
    assert store.list() == [updated]
