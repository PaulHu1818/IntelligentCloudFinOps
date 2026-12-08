"""Streamlit pages for saved scenarios, estimates and demand modeling."""

import sqlite3
from decimal import Decimal

import pandas as pd
import plotly.express as px
import streamlit as st

from config import DEMO_END, REGIONS
from services.billing import select_month, synthetic_rows
from services.estimate import (
    COMMITMENT_FRACTION,
    CONFIGURATIONS,
    EC2_KEYS,
    MODEL_CONDITIONS,
    MONTH_HOURS,
    STORAGE_TIER_LIMIT,
    Charge,
    Resource,
    compare_models,
    estimate,
    savings_pct,
)
from services.scenarios import ScenarioStore
from services.workloads import (
    BASE_STORAGE_GB,
    DB_REQUESTS_PER_INSTANCE,
    MAX_REQUESTS,
    PRESETS,
    REQUESTS_PER_STORAGE_GB,
    WEB_REQUESTS_PER_INSTANCE,
    plan,
)

SERVICES = tuple(dict.fromkeys(spec.service for spec in CONFIGURATIONS.values()))


def money(value: Decimal) -> str:
    return f"${value:,.2f}"


def monthly(charges: list[Charge]) -> Decimal:
    return sum((charge.monthly for charge in charges), Decimal(0))


@st.cache_data(show_spinner=False)
def historical_baseline() -> tuple[str, Decimal]:
    month = pd.Period(DEMO_END, "M") - 1
    rows = select_month(synthetic_rows(), month)
    return month.strftime("%B %Y"), Decimal(int(rows["cost_cents"].sum())) / 100


def estimate_context(include_history: bool = False) -> None:
    st.caption(
        f"Hypothetical USD estimates · {MONTH_HOURS} hours per modeled month · "
        "annual estimates repeat the same month 12 times. Excludes tax and any charges outside the listed components."
    )
    if include_history:
        month, baseline = historical_baseline()
        st.info(f"Historical reference · {month} simulated company spending was {money(baseline)}. "
                "Scenario estimates cover only the resources below.")


def resource_usage(resource: Resource) -> str:
    service = resource.spec.service
    if resource.spec.hourly:
        return f"{resource.count:,} × {resource.hours:,} hours/month"
    if service == "S3":
        return f"{resource.storage_gb:,} average GB"
    if service == "Lambda":
        return f"{resource.requests:,} requests · {resource.memory_mb:,} MB · {resource.duration_ms:,} ms"
    return f"{resource.read_units:,} RRUs · {resource.write_units:,} WRUs"


def resource_table(resources: tuple[Resource, ...]) -> None:
    st.dataframe([
        {"Service": resource.spec.service, "Configuration": resource.spec.label,
         "Region": resource.region, "Monthly usage": resource_usage(resource)}
        for resource in resources
    ], hide_index=True, width="stretch")


