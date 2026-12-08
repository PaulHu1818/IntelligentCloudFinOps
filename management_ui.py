"""Streamlit departmental budgets, utilization, and cost allocation."""

import sqlite3
from decimal import Decimal

import pandas as pd
import plotly.express as px
import streamlit as st

from config import DEMO_MONTHLY_BUDGET_USD, FlociSettings
from services.allocation import ALLOCATION_DIMENSIONS, allocate, allocation_totals, read_floci_tags, read_sample_tags
from services.billing import SIMULATED, select_month, synthetic_rows
from services.budgets import DEFAULT_BUDGETS, BudgetStore, compare_budgets, read_floci_budgets
from services.estimate import usd
from services.floci_client import AVAILABLE, ERROR, ApiResult
from services.optimization import MONTH, POTENTIAL, billing_scopes, read_evidence
from services.utilization import read_cloudwatch_catalog, summarize, utilization_review

PAGES = ("Budget Management", "Resource Utilization", "Cost Allocation")


@st.cache_data(ttl=60, show_spinner=False)
def management_source(page: str, settings: FlociSettings | None, error: str) -> ApiResult:
    if settings is None:
        return ApiResult(ERROR, error)
    return {
        "Budget Management": read_floci_budgets,
        "Resource Utilization": read_cloudwatch_catalog,
        "Cost Allocation": read_floci_tags,
    }[page](settings)


def money(cents: int) -> str:
    return f"${Decimal(int(cents)) / 100:,.2f}"


def display_amount(cents: int | None) -> float | None:
    return cents / 100 if cents is not None else None


def month_picker(months, default=None):
    return st.selectbox("Reporting month", months, index=list(months).index(default) if default else len(months) - 1,
                        format_func=lambda m: m.strftime("%B %Y"))


def table(frame: pd.DataFrame, amounts: tuple[str, ...] = ()) -> None:
    st.dataframe(frame, hide_index=True, width="stretch", column_config={
        key: st.column_config.NumberColumn(key, format="dollar") for key in amounts
    })


def draw_line(frame: pd.DataFrame, x: str, y: str, ylabel: str) -> None:
    chart = px.line(frame, x=x, y=y, color="Series", markers=True, labels={y: ylabel})
    chart.update_yaxes(rangemode="tozero")
    chart.update_layout(height=310, margin=dict(l=8, r=8, t=15, b=8), legend_title_text="")
    st.plotly_chart(chart, width="stretch", config={"displayModeBar": False})


