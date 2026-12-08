"""Streamlit simulations for infrastructure scaling and storage retention."""

from dataclasses import replace
from decimal import Decimal, DecimalException

import pandas as pd
import plotly.express as px
import streamlit as st

from config import REGIONS
from optimization_ui import load_history
from services.estimate import CONFIGURATIONS, EC2_KEYS, MONTH_HOURS, STORAGE_TIER_LIMIT, unit_cost, usd
from services.optimization import POTENTIAL, combine
from services.scaling import DEFAULT_HOURS, DEFAULT_LCU, LOAD_LEVELS, compare_scaling
from services.storage import DEFAULT_RULES, backup_retention, lifecycle_cost, load_storage_example, preferred_class, storage_tiers

PAGES = ("Scaling Analysis", "Storage & Backup")


def money(value: Decimal) -> str:
    return f"${usd(value):,.2f}"


def amounts(rows: list[dict], currency: tuple[str, ...]) -> None:
    data = pd.DataFrame(rows)
    for label in currency:
        data[label] = [float(usd(value)) for value in data[label]]
    st.dataframe(data, hide_index=True, width="stretch", column_config={
        label: st.column_config.NumberColumn(label, format="dollar") for label in currency
    })


def chart(rows: pd.DataFrame, x: str, y: str, *, color: str | None = None) -> None:
    figure = px.bar(
        rows, x=x, y=y, color=color, barmode="group",
        color_discrete_sequence=["#1769a7", "#11786c", "#536b80"],
        category_orders={"Demand": list(LOAD_LEVELS)},
    )
    figure.update_layout(height=260, margin=dict(l=8, r=8, t=8, b=8), legend_title_text="")
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})


def portfolio_reference(recommendation_ids: tuple[str, ...]) -> None:
    history = load_history()
    st.subheader("November portfolio reference")
    st.caption("Historical recommendation scopes use simulated November billing and evidence. The What-If values above use different inputs.")
    ids = set(st.session_state.get("phase3_selection", [item.id for item in history.recommendations]))
    selected = [item for item in history.recommendations if item.id in ids]
    applied = {item.recommendation.id: item for item in combine(history.scopes, selected)}
    rows = []
    for rec in history.recommendations:
        if rec.id not in recommendation_ids:
            continue
        decision = applied.get(rec.id)
        rows.append({"Historical recommendation": rec.id, "Standalone (USD)": rec.savings,
                     "Selected portfolio (USD)": decision.applied if decision else Decimal(0),
                     "Portfolio decision": decision.note if decision else "Not selected in Cost Optimizer."})
    if rows:
        amounts(rows, ("Standalone (USD)", "Selected portfolio (USD)"))


