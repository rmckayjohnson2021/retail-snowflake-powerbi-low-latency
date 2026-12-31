# Troubleshooting slow retail reports

**Find the wait. Make one useful change. Check the result.**

**123× faster from baseline to optimized: 1,718 ms → 13.9 ms on the matched
native Power BI store-decision query.**

The improvement came from changing the reporting grain and storage choice while
preserving the retail calculations. Ten measured runs per variant and 20,724
returned-value/label comparisons support the result. The chart and walkthrough
below show the intermediate improvement as well as the final result.

![Performance results from the recorded evidence: 123 times faster native query, 6.7 times faster source query, and 94 percent fewer scanned detail partitions](../images/performance/performance-results.png)

## The engineering payoff

The store-decision query lost **99.2% of its baseline query wait**. That result
came from two architectural changes: calculate monthly store totals once in
Snowflake, then import those totals into Power BI for repeated comparisons.
The source still retains the full transaction history.

| Business question | Detail DirectQuery | Summary DirectQuery | Imported summary | Baseline → optimized |
|---|---:|---:|---:|---:|
| Chain totals | 292.7 ms | 192.0 ms | **7.4 ms** | **40× faster** |
| Regional performance by year | 533.4 ms | 292.5 ms | **7.4 ms** | **72× faster** |
| Store performance by year | 540.3 ms | 323.9 ms | **11.3 ms** | **48× faster** |
| Store-decision comparison | 1,718.0 ms | 1,046.5 ms | **13.9 ms** | **123× faster** |

Ten measured runs per query and variant; medians and ratios are rounded from
the [native evidence](../evidence/100m-native-powerbi.json). The local semantic
cache was cleared before every query; variants ran in sequential blocks.

**The source improvements are substantial too.** The broad regional Snowflake
query fell from **826.5 to 123 ms median**, a **6.7× speedup** at the same warehouse
size. A representative monthly detail scan dropped from **64 partitions to 4**,
approximately **94% fewer**. Matching the reporting grain reduced the fact-row
requirement from **100 million lines to 2,880 monthly rows**, roughly **34,722×
fewer fact rows** for supported monthly store questions.

Those figures describe different improvements. Query durations, partition counts,
and reporting grain are measured separately; the row ratio is not byte compression.
The complete comparison includes a date-ordered query that was slower, and the
incremental-maintenance experiment below includes a slower first design. Those
results explain when each optimization helps.

A report that “takes thirty minutes to load” can have several different problems.
This guide explains how I would investigate the wait, then walks through the
incremental improvements actually tested in the Retail Analytics Studio.

[Back to the studio](../../README.md)
· [Try the investigation exercise](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/performance/)
· [Detailed capture runbook](../performance-investigation.md)

**New larger comparison:** the [100M performance walkthrough](../100m-performance-showcase.md)
records date ordering, monthly source summaries, and an external million-row
delivery. The broad regional source query improved from 826.5 to 123 ms median;
the complete chart also retains a workload where ordering was slower.

The follow-through in Power BI is now measured too: **40–123× lower native query
medians** across four matched model queries, using a monthly Import summary
instead of detail DirectQuery. The store-decision query fell from 1,718 to 13.9 ms.
The native current-source refresh reconciled at 101M represented sales lines.

![Native Power BI query comparison with the local semantic cache cleared before every query](../images/performance/100m-native-powerbi.png)

![Matched Snowflake query medians over 100 million sales lines](../images/performance/100m-sql-comparison.png)

The steps below explain the investigation and earlier connected experiments.
The small connector capture proves refresh correctness; it is not the scale
benchmark. The larger native model-query comparisons are complete; end-to-end
page rendering and production concurrency remain separate measurements.

## 1. Name the thing that's slow

| What the user experiences | Where I start | Why that distinction matters |
|---|---|---|
| **Refreshing data takes too long** | Refresh history, Power Query steps, rows and columns returned | The report may be importing unnecessary history or doing transformations locally. |
| **Opening a page is slow** | Power BI Performance Analyzer and matching source activity | A few expensive visuals, source queries, or rendering work can dominate. |
| **A slicer takes too long** | The affected visuals, DAX, and filter behavior | An Import interaction may use only the local model; faster Snowflake SQL would not change that wait. |
| **The report opens but values are old** | Source, ingestion, and model timestamps | This is a freshness problem even if the page draws quickly. |

