from config import ROOT
from streamlit.testing.v1 import AppTest


def test_dashboard_pages_with_simulated_data(monkeypatch):
    monkeypatch.setenv("FLOCI_ENDPOINT", "invalid-for-offline-test")
    app = AppTest.from_file(ROOT / "app.py", default_timeout=10).run()
    assert not app.exception
    assert app.title[0].value == "Cloud spending overview"
    assert "Simulated Billing Dataset" in app.markdown[0].value
    assert app.metric[0].value.startswith("$5,")
    app.sidebar.radio[0].set_value("Cost Explorer").run()
    assert not app.exception
    assert app.title[0].value == "Cost Explorer"
    assert len(app.get("plotly_chart")) == 4
    assert len(app.get("download_button")) == 1
    app.selectbox[0].select_index(0).run()
    assert not app.exception
    assert app.metric[0].label == "Spending in 2026-06"
    app.sidebar.radio[0].set_value("Pricing Explorer").run()
    assert not app.exception
    assert "Assumed Sample Rates" in app.markdown[0].value
    app.selectbox[0].select("RDS").run()
    assert not app.exception
    assert app.dataframe[0].value.iloc[0]["service"] == "RDS"
