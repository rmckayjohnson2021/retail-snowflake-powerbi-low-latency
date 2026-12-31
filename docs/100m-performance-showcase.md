# From 100 million sales lines to a focused retail model

**Keep the history. Stop asking every visual to read all of it.**

The Retail Analytics Studio now has a separate, validated **100-million-line
Snowflake source**: 20 million baskets, 120 fictional stores, and 12,000 products.
It represents **$2.653 billion in synthetic net sales**. A subsequent external
CSV delivery added another million lines; the current model contains **101 million**.

The original reports and earlier datasets remain available. This experiment
measures specific changes over the larger source, rather than extrapolating
timings from the earlier ten-million-row exercise.

![Measured Snowflake query medians for transaction detail, date-ordered detail, and monthly store summaries](images/performance/100m-sql-comparison.png)

## 1. Establish the answer before improving the speed

The initial fact table contains 100 million physical rows, not a query that
multiplies a smaller dataset. Validation checked unique line IDs, financial
arithmetic, dimension relationships, and complete five-line baskets. The
unordered and ordered detail tables have matching complete-row fingerprints.
All eight reporting measures reconcile with the monthly summary.

| Initial source | Reconciled value |
|---|---:|
| Sales lines | 100,000,000 |
| Baskets | 20,000,000 |
| Units | 174,994,811 |
| Net sales | $2,653,432,148.54 |
| Cost of goods | $1,849,737,172.42 |
| Gross profit | $803,694,976.12 |
| Monthly store summary | 2,880 rows |

The generator is deterministic. It preserves the date and store across each
basket, applies product prices and costs, and rounds monetary values in Snowflake
fixed decimals. These are fictional retail transactions, with no SAP extraction.

## 2. Give date filters a useful physical layout

One ordinary implementation leaves transactions in generated line order. The
next version writes the same rows in date/store order. That lets Snowflake skip
unrelated micro-partitions when a report asks for a limited period.

In the representative November query, the detail scan fell from **64 of 64
partitions to 4 of 64**. Its observed fact-table scan fell from **1,126,392,832
bytes to 55,971,840 bytes**, about 95% less. These are individual operator-profile
observations, separate from the ten-repetition timing medians below.

Ordering is not a universal speed switch. The November regional query was slower
after ordering despite reading less data. Compilation, distribution, caching,
and a small number of partitions still matter. That result is retained.

No ongoing automatic-clustering service was enabled. A production layout would
also need a maintenance-cost and workload review as new batches arrive.

## 3. Answer monthly questions at monthly grain

Store Operations compares sales, basket value, profit, and regions over months,
quarters, and years. Those questions can use **2,880 monthly store rows**, a
**34,722-to-1 reduction** from the initial transaction grain.

| Matched question | Transaction detail | Date-ordered detail | Monthly summary |
|---|---:|---:|---:|
| Two years by region | 826.5 ms | 716.5 ms | **123.0 ms** |
| Quarter by store | 343.5 ms | 241.5 ms | **78.5 ms** |
| Month by region | 260.5 ms | 328.0 ms | **91.5 ms** |
| Month, selected stores | 275.5 ms | 217.5 ms | **92.5 ms** |

These are **median Snowflake query durations**, on the same Gen1 Medium
warehouse, with ten measured repetitions per variant after one warm-up.
Persisted result reuse was disabled. Warehouse data cache remained available;
the representative scan profiles report cache reads. Execution order alternated
between variants. All 120 timed result sets matched their question's reference.

For the broad regional question, source duration fell **85.1%**, or **6.7×**.
The corresponding median client round trip fell from **913.209 to 210.539 ms**.
These are different clocks. Neither measures Power BI visual rendering.

For a reported thirty-minute dashboard wait, this is a diagnostic boundary:
these matched source questions already finish in under a second. If the captured
Power BI action still takes minutes, the next investigation follows refresh
volume, connector folding, DAX, visual concurrency, or rendering. This experiment
did not reproduce a thirty-minute failure or prove its cause in another system.

