# Intelligent Cloud FinOps Platform

The Sheridan Cloud Economics dashboard covers all 13 project modules across 14 pages, including historical spending, hypothetical infrastructure, budget and allocation analysis, optimization, and management reports.

## Run on Windows

```powershell
Set-Location 'F:\IntelligentCloudFinOps'
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
```

Open [http://127.0.0.1:8501](http://127.0.0.1:8501). The application requires Python 3.11 or newer. Phase 1 was verified with Python 3.12.

## Connect Floci

The default endpoint is `http://localhost:4566`, the SDK region is `us-east-1`, and the Boto3 clients use the emulator credentials `test` / `test`. Set `FLOCI_ENDPOINT`, `FLOCI_REGION`, or `FLOCI_ACCOUNT_ID` in PowerShell to override the local endpoint, signing region, or diagnostic Budgets account. The endpoint accepts loopback HTTP URLs only.

```powershell
docker version
docker ps -a --filter publish=4566
Invoke-RestMethod 'http://localhost:4566/_floci/health' | Select-Object version
```

Reuse a healthy Floci container. If an existing Floci container is stopped, use `docker start <existing-name>`. If the port is free and there is no existing Floci container to reuse, start the version used for Phase 1.

```powershell
docker run --name finops-floci -d -p 127.0.0.1:4566:4566 floci/floci:2.4.0-compat
```

Floci is optional for launching the dashboard. When a query fails or has no usable data, the dashboard displays the reason and the fallback source. **Refresh source data** retries without waiting for the one-minute cache to expire. [Floci installation](https://github.com/floci-io/floci/blob/main/docs/getting-started/installation.md)

## Verify Phase 1

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m scripts.diagnose_floci --demo-window --output reports/local/floci-check.json
```

1. On **Home**, check the data source and June–November 2026 reporting window. The simulated November spending is **$5,890.56** and EC2 is the largest service cost. The service and department charts use the same November records.
2. In **Pricing Explorer**, select EC2 and `us-east-1`. On the tested emulator this returns three rates. Select RDS or switch EC2 to `ca-central-1` to verify the assumed-rate label and explanation. Download the pricing CSV and inspect its source, region, unit, and model columns. Save a retrieved snapshot with **Save retrieved prices**.
3. In **Cost Explorer**, compare November and October. On the simulated data the totals are **$5,890.56** and **$5,654.89**, with a **$235.67** increase. Change the reporting month and check that the daily, service, and region views follow it. Download the selected month or all six months and sum `cost_usd` to reconcile the figures.

## Verify Phase 2

1. In **Infrastructure Builder**, choose **New scenario**, enter a name, and load the **Medium workload example** or add resources individually. For each resource, set a region, configuration, and applicable usage, then apply the resource change. Save, reopen, and duplicate the scenario. Change the copy to three EC2 instances and confirm the original still has two.
2. In **Cost Estimator**, select the original and compare it with the copy. The Medium example in `us-east-1` is **$203.92/month** and **$2,447.04/year** with the tested catalog. One additional m5.large at 730 hours adds **$70.08/month**. Check the per-line rate, source, billing unit, configuration, Region, and exclusions. The November simulated company baseline is shown separately.
3. In **Pricing Model Comparison**, select five `t3.micro` instances in `us-east-1` at 730 hours each. With the tested Floci rate, monthly results are **$37.96 On-Demand**, **$26.57 illustrative commitment**, and **$15.18 illustrative Spot**. Set hours to 100 to see when the modeled commitment costs more than On-Demand. Review the Spot interruption conditions.
4. In **Workload Simulator**, compare the 2, 8 and 15 million monthly request presets. They require 1, 2 and 4 m5.large web instances and cost **$130.53**, **$203.92**, and **$402.71** per modeled month in the tested `us-east-1` catalog. Enter 4,000,001 for Low and check that capacity rounds up to two web instances.

Saved configurations are local to `data/local/scenarios.sqlite3`. Estimates are recalculated from the available catalog when viewed. The estimator models specific configurations and billing components. It uses a 730-hour month, illustrative discounts, and a first-tier S3 estimate. See the architecture for exclusions, workload assumptions, and the interpretation of historical EC2 rates and daily S3 GB-month quantities.

## Verify Phase 3

1. In **Cost Explorer**, verify that November shows **$5,890.56** using the simulated data source. Open **Cost Optimizer** and verify the same baseline and eight ranked recommendations.
2. Select only E-commerce EC2 rightsizing and commitment. Verify **$612.97** combined and **$5,277.59** projected monthly spending. Add the E-commerce scaling recommendation and verify it contributes zero because it overlaps on the same billed scope.
3. Restore all selections. Verify **$1,271.60** before overlap, **$899.62** combined and **$4,990.94** projected. Target A requires **$883.59** at cent precision and Target B requires **$890.56**. Both display **Modeled met** with the default selection.
4. Open **Reports** in the same session and download both management exports. Verify the historical total, selected potential savings, projected spending, separate targets, and creation date. Check that actual Floci snapshot pricing is in its own section. Return to **Cost Optimizer** to download the detailed recommendation CSV.

Savings are potential, and selected recommendations do not change billing or infrastructure. The [optimization and reporting guide](docs/optimization_and_reporting.md) describes evidence, formulas, conflict handling and the worked example.

## Verify Phase 4

1. In **Budget Management**, check November departmental spending of **$5,890.56** against the **$7,000** default plan. Verify Analytics is over by **$35.70**, E-commerce and IT Operations show Warning, Development shows Normal, and Customer Services is below 50%. Reports still uses the separate **$5,000** management demonstration budget.
2. Create a December departmental limit and reopen the plan to check that it persists and that spending is unavailable outside the billing window. Edit the same limit and download the budget CSV. Verify that November's historical spending is unchanged and that both months have separate limits.
3. In **Resource Utilization**, switch between `shop-ec2`, `analytics-ec2`, and `dev-ec2`. Verify E-commerce CPU p95 of **24%**, Analytics CPU p95 of **85%**, and Development's idle-subset label. E-commerce shows the same **$324.98/month** modeled rightsizing opportunity as Cost Optimizer.
4. In **Cost Allocation**, group November by each tag dimension. Verify the billed total is **$5,890.56** for each view. Project unallocated is **$151.68**, including **$51.06** from an entirely untagged scope. Filter for incomplete and untagged resources, then reconcile both CSV exports.

Budget edits are local to `data/local/budgets.sqlite3` and apply to the selected department and month. [Phase 4 sources, formulas and limitations](docs/architecture.md#enterprise-finops)

## Verify Phase 5

1. In **Scaling Analysis**, keep the default `us-east-1` m5.large inputs. The 730-hour fixed fleet costs **$586.86/month** and the scaled fleet costs **$247.02/month**, a **$339.84** conditional difference. Verify the scaled peak is **8** and weighted average is **3.15**. Lower the maximum to 5 and inspect the warning. Enter an invalid demand-hour total and check that the estimate is withheld.
2. In **Storage & Backup**, verify the five S3 cohorts total **$34.86/month** in Standard and **$17.25/month** under the lowest eligible classes. Compare GET, retrieval, size-floor, minimum-duration and transition charges. In AWS Backup Retention, verify **$31.20/month** becomes **$22.88/month** in the sample. Enable legal hold and confirm savings drop to zero.
3. Use **Cost Optimizer** and **Reports** to confirm the separate November portfolio still shows **$5,890.56** historical spend, **$899.62** combined monthly potential, and **$4,990.94** projected. Download the management CSV and PDF. Both modeled targets are met with the default selection.

The Phase 5 figures above use the verified catalog and assumptions. The scaling and storage pages reference the relevant November recommendations. Their hypothetical outputs are outside the selected optimization portfolio.

[Final demonstration and manual acceptance](docs/final_demonstration.md) · [Submission checklist](docs/final_submission_checklist.md)

[Architecture and pricing assumptions](docs/architecture.md) · [Floci diagnostic results](docs/floci_compatibility.md) · [Requirements matrix](docs/requirements_matrix.md) · [Development plan](docs/development_plan.md)
