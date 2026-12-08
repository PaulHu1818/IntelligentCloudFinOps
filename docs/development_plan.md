# Development plan

| Phase | Scope | Exit evidence |
| --- | --- | --- |
| 1. Core data and cost visibility | Compatibility probes, pricing, cost and Home dashboards, simulated billing, CSV export | Unit tests and dashboard smoke tests pass, Boto3 probes recorded, Streamlit starts locally |
| 2. Infrastructure and cost modeling | Infrastructure Builder, Cost Estimator, Pricing Comparison and Workload Simulator | Save scenarios, verify unit conversions and model assumptions, compare at least two pricing models and three workload scenarios |
| 3. Optimization and reporting | Rule-based Cost Optimizer and management reporting | Verify recommendation rules, savings and ranking. Reconcile downloadable management totals and their source |
| 4. Enterprise FinOps management | Budget Management, Resource Utilization and Cost Allocation | Monitor three or more budgets, evaluate rightsizing with supporting utilization evidence, reconcile tag-based allocations |
| 5. Scaling, storage and final integration | Scaling Analysis, Storage and Backup, final test cycle, documentation and presentation | Compare fixed and auto-scaled cost and two storage cases. Complete the traceability matrix, screenshots, management report and live scenario |

## Phase 1 acceptance

- The automated offline suite passed 20 tests. The Streamlit server returned healthy and served its Home HTTP route on port 8501.
- A separate Streamlit smoke test with the installed emulator verified Home and Cost Explorer fallback, three retrieved EC2 prices, a saved pricing snapshot and RDS fallback. The emulator probe and available pricing selections are recorded in the [compatibility notes](floci_compatibility.md).
- The [README](../README.md) includes manual checks for month switching, export reconciliation, and pricing provenance.

## Phase 2 review

Approval is required before starting Phase 2. The initial modeling choices are the default resource configurations, which sample rates to use for catalog gaps and commitment-based offers, and what capacity assumptions translate requests into infrastructure. The instructor's 730-hour illustrative estimator example is a starting point. The estimator should show the actual hours used in each model. The [requirements matrix](requirements_matrix.md) records the remaining submission and demonstration evidence.
