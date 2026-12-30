# Snowflake aggregate maintenance at ten million rows

**A full rebuild, a Stream-driven procedure, and a streamlined incremental
consumer now run against the same ten-million-row retail model.** The experiment
captures actual Query Profile operators, verifies the complete aggregate result,
and tests rollback and duplicate delivery. The original source and reports remain
unchanged.

## The result

Five measured batches followed one warm-up. Each batch corrected one item's
quantity, moved a five-item basket to another date/store, canceled five items,
and inserted five items. The fact count stayed at 10,000,000. Each journal
consumer received 22 signed before/after records.

| Final matched comparison | Client median | Minimum | Maximum |
|---|---:|---:|---:|
| Rebuild the complete daily aggregate | 2,551.119 ms | 2,512.164 ms | 2,606.662 ms |
| Append-only journal + multi-statement procedure | 3,302.799 ms | 2,808.305 ms | 4,519.527 ms |
| Append-only journal + affected-date lookup + atomic MERGE | 2,401.267 ms | 2,058.096 ms | 2,791.038 ms |

The direct consumer's median was **5.87% lower than the full rebuild**. Its range
overlapped the baseline and one measured batch was slower. This small warm run
does not support a promised latency improvement or a production percentile.

The clearest difference is the work performed:

| Profiled work | Full rebuild | Direct incremental consumer |
|---|---:|---:|
| Input rows to the rollup Aggregate operator | 10,000,000 | 22 |
| Median source/feed TableScan bytes | 110,660,096 | 11,776 |
| Aggregate maintenance | Rewrite the entire rollup | Change affected groups |

The feed scan reduction is **not total pipeline I/O**. The target MERGE still
reads and rewrites micro-partitions: its target TableScan read roughly 10.6–13.0 MB
in these measured samples and scanned two or three of four target partitions.
The source fixtures, journal construction, and correctness checks are outside
these maintenance timings. Their costs still matter to an end-to-end design.

[Inspect all selected samples and operator statistics](evidence/advanced-tuning.json).

## The engineering decisions

1. **Isolate the experiment with zero-copy clones.** Existing detail and daily
   aggregate tables seed separate tuning schemas without regenerating ten million
   rows. Subsequent DML and retained history consume storage; clones are not
   permanently free copies. The original source's count, sums, and row fingerprint
   were unchanged. See Snowflake's [clone behavior](https://docs.snowflake.com/en/sql-reference/sql/create-clone).
2. **Profile the first incremental attempt.** A standard Stream correctly
   exposed only 22 logical changes, yet its internal old/new comparison scanned
   millions of physical rows. Its separate exploratory run had a 4,620.649 ms
   incremental median versus 2,618.431 ms for full rebuilds. Adding a Stream alone
   did not improve this workload.
3. **Write a transactional change journal.** Fact changes and signed before/after
   images commit together. An append-only Stream reads the journal, avoiding the
   large old/new comparison on mutable detail. The source writer records a batch
   ledger in the same transaction and skips a repeated batch. This fixture uses
   one serialized writer; standard-table uniqueness declarations are not a
   multiwriter deduplication mechanism.
4. **Preserve financial and grouping semantics.** Deletes subtract old values;
   inserts add new values. A changed date/store subtracts from the old group and
   adds to the new group. A correction can have zero line-count change and nonzero
   monetary change, so the consumer retains it. Empty groups are removed.