I record one repeatable action with the same page, filters, identity, and data.
Power BI's [Performance Analyzer](https://learn.microsoft.com/en-us/power-bi/create-reports/performance-analyzer)
separates query and display work and can export a trace. In a connected report,
I correlate that action with Snowflake query history rather than assuming every
delay comes from the warehouse.

The hosted thirty-minute incidents are **simulated teaching examples**. The
Snowflake results and connected refresh below are recorded executions. No
thirty-minute production incident was reproduced here.

## 2. Establish the totals before changing the design

The studio's scale dataset contains **10 million sales lines**, 120 fictional
stores, and 12,000 products. The baseline checks quantities, financial arithmetic,
keys, relationships, and daily aggregates. A separate original 1M source remains
available for the saved reports.

This gives each change a clear acceptance test: does it answer the same business
question with the same totals? A lower duration with a missing cancellation or
duplicated sale is a failed optimization.

**Useful habit:** record the filter selection and expected sales/profit alongside
the timing. Keep cold startup, warm queries, refresh, and visual interaction as
separate measurements.

## 3. Ask for less data

The first improvement is often small: request the columns and dates the report
actually needs. Move reusable shaping into Snowflake when it reduces repeated
client work, and check the SQL emitted by Power Query.

In the connected proof, the recent-data query reached Snowflake with a half-open
date range: December 30 inclusive through December 31 exclusive. It retrieved
51 recent rows after the update, while the historical Import table retained its
earlier processing timestamp. This confirmed that the filter reached the source.

![Actual Power BI connected report after the update, showing 101 active lines, 50 history rows, 51 recent rows, and source version 2](../images/reports/connected-ingestion.jpg)

| Reconciliation | Initial refresh | After the update |
|---|---:|---:|
| Active sales lines | 100 | 101 |
| Net sales | $6,050.00 | $6,313.00 |
| Gross profit | $2,420.00 | $2,525.20 |
| Historical rows | 50 | 50 |
| Recent rows | 50 | 51 |

The second delivery corrected one sale, canceled another, and added two sales.
Replaying it changed zero Snowflake target rows. Native DAX results matched the
source totals shown above; the screenshot abbreviates the currency cards.
[Connector SQL, exact values, and processing observations](../evidence/connected-ingestion.json)
are available alongside the [reproduction guide](../ingestion-validation-plan.md).

**Tips from this test**

- A newer processing timestamp alone did not prove that fresh source data had
  arrived. TOM processing and Desktop's Data-only refresh reused cached mashup
  results in this build. **RecentSales → Refresh → Schema and data** retrieved
  the corrected state. Exact totals caught the difference.
- A `[start, end)` date range avoids overlapping boundary rows. Historical
  corrections and cancellations also need a deliberate refresh overlap.
- A filter written in M is a starting point; the emitted source SQL confirms
  whether it folded. Microsoft's [query-folding overview](https://learn.microsoft.com/en-us/power-query/query-folding-basics)
  explains why some steps execute at the source and others in Power Query.
