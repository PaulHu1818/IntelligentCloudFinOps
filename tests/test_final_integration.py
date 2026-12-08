import csv
from datetime import date
from decimal import Decimal
from io import BytesIO, StringIO

from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

from config import DEMO_START, DEMO_END, ROOT
from services.allocation import allocate, allocation_totals, read_sample_tags
from services.billing import select_month, synthetic_rows, trend
from services.budgets import compare_budgets
from services.estimate import usd
from services.optimization import MONTH
from services.report_pdf import report_pdf
from services.reporting import build_history, make_report, report_csv


def test_final_baseline_and_exports_share_original_precision():
    rows = synthetic_rows()
    november = select_month(rows, MONTH)
    history = build_history(rows)
    assert trend(rows, DEMO_START, DEMO_END, "M")["cost_cents"].iloc[-1] == 589056
    days = trend(november, MONTH.start_time.date(), (MONTH + 1).start_time.date(), "D")
    assert len(days) == 30 and days["cost_cents"].sum() == 589056
    assert all(sum(value for _, value in breakdown) == Decimal("5890.56") for breakdown in history.breakdowns.values())
    budgets = compare_budgets(rows, MONTH, {}, [])
    assert sum(row.spent for row in budgets) == 589056 and sum(row.limit for row in budgets) == 700000
    allocated = allocate(november, {}, read_sample_tags())
    assert allocation_totals(allocated, "Project")["cost_cents"].sum() == 589056
    report = make_report(history, {rec.id for rec in history.recommendations}, date(2026, 12, 8))
    assert report.projection.budget == Decimal("5000")
    assert report.projection.baseline == Decimal("5890.56")
    assert usd(report.projection.savings) == Decimal("899.62")
    assert usd(report.projection.projected) == Decimal("4990.94")
    assert report.projection.target_a.met and report.projection.target_b.met
    data = list(csv.DictReader(StringIO(report_csv(report).decode())))
    amounts = {row["item"]: row["amount_usd"] for row in data if row["section"] == "summary"}
    text = " ".join(page.extract_text() for page in PdfReader(BytesIO(report_pdf(report))).pages)
    for item in ("Historical spending", "Combined monthly potential savings", "Projected monthly spending",
                 "Annualized potential savings", "Demonstration monthly budget"):
        assert f"${Decimal(amounts[item]):,.2f}" in text


def test_final_pages_invalid_inputs_and_optimizer_selection_survive_navigation(monkeypatch):
    monkeypatch.setenv("FLOCI_ENDPOINT", "invalid-for-offline-test")
    app = AppTest.from_file(ROOT / "app.py", default_timeout=20).run()
    app.sidebar.radio[0].set_value("Cost Optimizer").run()
    app.multiselect[0].set_value(["rightsizing:shop-ec2", "scaling:shop-ec2"]).run()
    assert app.metric[1].value == "$564.97"
    app.sidebar.radio[0].set_value("Scaling Analysis").run()
    assert not app.exception and not app.error
    assert [metric.value for metric in app.metric[:3]] == ["$586.86", "$247.02", "$339.84"]
    assert "3.15 avg" in app.metric[3].value
    get_input = lambda label: next(widget for widget in app.number_input if widget.label == label)
    get_input("Low demand hours").set_value(300).run()
    assert "must total 730" in app.error[0].value
    get_input("Low demand hours").set_value(330)
    get_input("Auto Scaling maximum").set_value(5).run()
    assert "40 Auto Scaling hours" in app.warning[0].value
    assert app.metric[2].label == "Monthly cost difference"
    get_input("Auto Scaling minimum").set_value(9)
    get_input("Auto Scaling maximum").set_value(9).run()
    assert app.metric[2].label == "Additional monthly cost"
    assert app.metric[2].value == "$70.08"
    app.sidebar.radio[0].set_value("Storage & Backup").run()
    assert not app.exception and not app.error
    assert [metric.value for metric in app.metric] == ["$34.86", "$17.25", "$17.61", "$31.20", "$22.88", "$8.32"]
    next(widget for widget in app.checkbox if widget.label == "Legal hold applies").check().run()
    assert app.metric[-1].value == "$0.00"
    assert any("legal hold prevents" in warning.value for warning in app.warning)
    app.sidebar.radio[0].set_value("Reports").run()
    assert not app.exception and app.metric[1].value == "$564.97"
    assert len(app.get("download_button")) == 2
