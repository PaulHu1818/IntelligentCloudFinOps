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

## Phase 2 price component checks

On December 8, 2026, read-only Pricing requests against the same local emulator verified the following `us-east-1` snapshot coverage. The estimator looks for a matching component in the selected region.

| Service | Observed response | Estimator behavior |
| --- | --- | --- |
| EC2 | Three Linux shared-tenancy offers with USD hourly rates | Uses $0.0104 for `t3.micro`, $0.096 for `m5.large` and $0.085 for `c5.large` |
| S3 | One Standard storage dimension from 0 through the 51,200 GB-month tier ceiling | Uses $0.023 per GB-month within the supported tier |
| Lambda | One standard requests offer | Uses $0.0000002 per request and a documented duration assumption |
| DynamoDB | `Invalid ServiceCode: AmazonDynamoDB` | Uses assumed read and write request unit rates |
| RDS | `Invalid ServiceCode: AmazonRDS` | Uses the assumed PostgreSQL instance rate |

The [estimate rate assumptions](../data/pricing/estimate_rates.json) cover catalog gaps in the three selectable regions. The tested catalog supplied On-Demand rates. The pricing comparison models commitment and Spot separately using documented assumptions.

## Phase 4 read-only probes

| Operation | Observed result | Dashboard behavior |
| --- | --- | --- |
| AWS Budgets `DescribeBudgets`, account `000000000000` | HTTP 200, zero budgets | Use the instructor's plans and local SQLite edits. The reader can recognize a unique monthly USD cost limit on a supported Department tag filter. |
| CloudWatch `ListMetrics` for `AWS/EC2:CPUUtilization` and `CWAgent:mem_used_percent` | HTTP 200, zero matching descriptors for both | Use deterministic November utilization on the same synthetic scopes as the billing fixture. |
| EC2 `DescribeTags` | HTTP 200, zero tags | Read-only compatibility check. |
| Resource Groups Tagging API `GetResources` | HTTP 200, six mappings in the configured region, zero matches to synthetic billed IDs | Use the sample tag inventory for the synthetic bill. Exact billed ARNs may use matching emulator tags. |

Floci discovery is read-only and scoped to configured settings. The grouped Cost Explorer response has no resource ARN or usable company department join when emulator billing is selected. [Budgets API](https://docs.aws.amazon.com/boto3/latest/reference/services/budgets/client/describe_budgets.html) · [EC2 CloudWatch metrics](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/viewing_metrics_with_cloudwatch.html) · [Tagging API](https://docs.aws.amazon.com/boto3/latest/reference/services/resourcegroupstaggingapi/client/get_resources.html)

## Phase 5 read-only probes

| Operation | Observed in `us-east-1` | Model behavior |
| --- | --- | --- |
| Pricing `GetProducts` for EC2 | Matching m5.large Linux shared compute at $0.096/hour | Use retrieved pricing for the default fleet |
| Pricing `GetProducts` for AWSELB | `Invalid ServiceCode: AWSELB` | Use illustrative hourly ALB and LCU prices |
| Pricing `GetProducts` for S3 | HTTP 200, one Standard storage offer | Price Standard from Floci and use assumed rates for alternate classes and request charges |
| Auto Scaling `DescribeAutoScalingGroups` and ELBv2 `DescribeLoadBalancers` | HTTP 200, both empty | Use hypothetical fleet bounds and ALB traffic |
| AWS Backup `ListBackupVaults` | HTTP 200, no vaults | Use the synthetic warm retention example |

All probes reused the existing endpoint. The scaling and storage pages can run on the same fallback catalog assumptions offline.
