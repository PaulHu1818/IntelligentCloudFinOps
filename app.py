"""Streamlit entry point for cloud spending and infrastructure modeling."""

from decimal import Decimal

import pandas as pd
import plotly.express as px
import streamlit as st

from config import DEMO_END, DEMO_START, REGIONS, SERVICES, FlociSettings
from infrastructure_ui import scaling_analysis, storage_backup
from management_ui import PAGES as MANAGEMENT_PAGES, management_page, management_source
from modeling_ui import modeling_page
from optimization_ui import optimization_page
from services.billing import (
    RETRIEVED,
    SIMULATED,
    billing_csv,
    compare_months,
    fetch_costs,
    select_month,
    synthetic_rows,
    totals,
    trend,
)
from services.floci_client import AVAILABLE, EMPTY, ERROR, ApiResult
from services.pricing import API_SOURCE, SAMPLE_SOURCE, fetch_prices, sample_prices, save_snapshot

MONTHS = pd.period_range(DEMO_START, DEMO_END, freq="M")[:-1]
BLUE = "#1769a7"
TEAL = "#11786c"


def settings() -> tuple[FlociSettings | None, str]:
    try:
        return FlociSettings.from_env(), ""
    except ValueError as exc:
        return None, str(exc)


@st.cache_data(ttl=60, show_spinner=False)
def load_billing(config: FlociSettings | None, error: str):
    result = fetch_costs(config, DEMO_START, DEMO_END) if config else ApiResult(ERROR, error)
    if result.status == AVAILABLE:
        return pd.DataFrame(result.data), RETRIEVED, ""
    reason = result.detail
    if result.status == EMPTY:
        reason = "Floci returned no grouped cost records with nonzero US cent amounts for this reporting period."
    return synthetic_rows(), SIMULATED, f"{result.status}. {reason}"


@st.cache_data(ttl=60, show_spinner=False)
def load_pricing(config: FlociSettings | None, error: str, service: str, region: str, include_attributes=False):
    return fetch_prices(config, service, region, include_attributes=include_attributes) if config else ApiResult(ERROR, error)


def money(cents: int) -> str:
    return f"${Decimal(int(cents)) / 100:,.2f}"


def chart_amounts(rows: pd.DataFrame) -> pd.DataFrame:
    return rows.assign(cost_usd=rows["cost_cents"] / 100)


def trend_chart(rows: pd.DataFrame, start, end, frequency: str, key: str) -> None:
    data = chart_amounts(trend(rows, start, end, frequency))
    time_format = "%b %Y" if frequency == "M" else "%b %d"
    figure = px.line(
        data, x="date", y="cost_usd", markers=frequency == "M",
        labels={"date": "", "cost_usd": "Cost (USD)"}, color_discrete_sequence=[BLUE],
    )
    figure.update_xaxes(tickformat=time_format)
    if frequency == "M":
        figure.update_xaxes(dtick="M1")
    figure.update_yaxes(tickprefix="$", rangemode="tozero")
    figure.update_traces(hovertemplate=f"%{{x|{time_format}}}<br>$%{{y:,.2f}}<extra></extra>")
    figure.update_layout(height=290, margin=dict(l=5, r=10, t=10, b=5))
    st.plotly_chart(figure, width="stretch", key=key, config={"displayModeBar": False})


def breakdown(rows: pd.DataFrame, dimension: str, key: str, limit: int | None = None) -> None:
    data = totals(rows, dimension)
    if limit is not None:
        data = data.head(limit)
    figure = px.bar(
        chart_amounts(data.iloc[::-1]), x="cost_usd", y=dimension, orientation="h",
        color_discrete_sequence=[TEAL], labels={dimension: "", "cost_usd": "Cost (USD)"},
    )
    figure.update_xaxes(tickprefix="$", rangemode="tozero")
    figure.update_traces(hovertemplate="%{y}<br>$%{x:,.2f}<extra></extra>")
    figure.update_layout(height=max(235, len(data) * 29 + 70), margin=dict(l=5, r=15, t=10, b=5))
    st.plotly_chart(figure, width="stretch", key=key, config={"displayModeBar": False})


def billing_header(title: str, source: str, reason: str) -> None:
    st.title(title)
    st.markdown(f"**Data Source: {source}**")
    st.caption(f"{MONTHS[0].strftime('%B %Y')} through {MONTHS[-1].strftime('%B %Y')} · USD")
    if reason:
        st.info(reason)
    else:
        st.caption("Daily unblended cost calculated by the local emulator. Department allocations are unavailable.")