5. **Keep the consumer atomic.** A failed or deliberately rolled-back transaction
   must preserve both aggregate state and pending changes. Separate consumers
   own independent Stream offsets. Snowflake advances a Stream offset when its
   consuming DML transaction commits, not when it is merely queried. See
   [Stream transaction semantics](https://docs.snowflake.com/en/user-guide/streams-intro).
6. **Remove avoidable orchestration.** The procedure reduced source work but
   retained staging, validation, and statement overhead. The final consumer groups
   signed changes directly inside MERGE and supplies affected dates to help prune
   the date-ordered target. Query Profile confirms actual target pruning; no paid
   automatic clustering or search optimization was enabled.

The journal/procedure exploratory phase is retained separately in the evidence.
Its medians are not pooled with the final matched experiment. The final comparison
puts full rebuild, procedure, and direct consumer on identical committed batches.

## What was checked

- Every warm-up and measured batch matched a full recomputation using two-way
  `MINUS` comparisons. Final aggregate keys were unique.
- Explicit rollback drills left the aggregate fingerprint unchanged and all
  22 Stream records pending for successful processing.
- Duplicate journal delivery was skipped. An empty retry changed zero target
  rows and left the aggregate unchanged.
- Twenty final data checks passed across the two tuning datasets: row counts,
  unique item IDs, dimension counts, referential integrity, financial arithmetic,
  five-item basket consistency, and aggregate grain.
- Both independent journal consumers finished with empty Streams. The final
  direct rollup represented 10,000,000 items in 1,376,152 groups with
  $265,336,949.14 net sales and $184,974,774.69 cost.
- All original ten-million-row source-preservation checks passed.

These rollups maintain additive measures. Weighted margin should be calculated
from summed sales and profit. Distinct basket counts, medians, and inventory
balances need their own grain and maintenance rules.

## Measurement and concurrency boundaries

All variants used the existing Gen1 X-Small single-cluster warehouse. Persisted
result reuse was disabled; warehouse data cache was allowed. Variant order
rotated. Timings include client/connector overhead and completing maintenance;
source/journal writes, full reconciliation, and profile collection are excluded.
The procedure includes an extra inline aggregate-state check. Direct and full
variants rely on validated input plus the external reconciliation.

The measured batch runner **serializes writes and consumers**. Its direct path
includes a date lookup followed by one autocommitted MERGE. For a concurrent
writer, that lookup and MERGE must share a transaction snapshot; otherwise new
dates could arrive between them. The reusable `apply_direct` defaults to an
explicit transaction around both statements. That default was smoke-tested on
an empty feed. Its latency and concurrent-ingestion behavior were not benchmarked.
Only the controlled runner explicitly opts into serialized mode.

Ten million narrow synthetic facts compress into about 110 MB of scanned detail
and nine partitions here. A hot full rebuild is already inexpensive. The results
show why a more elaborate pipeline can be slower and why logical row counts
must be checked against actual operator statistics. Profiles were captured with
[GET_QUERY_OPERATOR_STATS](https://docs.snowflake.com/en/sql-reference/functions/get_query_operator_stats).

The cumulative warehouse monitor rose from **0.24 to 0.38 credits** across these
experiments and final checks, an observed **0.14-credit increase**. The warehouse
was explicitly suspended; the two-credit quota and auto-suspend stayed enabled.
Rounded monitor readings can lag metering and exclude storage.

## Reproduce

The [10M source setup](scale-and-low-latency.md) and the existing connection profile
are prerequisites. Each setup refuses to overwrite an existing experiment.
The direct phase requires the completed journal phase. Run in a fresh account or
reviewed fresh studio environment; these commands do not silently reset the
published demonstration's state.

```powershell
# Offline financial/group-movement checks.
python -m unittest tests/test_advanced_tuning.py -v

# Bounded cloud runs; each explicitly suspends the dedicated warehouse.
python scripts/advanced_tuning.py --prompt-password
python scripts/journal_tuning.py --prompt-password
python scripts/direct_tuning.py --prompt-password
```

The core signed-delta SQL is in [11_incremental_rollup.sql](../sql/11_incremental_rollup.sql).
The [journal runner](../scripts/journal_tuning.py) builds the caller-rights SQL
procedure; the [direct runner](../scripts/direct_tuning.py) builds and measures
the MERGE consumer. All raw outputs default to local ignored storage.

This demonstrates Snowflake engineering and measured aggregate maintenance.
The [connected Power BI proof](ingestion-validation-plan.md) is separate. The
four original reports retain their snapshots. SAP extraction, scheduling,
production concurrency, Power BI aggregation routing, and a fix for an actual
thirty-minute dashboard remain additional work.
