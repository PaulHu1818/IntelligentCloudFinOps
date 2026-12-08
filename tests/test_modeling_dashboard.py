from streamlit.testing.v1 import AppTest

import modeling_ui
from config import ROOT
from services.scenarios import ScenarioStore


def test_modeling_pages_with_save_duplicate_edit_and_price_comparison(tmp_path, monkeypatch):
    monkeypatch.setenv("FLOCI_ENDPOINT", "invalid-for-offline-test")
    store = ScenarioStore(tmp_path / "scenarios.sqlite3")
    monkeypatch.setattr(modeling_ui, "ScenarioStore", lambda: store)
    app = AppTest.from_file(ROOT / "app.py", default_timeout=15).run()
    app.sidebar.radio[0].set_value("Infrastructure Builder").run()
    assert not app.exception
    next(b for b in app.button if b.label == "Use Medium workload example").click().run()
    next(t for t in app.text_input if t.label == "Scenario name").set_value("Store").run()
    next(b for b in app.button if b.label == "Save scenario").click().run()
    assert [row.name for row in store.list()] == ["Store"]
    next(b for b in app.button if b.label == "Duplicate saved scenario").click().run()
    assert [row.name for row in store.list()] == ["Store", "Store copy"]
    next(w for w in app.selectbox if w.label == "Resource to edit").select_index(1).run()
    next(w for w in app.number_input if w.label == "Instances").set_value(3)
    next(b for b in app.button if b.label == "Apply resource changes").click().run()
    next(b for b in app.button if b.label == "Save scenario").click().run()
    assert not app.exception
    assert [row.resources[0].count for row in store.list()] == [2, 3]
    app.sidebar.radio[0].set_value("Cost Estimator").run()
    assert not app.exception
    assert "$5,890.56" in app.info[0].value
    app.selectbox[1].select_index(1).run()
    assert not app.exception
    assert app.metric[-1].value == "$70.08"
    app.sidebar.radio[0].set_value("Pricing Model Comparison").run()
    assert not app.exception
    assert len(app.dataframe[0].value) == 3
    app.sidebar.radio[0].set_value("Workload Simulator").run()
    assert not app.exception
    assert list(app.dataframe[0].value["Workload"]) == ["Low", "Medium", "High"]