def home(rows: pd.DataFrame, source: str, reason: str) -> None:
    billing_header("Cloud spending overview", source, reason)
    latest, previous = MONTHS[-1], MONTHS[-2]
    period = select_month(rows, latest)
    comparison = compare_months(rows, previous, latest)
    monthly, cumulative, driver = st.columns(3)
    monthly.metric(latest.strftime("%B %Y"), money(comparison["selected_cents"]))
    cumulative.metric("Six-month spending", money(rows["cost_cents"].sum()))
    leaders = totals(period, "service")
    if not leaders.empty:
        leader = leaders.iloc[0]
        driver.metric("Largest service in " + latest.strftime("%B"), leader["service"], help=money(leader["cost_cents"]))
    st.subheader("Monthly spending")
    trend_chart(rows, DEMO_START, DEMO_END, "M", "home_monthly")
    services, departments = st.columns(2)
    with services:
        st.subheader("Top services")
        st.caption(latest.strftime("%B %Y"))
        breakdown(period, "service", "home_service", 5)
    with departments:
        st.subheader("Department spending")
        st.caption(latest.strftime("%B %Y"))
        if source == SIMULATED:
            breakdown(period, "department", "home_department")
        else:
            st.info("The Floci response has no department dimension.")


def cost_explorer(rows: pd.DataFrame, source: str, reason: str) -> None:
    billing_header("Cost Explorer", source, reason)
    first, second = st.columns(2)
    selected = first.selectbox("Reporting month", MONTHS, index=len(MONTHS) - 1, format_func=lambda m: m.strftime("%B %Y"))
    baseline = second.selectbox("Compare with", MONTHS, index=len(MONTHS) - 2, format_func=lambda m: m.strftime("%B %Y"))
    comparison = compare_months(rows, baseline, selected)
    current, prior, change = st.columns(3)
    current.metric(f"Spending in {selected}", money(comparison["selected_cents"]))
    prior.metric(f"Spending in {baseline}", money(comparison["baseline_cents"]))
    percent = comparison["change_pct"]
    change.metric(
        "Change from comparison month", money(comparison["change_cents"]),
        delta=f"{percent:+.1f}%" if percent is not None else None, delta_color="inverse",
    )
    if percent is None:
        change.caption("Percentage change is undefined from a zero baseline.")
    monthly, daily = st.columns(2)
    period = select_month(rows, selected)
    with monthly:
        st.subheader("Monthly trend")
        trend_chart(rows, DEMO_START, DEMO_END, "M", "cost_monthly")
    with daily:
        st.subheader("Daily trend")
        trend_chart(period, selected.start_time.date(), (selected + 1).start_time.date(), "D", "cost_daily")
    service, region = st.columns(2)
    with service:
        st.subheader("Service breakdown")
        breakdown(period, "service", "cost_service")
    with region:
        st.subheader("Regional breakdown")
        breakdown(period, "region", "cost_region")
    st.subheader("Top cost drivers")
    st.dataframe(
        chart_amounts(totals(period, "service").head(5)).drop(columns="cost_cents"),
        hide_index=True, width="stretch",
        column_config={"service": "Service", "cost_usd": st.column_config.NumberColumn("Cost (USD)", format="dollar")},
    )
    st.subheader("Spending change by service")
    baseline_rows = totals(select_month(rows, baseline), "service").set_index("service")["cost_cents"]
    period_rows = totals(period, "service").set_index("service")["cost_cents"]
    by_service = pd.concat([baseline_rows.rename("baseline"), period_rows.rename("selected")], axis=1).fillna(0)
    by_service["change"] = by_service["selected"] - by_service["baseline"]
    st.dataframe(
        by_service.sort_values("change", ascending=False).div(100),
        width="stretch",
        column_config={
            "baseline": st.column_config.NumberColumn(f"{baseline} comparison (USD)", format="dollar"),
            "selected": st.column_config.NumberColumn(f"{selected} reporting (USD)", format="dollar"),
            "change": st.column_config.NumberColumn("Change (USD)", format="dollar"),
        },
    )
    if source == SIMULATED:
        with st.expander("Usage behind simulated charges"):
            st.caption("Quantities are grouped by resource and usage unit. Rates are scenario assumptions.")
            st.caption("Daily S3 GB-month quantities are shares of the monthly storage charge, not daily stored GB.")
            usage = period.assign(usage_quantity=period["usage_quantity"].map(Decimal))
            fields = ["service", "region", "configuration", "usage_unit", "rate_usd"]
            summary = usage.groupby(fields, as_index=False)["usage_quantity"].sum()
            summary["usage_quantity"] = summary["usage_quantity"].map(lambda quantity: f"{quantity:f}")
            st.dataframe(summary, hide_index=True, width="stretch")
    st.subheader("Export cost records")
    full = st.checkbox("Include all six months")
    st.download_button(
        "Download cost CSV", billing_csv(rows if full else period),
        file_name="cloud-cost-six-months.csv" if full else f"cloud-cost-{selected}.csv",
        mime="text/csv",
    )


