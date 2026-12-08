# Requirements traceability matrix

The [instructor specification](../doc/Term%20Project.docx) governs the term project. The tables map each requirement to its implementation or planned phase, verification, and demonstration evidence. Planned items require the verification shown before they can be marked complete.

## Modules and application pages

| Module | Implementation and status | Verification | Demonstration evidence |
| --- | --- | --- | --- |
| 1. Cloud Service Pricing Explorer | Implemented in [Pricing Explorer](../app.py) and [pricing service](../services/pricing.py). Service and region selection, normalized rates, saved JSON, CSV. | [Pricing tests](../tests/test_pricing.py), [live Pricing probe](floci_compatibility.md) | Retrieve EC2 rates, show a regional or RDS fallback, save or export prices |
| 2. Cloud Cost Explorer | Implemented in [Cost Explorer](../app.py) and [billing service](../services/billing.py). Daily and monthly charts, service and region totals, top costs, two-month comparison, usage detail for simulated charges, CSV. | [Billing tests](../tests/test_billing.py), [dashboard test](../tests/test_dashboard.py), [live Cost Explorer probe](floci_compatibility.md) | Compare November with October, reconcile CSV and source label |
| 3. Cloud Infrastructure Configuration Builder | Implemented in [Infrastructure Builder](../modeling_ui.py) and [SQLite scenario store](../services/scenarios.py). Five services, configurable specifications, region, counts and usage. Create, edit, save and duplicate scenarios. | [Persistence tests](../tests/test_scenarios.py), [dashboard workflow](../tests/test_modeling_dashboard.py) | Save and duplicate a Medium e-commerce scenario, change its EC2 count |
| 4. Cloud Infrastructure Cost Estimator | Implemented with the [shared estimate engine](../services/estimate.py). Resource and service breakdowns, active-hour and average daily costs where applicable, monthly and annual costs, pricing assumptions, saved scenario comparison. | [Formula tests](../tests/test_estimate.py) and live priced scenario check | Show $203.92/month and $2,447.04/year for Medium. Compare the edited copy |
| 5. Cloud Pricing Model Comparison | Implemented for EC2 using On-Demand, illustrative one-year commitment, and illustrative Spot. Shows eligibility, billed hours, savings and interruption risk. | [Model formula tests](../tests/test_estimate.py) and live checked EC2 rates | Compare costs at 730 hours and repeat at 100 hours to show commitment underuse |
| 6. Cloud Workload Simulator | Implemented using [demand sizing rules](../services/workloads.py). Editable Low, Medium and High scenarios, capacity metrics, cost chart and charge detail. | [Workload tests](../tests/test_workloads.py) and live scenario totals | Show the 2, 8 and 15 million request scenarios. Change Low to 4,000,001 and inspect capacity |
| 7. Intelligent Cost Optimization Engine | Planned for Phase 3. Rule-based findings, estimated monthly savings, rankings and original/optimized comparison. | Verify rules, ranking, savings and overlap handling | Rank five opportunities with supporting inputs and tradeoffs |
| 8. Cost Reporting and Visualization | Planned for Phase 3 with later integrations. Consolidate monthly/annual spend, breakdowns, budgets, trends, recommendations and savings. Phase 1 provides cost export. | Reconcile management report to source totals and assumptions | Download the consolidated management report |
| 9. Cloud Budget Management | Planned for Phase 4. Test Budgets support, monitor at least three budgets, apply thresholds and warnings. | Verify remaining budget and 50%, 80%, 100% and above-budget cases | Show budget status by department and for the $5,000 scenario |
| 10. Resource Utilization and Rightsizing Analysis | Planned for Phase 4. CPU, memory when available, peaks, sizing alternatives and estimated savings. | Verify low CPU alone is insufficient for a rightsizing decision | Show utilization evidence and investigate a smaller instance |
| 11. Cost Allocation and Resource Tagging | Planned for Phase 4. Department, Project, Environment, Owner, CostCenter tags, missing-tag detection, allocation report. Phase 1 provides simulated department totals. | Check tag retrieval, missing tags and allocation reconciliation | Show project and environment costs and a resource with incomplete tags |
| 12. Infrastructure Scaling and Auto Scaling Cost Analysis | Planned for Phase 5. Fixed count vs workload-dependent count, min/max, load balancer cost and savings. | Check scaling bounds, usage intervals and load balancer charges | Compare both designs for promotional traffic |
| 13. Storage Lifecycle and Backup Cost Optimization | Planned for Phase 5. Age/access tiers, lifecycle simulation, backup retention and estimated savings. | Check storage rate, transition, retrieval and retention assumptions | Compare lifecycle and backup retention scenarios |
| Home | Implemented in [app.py](../app.py). Latest month, six-month trend, top services, simulated departments, and source label. | [Dashboard test](../tests/test_dashboard.py); live launch and source checks passed | Open Home and identify the November spending and largest service |

## Minimum functional requirements (Section 7)

