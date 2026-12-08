# Optimization rules and management reporting

The November 2026 baseline is $5,890.56. Cost Optimizer and Reports use the Phase 1 simulated USD billing rows and [separate synthetic operating evidence](../data/optimization/november_2026.json). Resource IDs join the datasets. The engine accepts evidence for the same reporting month, service, usage unit and billed scope. Evidence includes observed quantities, windows, simulated reviews and assumptions. These are synthetic observations for the demonstration. Performance, recoverability and realized savings depend on validation and measurement.

## Rules and financial assumptions

| Category | Trigger and expected savings model |
| --- | --- |
| Rightsizing | At least 28 days of CPU, memory and network p95 with a passed synthetic peak replay. Each peak must be at or below 70% of the candidate's corresponding capacity. Multiply the billed scope by one minus the candidate/current effective rate ratio. |
| Idle compute | At least 28 days, p95 CPU up to 5%, memory up to 20%, network up to 2 Mbps, no observed jobs and a clear synthetic dependency review. Multiply billed cost by reviewed idle hours divided by billed hours. |
| Storage cleanup | Checksum-confirmed duplicates with a retained original and clear retention review. Multiply billed storage cost by duplicate GB-month divided by billed GB-month. |
| Storage lifecycle | Require a 90-day access inventory, objects at least 128 KiB, minimum age and expected remaining life of at least 30 days, and monthly retrieved GB at most 5% of the eligible cohort. Multiply the billed storage cost by the eligible GB-month share and the proportional rate reduction, then subtract modeled retrieval, GET and transition charges. |
| Commitment | At least six months of stable, eligible compute with 12 months of expected demand. Apply the Phase 2 illustrative 30% discount only to eligible stable hours, assuming the commitment is used throughout the term. |
| Backup retention | Warm recovery points with a passed synthetic restore test, independent retention chains and no legal hold. Proposed days must meet the stated requirement. Multiply the eligible GB-month share by one minus proposed days divided by current days, then apply it to the storage bill. |
| Cost allocation tags | Flag missing entries among Department, Project, Environment, Owner and CostCenter. Record the improvement with zero direct savings. |
| Peak-demand scaling | At least 28 days of reviewed demand, a peak at least twice median demand, and a synthetic replay meeting minimum capacity. Multiply the avoided compute hours' share by the EC2 scope cost. The existing load balancer costs remain in the bill. |

S3 Standard-IA uses assumed USD rates of $0.0125/GB-month, $0.01/GB retrieved, $0.001 per 1,000 GETs, and $0.01 per 1,000 transitions amortized over 12 months. Temporary access spikes, transfers, first-month transition cash flow and early deletion can affect realized savings. The backup model assumes steady storage proportional to retention on eligible warm backups and excludes shared incremental chains and locked recovery points. Test restore and policy requirements before changing retention. [S3 pricing](https://aws.amazon.com/s3/pricing/) · [S3 storage classes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-class-intro.html) · [AWS Backup plans](https://docs.aws.amazon.com/aws-backup/latest/devguide/creating-a-backup-plan.html)

Priorities sort by unrounded standalone monthly savings, with recommendation ID as a tie-breaker. High starts at $200 and Medium at $50. Low covers smaller financial opportunities and governance findings. Confidence describes the type of evidence. Recommendations are proposed and require human validation. The threshold and pricing parameters are in the [Rules dataclass](../services/optimization.py).

## Overlap and worked example

The individual amount shows a recommendation on its original billed scope. The combined calculation groups selected actions by resource ID and validates each against the original scope. Rightsize first. Apply only the greatest supported remaining capacity action on that scope among idle removal, commitment and peak-demand scaling. These alternatives can affect the same hours, and the fixture lacks hourly evidence to prove a safe combined case. The engine similarly treats duplicate cleanup and storage-class transition as alternatives on a shared S3 scope unless distinct scopes are modeled. Backup retention is evaluated on its own billed scope. Tagging contributes zero.

For `shop-ec2`, the historical scope is $1,624.92. Rightsizing changes the effective hourly rate from $0.20 to $0.16. The 20% reduction is $324.984 before rounding, leaving $1,299.936. Commitment applies its 30% discount to 6,000 stable hours out of roughly 8,125 billed hours. On the adjusted cost its contribution is about $287.99. The selected peak-demand alternative would contribute less on the same adjusted scope, so it adds $0. Together the EC2 scope contributes $612.97. Idle compute, backup retention, Standard-IA and duplicate cleanup contribute the balance on separate billed scopes. The selected standalone total is $1,271.60, and the combined result is $899.62 monthly and $10,795.41 annualized. Figures are rounded independently for display.

Target A requires $883.584 before rounding and displays the actionable cent requirement of $883.59. Target B requires $890.56. The default modeled portfolio projects $4,990.94, a 15.27% reduction. Both targets are met in the model. The budget margin is about $9.06, so small differences in execution or prices could change the result. Gaps round up to the next cent and target status uses the unrounded amounts.

## Report fields and verification

Cost Optimizer and Reports share the same portfolio within a Streamlit session. The ranking filters affect the view while the selection controls the projection. Each recommendation shows scope, department, region, configuration, usage, evidence, action, assumptions, risk, source, priority, confidence, status, and standalone and combined financial values.

Management CSV and PDF include the reporting month, creation date, USD amounts, source labels, historical trend, service, department and region totals, top drivers, budget, projection, target results, and recommendations. The CSV separates records with a `section` field. ReportLab produces the PDF, and pypdf verifies its financial text in offline tests. Available actual Floci EC2 snapshot results appear in a separate reference section, with pricing provenance and unit. The report can run when Floci is unavailable.

Use the [README walkthrough](../README.md#verify-phase-3) to verify the recommendation selection, the projection, and both exports. Check the budget and percentage thresholds independently and reconcile the historical totals with Cost Explorer using its simulated source.