def budgets(rows, source, months, result: ApiResult) -> None:
    st.title("Budget Management")
    st.markdown(f"**Spending source: {source}**")
    st.caption(f"Instructor default departmental plan {money(sum(DEFAULT_BUDGETS.values()))} per month. "
               f"The {money(DEMO_MONTHLY_BUDGET_USD * 100)} management demonstration budget is a separate scope.")
    remote = result.data if result.status == AVAILABLE else []
    if remote:
        st.caption(f"Floci AWS Budgets returned {len(remote)} records. Only unique matching departmental monthly USD limits are eligible.")
    else:
        st.info(f"Floci AWS Budgets: {result.status}. {result.detail} Using instructor defaults and saved local limits.")
    store = BudgetStore()
    saved = store.limits()
    periods = sorted(set(months) | {pd.Period(period, freq="M") for period, _ in saved})
    month = month_picker(periods, months[-1])
    plans = {period: compare_budgets(rows, period, saved, remote) for period in periods}
    current = plans[month]
    if notice := st.session_state.pop("budget_saved", None):
        st.success(notice)
    limit_metric, spend_metric, total_use = st.columns(3)
    limit = sum(item.limit for item in current)
    spent = sum(item.spent for item in current) if all(item.spent is not None for item in current) else None
    limit_metric.metric("Departmental plan", money(limit))
    spend_metric.metric("Departmental spending", money(spent) if spent is not None else "Unavailable")
    total_use.metric("Departmental plan utilization", f"{Decimal(spent) * 100 / limit:.2f}%" if spent is not None else "Unavailable")
    if month not in months:
        st.info("This is a saved plan outside the historical billing window. Spending is unavailable for this month.")
    elif spent is None:
        st.warning("The selected billing source has no reliable department dimension. Department utilization and alerts are unavailable.")
    for item in current:
        if item.status == "Budget exceeded":
            st.warning(f"{item.department} exceeded budget by {money(item.overspend)}.")
        elif item.status in {"Warning", "Budget reached"}:
            st.warning(f"{item.department} · {item.status} · {item.utilization:.2f}% used.")
    st.caption("Below 50% is low utilization, 50% starts Normal, 80% starts Warning, 100% is Budget reached, and above 100% is Budget exceeded.")
    records = pd.DataFrame([
        {"Period": item.month, "Department": item.department, "Budget (USD)": display_amount(item.limit),
         "Spending (USD)": display_amount(item.spent), "Utilization (%)": float(item.utilization) if item.utilization is not None else None,
         "Remaining (USD)": display_amount(item.remaining), "Overspending (USD)": display_amount(item.overspend),
         "Status": item.status, "Budget source": item.source, "Spending source": source}
        for plan in plans.values() for item in plan
    ])
    amounts = ("Budget (USD)", "Spending (USD)", "Remaining (USD)", "Overspending (USD)")
    table(records[records["Period"] == str(month)], amounts)
    with st.expander("Create or edit a monthly departmental budget"):
        department = st.selectbox("Budget department", list(DEFAULT_BUDGETS))
        edit_date = st.date_input("Budget month (any day in the month)", month.start_time.date())
        if edit_date is None:
            st.caption("Choose a month to edit its limit.")
        else:
            edit_month = pd.Period(edit_date, freq="M")
            edit_plan = plans.get(edit_month) or compare_budgets(rows, edit_month, saved, remote)
            initial = next(item for item in edit_plan if item.department == department)
            with st.form(f"save_budget_{edit_month}_{department}"):
                amount = st.text_input("Monthly limit (USD)", f"{Decimal(initial.limit) / 100:.2f}")
                if st.form_submit_button("Save monthly budget"):
                    store.save(edit_month, department, amount)
                    st.session_state.budget_saved = f"Saved {department}'s {edit_month} budget."
                    st.rerun()
    st.subheader("Historical spending and budget limits")
    department = st.selectbox("Historical scope", ["All departments", *DEFAULT_BUDGETS])
    historical = records if department == "All departments" else records[records["Department"] == department]
    trend = historical.groupby("Period")[["Budget (USD)", "Spending (USD)"]].sum(min_count=1)
    draw_line(trend.reset_index().melt("Period", var_name="Series", value_name="USD"), "Period", "USD", "USD")
    st.caption("Spending uses Cost Explorer data when covered. Each month's limits use saved plans, eligible Floci records, or instructor defaults.")
    st.download_button("Download budget CSV", records.to_csv(index=False, float_format="%.2f").encode(),
                       file_name=f"departmental-budgets-{periods[0]}-to-{periods[-1]}.csv", mime="text/csv")


@st.cache_data(show_spinner=False)
def utilization_data():
    return utilization_review(billing_scopes(select_month(synthetic_rows(), MONTH)), read_evidence())


def utilization(result: ApiResult) -> None:
    st.title("Resource Utilization")
    st.markdown("**Data source: Deterministic simulated November 2026 utilization**")
    if result.status == AVAILABLE:
        st.caption(f"Floci CloudWatch returned {result.data['CPU']} EC2 CPU and {result.data['Memory']} agent memory "
                   "metric descriptors. None are linked to the synthetic fleet scopes.")
    else:
        st.info(f"Floci CloudWatch: {result.status}. {result.detail}")
    review = utilization_data()
    table(pd.DataFrame([
        {"Billed scope": key, "Region": scope.region, "Configuration": scope.configuration,
         "Metric scope": profile["coverage"], "CPU p95 (%)": summarize(series).iloc[0]["p95"] if series is not None else None,
         "Review": assessment.status}
        for key, (scope, profile, series, assessment) in review.items()
    ]))
    key = st.selectbox("EC2 billed scope", list(review), index=list(review).index("shop-ec2") if "shop-ec2" in review else 0)
    scope, profile, series, assessment = review[key]
    st.subheader(scope.configuration)
    st.caption(f"{scope.department} · {scope.region} · {profile['coverage']} · November 2026")
    rec = assessment.recommendation
    st.write(f"**{assessment.status}.** {assessment.explanation}")
    if series is not None:
        draw_line(series.melt("Date", value_vars=["CPU (%)", "Memory (%)"], var_name="Series", value_name="Percent"),
                  "Date", "Percent", "Utilization (%)")
        summary = summarize(series).round(2)
        summary["Metric"] = summary["Metric"].replace({"Network": "Network (Mbps)" if key == "dev-ec2" else "Network (%)"})
        table(summary)
        st.caption("Average, peak and p95 summarize daily simulated observations. In-day peaks may be higher.")
    if rec:
        st.markdown(f"**{POTENTIAL}**")
        st.write(f"Proposed configuration — {profile['candidate']}")
        first, second, third = st.columns(3)
        first.metric("Current billed scope", f"${usd(scope.cost):,.2f}")
        second.metric("Standalone modeled cost", f"${usd(rec.optimized_cost):,.2f}")
        third.metric("Monthly potential savings", f"${usd(rec.savings):,.2f}")
        st.write(f"Assumed historical fleet rates · {rec.finding.assumptions}")
        st.write(f"{rec.source}. {rec.finding.confidence}. {rec.status}.")
        st.caption(f"Shared Cost Optimizer recommendation {rec.id}. Its savings are counted through the existing overlap model.")
        st.warning(f"{rec.finding.risk} Confirm storage I/O, failover, and rollback before resizing.")
    else:
        st.caption("No standalone rightsizing saving is included for this scope.")


