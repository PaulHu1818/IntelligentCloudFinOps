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
| 7. Intelligent Cost Optimization Engine | Implemented in [optimization service](../services/optimization.py) and Cost Optimizer. Eight evidence-backed categories, scoped savings, priority, confidence, risks and interactive conflict-aware selection. | [Rule and finance tests](../tests/test_optimization.py), [dashboard checks](../tests/test_reporting.py) | Select overlapping EC2 actions and inspect the adjusted cost and exclusion |
| 8. Cost Reporting and Visualization | Implemented in [management reporting](../services/reporting.py). Monthly and annual expenditure, trend, service, region and department breakdowns, demo budget, recommendations and projection, CSV and PDF. Later modules add operational inputs. | [Cross-format and dashboard tests](../tests/test_reporting.py) | Export both formats and reconcile November totals, two targets and separate Floci pricing |
| 9. Cloud Budget Management | Implemented. Five default departmental limits, local monthly edits, historical comparison, warning thresholds, and CSV. | [Threshold and persistence tests](../tests/test_management.py), [Floci probe](floci_compatibility.md#phase-4-read-only-probes) | Show Analytics $35.70 over budget and compare the $7,000 plan with the separate $5,000 scope |
| 10. Resource Utilization and Rightsizing Analysis | Implemented. Deterministic CPU, memory and network samples, peaks, p95, candidate headroom and availability checks. Reuses the Phase 3 recommendation. | [Evidence and safety tests](../tests/test_management.py) | Compare the E-commerce candidate, Analytics high CPU and Development idle subset |
| 11. Cost Allocation and Resource Tagging | Implemented. Five required tags, exact matching of billed scopes, explicit unallocated groups, and CSV exports. | [Reconciliation tests](../tests/test_management.py) and [tagging probe](floci_compatibility.md#phase-4-read-only-probes) | Reconcile department, project and environment to $5,890.56 and inspect untagged and incomplete scopes |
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
| FR08 | Create and monitor at least three budgets | Module 9, implemented and verified | Verify five default limits and save a month-specific edit |
| FR09 | Analyze resource utilization | Module 10, implemented and verified | Review daily CPU/memory, p95, peak, and candidate safeguards |
| FR10 | Demonstrate cost allocation using resource tags | Module 11, implemented and verified | Reconcile allocated and unallocated costs in each dimension |
| FR11 | Compare fixed and auto-scaled infrastructure costs | Module 12, Phase 5 | Reconcile instance-hours and load balancer costs for both |
| FR12 | Evaluate at least two storage optimization scenarios | Module 13, Phase 5 | Compare S3 lifecycle and backup retention changes |
| FR13 | Generate at least five optimization recommendations | Module 7, implemented and verified. Eight supported opportunities including one allocation finding with zero direct savings. | Inspect supporting evidence and rank potential savings |
| FR14 | Display results in Streamlit | Implemented and verified for twelve Phase 1–4 pages. Remaining pages follow the module schedule. | Launch app, navigate all current pages, exercise controls |
| FR15 | Generate a downloadable cost report | Phase 1 historical cost CSV plus Module 8 management CSV and PDF, implemented and verified. | Reconcile the exported financial figures to Cost Explorer and the selected what-if portfolio |

## Final submission (Section 10)

| Deliverable | Phase 1 evidence or remaining work | Final acceptance evidence |
| --- | --- | --- |
| Complete Python source | Phase 1–4 code in the local repository | All 13 modules pass final acceptance |
| Streamlit dashboard | Twelve working pages and a verified launch | Demonstrate the full Section 6 page set or combined equivalents |
| Floci configuration and setup instructions | [README](../README.md) and [compatibility results](floci_compatibility.md) | Reproduce on a clean setup and rerun probes for later modules |
| Sample datasets | Versioned [billing fixture](../data/billing/scenario.json), [sample rates](../data/pricing/sample_rates.json), [estimator rate assumptions](../data/pricing/estimate_rates.json), [workload presets](../services/workloads.py), [optimization evidence](../data/optimization/november_2026.json), and CSV exports | Include inputs for every demo scenario and their provenance |
| GitHub repository | Local Git history; publishing awaits explicit authorization | Supply the authorized repository link |
| Project documentation | Architecture, compatibility, plan and this matrix | Document final setup, interfaces, assumptions and limitations |
| Screenshots of major pages | Planned for Phase 5 | Capture representative final pages |
| Cost analysis and optimization report | Phase 3 CSV and PDF management exports, including baseline, potential savings and risks | Refresh with later module results and export the final management report |
| Short demonstration and live presentation | Phase 1–4 manual walkthroughs in the README | Run and present the scenario below |

## Final demonstration (Section 10)

The scenario compares spending with a $5,000 monthly budget and assesses a target reduction of at least 15%. The historical baseline is $5,890.56 in November 2026. Phase 3 models $899.62 in combined potential monthly savings and $4,990.94 in projected spending. Both targets are modeled as met. Realized savings and performance or availability effects require implementation and measurement.

| Required demonstration | Evidence or planned acceptance check |
| --- | --- |
| Explore cloud service pricing | Phase 1. Show retrieved EC2 rates and an assumed-rate fallback |
| Analyze current or simulated expenditure | Phase 1. Show six months and reconcile a monthly cost export |
| Identify the most expensive services | Phase 1. Show the ranked service chart and table |
| Compare spending with allocated budget | Phase 3 shows utilization against the $5,000 demonstration budget. Phase 4 compares the independent $7,000 default departmental plan with the same historical bill. |
| Investigate resource utilization | Phase 4 shows daily synthetic series, p95, peaks and data coverage. |
| Identify rightsizing opportunities | Phase 4 checks candidate peak headroom and reuses the same scoped recommendation as Cost Optimizer. |
| Simulate workload growth | Phase 2, implemented and verified. Increase monthly requests and compare capacity and cost |
| Compare fixed infrastructure with auto scaling | Phase 5. Compare instance-hours and load balancer charges |
| Investigate storage and backup costs | Phase 5. Compare age, access and retention scenarios |
| Generate cost optimization recommendations | Phase 3 shows eight ranked recommendations with scope, evidence and risks. Later inputs can extend them. |
| Calculate potential savings | Phase 3 reconciles overlap and evaluates the 15% reduction and the budget separately. |
| Produce a final management report | Phase 3 downloads and reconciles the management CSV and PDF. Final integration is planned for Phase 5. |

## Optional advanced features (Section 8)

| Optional feature | Planned status | Verification and demonstration if selected |
| --- | --- | --- |
| A. Cost forecasting | Deferred | Backtest against held-out months and show forecast assumptions |
| B. Cost anomaly detection | Deferred | Inject a known spike and show a flagged day and threshold |
| C. AI-based recommendations | Deferred | Check that explanations align with rule-based findings and assumptions |
| D. Multi-account cost analysis | Deferred | Reconcile two simulated account totals with the combined view |
| E. What-if cost analysis | Deferred | Change capacity, storage or pricing and reconcile the before/after estimate |