def scaling_analysis(lookup) -> None:
    st.title("Scaling Analysis")
    st.caption("What-If estimate · synthetic demand profile · USD · On-Demand EC2 · 730-hour modeled month")
    selection = st.columns(2)
    configuration = selection[0].selectbox("EC2 configuration", EC2_KEYS, index=1,
                                           format_func=lambda key: CONFIGURATIONS[key].label)
    region = selection[1].selectbox("AWS Region", REGIONS)
    controls = st.columns(3)
    fixed = controls[0].number_input("Fixed EC2 instances", 1, 1000, 8)
    minimum = controls[1].number_input("Auto Scaling minimum", 1, 1000, 2)
    maximum = controls[2].number_input("Auto Scaling maximum", 1, 1000, 8)
    include_alb = st.checkbox("Include an Application Load Balancer in each alternative", value=True)
    st.subheader("Demand schedule")
    duration_inputs = st.columns(4)
    hours = tuple(column.number_input(f"{label} demand hours", 0, MONTH_HOURS, default)
                  for label, default, column in zip(LOAD_LEVELS, DEFAULT_HOURS, duration_inputs, strict=True))
    st.caption(f"Modeled hours entered {sum(hours)} of {MONTH_HOURS}. Required instances by level are 2, 3, 5 and 8.")
    lcu = DEFAULT_LCU
    if include_alb:
        with st.expander("Application Load Balancer demand"):
            columns = st.columns(4)
            lcu = tuple(Decimal(str(column.number_input(f"{label} mean LCU", 0.0, 100000.0, float(default), step=0.1)))
                        for label, default, column in zip(LOAD_LEVELS, DEFAULT_LCU, columns, strict=True))
            st.caption("Enter the average billable LCU level during each demand band. Both alternatives serve the same modeled traffic.")
    try:
        model = compare_scaling(configuration, region, fixed, minimum, maximum, hours, lcu, include_alb, lookup)
    except ValueError as exc:
        st.error(str(exc))
        return

    fixed_cost, scaled_cost = model.total(scaled=False), model.total(scaled=True)
    shortage = model.unmet_hours(scaled=True)
    fixed_shortage = model.unmet_hours(scaled=False)
    qualifies = not shortage and not fixed_shortage
    title = (
        "Additional monthly cost" if model.savings < 0 else
        "Potential monthly savings" if qualifies else "Monthly cost difference"
    )
    fields = st.columns(4)
    fields[0].metric("Fixed monthly cost", money(fixed_cost))
    fields[1].metric("Auto Scaling monthly cost", money(scaled_cost))
    fields[2].metric(title, money(abs(model.savings)))
    fields[3].metric("Auto Scaling fleet", f"{model.peak} peak · {model.average:.2f} avg")
    if qualifies and model.savings > 0:
        st.caption(POTENTIAL)
    if shortage or fixed_shortage:
        st.warning(f"Capacity shortfall affects {fixed_shortage} fixed and {shortage} Auto Scaling hours. "
                   "The cheaper alternative may not serve equivalent demand.")

    fixed_alb, usage_alb = model.alb
    summary = []
    for label, scaled in (("Fixed", False), ("Auto Scaling", True)):
        instance_hours = model.scaled_instance_hours if scaled else model.fixed_instance_hours
        monthly = model.total(scaled=scaled)
        summary.append({"Model": label, "Instance-hours": instance_hours, "Unmet hours": model.unmet_hours(scaled=scaled),
                        "EC2 (USD)": unit_cost(instance_hours, model.ec2.amount), "ALB fixed (USD)": fixed_alb,
                        "ALB LCU (USD)": usage_alb, "Monthly (USD)": monthly, "Annual (USD)": monthly * 12})
    finance = ("EC2 (USD)", "ALB fixed (USD)", "ALB LCU (USD)", "Monthly (USD)", "Annual (USD)")
    amounts(summary, finance)
    st.caption(f"Annual cost difference {money(abs(model.savings) * 12)} "
               f"({'additional cost with Auto Scaling' if model.savings < 0 else 'lower cost with Auto Scaling' if model.savings else 'same cost'}).")
    data = pd.DataFrame([
        {"Demand": band.label, "Hours": band.hours, "Required": band.required, "Fixed": fixed, "Auto Scaling": band.scaled,
         "LCU-hours": float(band.average_lcu * band.hours) if include_alb else 0}
        for band in model.bands
    ])
    charts = st.columns(3)
    with charts[0]:
        st.subheader("Demand hours")
        chart(data, "Demand", "Hours")
    with charts[1]:
        st.subheader("Instances by demand")
        fleets = data.melt("Demand", value_vars=["Required", "Fixed", "Auto Scaling"], var_name="Fleet", value_name="Instances")
        chart(fleets, "Demand", "Instances", color="Fleet")
    with charts[2]:
        st.subheader("Monthly costs")
        costs = pd.DataFrame([{"Model": row["Model"], "USD": float(usd(row["Monthly (USD)"]))} for row in summary])
        chart(costs, "Model", "USD")
    with st.expander("Rates, assumptions and capacity details"):
        st.write(f"EC2 USD {model.ec2.amount:f}/instance-hour · {model.ec2.source}. {model.ec2.detail}")
        if model.alb_hourly and model.alb_usage:
            st.write(f"ALB USD {model.alb_hourly.amount:f}/ALB-hour · {model.alb_hourly.source}. {model.alb_hourly.detail}")
            st.write(f"ALB USD {model.alb_usage.amount:f}/LCU-hour · {model.alb_usage.source}. {model.alb_usage.detail}")
            st.caption(f"{model.lcu_hours:,.2f} LCU-hours are included once per alternative.")
        st.dataframe(data, hide_index=True, width="stretch")
        st.write("Fixed instances run for the full 730-hour month. The scaled fleet is clamped between its minimum and maximum "
                 "at each demand level. Its average is instance-hours divided by 730, and its peak uses bands with positive hours.")
        st.write("Each alternative has one ALB with the same fixed and usage charges for offered traffic. Annual amounts repeat the "
                 "modeled month 12 times. Excludes EBS, taxes, data transfer, cross-zone effects, and ALB reservations.")
        st.warning("Capacity assumes immediate transitions. Validate startup, warm-up, cooldown, headroom, and multi-AZ capacity before changing a fleet.")
    portfolio_reference(("scaling:shop-ec2",))


