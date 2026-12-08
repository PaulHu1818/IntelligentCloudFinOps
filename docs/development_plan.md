# Development plan

| Phase | Scope | Exit evidence |
| --- | --- | --- |
| 1. Core data and cost visibility | Compatibility probes, pricing, cost and Home dashboards, simulated billing, CSV export | Unit tests and dashboard smoke tests pass, Boto3 probes recorded, Streamlit starts locally |
| 2. Infrastructure and cost modeling | Infrastructure Builder, Cost Estimator, Pricing Comparison and Workload Simulator | Completed. SQLite scenario lifecycle, shared five-service cost engine, three EC2 pricing models and three editable demand presets |
| 3. Optimization and reporting | Rule-based Cost Optimizer and management reporting | Completed. Eight evidence-backed recommendations, overlap handling, separate targets, and reconciled CSV and PDF reports |
| 4. Enterprise FinOps management | Budget Management, Resource Utilization and Cost Allocation | Completed. Five monthly departmental budgets, utilization and rightsizing review, and reconciliation across three tag dimensions |
| 5. Scaling, storage and final integration | Scaling Analysis, Storage and Backup, final test cycle and submission preparation | Completed locally. 14 pages, 104 tests, reconciled downloads, screenshots, demonstration guide and submission checklist |

## Phase 1 acceptance

- The automated offline suite passed 20 tests. The Streamlit server returned healthy and served its Home HTTP route on port 8501.
- A separate Streamlit smoke test with the installed emulator verified Home and Cost Explorer fallback, three retrieved EC2 prices, a saved pricing snapshot and RDS fallback. The emulator probe and available pricing selections are recorded in the [compatibility notes](floci_compatibility.md).
- The [README](../README.md) includes manual checks for month switching, export reconciliation, and pricing provenance.

## Phase 2 acceptance

- The automated suite passed 37 tests for Phases 1–2. It covers formula precision, regional price selection, three model comparisons, validation, concurrent edit handling, persistence, capacity boundaries, and Streamlit workflows.
- The Streamlit server passed localhost HTTP checks. A separate live run exercised all seven pages, verified Floci rates and component fallbacks, saved and duplicated a scenario in a test database, and reconciled the three workload totals.
- The Phase 1 billing fixture continues to show a November 2026 simulated baseline of $5,890.56. The [architecture](architecture.md) explains how historical EC2 rates and S3 allocation units relate to Phase 2 calculations.
- The [manual acceptance steps](../README.md#verify-phase-2) cover the scenario editor, source and period labels, configuration comparisons and the cost of committing below the break-even point.

## Phase 3 acceptance

- The automated suite passed 60 tests, including savings formulas and bounds, evidence guards, duplicate and overlap cases, the two target thresholds, PDF and CSV consistency, and the integrated Streamlit selection.
- Eight recommendations produce $1,271.60 in standalone estimates and $899.62 in combined monthly potential savings when all are selected. The hypothetical projection is $4,990.94. Both financial targets are met in that modeled scenario.
- The browser acceptance check opened all nine pages, exercised a narrowed portfolio and an overlapping action, and reconciled the downloaded recommendation CSV and management CSV and PDF. The five-page management PDF was rendered and inspected. The saved scenario database checksum matched its pre-Phase 3 value.
- The [manual walkthrough](../README.md#verify-phase-3) covers the baseline, overlap, both targets, and report reconciliation. The [technical guide](optimization_and_reporting.md) records formulas, provenance, limitations and the worked example.

## Phase 4 acceptance

- The offline suite passed 82 tests, including future-month budget persistence, threshold boundaries, peak-safety checks, and per-dimension allocation. The historical company baseline and the Phase 3 projected savings retain their original values.
- The November budget and allocation downloads reconciled to $5,890.56 in the local browser. The utilization review corroborated the existing $324.98 rightsizing estimate and withheld an estimate for the high-CPU Analytics pool.
- See [manual verification](../README.md#verify-phase-4) and [Floci compatibility](floci_compatibility.md#phase-4-read-only-probes).

## Phase 5 acceptance

- All 104 automated tests passed, covering the 730-hour scaling schedule, demand caps, ALB cost, lifecycle eligibility and charges, backup safeguards, unrounded calculations, portfolio persistence, and Phases 1–4 regression.
- A local Chrome session opened all 14 pages, checked invalid hours, capped fleet capacity and legal-hold behavior, captured 13 screenshots of major views and reconciled actual CSV and PDF downloads.
- The November baseline is $5,890.56. All-selected combined potential savings are $899.62/month, producing a hypothetical $4,990.94 projection. The $5,000 management and $7,000 departmental scopes remain separate.
- See [final demonstration](final_demonstration.md) and [submission checklist](final_submission_checklist.md). Publication and final submission require explicit approval.
