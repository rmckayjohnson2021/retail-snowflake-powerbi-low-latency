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

Native before/after report measurements are in progress. No new page-load,
Import-refresh, Service-incremental-policy, or real-time SLA is established by
the SQL table above. The earlier [small connected refresh](ingestion-validation-plan.md)
remains a completed, separate connector proof.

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
`run(connection, output_directory)` using an authenticated connector connection.
It preserves a completed delivery rather than resetting the source on rerun.
The [report generator](../scripts/connected_store_report.py) creates separate
local bindings from the saved native Store Operations project.

Observed cumulative monitor readings moved from **0.41 to 0.69 credits** through
the scale build, source comparisons, and external delivery. Rounded readings can
lag metering and exclude storage; this is not a final invoice. Compute was
returned to X-Small and suspended after each source phase. The extra budget
allows the test to run; unused credits are not a performance result.

[Selected measurements and operator evidence](evidence/100m-showcase.json)
· [Troubleshooting guide](troubleshooting/README.md)
· [Implementation status](solution-status.md)
