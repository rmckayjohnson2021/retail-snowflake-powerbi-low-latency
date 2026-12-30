# Implemented work and the next proof

## Larger source comparison completed

A separate PERFORMANCE_100M schema now contains a validated 100-million-line
baseline and matching date-ordered detail. Eight reporting measures reconcile
with a 2,880-row monthly store summary. The matched source benchmark recorded
120 timings on Gen1 Medium, with persisted result reuse disabled. For the broad
regional question, median Snowflake duration fell from 826.5 to 123 ms. A monthly
detail profile scanned four rather than sixty-four partitions. Ordering was
slower for one measured question; that result remains in the comparison.

An external million-row CSV was staged and copied, reconciled with its independent
manifest, then atomically applied to a current detail clone, monthly summary, and
delivery ledger. The current source contains 101M lines and $2,691,171,518.30 net
sales. All monthly rows matched a full recomputation. Replaying the file loaded
zero rows and preserved complete current-model fingerprints. One observed
incremental MERGE took 1.118 s versus 1.568 s for a full monthly rebuild; those
single-batch observations are separate from repeated query medians.

The original schemas and four snapshot reports are preserved. New connected
Store Operations copies have parsed models; native report validation is in
progress. No new page-rendering, Import-refresh, or Service-policy result is
claimed yet. [Full method and selected evidence](100m-performance-showcase.md).

## Earlier completed work

The public studio combines three completed parts:

- A real Snowflake build containing 10 million generated sales lines, ordered
  detail, daily aggregates, 18 validation checks, and 120 matched SQL timings.
- Native Power BI retail reports and an Experiment Studio whose financial logic
  passed 1,280 correctness checks. The reports use imported snapshots derived
  from reconciled source exports.
- A website with a scenario companion, actual Desktop screenshots, report
  downloads, measured SQL evidence, and a performance investigation exercise.

The SQL comparisons are measured. The thirty-minute incident exercise is
simulated. The browser companion executes JavaScript; the native project executes
DAX in Power BI. The reports' 1M-derived snapshots are separate from the 10M SQL
dataset.

An additional connected proof executed on December 30, 2026: external CSVs were
staged and loaded into an isolated Snowflake schema, merged by item/version,
and refreshed through the Snowflake connector into a separate Power BI report.
The baseline reconciled at 100 active lines and $6,050 in sales. A four-event
update reconciled at 101 lines, $6,313 in sales, and $2,525.20 in gross profit.
The recent Import table refreshed while the history table's processing timestamp
stayed unchanged. Captured source SQL includes the folded date predicates.
Replaying the delivery inserted and updated zero target rows. The cumulative
monitor increased from 0.15 to 0.24 credits, and the warehouse was suspended.
These rounded readings can lag metering and exclude storage.

The [execution guide and evidence](ingestion-validation-plan.md) records the
source/model reconciliation and a cache-related refresh pitfall. This is a
bounded correctness proof, separate from the original four offline reports and
the 10M SQL experiment. Source and processing timestamps are captured; automated
freshness and matched native performance benchmarks remain future measurements.

No SAP extraction, deployed incremental Service policy, verified composite
aggregation routing, or native before/after latency result is claimed.

An advanced Snowflake experiment now compares full 10M aggregate rebuilds,
standard Stream maintenance, an append-only journal procedure, and a streamlined
MERGE. In the final five matched batches, client medians were 2,551.119 ms full,
3,302.799 ms procedure, and 2,401.267 ms direct. The rollup operator processed 22
change records instead of 10M facts; actual source/feed scan medians were
110,660,096 and 11,776 bytes. Target I/O remains. Exact aggregate comparisons,
rollback/replay checks, and 20 final data checks passed. Observed monitor usage
rose from 0.24 to 0.38 credits; warehouse suspended. See the
[method, concurrency boundaries, and evidence](advanced-snowflake-tuning.md).