def allocation(rows, source, months, result: ApiResult) -> None:
    st.title("Cost Allocation")
    st.markdown(f"**Spending source: {source}**")
    month = month_picker(months)
    sample = read_sample_tags()
    inventory = result.data if result.status == AVAILABLE else {}
    resources = allocate(select_month(rows, month), inventory, sample)
    if resources.empty:
        st.info("No billing records are available for this period.")
        return
    st.caption(f"Tag sources for billed scopes · {', '.join(sorted(set(resources['tag_source'])))}")
    if inventory:
        matched = int(resources["tag_source"].str.startswith("Floci").sum())
        st.caption(f"Floci returned {len(inventory)} resource tag mappings. Exact ARN matches to billed scopes: {matched}.")
    else:
        st.caption(f"Floci Resource Groups Tagging API: {result.status}. {result.detail}")
    total = int(resources["cost_cents"].sum())
    labels = ["Complete", "Incomplete", "Untagged"]
    if resources["tag_status"].eq("No tag evidence").any():
        labels.append("No tag evidence")
    columns = st.columns(len(labels) + 1)
    columns[0].metric("Total billed spend", money(total))
    for label, column in zip(labels, columns[1:], strict=True):
        category = resources[resources["tag_status"] == label]
        column.metric(f"{label} tag scopes ({len(category)})", money(category["cost_cents"].sum()))
    dimension = st.radio("Group spending by tag", ALLOCATION_DIMENSIONS, horizontal=True)
    grouped = allocation_totals(resources, dimension)
    unallocated = ~grouped["allocated"]
    reconciliation = st.columns(2)
    reconciliation[0].metric(f"Allocated by {dimension}", money(grouped.loc[~unallocated, "cost_cents"].sum()))
    reconciliation[1].metric(f"Unallocated by {dimension}", money(grouped.loc[unallocated, "cost_cents"].sum()))
    st.caption("An incomplete scope can be allocated on a tag it has. Untagged and dimension-missing scopes remain visible.")
    summary = grouped.assign(**{"Cost (USD)": grouped["cost_cents"].div(100)}).drop(columns="cost_cents")
    table(summary.rename(columns={"allocation": dimension, "allocated": "Allocated"}), ("Cost (USD)",))
    st.subheader("Resource tags and missing fields")
    view = st.selectbox("Tag completeness", ["All billed scopes", *labels])
    details = resources.assign(**{"Cost (USD)": resources["cost_cents"].div(100)}).drop(columns="cost_cents")
    table(details if view == "All billed scopes" else details[details["tag_status"] == view], ("Cost (USD)",))
    left, right = st.columns(2)
    left.download_button("Download allocation CSV",
                         summary.assign(dimension=dimension, period=str(month), billing_source=source,
                                        tag_sources=", ".join(sorted(set(resources["tag_source"]))))
                         .to_csv(index=False, float_format="%.2f").encode(),
                         file_name=f"cost-allocation-{dimension.lower()}-{month}.csv", mime="text/csv")
    right.download_button("Download resource tags CSV", details.assign(period=str(month))
                          .to_csv(index=False, float_format="%.2f").encode(),
                          file_name=f"cost-allocation-resources-{month}.csv", mime="text/csv")


def management_page(page, settings, error, rows=None, source=None, months=None) -> None:
    result = management_source(page, settings, error)
    try:
        if page == "Budget Management":
            budgets(rows, source, months, result)
        elif page == "Cost Allocation":
            allocation(rows, source, months, result)
        else:
            utilization(result)
    except (ValueError, OSError, sqlite3.Error) as exc:
        st.error(str(exc))