def lifecycle_section(defaults, region, lookup) -> None:
    st.subheader("S3 lifecycle")
    by_name = {cohort.name: cohort for cohort in defaults}
    selected = st.selectbox("Object cohort", list(by_name), index=2)
    cohort = by_name[selected]
    with st.expander("Edit cohort assumptions"):
        left, middle, right = st.columns(3)
        gb = left.number_input("Average stored GB", 1, STORAGE_TIER_LIMIT, cohort.gb, key=f"s3_gb_{selected}")
        objects = left.number_input("Number of objects", 1, 1_000_000_000, cohort.objects, key=f"s3_objects_{selected}")
        age = middle.number_input("Current object age (days)", 0, 36500, cohort.age, key=f"s3_age_{selected}")
        remaining = middle.number_input("Expected remaining lifetime (days)", 1, 36500, cohort.remaining, key=f"s3_remaining_{selected}")
        gets = right.number_input("Monthly GET requests", 0, 1_000_000_000, cohort.gets, key=f"s3_gets_{selected}")
        retrieved = right.number_input("Monthly retrieved GB", 0, 1_000_000_000, cohort.retrieved_gb, key=f"s3_bytes_{selected}")
        horizon = left.number_input("Maximum transition amortization (months)", 1, 120, DEFAULT_RULES.transition_months)
        allow_small = st.checkbox("Model an explicit lifecycle size filter allowing small objects")
    cohort = replace(cohort, gb=gb, objects=objects, age=age, remaining=remaining, gets=gets, retrieved_gb=retrieved)
    cohorts = tuple(cohort if item.name == selected else item for item in defaults)
    tiers = storage_tiers(region, sum(item.gb for item in cohorts), lookup)
    comparisons = {
        item.name: tuple(lifecycle_cost(item, tier, horizon_months=horizon, override_small=allow_small) for tier in tiers)
        for item in cohorts
    }
    rows = []
    for item in cohorts:
        current, *alternatives = comparisons[item.name]
        best = preferred_class((current, *alternatives))
        rows.append({
            "Cohort": item.name, "Lowest eligible class": best.tier.name,
            "Standard (USD)": current.monthly, "Modeled (USD)": best.monthly,
            "Monthly potential (USD)": current.monthly - best.monthly,
            "Sample access pattern": item.access, "Stored GB": item.gb, "Age (days)": item.age,
            "Remaining days": item.remaining, "Monthly GETs": item.gets, "Retrieved GB per month": item.retrieved_gb,
        })
    totals = st.columns(3)
    for column, key in zip(totals, ("Standard (USD)", "Modeled (USD)", "Monthly potential (USD)"), strict=True):
        column.metric(key, money(sum(row[key] for row in rows)))
    st.caption(POTENTIAL)
    amounts(rows, ("Standard (USD)", "Modeled (USD)", "Monthly potential (USD)"))
    st.subheader(f"{selected} pricing comparison")
    st.caption(f"Modeled equal-size objects average {cohort.average_kib:,.1f} KiB each. "
               "Charges for real mixed-size objects require an inventory by size.")
    detailed = [{
        "Storage class": cost.tier.name, "Monthly equivalent (USD)": cost.monthly,
        "Eligibility": " ".join(cost.blockers) or "Eligible for comparison",
        "Billed GB": float(cost.billed_gb), "Monthly storage (USD)": cost.storage,
        "GETs (USD)": cost.requests, "Retrieved GB fees (USD)": cost.retrieval,
        "One-time transitions (USD)": cost.transition, "Transition allocation (USD)": cost.transition_monthly,
        "Early deletion allocation (USD)": cost.early_deletion_monthly, "Minimum days": cost.tier.minimum_days,
        "Minimum billable KiB": cost.tier.minimum_kib,
    } for cost in comparisons[selected]]
    amounts(detailed, ("Monthly storage (USD)", "GETs (USD)", "Retrieved GB fees (USD)", "One-time transitions (USD)",
                       "Transition allocation (USD)", "Early deletion allocation (USD)", "Monthly equivalent (USD)"))
    with st.expander("Storage rates and interpretation"):
        for tier in tiers:
            st.write(f"{tier.name} · USD {tier.price.amount:f}/GB-month · {tier.price.source}. {tier.price.detail} "
                     f"Assumed USD {tier.get_per_thousand:f}/1,000 GETs, USD {tier.retrieval_per_gb:f}/GB retrieved, "
                     f"and USD {tier.transition_per_thousand:f}/1,000 transitions.")
        st.write("A lower-cost class is preferred only when its modeled total is lower and eligibility constraints pass. "
                 "One-time transitions are spread over the shorter of the selected horizon and expected remaining life, using 30 days per storage month. "
                 "Modeled early deletion charges are shown but disqualify the transition from the recommendation.")
        st.warning("Confirm the real object-size distribution, retrieval volume, request mix and service objectives. "
                   "The model excludes egress, writes, versions, taxes, retrieval spikes and replication effects.")


