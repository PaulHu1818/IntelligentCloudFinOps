from datetime import date

from streamlit.testing.v1 import AppTest

import management_ui
from config import ROOT
from services.budgets import BudgetStore


def test_phase_four_pages_save_budget_and_preserve_historical_totals(monkeypatch, tmp_path):
    monkeypatch.setenv("FLOCI_ENDPOINT", "invalid-for-offline-test")
    store = BudgetStore(tmp_path / "budgets.sqlite3")
    monkeypatch.setattr(management_ui, "BudgetStore", lambda: store)
    app = AppTest.from_file(ROOT / "app.py", default_timeout=20).run()
    app.sidebar.radio[0].set_value("Budget Management").run()
    assert not app.exception and not app.error
    assert [m.value for m in app.metric] == ["$7,000.00", "$5,890.56", "84.15%"]
    assert any("Analytics exceeded budget by $35.70" in item.value for item in app.warning)
    next(w for w in app.selectbox if w.label == "Budget department").select("Analytics").run()
    app.text_input[0].set_value("1600")
    next(b for b in app.button if b.label == "Save monthly budget").click().run()
    assert not app.exception and not app.error
    assert store.limits() == {("2026-11", "Analytics"): 160000}
    assert app.metric[0].value == "$7,100.00"
    app.date_input[0].set_value(date(2026, 12, 1)).run()
    app.text_input[0].set_value("1625")
    next(b for b in app.button if b.label == "Save monthly budget").click().run()
    assert not app.exception and not app.error
    assert store.limits()[("2026-12", "Analytics")] == 162500
    next(w for w in app.selectbox if w.label == "Reporting month").select_index(6).run()
    assert app.metric[1].value == "Unavailable"
    app.sidebar.radio[0].set_value("Resource Utilization").run()
    assert not app.exception and not app.error
    assert app.metric[-1].value == "$324.98"
    app.selectbox[0].select("analytics-ec2").run()
    assert not app.exception and "High CPU demand" in app.markdown[1].value
    app.sidebar.radio[0].set_value("Cost Allocation").run()
    assert not app.exception and not app.error
    assert app.metric[0].value == "$5,890.56"
    next(w for w in app.radio if w.label == "Group spending by tag").set_value("Project").run()
    assert app.metric[-1].value == "$151.68"
    assert len(app.get("download_button")) == 2
