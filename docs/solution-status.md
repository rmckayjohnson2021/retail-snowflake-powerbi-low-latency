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

The original schemas and four snapshot reports are preserved. The separate
connected Store Operations model now passed 120 native DAX timings, with the
local semantic cache cleared before each query. The store-decision median was
1,718.037 ms over detail DirectQuery, 1,046.490 ms over summary DirectQuery, and
13.938 ms over summary Import. All compared values matched. The four queries
improved approximately 40–123× from detail DirectQuery to summary Import. These
are ADOMD query round trips, not page-rendering timings; variant blocks ran in
fixed order.

Native processing of the current monthly source took 1.431 s in one observation.
Its values reconciled to 101M represented lines, 20.2M baskets, $2,691,171,518.30
sales, and $814,873,253.08 gross profit. The actual imported model contains 2,880
monthly facts, 730 dates, and 120 stores; source history confirms a 2,880-row current
fetch. The three-table saved cache is 297,572 bytes on disk, not a RAM measurement.
The connected copy saved and reopened correctly; its actual 2026-filter capture
is published. Observed monitor 0.95 credits; X-Small/suspended and inherited cache
setting restored. No Service-policy, automatic aggregation-routing, real-time
SLA, or end-to-end page-render result is claimed.
[Full method and selected evidence](100m-performance-showcase.md).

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
freshness remains a further measurement. The larger 100M experiment above now
adds native model-query comparisons and a current-source summary refresh.

No SAP extraction, deployed incremental Service policy, verified composite
aggregation routing, or native before/after page-rendering result is claimed.

An advanced Snowflake experiment now compares full 10M aggregate rebuilds,
standard Stream maintenance, an append-only journal procedure, and a streamlined
MERGE. In the final five matched batches, client medians were 2,551.119 ms full,
3,302.799 ms procedure, and 2,401.267 ms direct. The rollup operator processed 22
change records instead of 10M facts; actual source/feed scan medians were
110,660,096 and 11,776 bytes. Target I/O remains. Exact aggregate comparisons,
rollback/replay checks, and 20 final data checks passed. Observed monitor usage
rose from 0.24 to 0.38 credits; warehouse suspended. See the
[method, concurrency boundaries, and evidence](advanced-snowflake-tuning.md).