def backup_section(example, region) -> None:
    st.subheader("AWS Backup retention")
    st.caption(f"{example['name']} · synthetic What-If evidence · {region} · illustrative warm USD/GB-month")
    columns = st.columns(3)
    volume = columns[0].number_input("Warm backup volume (GB)", 1, 10_000_000, example["volume"])
    eligible = columns[0].number_input("Eligible independent warm storage (GB)", 0, 10_000_000, example["eligible"])
    current = columns[1].number_input("Current retention (days)", 1, 36500, example["current_days"])
    proposed = columns[1].number_input("Proposed retention (days)", 1, 36500, example["proposed_days"])
    required = columns[2].number_input("Required recovery or compliance retention (days)", 1, 36500, example["required_days"])
    rate = columns[2].text_input("Warm storage rate (USD/GB-month)", example["rate"])
    with st.expander("Recovery and compliance safeguards"):
        hold = st.checkbox("Legal hold applies")
        locked = st.checkbox("Immutable backups or Vault Lock apply")
        independent = st.checkbox("Eligible recovery points have independent retention chains", value=True)
        verified = st.checkbox("Recovery and restore evidence reviewed in this simulation", value=True)
    model = backup_retention(volume, eligible, current, proposed, required, Decimal(rate), legal_hold=hold,
                             immutable=locked, chain_independent=independent, restore_verified=verified)
    summary = st.columns(3)
    summary[0].metric("Current backup cost", money(model.current_cost))
    summary[1].metric("Modeled backup cost", money(model.optimized_cost))
    summary[2].metric("Monthly backup potential", money(model.savings))
    st.caption(f"{POTENTIAL} · Expected steady-state warm storage {model.optimized_gb:,.2f} GB.")
    for blocker in model.blockers:
        st.warning(blocker)
    st.write("The model scales only the eligible independent warm volume by proposed days divided by current days. "
             "It assumes a constant rate and steady recoverable history. It excludes cold tier, restores, early deletion, and point-in-time recovery charges.")
    st.warning("Verify retention policy, recovery objectives, restore tests and real reclaimable storage before changing the plan.")


def storage_backup(lookup) -> None:
    st.title("Storage & Backup")
    source, defaults, example = load_storage_example()
    st.caption(f"What-If estimate · {source} · USD per modeled month")
    region = st.selectbox("AWS Region", REGIONS, key="storage_region")
    lifecycle, backup = st.tabs(["S3 Lifecycle", "AWS Backup Retention"])
    with lifecycle:
        try:
            lifecycle_section(defaults, region, lookup)
        except ValueError as exc:
            st.error(str(exc))
    with backup:
        try:
            backup_section(example, region)
        except DecimalException:
            st.error("Enter a valid warm storage rate.")
        except ValueError as exc:
            st.error(str(exc))
    portfolio_reference(("storage_class:shop-s3", "storage_cleanup:analytics-s3", "backup:ops-backup"))
