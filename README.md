<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/brand/agiletech-logo-on-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/images/brand/agiletech-logo-on-light.png">
    <img src="docs/images/brand/agiletech-logo-on-light.png" alt="1:1 AgileTech Solutions" width="300">
  </picture>
</p>

# Retail Analytics Studio

**From ten million sales lines to clearer retail decisions.**

A working demonstration of Snowflake engineering, Power BI semantic modeling,
retail report design, and promotion scenario economics — backed by reproducible
code, correctness checks, and measured SQL comparisons.

**[Explore the live studio](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/)**
· **[See the reports](#report-gallery)**
· **[Inspect the performance results](docs/scale-and-low-latency.md)**

| Data scale | Retail scope | SQL experiment | Scenario validation |
|---|---|---|---|
| **10,000,000** validated synthetic sales lines | **120** fictional stores · **12,000** products | **120** timed queries · **18** data checks | **1,280** native Power BI correctness checks |

Independent work by **Ryan M. Johnson**. All data is synthetic; no retailer's
systems, customer information, sponsorship, or production results are represented.

## The business questions

- **Executive performance:** Where are sales and margin moving, and which regions
  or departments deserve attention?
- **Store operations:** Which stores lag the chain, and is revenue growth
  translating into better margin?
- **Promotion economics:** How do discounts, promotional mix, and SKU performance
  affect gross profit?
- **Decision support:** What would a promotion need to achieve to improve
  contribution after incremental costs?
- **Report responsiveness:** What causes the delay, and how do we prove that an
  optimization addresses it?

## The flagship: Retail Experiment Studio

**Test the upside. Protect the margin.**

Eight assumptions drive a native Power BI decision workspace: duration, exposure,
price, gross volume, substitution, unit cost, variable expense, and fixed expense.
Explore 40 price/volume combinations, follow the profit frontier, inspect
contribution drivers, rank stores, and compare independent live/A/B scenarios.

![Retail Experiment Studio running in Power BI Desktop](docs/images/reports/report4-1.png)

The opening case makes a useful tradeoff visible: projected sales rise by about
**$19,268**, while contribution falls by **$16,814** after test expenses. The report
calculates the break-even volume hurdle rather than treating revenue growth as
success.

<details>
<summary><strong>See the native three-scenario comparison</strong></summary>

![Independent live, A, and B scenarios in native Power BI](docs/images/reports/report4-2.png)

</details>

The native project contains two branded pages, 344 measures, preset/reset actions,
an actionable sensitivity surface, and synchronized scope. Its financial logic
passed 1,280 native checks; representative interactions were exercised in Desktop.
These verify scenario arithmetic, not demand elasticity or causal promotion lift.

**[Open the final native project and guide](powerbi/reports/experiment-lab/README.md)**
· **[Try the browser companion](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/#experiment)**

## Report gallery

Actual Power BI Desktop captures supplied after the reports were saved. These
are not HTML mockups. Select an image to inspect it at full size.

### 01 · Executive Retail Overview

Sales, gross profit, weighted margin, units, promotional mix, regional contribution,
and current/prior-year trends.

![Executive Retail Overview in Power BI Desktop](docs/images/reports/report1.png)

### 02 · Store Operations

Store performance, average basket value, chain-margin comparisons, sales versus
margin, and regional monthly patterns.

![Store Operations in Power BI Desktop](docs/images/reports/report2.png)

### 03 · Promotion & SKU Performance

Promotional sales, discounts, weighted promotional/regular margins, seasonal mix,
and SKU comparisons across 12,000 synthetic products.

![Promotion and SKU Performance in Power BI Desktop](docs/images/reports/report3.png)

[Download all four native reports from the website](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/#native-reports).
The final Experiment Studio source is also included here.

## What the work proves

| Area | Implemented and verified | Boundary |
|---|---|---|
| **Snowflake engineering** | Actual 10M-row generation, dimensions, ordered detail, daily aggregates, reconciliation, cost controls | Generated data; no SAP or retailer-source integration |
| **SQL optimization** | Same warehouse, filters, definitions, and matching results across 120 timed queries | Warm SQL client timings; improvements vary by workload |
| **Incremental Snowflake engineering** | Transactional change journal, independent Streams, aggregate MERGE, actual operator profiles, rollback and duplicate checks | Matched 10M aggregate-maintenance experiment; serialized batches, separate from Power BI latency |
| **Original Power BI reports** | Native reports, semantic models, DAX, filtering, scenario logic, financial checks | Fixed Import snapshots; connected ingestion demonstrated separately |
| **Connected ingestion** | External CSV load, version-aware merge, captured Snowflake connector refresh, recent-only Desktop update, duplicate replay | Separate 100-row proof; Service scheduling and incremental policies remain future work |
| **Performance investigation** | Runnable diagnostic exercise, capture worksheet, prepared source diagnostics | Incident durations are explicitly simulated |
| **Public delivery** | Hosted scenario companion, report screenshots, downloads, source, evidence | Browser companion uses JavaScript, separate from the native Power BI engine |

The reports exercise model relationships, DAX, filter context, reconciliation,
and interactive economics. Their data is a fixed snapshot.
An embedded snapshot does **not** establish a live Snowflake-to-Power BI ingestion
pipeline. The snapshots derive from reconciled Snowflake exports; the 10M-row SQL
benchmark is separate.

**A separate connected proof now closes the external-file-to-report gap.**
A 100-line CSV was loaded into Snowflake and refreshed into a native Power BI
Import model. A correction, cancellation, and two new sales changed the report
to **101 active lines, $6,313 in sales, and $2,525.20 in gross profit**. Only the
recent table refreshed; the historical table's processing timestamp stayed
unchanged. Snowflake query history confirms the date filter reached the source.
Replaying the delivery changed zero target rows.

![Connected Power BI report after the reconciled update](docs/images/reports/connected-ingestion.jpg)

The monitor rose by **0.09 credits** during this bounded exercise; the warehouse
was suspended afterward. Rounded monitor readings can lag billing.
See the [execution evidence and reproduction guide](docs/ingestion-validation-plan.md).
This proves a small connected flow and selective Desktop refresh. Scheduled
Service refresh and a deployed incremental refresh policy remain separate work.

## Measured performance, with the complete comparison

The isolated 10M schema contains baseline detail, date/store-ordered detail, and
**1,376,154** daily aggregates. Eighteen checks passed; the original 1M source
was preserved.

| Workload | Baseline median | Aggregate median | Observation |
|---|---:|---:|---|
| Week / store | 168.43 ms | 120.16 ms | Lower median; worse exploratory tail |
| Month / department | 208.30 ms | 222.28 ms | Aggregate median was slower |
| Quarter / region | 278.26 ms | 189.74 ms | Lower median |
| Year over year | 301.71 ms | 143.53 ms | **52.4% lower median** in this run |

One Gen1 X-Small warehouse; ten repetitions per combination; 12 warm-ups;
persisted result reuse disabled. Warehouse data cache remained possible. All
ordered result fingerprints matched. With ten samples, nearest-rank p95 is the
maximum; server/pruning/cache telemetry was not captured.

These are **SQL client times**, not Power BI rendering or refresh times. They
do not establish a fix for a thirty-minute production dashboard.

**[Full methodology and all three variants](docs/scale-and-low-latency.md)**
· **[All 120 sanitized samples](docs/evidence/10m-sql-benchmark.json)**
· **[Data validation evidence](docs/evidence/10m-scale.json)**

## Investigating a thirty-minute dashboard

The [advanced Snowflake experiment](docs/advanced-snowflake-tuning.md) compares a
full 10M-row aggregate rebuild with a journal procedure and an incremental MERGE.
Query Profile shows **10,000,000 versus 22 input records** to the rollup operator.
Median source/feed scan bytes fell from **110,660,096 to 11,776**; target reads
and writes still apply. Final matched client medians were **2.55 s full rebuild,
3.30 s procedure, and 2.40 s streamlined MERGE**. Every batch reconciled exactly.
Rollback and duplicate delivery were checked. The modest elapsed-time difference
and the slower procedure are included in the results.

The [performance playbook](docs/performance-investigation.md) distinguishes data
refresh, page opening, slicer interaction, and stale data. It correlates Power BI
traces with source activity, isolates one bottleneck, and verifies an equivalent
before/after result.

**[Try the hosted incident exercise](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/performance/).**
It demonstrates why faster SQL can leave a report slow, and why a Snowflake-only
change cannot accelerate an Import interaction that does not call Snowflake.
Every incident and candidate duration is a chosen teaching input.

## Architecture: implemented versus next

```mermaid
flowchart LR
    G[Deterministic synthetic generation] --> B[Snowflake baseline detail]
    B --> O[Ordered detail]
    O --> A[Daily aggregates]
    B --> Q[Matched SQL checks and timings]
    O --> Q
    A --> Q
    E[Reconciled 1M-derived exports] --> I[Embedded Power BI Import snapshots]
    I --> R[Native retail reports and scenario studio]
    F[External synthetic CSV deliveries] --> M[Snowflake version-aware merge]
    M --> V[Filtered current-sales view]
    V --> P[Separate connected Power BI proof]
    A -. proposed aggregation mapping .-> C[Future composite model]
    O -. proposed DirectQuery detail .-> C
```

The analytical concepts transfer to SAP-sourced retail reporting: sales items,
stores, products, prices, discounts, quantities, costs, and dates. This is not an
SAP schema reproduction or extraction. Production ingestion additionally needs
document keys, currency/units, pricing conditions, returns, cancellations, CDC,
and late corrections.

## Run and inspect

```powershell
# Local checks: no Snowflake connection or warehouse spend.
python -m unittest discover -s tests -v

# Regenerate the fictional incident walkthrough locally.
python scripts/simulate_performance_incident.py
```

For cloud execution, first follow the [connection guide](docs/snowflake-connection.md)
and review the [benchmark protocol](docs/benchmark-protocol.md). The guarded
[10M runner](scripts/scale_studio.py) verifies the dedicated X-Small warehouse and
a cumulative monitor ceiling of at most two credits. Storage is outside that
warehouse monitor; cloud commands consume resources.

| Public source | Purpose |
|---|---|
| [`sql/`](sql/) | Generation, transformations, reconciliation, diagnostics |
| [`scripts/`](scripts/) | Warehouse runner, scale experiment, financial logic, incident replay |
| [`powerbi/`](powerbi/) | Final Studio source, model guidance, DAX, Power Query, themes |
| [`docs/`](docs/) | Selected screenshots, measured evidence, methodology, ingestion plan |
| [`tests/`](tests/) | Offline correctness and safety checks |

The final Studio source and core engineering code are included here. The
website provides the larger native report download.

---

**Ryan M. Johnson · 1:1 AgileTech Solutions**

[Explore the portfolio](https://www.1to1agiletechsolutions.com/portfolio/)
· [Discuss a retail analytics challenge](https://www.1to1agiletechsolutions.com/contact/)