| ID | Requirement | Implementation and status | Verification and demonstration |
| --- | --- | --- | --- |
| FR01 | Retrieve cloud pricing through Floci | Module 1, implemented and verified | Probe EC2 and show three rates in the dashboard |
| FR02 | Analyze cost and usage through Cost Explorer where supported | Module 2, implemented for grouped costs and verified. Usable company billing and usage units were absent from the tested Floci data. | Verify query and timestamp formats, examine live probe, show source and fallback |
| FR03 | Support simulated billing | Module 2, implemented and verified | Reproduce fixture totals and show the source label and unit-specific simulated usage |
| FR04 | Configure hypothetical infrastructure | Module 3, implemented and verified | Configure, save, duplicate, edit and reopen a scenario |
| FR05 | Calculate monthly and annual infrastructure costs | Module 4, implemented and verified | Hand-check all five services and show monthly and annual totals |
| FR06 | Compare at least two applicable pricing models | Module 5, implemented and verified | Reconcile On-Demand, illustrative commitment and Spot for the same EC2 workload |
| FR07 | Simulate at least three workload scenarios | Module 6, implemented and verified | Show Low, Medium and High demand, capacity and monthly costs |
| FR08 | Create and monitor at least three budgets | Module 9, Phase 4 | Demonstrate persistence and three budget statuses |
| FR09 | Analyze resource utilization | Module 10, Phase 4 | Review time series, peaks, and limits of available metrics |
| FR10 | Demonstrate cost allocation using resource tags | Module 11, Phase 4 | Reconcile tagged and unallocated cost to the full total |
| FR11 | Compare fixed and auto-scaled infrastructure costs | Module 12, Phase 5 | Reconcile instance-hours and load balancer costs for both |
| FR12 | Evaluate at least two storage optimization scenarios | Module 13, Phase 5 | Compare S3 lifecycle and backup retention changes |
| FR13 | Generate at least five optimization recommendations | Module 7, Phase 3 with final inputs in Phase 5 | Check five triggered rules and rank potential savings |
| FR14 | Display results in Streamlit | Implemented and verified for seven Phase 1–2 pages. Remaining pages follow the module schedule. | Launch app, navigate all current pages, exercise controls |
| FR15 | Generate a downloadable cost report | Phase 1 cost CSV implemented and verified. Consolidated management report is planned for Module 8. | Reconcile the downloaded cost rows with the selected month |

## Final submission (Section 10)

| Deliverable | Phase 1 evidence or remaining work | Final acceptance evidence |
| --- | --- | --- |
| Complete Python source | Phase 1–2 code in the local repository | All 13 modules pass final acceptance |
| Streamlit dashboard | Seven working pages and a verified launch | Demonstrate the full Section 6 page set or combined equivalents |
| Floci configuration and setup instructions | [README](../README.md) and [compatibility results](floci_compatibility.md) | Reproduce on a clean setup and rerun probes for later modules |
| Sample datasets | Versioned [billing fixture](../data/billing/scenario.json), [sample rates](../data/pricing/sample_rates.json), [estimator rate assumptions](../data/pricing/estimate_rates.json), [workload presets](../services/workloads.py), and CSV exports | Include inputs for every demo scenario and their provenance |
| GitHub repository | Local Git history; publishing awaits explicit authorization | Supply the authorized repository link |
| Project documentation | Architecture, compatibility, plan and this matrix | Document final setup, interfaces, assumptions and limitations |
| Screenshots of major pages | Planned for Phase 5 | Capture representative final pages |
| Cost analysis and optimization report | Phase 1 cost CSV; consolidated report planned for Phases 3–5 | Export recommendations, baseline, savings, and performance caveats |
| Short demonstration and live presentation | Phase 1 and 2 manual walkthroughs in the README | Run and present the scenario below |

## Final demonstration (Section 10)

The scenario compares spending with a $5,000 monthly budget and assesses a target reduction of at least 15%. The historical fixture establishes a rising baseline ending at $5,890.56 in November 2026. Phase 2 uses that figure as a historical reference beside the hypothetical configurations and growth scenarios. Verification of savings and performance or availability effects requires the later modules.

| Required demonstration | Evidence or planned acceptance check |
| --- | --- |
| Explore cloud service pricing | Phase 1. Show retrieved EC2 rates and an assumed-rate fallback |
| Analyze current or simulated expenditure | Phase 1. Show six months and reconcile a monthly cost export |
| Identify the most expensive services | Phase 1. Show the ranked service chart and table |
| Compare spending with allocated budget | Phase 4. Compare simulated November spend with $5,000 and show status |
| Investigate resource utilization | Phase 4. Inspect utilization trends, peaks and data coverage |
| Identify rightsizing opportunities | Phase 4. Explain requirements and a smaller candidate configuration |
| Simulate workload growth | Phase 2, implemented and verified. Increase monthly requests and compare capacity and cost |
| Compare fixed infrastructure with auto scaling | Phase 5. Compare instance-hours and load balancer charges |
| Investigate storage and backup costs | Phase 5. Compare age, access and retention scenarios |
| Generate cost optimization recommendations | Phases 3–5. Show at least five ranked recommendations with evidence |
| Calculate potential savings | Phases 3–5. Reconcile non-overlapping savings, compare with 15%, and discuss performance and availability |
| Produce a final management report | Phases 3–5. Download and reconcile the management report |

## Optional advanced features (Section 8)

| Optional feature | Planned status | Verification and demonstration if selected |
| --- | --- | --- |
| A. Cost forecasting | Deferred | Backtest against held-out months and show forecast assumptions |
| B. Cost anomaly detection | Deferred | Inject a known spike and show a flagged day and threshold |
| C. AI-based recommendations | Deferred | Check that explanations align with rule-based findings and assumptions |
| D. Multi-account cost analysis | Deferred | Reconcile two simulated account totals with the combined view |
| E. What-if cost analysis | Deferred | Change capacity, storage or pricing and reconcile the before/after estimate |
