# FinOps platform architecture

[app.py](../app.py) runs the Streamlit pages and builds Plotly charts. [config.py](../config.py) defines the reporting window, local endpoint, scenario targets, and supported selectors. The [Floci client](../services/floci_client.py) centralizes Boto3 construction, pagination and response status. The [pricing](../services/pricing.py) and [billing](../services/billing.py) services normalize inputs before the UI displays them. [The instructor specification](../doc/Term%20Project.docx) remains in its original location.

## Pricing

Pricing queries `GetProducts` using the selected service code and `regionCode` filter. Each returned rate keeps the SKU, configuration, currency, unit, tier bounds, term, model, and available effective date. Decimal rates are exported as text to preserve precision. A user can save retrieved rates as timestamped JSON in `data/pricing/retrieved/`. The CSV contains the displayed selection and its source.

[Sample rates](../data/pricing/sample_rates.json) are illustrative USD unit prices for EC2, Lambda, S3 and RDS across `us-east-1`, `us-west-2`, and `ca-central-1`. Each entry states its configuration, unit and exclusions. Pricing Explorer displays unit rates. Floci supplies emulator snapshot prices with limited service and region coverage. [Floci Pricing](https://floci.io/floci/services/pricing/)

## Billing and aggregation

- Home and Cost Explorer query the same six calendar months, June 1 through November 30, 2026. Boto3 uses an exclusive December 1 end date. Cost Explorer asks for daily USD `UnblendedCost` grouped by service and region and reads all pages.
- An emulator result must cover the requested daily periods and contain at least one service-region-day cost that rounds to a nonzero US cent. The implementation accepts date-only and Floci UTC midnight timestamps. Missing currency, invalid dates, repeated group keys, and incomplete reporting windows surface as fallback reasons. Floci billing is labeled as emulated. It has no department or resource usage detail in this view.
- [The billing fixture](../data/billing/scenario.json) defines 16 daily charge lines for the five company departments, using their assigned services and three regions. Each line stores a resource ID, department, service, region, configuration, usage unit, base monthly quantity, and assumed USD rate. Some services have multiple usage units. The billing fixture uses purpose-built scenario rates independent of the four-service sample pricing catalog.
- The simulator increases base usage each month on a linear schedule, starting at 100% in June and reaching 125% in November. Within a month, weekday weights are 1.0 and weekend weights are 0.8. Each daily quantity equals the adjusted monthly usage multiplied by its normalized daily weight, rounded to six decimal places.
- Daily cost is usage quantity multiplied by the assumed on-demand rate, rounded to US cents using decimal half-up rounding. The simulator excludes taxes, credits, discounts, and charges outside the fixture. The dashboard sums integer cents; the billing CSV writes USD with two decimal places. The selected and comparison months use the same source. Percentage change is `(selected − baseline) ÷ abs(baseline)` and is undefined for a zero baseline.
- Simulated usage can be viewed by configuration and billing unit. Usage quantities with different units have no common total. Daily and monthly charts fill missing dates in the display grid with zero only after source selection.

### Historical EC2 rates and S3 allocations

- Historical billing uses illustrative fleet rates of $0.18, $0.20 and $0.22 per EC2 instance-hour for Development, E-commerce and Analytics. Those effective scenario rates have no instance SKU. Floci 2.4.0 returned $0.0104, $0.096 and $0.085 per instance-hour for individual Linux shared-tenancy `t3.micro`, `m5.large`, and `c5.large` configurations in `us-east-1`. Pricing Explorer and the estimator use configuration-specific catalog rates when available. The historical rates remain part of the simulated billing fixture.
- A daily S3 `GB-month` quantity in the historical CSV represents that day's weighted share of the month's billable storage usage. Sum the daily quantities once to recover the modeled monthly GB-months, subject to six-decimal rounding. These values do not measure stored GB on individual days. In the estimator, 500 average stored GB over one modeled month means 500 GB-month, with no multiplier for the number of days.

## Scenario and persistence

The simulated baseline rises from $4,711.64 in June to $5,890.56 in November. The final demonstration uses a $5,000 organization-wide monthly budget and a 15% reduction target. The instructor also provided departmental budgets of $1,000, $3,000, $1,500, $800, and $700, totaling $7,000. The demonstration budget is its own scenario value. Budget monitoring and savings calculations are scheduled for later phases.

[Infrastructure Builder](../modeling_ui.py) collects typed resource inputs and saves them to `data/local/scenarios.sqlite3` through the [scenario store](../services/scenarios.py). Each scenario contains a stable ID, unique name, resource configurations, regions, usage, and a revision. Transactions persist a complete scenario. Revision checks protect a newer edit if another session tries to save stale data. A duplicate gets its own row. Billing fixtures and price snapshots remain independent of scenario persistence. Saved scenarios preserve inputs and are repriced when viewed.

## Shared estimate engine

[Cost Estimator, Pricing Model Comparison and Workload Simulator](../modeling_ui.py) use the same [calculation engine](../services/estimate.py). Each component requires a unique USD On-Demand rate in the selected region, with matching product attributes, billing unit and a zero-start tier covering the modeled usage. Where Floci lacks a match, the engine displays the [illustrative regional estimate rate](../data/pricing/estimate_rates.json) with the selection reason. The checked Floci catalog provided EC2 compute, S3 Standard storage, and Lambda request rates in `us-east-1`. Lambda duration, DynamoDB and RDS used assumptions. Rates specify their sources and do not represent live AWS quotes.

| Service | Supported configuration | Monthly billed quantity and exclusions |
| --- | --- | --- |
| EC2 | Linux shared tenancy, `t3.micro`, `m5.large` or `c5.large` | Instance count × active hours per instance (0–730). Excludes EBS, surplus CPU credits, transfers and software surcharges. |
| RDS | `db.t3.medium`, PostgreSQL, Single-AZ | Instance count × active hours per instance (0–730). Excludes storage, I/O, backup and transfer. |
| S3 | S3 Standard | Average stored GB × one month. Supports the first 51,200 GB-month per region across the scenario. Excludes requests and transfer. |
| Lambda | x86, standard invocations | Requests are charged per invocation. Compute is requests × memory MB ÷ 1024 × billed duration ms ÷ 1000. Assumes base-tier rates and excludes free tier, concurrency, extra storage and transfer. |
| DynamoDB | Standard, on-demand | Read and write request units are priced independently. Inputs are billable units, which depend on item size and access mode. Excludes storage, backup, replication and free tier. |

Every monthly charge is quantity × rate, rounded to cents with decimal half-up, and included in the resource and total costs at that precision. Annual cost is twelve identical months. For EC2 and RDS the active-hour cost is count × unit rate and the average daily cost is the rounded monthly charge × 24 ÷ 730. A fleet that runs fewer than 730 hours has a lower average daily cost than one that runs continuously. The interface leaves hourly and daily projections blank for storage and per-request charges. All costs exclude taxes.

### Pricing models

The EC2 comparison prices the same expected active hours under On-Demand and illustrative Spot at 40% of the selected On-Demand rate. The illustrative no-upfront one-year commitment uses 70% of the On-Demand rate and bills the fleet for all 730 hours per modeled month. Commitment break-even is 511 active hours per instance before rounding. Savings are the On-Demand cost minus the alternative and are shown as a percentage only when the baseline is nonzero. Spot prices and availability can change, and AWS can reclaim capacity. The model omits retry and fallback costs. The commitment is a simplified planning assumption for predictable eligible EC2 usage. It does not model allocation across multiple resources or specific contract terms. [AWS Savings Plans](https://docs.aws.amazon.com/savingsplans/latest/userguide/what-is-savings-plans.html) · [EC2 Spot](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/using-spot-instances.html)

### Workloads

The [simulator](../services/workloads.py) starts with 2, 8, and 15 million e-commerce requests per month. It assigns one continuously modeled m5.large per 4 million site requests and one db.t3.medium per 10 million, rounding up and keeping one of each at idle. Storage starts at 200 GB and adds one GB per 200,000 requests, rounded up. It adds one Lambda invocation per ten site requests at 512 MB and 200 ms, one DynamoDB read unit per request, and one write unit per five requests, rounding fractional invocations and writes up. The three demand levels can be edited. Capacity ratios are illustrative, with no load or availability validation. The November 2026 company-wide baseline is derived from the historical billing fixture and shown separately from the five-service e-commerce estimate.

## Optimization and reports

[Optimization](../services/optimization.py) joins November's billing scopes to a separate month-specific synthetic evidence fixture. Rules emit a scoped finding and a formula for the eligible rate or quantity reduction. A second pass checks duplicate actions, scope identity and compatibility, applies a deterministic sequence, and recalculates savings against the adjusted cost. Decimal calculations retain precision through projection and threshold checks.

[Reporting](../services/reporting.py) builds one view of historical totals, recommendations, and the selected projection for Streamlit and both exports. [ReportLab](../services/report_pdf.py) generates printable tables and explanations in memory, with pypdf used by tests. Actual Floci Pricing API results appear as a separate EC2 reference. The optimizer and reports read the historical data and the evidence fixture. The existing SQLite database continues to store only saved infrastructure scenarios. [Rules and worked example](optimization_and_reporting.md)