def pricing_explorer(config: FlociSettings | None, error: str) -> None:
    st.title("Pricing Explorer")
    first, second = st.columns(2)
    service = first.selectbox("Cloud service", SERVICES.keys())
    region = second.selectbox("AWS Region", REGIONS)
    with st.spinner("Checking the Floci Pricing API"):
        result = load_pricing(config, error, service, region)
    retrieved = result.status == AVAILABLE
    rows = result.data if retrieved else sample_prices(service, region)
    st.markdown(f"**Data Source: {API_SOURCE if retrieved else SAMPLE_SOURCE}**")
    if retrieved:
        st.caption("Unit rates from the local emulator snapshot. See each row for its unit, model and tier.")
    else:
        st.info(f"{result.status}. {result.detail} Showing illustrative unit rates for this selection.")
    st.dataframe(
        pd.DataFrame(rows),
        column_order=["configuration", "pricing_model", "rate", "currency", "unit", "tier_start",
                      "tier_end", "effective_date", "description", "term_attributes", "assumptions", "sku"],
        column_config={
            "configuration": "Configuration", "pricing_model": "Pricing model", "rate": "Unit rate",
            "currency": "Currency", "unit": "Billing unit", "tier_start": "Tier start",
            "tier_end": "Tier end", "effective_date": "Effective date", "description": "Description",
            "term_attributes": "Term attributes", "assumptions": "Assumptions", "sku": "SKU",
        },
        hide_index=True, width="stretch",
    )
    download, snapshot = st.columns(2)
    download.download_button(
        "Download pricing CSV", pd.DataFrame(rows).to_csv(index=False).encode("utf-8"),
        file_name=f"pricing-{service.lower()}-{region}.csv", mime="text/csv",
    )
    if retrieved and snapshot.button("Save retrieved prices"):
        try:
            path = save_snapshot(rows, service, region)
        except (OSError, ValueError) as exc:
            snapshot.error(f"Could not save pricing snapshot. {exc}")
        else:
            snapshot.success(f"Saved {path.name} in data/pricing/retrieved.")


def main() -> None:
    st.set_page_config(page_title="Cloud FinOps", page_icon=":material/monitoring:", layout="wide")
    config, error = settings()
    st.sidebar.header("Cloud FinOps")
    page = st.sidebar.radio("Dashboard", (
        "Home", "Pricing Explorer", "Cost Explorer", "Infrastructure Builder", "Cost Estimator",
        "Pricing Model Comparison", "Workload Simulator", "Cost Optimizer", *MANAGEMENT_PAGES,
        "Scaling Analysis", "Storage & Backup", "Reports",
    ))
    if st.sidebar.button("Refresh source data"):
        load_billing.clear()
        load_pricing.clear()
        management_source.clear()
    if page == "Pricing Explorer":
        pricing_explorer(config, error)
        return
    if page in {"Cost Optimizer", "Reports"}:
        optimization_page(page, lambda service, region: load_pricing(config, error, service, region))
        return
    if page in {"Scaling Analysis", "Storage & Backup"}:
        view = scaling_analysis if page == "Scaling Analysis" else storage_backup
        view(lambda service, region: load_pricing(config, error, service, region, True))
        return
    if page in MANAGEMENT_PAGES:
        if page == "Resource Utilization":
            management_page(page, config, error)
        else:
            rows, source, _ = load_billing(config, error)
            management_page(page, config, error, rows, source, MONTHS)
        return
    if page not in {"Home", "Cost Explorer"}:
        modeling_page(page, lambda service, region: load_pricing(config, error, service, region, True))
        return
    with st.spinner("Checking the Floci Cost Explorer API"):
        rows, source, reason = load_billing(config, error)
    if page == "Home":
        home(rows, source, reason)
    else:
        cost_explorer(rows, source, reason)


if __name__ == "__main__":
    main()
