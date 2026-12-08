# Phase 1 architecture

[app.py](../app.py) runs the Streamlit pages and builds Plotly charts. [config.py](../config.py) defines the reporting window, local endpoint, scenario targets, and supported selectors. The [Floci client](../services/floci_client.py) centralizes Boto3 construction, pagination and response status. The [pricing](../services/pricing.py) and [billing](../services/billing.py) services normalize inputs before the UI displays them. [The instructor specification](../doc/Term%20Project.docx) remains in its original location.

## Pricing

Pricing queries `GetProducts` using the selected service code and `regionCode` filter. Each returned rate keeps the SKU, configuration, currency, unit, tier bounds, term, model, and available effective date. Decimal rates are exported as text to preserve precision. A user can save retrieved rates as timestamped JSON in `data/pricing/retrieved/`. The CSV contains the displayed selection and its source.

[Sample rates](../data/pricing/sample_rates.json) are illustrative USD unit prices for EC2, Lambda, S3 and RDS across `us-east-1`, `us-west-2`, and `ca-central-1`. Each entry states its configuration, unit and exclusions. Rates are per hour, per request or per GB-month as indicated. Pricing Explorer displays unit prices and leaves usage quantity and projected cost to the estimator in Phase 2. Floci supplies prices from its installed snapshot, which has limited service and region coverage. [Floci Pricing](https://floci.io/floci/services/pricing/)

## Billing and aggregation

- Home and Cost Explorer query the same six calendar months, June 1 through November 30, 2026. Boto3 uses an exclusive December 1 end date. Cost Explorer asks for daily USD `UnblendedCost` grouped by service and region and reads all pages.
- An emulator result must cover the requested daily periods and contain at least one service-region-day cost that rounds to a nonzero US cent. The implementation accepts date-only and Floci UTC midnight timestamps. Missing currency, invalid dates, repeated group keys, and incomplete reporting windows surface as fallback reasons. Floci billing is labeled as emulated. It has no department or resource usage detail in this view.
- [The billing fixture](../data/billing/scenario.json) defines 16 daily charge lines for the five company departments, using their assigned services and three regions. Each line stores a resource ID, department, service, region, configuration, usage unit, base monthly quantity, and assumed USD rate. Some services have multiple usage units. The billing fixture uses purpose-built scenario rates independent of the four-service sample pricing catalog.
- The simulator increases base usage each month on a linear schedule, starting at 100% in June and reaching 125% in November. Within a month, weekday weights are 1.0 and weekend weights are 0.8. Each daily quantity equals the adjusted monthly usage multiplied by its normalized daily weight, rounded to six decimal places.
- Daily cost is usage quantity multiplied by the assumed on-demand rate, rounded to US cents using decimal half-up rounding. The simulator excludes taxes, credits, discounts, and charges outside the fixture. The dashboard sums integer cents; the billing CSV writes USD with two decimal places. The selected and comparison months use the same source. Percentage change is `(selected − baseline) ÷ abs(baseline)` and is undefined for a zero baseline.
- Simulated usage can be viewed by configuration and billing unit. Usage quantities with different units have no common total. Daily and monthly charts fill missing dates in the display grid with zero only after source selection.

## Scenario and persistence

The simulated baseline rises from $4,711.64 in June to $5,890.56 in November. The final demonstration uses a $5,000 organization-wide monthly budget and a 15% reduction target. The instructor also provided departmental budgets of $1,000, $3,000, $1,500, $800, and $700, totaling $7,000. The demonstration budget is its own scenario value. Budget monitoring and savings calculations are scheduled for later phases.

Phase 1 uses versioned JSON fixtures and reproducible CSV downloads. Local retrieved price snapshots are JSON files. SQLite can support persistent infrastructure scenarios and budgets when those modules are implemented.