- This test refreshed a Desktop table selectively. A Service incremental policy
  has additional partition and deployment behavior; it is a separate
  [configuration and validation step](https://learn.microsoft.com/en-us/power-bi/connect-data/incremental-refresh-overview).

## 4. Summarize the questions people ask repeatedly

An executive page commonly asks for daily, store, department, or regional totals.
Precomputing the right daily totals can reduce repeated work over transaction
detail. The studio compared baseline detail, date/store-ordered detail, and daily
aggregates with identical business queries.

| Measured workload | Baseline median | Aggregate median | What it taught us |
|---|---:|---:|---|
| Week / store | 168.43 ms | 120.16 ms | Lower median, but the exploratory tail was worse. |
| Month / department | 208.30 ms | 222.28 ms | The aggregate was slower in this run. |
| Quarter / region | 278.26 ms | 189.74 ms | Less work helped this question. |
| Year over year | 301.71 ms | 143.53 ms | The largest median reduction: 52.4%. |

These are warm SQL client timings from 120 measured queries, with persisted
result reuse disabled. Warehouse data cache remained possible.
[Full methodology and samples](../scale-and-low-latency.md).

**Practical detail:** a useful aggregate preserves the report's grain and
definitions. Weighted margin comes from summed profit divided by summed sales;
averaging store margin percentages changes the answer. Distinct baskets and
inventory balances need their own modeling rules. An aggregate table's existence
also does not prove that a Power BI composite model actually routes queries to it.

## 5. Maintain the changes instead of rebuilding everything

The next experiment handled updates to the 10M dataset. A small batch corrected
a quantity, moved a five-item basket to another date/store, canceled five items,
and inserted five items. That produced **22 before/after change records**.

The first standard Stream design returned those 22 records but read millions of
rows internally to compare old and new table versions. It was slower than a full
rebuild. Query Profile exposed the work that the small logical row count hid.

The next changes were incremental:

| Improvement | What changed | Why it matters |
|---|---|---|
| **Isolated clones** | Existing data seeded separate tuning tables. | Experiments preserved the original source without regenerating 10M rows. |
| **Transactional journal** | Fact updates and signed before/after images committed together. | Corrections and cancellations reached the rollup consistently. |
| **Append-only Stream** | The consumer read new journal entries. | It avoided the large mutable-table comparison. |
| **Direct aggregate MERGE** | Grouped changes updated the affected daily totals. | It removed staging and orchestration work from the direct path. |
| **Affected-date filtering** | The target lookup included the changed dates. | Query Profile confirmed target partition pruning. |

### The final matched comparison

| Maintenance approach | Client median | Measured range |
|---|---:|---:|
| Full daily aggregate rebuild | **2.55 s** | 2.51–2.61 s |
| Journal + multi-statement procedure | **3.30 s** | 2.81–4.52 s |
| Journal + streamlined MERGE | **2.40 s** | 2.06–2.79 s |

Five serialized batches followed one warm-up. All three approaches produced the
same aggregate result. The direct median was 5.87% lower than the full rebuild,
but ranges overlapped and one direct batch was slower. The dataset is narrow,
compressed, and hot in cache; the full rebuild was already inexpensive.

The clearer structural change was **10M versus 22 inputs to the aggregation
operator**. Median source/feed scan bytes were **110,660,096 versus 11,776**.
That is not total pipeline I/O: target reads/writes still apply, and source/journal
construction is outside these maintenance timings.

The [advanced tuning report](../advanced-snowflake-tuning.md) and
[selected operator evidence](../evidence/advanced-tuning.json) include the slower
designs, sample order, cache conditions, and full measurement boundary.

### Tips that prevent subtle incremental errors

- **Keep zero-count corrections.** A price or quantity correction can change
  money while the number of sales lines stays unchanged.
- **Move both sides of a grouping change.** A new date/store receives the updated
  amount; the old group loses its prior amount.
- **Commit state and checkpoint together.** A rollback should preserve both the
  aggregate and the pending Stream records. The rollback drills left all 22
  records available for retry.
- **Give each consumer its own Stream.** Independent offsets prevent one
  consumer from consuming another's work.
- **Make retries visible.** The journal's serialized writer records completed
  batches and skips duplicate delivery. Standard-table uniqueness declarations
  are not a multiwriter deduplication mechanism.
- **Keep the date lookup consistent.** With a concurrent writer, the affected-date
  lookup and MERGE share a transaction snapshot. The reusable consumer defaults
  to that transaction. Its concurrent behavior and latency were not benchmarked;
  the measured runner explicitly serialized writes and consumers.

## 6. Choose the next change from the evidence

| Evidence points to… | Next focused experiment |
|---|---|
| Broad source extracts | Confirm date/column folding and reduce transfer volume. |
| Large repeated history refreshes | Test a correction-aware incremental window, then verify actual Service partitions. |
| Slow Snowflake operators | Inspect scan bytes, pruning, joins, spills, and queueing for the captured query. |
| Expensive DAX or visual display | Isolate one visual, simplify its work, and repeat the same interaction. |
| Frequent small updates | Compare full recomputation with transactional incremental maintenance, including upstream cost. |
| Import interactions with no source calls | Focus on model and visual work before changing warehouse compute. |

The published experiments used one Gen1 X-Small warehouse. Tuning and final
checks increased the observed cumulative monitor from 0.24 to 0.38 credits; the
warehouse was suspended afterward. Rounded monitor readings can lag billing and
exclude storage. Larger compute was not needed to learn where the work went.

## Reproduce or go deeper

- [Detailed incident capture runbook](../performance-investigation.md)
- [Blank capture worksheet](../templates/performance-capture.csv)
- [Snowflake diagnostic SQL](../../sql/10_performance_diagnostics.sql)
- [Connected ingestion steps](../ingestion-validation-plan.md)
- [Advanced tuning code and results](../advanced-snowflake-tuning.md)

The original four reports use fixed snapshots. The connected proof is a separate
small model. The studio has not demonstrated a production thirty-minute fix,
native before/after page-load benchmarks, SAP extraction, or deployed Service
incremental refresh. Those are useful next measurements, not completed claims.