The summary does not support day-level, product, or department drill-through.
Its basket count assigns one anchor to each complete five-line basket; that is
additive for the supported date/store scope, not arbitrary item filters. Detail
remains available for questions outside that scope. Automatic composite-model
aggregation routing is a separate validation, not an implied capability here.

## 4. Deliver a real external million-row batch

The next step generated a **75.5 MB CSV outside Snowflake**, using the product
price list. The file was uploaded to an internal stage and loaded with `COPY
INTO`. Landing counts and all eight measures matched the independent CSV
manifest before the current fact, summary, and delivery ledger committed together.

| Delivery observation | Measured result |
|---|---:|
| External rows loaded | 1,000,000 |
| Upload round trip | 3.061 s |
| COPY round trip | 4.704 s |
| Insert into current detail | 1.997 s |
| Incremental monthly MERGE | 1.118 s |
| Full 101M-row monthly rebuild | 1.568 s |
| Monthly store groups updated | 120 |
| Same file delivered again | **0 rows loaded; ledger skipped reapplication** |

The incremental MERGE read the landed batch and updated 120 monthly groups. The
full rebuild read the 101-million-line current source. Every resulting summary
row matched. Repeat delivery preserved the complete current-detail and summary
fingerprints.

These maintenance durations describe **one actual batch**, not repeated medians
or an end-to-end refresh SLA. The faster maintenance step saved about 0.45 s in
this execution; the larger benefit was limiting recomputation to the change.
The source transaction uses one writer. A production service would need explicit
concurrent-delivery control, monitoring, and retry ownership.

| Current source | After delivery | Change |
|---|---:|---:|
| Physical sales lines | 101,000,000 | +1,000,000 |
| Baskets | 20,200,000 | +200,000 |
| Net sales | $2,691,171,518.30 | +$37,739,369.76 |
| Cost of goods | $1,876,298,265.22 | +$26,561,092.80 |
| Gross profit | $814,873,253.08 | +$11,178,276.96 |

## 5. Carry the improvement into Power BI

Separate copies of the finished Store Operations page bind to the transaction
view, monthly DirectQuery view, and monthly Import view. The original four
snapshot reports are preserved. A 16-GB desktop queries the 100M-row detail
remotely; it does not import that history into memory.

The native model comparison is complete: **120 timed Power BI DAX queries** over
the same three-table, 24-measure Store Operations model. The local semantic cache
was cleared before each query. Each variant had one warm-up and ten measured
repetitions, in three sequential blocks. All returned business values matched.

![Native Power BI query comparison over detail DirectQuery, summary DirectQuery, and summary Import](images/performance/100m-native-powerbi.png)

| Representative model query | Detail DirectQuery | Summary DirectQuery | Summary Import |
|---|---:|---:|---:|
| Chain totals | 292.652 ms | 191.954 ms | **7.350 ms** |
| Year by region | 533.370 ms | 292.525 ms | **7.357 ms** |
| Year by 120 stores | 540.289 ms | 323.877 ms | **11.251 ms** |
| Store decisions | 1,718.037 ms | 1,046.490 ms | **13.938 ms** |

The store-decision query combines active stores, below-chain margin, top-store
sales share, and a year-over-year calculation. Its median improved about **123×**
from detail DirectQuery to summary Import. Across the four queries, that change
improved median round trips approximately **40–123×**. This demonstrates the
architectural benefit of keeping a small decision model local while retaining
transaction history remotely.

The native timings are ADOMD client round trips through the Desktop semantic
model. They include calculation and, for DirectQuery, connector/source work.
They are **not page-rendering durations**. Blocks ran in fixed order; cold
startup and production concurrency were not benchmarked. Source history recorded
nonzero scans for every captured SELECT over the measured views. Both DirectQuery
variants used Gen1 Medium; the imported queries execute locally.

Next, the same model refreshed from the delivered current summary. Native DAX
reconciled **101,000,000 represented sales lines**, **20,200,000 baskets**,
**$2,691,171,518.30 sales**, and **$814,873,253.08 gross profit**. The actual Import
fact contains **2,880 monthly rows**, alongside 730 calendar rows and 120 stores.
Source history confirms the current-summary fetch returned 2,880 rows.