def resource_editor(resources: tuple[Resource, ...], version: int) -> tuple[Resource, ...] | None:
    def label(index):
        if index is None:
            return "Add a resource"
        resource = resources[index]
        return f"{index + 1}. {resource.spec.label} · {resource.region}"

    choice = st.selectbox("Resource to edit", [None, *range(len(resources))], format_func=label, key=f"line_{version}")
    original = resources[choice] if choice is not None else None
    key = f"{version}_{choice}"
    service = st.selectbox(
        "Service", SERVICES, index=SERVICES.index(original.spec.service) if original else 0, key=f"service_{key}",
    )
    options = [code for code, spec in CONFIGURATIONS.items() if spec.service == service]
    configuration = st.selectbox(
        "Configuration", options, format_func=lambda code: CONFIGURATIONS[code].label,
        index=options.index(original.configuration) if original and original.configuration in options else 0,
        key=f"config_{key}_{service}",
    )
    default = original if original and original.spec.service == service else Resource(configuration, REGIONS[0])
    with st.form(f"resource_{key}_{service}", border=True):
        region = st.selectbox("AWS Region", REGIONS, index=REGIONS.index(default.region))
        fields = {}
        if CONFIGURATIONS[configuration].hourly:
            fields["count"] = st.number_input("Instances", 1, 10000, default.count)
            fields["hours"] = st.number_input("Hours per instance per month", 0, MONTH_HOURS, default.hours)
        elif service == "S3":
            fields["storage_gb"] = st.number_input("Average stored GB for the month", 0, STORAGE_TIER_LIMIT, default.storage_gb)
        elif service == "Lambda":
            fields["requests"] = st.number_input("Monthly Lambda requests", 0, 1_000_000_000, default.requests)
            fields["memory_mb"] = st.number_input("Allocated memory (MB)", 128, 10240, default.memory_mb)
            fields["duration_ms"] = st.number_input("Average billed duration (ms)", 1, 900_000, default.duration_ms)
        else:
            fields["read_units"] = st.number_input("Monthly read request units", 0, 1_000_000_000, default.read_units)
            fields["write_units"] = st.number_input("Monthly write request units", 0, 1_000_000_000, default.write_units)
        st.caption(CONFIGURATIONS[configuration].assumptions)
        submit = st.form_submit_button("Add resource" if original is None else "Apply resource changes")
        remove = st.form_submit_button("Remove resource from draft") if original is not None else False
    if not submit and not remove:
        return None
    updated = list(resources)
    if remove:
        updated.pop(choice)
    else:
        resource = Resource(configuration, region, **fields)
        if choice is None:
            updated.append(resource)
        else:
            updated[choice] = resource
    return tuple(updated)


def infrastructure_builder() -> None:
    st.title("Infrastructure Builder")
    store = ScenarioStore()
    saved = {scenario.id: scenario for scenario in store.list()}
    state = st.session_state
    if "next_infra_pick" in state:
        state.infra_pick = state.pop("next_infra_pick")
    active_id = st.selectbox(
        "Scenario to edit", [None, *saved], format_func=lambda key: saved[key].name if key else "New scenario",
        key="infra_pick",
    )
    if "draft" not in state or active_id != state.get("draft_id"):
        original = saved.get(active_id)
        state.draft = original.resources if original else ()
        state.draft_id = active_id
        state.draft_original = original
        state.draft_version = state.get("draft_version", 0) + 1
        state.resource_version = state.get("resource_version", 0) + 1
    if "infra_notice" in state:
        st.success(state.pop("infra_notice"))
    original = state.draft_original
    name = st.text_input("Scenario name", value=original.name if original else "", max_chars=80,
                         key=f"scenario_name_{state.draft_version}")
    with st.container(border=True):
        st.subheader("Resources")
        if not state.draft and st.button("Use Medium workload example"):
            state.draft = plan("Medium", PRESETS["Medium"], REGIONS[0]).resources
            state.resource_version += 1
            st.rerun()
        if state.draft:
            resource_table(state.draft)
        update = resource_editor(state.draft, state.resource_version)
        if update is not None:
            state.draft = update
            state.resource_version += 1
            st.rerun()
    st.caption("Apply changes to each resource, then save the scenario. You can compare saved scenarios in Cost Estimator.")
    if st.button("Save scenario", type="primary"):
        updated = store.save(name, state.draft, original)
        state.next_infra_pick = updated.id
        state.pop("draft")
        state.infra_notice = f"Saved {updated.name}."
        st.rerun()
    if original:
        if st.button("Reload saved scenario"):
            state.pop("draft")
            st.rerun()
        with st.form("duplicate_scenario"):
            copy_name = st.text_input("Name for saved copy", value=f"{original.name[:75]} copy", max_chars=80,
                                      key=f"copy_{state.draft_version}")
            if st.form_submit_button("Duplicate saved scenario"):
                copy = store.duplicate(saved[original.id], copy_name)
                state.next_infra_pick = copy.id
                state.pop("draft")
                state.infra_notice = f"Created {copy.name}."
                st.rerun()


