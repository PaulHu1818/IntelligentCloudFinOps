# Intelligent Cloud FinOps Platform

Phase 1 provides a Streamlit Home dashboard, Pricing Explorer, and Cost Explorer for the Sheridan Cloud Economics term project.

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

[Architecture and pricing assumptions](docs/architecture.md) · [Floci diagnostic results](docs/floci_compatibility.md) · [Requirements matrix](docs/requirements_matrix.md) · [Development plan](docs/development_plan.md)