Processing the initial imported summary took **1.064 seconds**; processing the
updated current summary took **1.431 seconds**, as measured around native model
processing. These are single observations, separate from repeated query medians
and from the earlier CSV upload/COPY timings. The saved three-table Import cache
was **297,572 bytes** on disk; that file size does not measure loaded RAM or the
complete report package.

![Actual saved Store Operations report after the million-row delivery, with the 2026 filter selected](images/reports/connected-store-101m.jpg)

The screenshot shows the **2026 filter**, so its $1.36 billion sales and $412.99
million gross profit differ from the two-year source totals above. The connected
copy was saved and reopened successfully. Its original snapshot captions were
replaced only in this copy; the four earlier reports remain unchanged.

No Service incremental refresh policy, automatic composite aggregation routing,
thirty-minute incident resolution, or real-time SLA is established by these
measurements. The earlier [small connected refresh](ingestion-validation-plan.md)
also retains its separate correction/cancellation and selective-table evidence.

One connector lesson already mattered: adding numeric type conversions in M
prevented DirectQuery folding in this Desktop build. The corrected source
binding preserves connector-derived numeric types. Financial reconciliation
against Snowflake fixed decimals remains the acceptance test.

## Reproduce the source comparison

The [scale runner](../scripts/showcase_100m.py) builds an isolated schema and
compares the three source variants. It uses the dedicated warehouse, raises the
existing cumulative monitor to twelve credits without resetting consumption,
uses Gen1 Medium for the bounded experiment, and restores X-Small/suspension.
Review that explicit experiment budget before running it in another account.

```powershell
python scripts/showcase_100m.py build --connection-name retail_lab --prompt-password
python scripts/showcase_100m.py benchmark --connection-name retail_lab --prompt-password
```

The [external delivery module](../scripts/showcase_ingestion.py) exposes
an equivalent command-line entry point:

```powershell
python scripts/showcase_ingestion.py --connection-name retail_lab --prompt-password
```

It preserves a completed delivery rather than resetting the source on rerun.
The [report generator](../scripts/connected_store_report.py) creates separate
local bindings from the saved native Store Operations project. Use `--variant
current` for the delivered 101M monthly Import view and `--server` for your own
Snowflake hostname. Connection bindings and caches remain local. The
[native measurement script](../scripts/measure_showcase_model.ps1) operates only
on an annotated local showcase model, verifies totals, changes the source/storage
mode explicitly, and records the matched DAX queries.

For a matched native rerun, use Medium for both DirectQuery variants and disable
persisted result reuse for the benchmark user's new Snowflake sessions before
opening the connected model. Record the prior user setting first; restore that
value or its inheritance afterward. The measurement script clears the local
semantic cache; the Snowflake setting controls a different cache.

```sql
ALTER WAREHOUSE RETAIL_LAB_WH SET WAREHOUSE_SIZE='MEDIUM';
ALTER USER <benchmark_user> SET USE_CACHED_RESULT=FALSE;
```

With the local Desktop model port and the installed DAX Studio libraries, the
sequence is `Benchmark`, `Summary`, `Benchmark`, `Import`, `Benchmark`, then
`Current` for the delivered-source reconciliation. Each is an `-Action` value
for the native script. Verify source SELECT profiles rather than assuming a
cleared local cache also forced source computation. At completion, restore the
user's prior cache setting, restore X-Small, and suspend the dedicated warehouse.
If the setting was originally inherited, its restoration uses `ALTER USER
<benchmark_user> UNSET USE_CACHED_RESULT`. These account controls are separate
from the report's read-only reporting role.

Observed cumulative monitor readings moved from **0.41 to 0.69 credits** through
the scale build, source comparisons, and external delivery, then to **0.95 credits**
after the native comparison and source-profile capture. Rounded readings can
lag metering and exclude storage; this is not a final invoice. Compute was
returned to X-Small and suspended after each source phase. The extra budget
allows the test to run; unused credits are not a performance result.

[Selected measurements and operator evidence](evidence/100m-showcase.json)
· [Native Power BI measurements](evidence/100m-native-powerbi.json)
· [Troubleshooting guide](troubleshooting/README.md)
· [Implementation status](solution-status.md)