def charge_table(charges: list[Charge]) -> None:
    rows = []
    for charge in charges:
        resource = charge.resource
        hour, day = charge.active_hour, charge.average_day
        rows.append({
            "Service": resource.spec.service, "Configuration": resource.spec.label, "Region": resource.region,
            "Usage inputs": resource_usage(resource), "Component": charge.component.label,
            "Monthly billed quantity": f"{charge.quantity:,f}", "Unit": charge.component.unit,
            "Model": charge.model, "Source": charge.rate.source, "USD per unit": f"{charge.rate.amount:f}",
            "Active hour (USD)": f"{hour:f}" if hour is not None else None,
            "Average day (USD)": float(day) if day is not None else None,
            "Monthly (USD)": float(charge.monthly), "Annual (USD)": float(charge.annual),
            "Assumptions": resource.spec.assumptions, "Price selection": charge.rate.detail,
        })
    st.dataframe(rows, hide_index=True, width="stretch", column_config={
        column: st.column_config.NumberColumn(column, format="dollar")
        for column in ("Average day (USD)", "Monthly (USD)", "Annual (USD)")
    })


def cost_estimator(lookup) -> None:
    st.title("Cost Estimator")
    estimate_context(include_history=True)
    scenarios = {scenario.id: scenario for scenario in ScenarioStore().list()}
    if not scenarios:
        st.info("Save a scenario in Infrastructure Builder to estimate costs.")
        return
    selected = st.selectbox("Saved scenario", list(scenarios), format_func=lambda key: scenarios[key].name)
    choices = [None, *(key for key in scenarios if key != selected)]
    other = st.selectbox("Compare with another saved scenario", choices,
                         format_func=lambda key: scenarios[key].name if key else "No comparison")
    charges = estimate(scenarios[selected].resources, lookup)
    total = monthly(charges)
    first, second = st.columns(2)
    first.metric("Estimated month", money(total))
    second.metric("Estimated year", money(total * 12))
    grouped = pd.DataFrame([{"Service": c.resource.spec.service, "Monthly (USD)": float(c.monthly)} for c in charges])
    figure = px.bar(grouped.groupby("Service", as_index=False).sum(), x="Service", y="Monthly (USD)")
    figure.update_layout(height=300, margin=dict(l=8, r=8, t=10, b=5))
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    st.subheader("Resource charges")
    st.caption("Active hour is the full fleet rate while running. Average day spreads the scheduled monthly charges "
               "over 730 ÷ 24 days. Monthly usage-based lines have no hourly or daily projection.")
    charge_table(charges)
    if other is not None:
        st.subheader("Scenario comparison")
        comparison = estimate(scenarios[other].resources, lookup)
        compared_total = monthly(comparison)
        st.metric("Comparison minus selected scenario", money(compared_total - total))
        st.dataframe([
            {"Scenario": scenarios[key].name, "Monthly (USD)": float(cost), "Annual (USD)": float(cost * 12)}
            for key, cost in ((selected, total), (other, compared_total))
        ], hide_index=True, width="stretch", column_config={
            label: st.column_config.NumberColumn(label, format="dollar") for label in ("Monthly (USD)", "Annual (USD)")
        })
        charge_table(comparison)


