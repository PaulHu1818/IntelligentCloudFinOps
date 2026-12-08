import csv
from datetime import date
from decimal import Decimal
from io import BytesIO, StringIO

from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

from config import ROOT
from services.billing import synthetic_rows
from services.floci_client import AVAILABLE, ApiResult
from services.pricing import API_SOURCE
from services.report_pdf import report_pdf
from services.reporting import build_history, make_report, report_csv


def sample_report():
    history = build_history(synthetic_rows())
    pricing = ApiResult(AVAILABLE, "", [{
        "service": "EC2", "sku": "FLOCI-EC2-T3MICRO-USE1", "region": "us-east-1",
        "configuration": "t3.micro, Linux, Shared", "unit": "Hrs", "currency": "USD",
        "rate": "0.0104000000", "pricing_model": "OnDemand", "data_source": API_SOURCE,
    }])
    return make_report(history, {row.id for row in history.recommendations}, date(2026, 12, 8), pricing)


def test_csv_reports_reconcile_and_label_sources():
    report = sample_report()
    rows = list(csv.DictReader(StringIO(report_csv(report).decode())))
    summary = {row["item"]: row["amount_usd"] for row in rows if row["section"] == "summary"}
    assert summary["Historical spending"] == "5890.56"
    assert summary["Combined monthly potential savings"] == "899.62"
    assert summary["Annualized potential savings"] == "10795.41"
    assert summary["Projected monthly spending"] == "4990.94"
    assert all(row["created_on"] == "2026-12-08" for row in rows)
    for section in ("service", "department", "region"):
        assert sum(Decimal(row["amount_usd"]) for row in rows if row["section"] == section) == Decimal("5890.56")
    assert len([row for row in rows if row["section"] == "monthly_history"]) == 6
    floci, = [row for row in rows if row["section"] == "floci_price"]
    assert floci["source"] == API_SOURCE and floci["unit_rate"] == "0.0104000000" and not floci["amount_usd"]
    recs = list(csv.DictReader(StringIO(report_csv(report, recommendations_only=True).decode())))
    assert len([row for row in recs if row["section"] == "recommendation"]) == 8
    scaling, = [row for row in recs if row["id"] == "scaling:shop-ec2"]
    assert scaling["standalone_usd"] == "299.99" and scaling["combined_contribution_usd"] == "0.00"
    assert "overlaps" in scaling["decision"]


def test_pdf_has_same_totals_and_sources_as_csv():
    report = sample_report()
    data = report_pdf(report)
    assert data.startswith(b"%PDF-")
    pages = PdfReader(BytesIO(data)).pages
    assert len(pages) > 1
    text = "\n".join(page.extract_text() for page in pages)
    for value in ("$5,890.56", "$899.62", "$10,795.41", "$4,990.94", "$883.59", "$890.56",
                  "Modeled met", "2026-12-08", "Simulated Billing Dataset", "0.0104000000", "Excluded: overlaps"):
        assert value in text
    assert report.stem == "finops-management-2026-11-created-2026-12-08"


def test_dashboard_what_if_filters_and_report_share_selection(monkeypatch):
    monkeypatch.setenv("FLOCI_ENDPOINT", "invalid-for-offline-test")
    app = AppTest.from_file(ROOT / "app.py", default_timeout=20).run()
    assert app.metric[0].value == "$5,890.56"
    app.sidebar.radio[0].set_value("Cost Explorer").run()
    assert app.metric[0].value == "$5,890.56"
    app.sidebar.radio[0].set_value("Cost Optimizer").run()
    assert not app.exception
    assert [m.value for m in app.metric[:4]] == ["$5,890.56", "$899.62", "$4,990.94", "15.27%"]
    app.multiselect[0].set_value(["rightsizing:shop-ec2", "commitment:shop-ec2"]).run()
    assert not app.exception
    assert app.metric[1].value == "$612.97"
    next(item for item in app.selectbox if item.label == "Filter by service").select("S3").run()
    assert app.metric[1].value == "$612.97"
    assert len(app.dataframe[0].value) == 2
    app.sidebar.radio[0].set_value("Reports").run()
    assert not app.exception
    assert app.metric[1].value == "$612.97"
    assert len(app.get("download_button")) == 2
