"""Streamlit optimizer and management reporting pages."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import streamlit as st

from services.billing import SIMULATED, synthetic_rows
from services.estimate import usd
from services.optimization import POTENTIAL, gap_display
from services.report_pdf import report_pdf
from services.reporting import ASSUMPTIONS, HISTORY, PERIOD, build_history, make_report, recommendation_rows, report_csv


@st.cache_data(show_spinner=False)
def load_history():
    return build_history(synthetic_rows())


def money(value: Decimal) -> str:
    return f"${usd(value):,.2f}"


def overview(report) -> None:
    p = report.projection
    st.markdown(f"**{POTENTIAL}**")
    baseline, monthly, projected, savings_pct = st.columns(4)
    baseline.metric("Historical monthly spending", money(p.baseline))
    monthly.metric("Combined monthly potential savings", money(p.savings))
    projected.metric("Projected monthly spending", money(p.projected))
    savings_pct.metric("Projected reduction", f"{usd(p.savings_pct):.2f}%")
    st.caption(
        f"Selected standalone estimates before overlap {money(report.individual_total)}. "
        f"Annualized potential savings {money(p.savings * 12)}."
    )


def target_panels(report) -> None:
    projection = report.projection
    columns = st.columns(2)
    for column, target in zip(columns, (projection.target_a, projection.target_b), strict=True):
        with column:
            st.markdown(f"**{target.label}**")
            result = "Modeled met" if target.met else "Modeled shortfall"
            st.progress(
                float(min(1, projection.savings / target.required)) if target.required else 1.0,
                text=f"{result}. Remaining gap {money(gap_display(target.remaining))}. "
                     f"Required savings {money(gap_display(target.required))}.",
            )
    st.caption("Both targets are hypothetical until implementation and measured results confirm the outcome.")


def recommendation_table(rows: list[dict], key: str) -> None:
    if not rows:
        st.info("No recommendations match these filters.")
        return
    table = pd.DataFrame(rows)
    amounts = {
        "baseline_usd": "Baseline (USD)",
        "optimized_usd": "Standalone optimized (USD)",
        "standalone_usd": "Standalone savings (USD)",
        "combined_contribution_usd": "Combined contribution (USD)",
    }
    for field in amounts:
        table[field] = table[field].astype(float)
    st.dataframe(
        table,
        column_order=["id", "priority", "category", "service", "resource", "department", *amounts, "selection", "decision"],
        column_config={
            "id": "ID", "priority": "Priority", "category": "Category", "service": "Service", "resource": "Billed scope",
            "department": "Department", "selection": "Selection", "decision": "What-if decision",
            **{field: st.column_config.NumberColumn(label, format="dollar") for field, label in amounts.items()},
        },
        hide_index=True, width="stretch", key=key,
    )


def detail(rows: list[dict]) -> None:
    if not rows:
        return
    by_id = {row["id"]: row for row in rows}
    chosen = st.selectbox("Recommendation details", list(by_id),
                          format_func=lambda rec_id: f"{by_id[rec_id]['category']} · {by_id[rec_id]['resource']}")
    rec = by_id[chosen]
    st.markdown(f"**{rec['item']}**")
    st.caption(f"{rec['service']} · {rec['region']} · {rec['department']} · {rec['configuration']} · {PERIOD}")
    st.write(f"Evidence — {rec['evidence']}")
    st.write(f"Action — {rec['action']}")
    st.write(f"Assumptions — {rec['assumptions']}")
    st.write(f"Data source — {rec['source']}. {rec['confidence']}. {rec['status']}.")
    percent = f" ({rec['standalone_pct']}%)" if rec["standalone_pct"] else ""
    st.write(f"Billed scope {rec['billed_quantity']} {rec['unit']}. Standalone potential savings "
             f"USD {rec['standalone_usd']}{percent}. {rec['decision']}")
    st.warning(f"Performance, availability and implementation risks — {rec['risk']}")


def optimizer(history, created) -> None:
    st.title("Cost Optimizer")
    st.caption(f"November 2026 · USD · {SIMULATED} and simulated operating evidence")
    options = {rec.id: rec for rec in history.recommendations}
    prior = st.session_state.get("phase3_selection", list(options))
    selections = st.multiselect(
        "Recommendations to model", list(options), default=[key for key in prior if key in options],
        format_func=lambda key: f"{options[key].finding.category} · {options[key].scope.resource_id}",
        key="optimizer_selection",
    )
    st.session_state.phase3_selection = selections
    report = make_report(history, set(selections), created)
    overview(report)
    target_panels(report)
    st.subheader("Ranked recommendations")
    st.caption("Filters change the table and evidence view. Use the selection above to change combined savings.")
    rows = recommendation_rows(report)
    fields = ("department", "service", "priority", "category")
    filters = {
        field: column.selectbox(f"Filter by {field}", ["All", *sorted({row[field] for row in rows})])
        for field, column in zip(fields, st.columns(4), strict=True)
    }
    filtered = [row for row in rows if all(value == "All" or row[field] == value for field, value in filters.items())]
    recommendation_table(filtered, "optimizer_recommendations")
    detail(filtered)
    st.download_button(
        "Download recommendation CSV", report_csv(report, recommendations_only=True),
        file_name=f"finops-recommendations-{PERIOD}-created-{created.isoformat()}.csv", mime="text/csv",
    )


def reports(history, created, pricing) -> None:
    st.title("Reports")
    st.caption(f"Reporting month {PERIOD} · History {HISTORY} · Created {created.isoformat()} · USD")
    st.markdown(f"**Historical data source: {SIMULATED}**")
    st.caption("This report uses the Cost Optimizer selection from this session.")
    selected = st.session_state.get("phase3_selection", [rec.id for rec in history.recommendations])
    report = make_report(history, set(selected), created, pricing)
    overview(report)
    target_panels(report)
    p = report.projection
    annual, budget, variance = st.columns(3)
    annual.metric("Estimated annual baseline run rate", money(p.baseline * 12))
    budget.metric(f"Utilization of {money(p.budget)} demonstration budget", f"{usd(100 * p.baseline / p.budget):.2f}%")
    variance.metric("Historical budget variance (spending minus budget)", money(p.baseline - p.budget))
    st.subheader("Historical monthly spending")
    monthly = pd.DataFrame([(period, float(amount)) for period, amount in history.monthly], columns=["Month", "USD"])
    chart = px.line(monthly, x="Month", y="USD", markers=True)
    chart.update_yaxes(rangemode="tozero", tickprefix="$")
    chart.update_layout(height=290, margin=dict(l=8, r=8, t=10, b=5))
    st.plotly_chart(chart, width="stretch", config={"displayModeBar": False})
    tabs = st.tabs(["Top cost drivers", "Service", "Region", "Department"])
    for tab, breakdown in zip(tabs, (
        history.breakdowns["service"][:5], *history.breakdowns.values(),
    ), strict=True):
        with tab:
            st.dataframe(
                [{"Scope": label, "November (USD)": float(amount)} for label, amount in breakdown],
                column_config={"November (USD)": st.column_config.NumberColumn(format="dollar")},
                hide_index=True, width="stretch",
            )
    st.subheader("Optimization recommendations")
    recommendation_table(recommendation_rows(report), "report_recommendations")
    with st.expander("Actual Floci API pricing results"):
        st.caption(report.pricing_status)
        st.write("Retrieved emulator snapshot prices are shown as reference and excluded from historical and projected spending.")
        if report.prices:
            st.dataframe(
                pd.DataFrame(report.prices), hide_index=True, width="stretch",
                column_order=["service", "region", "configuration", "pricing_model", "currency", "rate", "unit", "data_source"],
            )
    with st.expander("Key assumptions and limitations"):
        for assumption in ASSUMPTIONS:
            st.write(assumption)
    csv, pdf = st.columns(2)
    csv.download_button("Download management CSV", report_csv(report), file_name=f"{report.stem}.csv", mime="text/csv")
    pdf.download_button("Download management PDF", report_pdf(report), file_name=f"{report.stem}.pdf", mime="application/pdf")


def optimization_page(page: str, lookup) -> None:
    created = datetime.now(ZoneInfo("America/Toronto")).date()
    history = load_history()
    if page == "Cost Optimizer":
        optimizer(history, created)
    else:
        reports(history, created, lookup("EC2", "us-east-1"))
