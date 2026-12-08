# Final demonstration walkthrough

Allow about ten minutes. Use the June–November 2026 simulated billing window and the default portfolio. The management budget is $5,000 per month, and the company wants to reduce the November baseline by at least 15%.

## Prepare the session

1. Install the [requirements](../requirements.txt) and launch Streamlit using the [README](../README.md). If Floci is running, check its local health and keep its existing container. The walkthrough also works with the labeled fallback rates.
2. Start with the November reporting month, `us-east-1` pricing, default scaling and storage inputs, and the full Cost Optimizer selection. Use a saved hypothetical scenario for the Builder and Estimator walkthrough. The Medium workload example can be saved from Infrastructure Builder.
3. Keep the [final submission checklist](final_submission_checklist.md) available. A recorded local acceptance run is under `reports/local/final-acceptance/`, which contains screenshots and downloaded reports.

## Present the scenario

| Time | Pages | Show and explain |
| --- | --- | --- |
| 1 minute | Home and Pricing Explorer | Start with the November baseline of $5,890.56. Show retrieved `us-east-1` EC2 rates and an assumed-rate fallback. |
| 1 minute | Cost Explorer | Identify EC2 as the largest November service at $3,290.13. Compare October and November and show the regional breakdown. |
| 1 minute | Budget Management and Cost Allocation | Show the $7,000 departmental plan, including Analytics $35.70 over budget, and distinguish it from the $5,000 management target. Show $151.68 unallocated by project and reconcile to the full November bill. |
| 2 minutes | Resource Utilization, Infrastructure Builder, Cost Estimator and Pricing Model Comparison | Show the E-commerce web pool at 24% CPU p95 and the Analytics pool at 85%. Explain the shared $324.98 E-commerce estimate and validation required. Show a saved scenario and compare On-Demand, illustrative commitment, and Spot. |
| 1 minute | Workload Simulator | Compare 2, 8, and 15 million requests and the resulting capacity and monthly costs. The workload estimates cover a hypothetical scope. |
| 1 minute | Scaling Analysis | Show the 730-hour schedule and $586.86 versus $247.02 per month. Explain the peak of 8 and weighted average of 3.15 scaled instances. Set the Auto Scaling maximum to 5 and show the 40-hour shortfall. Restore 8. |
| 1 minute | Storage & Backup | Show the S3 comparison from $34.86 to $17.25 per modeled month and why frequently accessed files remain in Standard. Show warm backup from $31.20 to $22.88, then enable the legal-hold safeguard to suppress the savings estimate. |
| 2 minutes | Cost Optimizer and Reports | Review eight ranked recommendations. Show the overlap decision for E-commerce EC2 and the full modeled portfolio of $899.62 monthly potential savings. Confirm $4,990.94 projected spend and 15.27% reduction. Download CSV and PDF, and point out the separate historical, modeled and Floci reference figures. |

Conclude that both targets are met in the model. The projected budget margin is $9.06. Capacity, availability, recovery, and realized costs require implementation and measurement. Scaling and storage page estimates are stand-alone scenarios. The management report uses the selected Cost Optimizer portfolio and its overlap rules.

## Final manual checks

- Verify the dashboard displays the historical baseline consistently on Home, Cost Explorer, Budget Management, Cost Allocation, Cost Optimizer, and Reports.
- Confirm a scaling schedule totaling 700 hours displays a validation error. With 730 hours restored, check that a nine-instance scaling floor shows an additional $70.08 per month over the eight-instance fixed fleet.
- Increase retrieved GB for Historical reports and verify S3 Standard becomes preferable when access charges exceed the storage reduction. Inspect early deletion and minimum object size conditions in the pricing comparison.
- Try a proposed backup retention of 20 days against the 21-day minimum. Verify the savings are suppressed. Repeat for legal hold, immutable backups, or unverified restore evidence.
- Deselect the E-commerce commitment in Cost Optimizer. Navigate through Scaling Analysis to Reports and verify the report follows the newly selected portfolio. Restore the default portfolio before capturing the final report.
- Confirm downloaded CSV and PDF show $5,890.56 baseline, $899.62 combined potential, $4,990.94 projected and both distinct targets. Check the version and connection status of the local Floci instance before presenting.