def pricing_comparison(lookup) -> None:
    st.title("Pricing Model Comparison")
    estimate_context()
    left, right = st.columns(2)
    configuration = left.selectbox("EC2 configuration", EC2_KEYS, format_func=lambda key: CONFIGURATIONS[key].label)
    region = right.selectbox("AWS Region", REGIONS)
    count = left.number_input("Instances", 1, 10000, 5)
    hours = right.number_input("Expected active hours per instance per month", 0, MONTH_HOURS, MONTH_HOURS)
    st.caption(CONFIGURATIONS[configuration].assumptions)
    baseline, = estimate((Resource(configuration, region, count=count, hours=hours),), lookup)
    results = compare_models(baseline)
    rows = []
    for charge in results:
        percent = savings_pct(baseline.monthly, charge.monthly)
        rows.append({
            "Pricing model": charge.model, "Configuration": charge.resource.spec.label,
            "Region": region, "Billed instance-hours per month": int(charge.quantity),
            "USD per instance-hour": f"{charge.rate.amount:f}",
            "Monthly (USD)": float(charge.monthly), "Annual (USD)": float(charge.annual),
            "Monthly savings vs On-Demand (USD)": float(baseline.monthly - charge.monthly),
            "Savings (%)": float(percent) if percent is not None else None, "Source": charge.rate.source,
            "Eligibility and conditions": MODEL_CONDITIONS[charge.model], "Price selection": charge.rate.detail,
        })
    st.dataframe(rows, hide_index=True, width="stretch", column_config={
        label: st.column_config.NumberColumn(label, format="dollar")
        for label in ("Monthly (USD)", "Annual (USD)", "Monthly savings vs On-Demand (USD)")
    })
    st.markdown(f"**Commitment.** {MODEL_CONDITIONS[results[1].model]} "
                f"The unrounded break-even point is {MONTH_HOURS * COMMITMENT_FRACTION:g} active hours per instance per month.")
    st.warning(MODEL_CONDITIONS[results[2].model])
    if not baseline.monthly:
        st.caption("Savings percentage is undefined at zero On-Demand cost.")


def workload_simulator(lookup) -> None:
    st.title("Workload Simulator")
    estimate_context(include_history=True)
    region = st.selectbox("AWS Region", REGIONS, key="workload_region")
    columns = st.columns(3)
    requests = {name: column.number_input(f"{name} monthly site requests", 0, MAX_REQUESTS, default, step=100_000)
                for (name, default), column in zip(PRESETS.items(), columns, strict=True)}
    if tuple(sorted(requests.values())) != tuple(requests.values()):
        st.warning("The entered demand levels are out of Low-to-High order.")
    with st.expander("Capacity and usage assumptions"):
        st.write(
            f"One m5.large web instance per {WEB_REQUESTS_PER_INSTANCE:,} monthly site requests and one "
            f"db.t3.medium database per {DB_REQUESTS_PER_INSTANCE:,}. Round capacity up with a minimum of one "
            f"of each, running {MONTH_HOURS} hours. Assume {BASE_STORAGE_GB} base GB plus one GB per "
            f"{REQUESTS_PER_STORAGE_GB:,} requests, rounded up. One Lambda invocation per ten site requests "
            "at 512 MB for 200 ms, one DynamoDB read unit per request, and one write unit per five requests. "
            "Fractional invocation and write counts round up. These are planning assumptions without load testing."
        )
    totals = []
    details = {}
    for name, volume in requests.items():
        workload = plan(name, volume, region)
        charges = estimate(workload.resources, lookup)
        details[name] = charges
        web, database, storage, function, table = workload.resources
        totals.append({
            "Workload": name, "Site requests": volume, "EC2 instances": web.count, "RDS instances": database.count,
            "S3 average GB": storage.storage_gb, "Lambda invocations": function.requests,
            "DynamoDB read units": table.read_units, "DynamoDB write units": table.write_units,
            "Monthly (USD)": float(monthly(charges)),
        })
    chart = px.scatter(pd.DataFrame(totals), x="Site requests", y="Monthly (USD)", color="Workload")
    chart.update_traces(marker_size=12)
    chart.update_layout(height=310, margin=dict(l=8, r=8, t=10, b=5))
    st.plotly_chart(chart, width="stretch", config={"displayModeBar": False})
    st.dataframe(totals, hide_index=True, width="stretch", column_config={
        "Monthly (USD)": st.column_config.NumberColumn("Monthly (USD)", format="dollar"),
    })
    workload = st.selectbox("Workload charge details", list(PRESETS), index=1)
    charge_table(details[workload])


def modeling_page(page: str, lookup) -> None:
    try:
        if page == "Infrastructure Builder":
            infrastructure_builder()
        elif page == "Cost Estimator":
            cost_estimator(lookup)
        elif page == "Pricing Model Comparison":
            pricing_comparison(lookup)
        else:
            workload_simulator(lookup)
    except (ValueError, sqlite3.Error, OSError) as error:
        st.error(str(error))
