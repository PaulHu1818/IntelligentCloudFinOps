# Floci compatibility

The initial sandboxed shell could neither find Docker nor reach port 4566. With host access, Docker Desktop 4.92.0 and Docker Engine 29.8.0 were available. The existing `floci` container was healthy on port 4566 and reported Floci 2.4.0. The checks reused it and only issued read requests. The project uses Python 3.12. The first dependency download was blocked by sandbox networking and succeeded with approved network access.

The [recorded Boto3 diagnostic](floci-baseline.json) ran in `us-east-1` on December 7, 2026, using the June through November project window. It records counts and error categories without retaining resource names.

| Service and operation | Observed result | Phase 1 effect |
| --- | --- | --- |
| Pricing `GetProducts` | HTTP 200, three EC2 offers in `us-east-1` | Show retrieved rates |
| Cost Explorer `GetCostAndUsage` | HTTP 200, 183 daily periods, 6,588 groups, 183 nonzero groups, $0.0000006771 in total before rounding | Use simulated billing because all returned line costs round to zero cents |
| Budgets `DescribeBudgets` | HTTP 200, zero budgets for account `000000000000` | Budget management is planned for Phase 4 |
| EC2 `DescribeInstances` | HTTP 200, zero reservations | Rightsizing is planned for Phase 4 |
| S3 `ListBuckets` | HTTP 200, eight buckets | Storage analysis is planned for Phase 5 |
| CloudWatch `ListMetrics` | HTTP 200, zero metrics | Utilization analysis is planned for Phase 4 |

Additional Pricing checks returned one Lambda offer and one S3 offer in `us-east-1`. EC2, Lambda and S3 returned empty lists in `us-west-2` and `ca-central-1`. For all three regions, RDS received `InvalidParameterException` with `Invalid ServiceCode: AmazonRDS`. That response indicates the tested catalog lacks RDS. A November Cost Explorer request for DynamoDB `UsageQuantity` grouped by `USAGE_TYPE` returned a zero amount with both type and unit reported as `Unknown`.

The diagnostic reports available records, successful empty responses, explicit unsupported-operation errors, endpoint connection failures, and other API or configuration errors. A healthy endpoint and HTTP 200 establish that the request path responded. Useful content depends on the account, region, catalog and requested window. Only the listed operations were exercised.

```powershell
& .\.venv\Scripts\python.exe -m scripts.diagnose_floci --demo-window --output reports/local/floci-check.json
```

With no `--demo-window`, the script probes the seven days before the current Toronto calendar date. `--output` is optional.
