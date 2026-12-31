# Ten-million-row scale and the path to low latency

The newer [100M performance showcase](100m-performance-showcase.md) extends this
work with a 101M current source, an external million-row delivery, and 120 native
Power BI query timings. This page records the earlier 10M experiment.

The Retail Analytics Studio now has **10,000,000 actual synthetic sales lines in
Snowflake**, with a matched SQL comparison of baseline detail, ordered detail,
and daily aggregates. This is an executed engineering demonstration. It is not
an SAP extraction, a production workload, or a real-time Power BI deployment.

The flagship **Retail Experiment Studio** remains a working native Power BI
report with eight what-if assumptions, a profit frontier, a clickable decision
surface, a contribution bridge, ranked stores, and independent A/B scenarios.
Its embedded snapshot still contains **2,880 monthly store aggregates derived
from the original one-million-row source**. It does not import ten million rows
or connect to the new scale schema. Opening and exploring it uses no Snowflake
warehouse compute.

## Executed scale validation

The separate `RETAIL_ANALYTICS_LAB.SCALE_10M` schema contains four dimensions,
baseline detail, a date/store-ordered detail copy, and daily store/department
aggregates. The original `ANALYTICS` source and report snapshots were preserved;
the original source's count, financial sums, units, and full-row fingerprint
were unchanged before and after the run.

| Observation | Measured value |
|---|---:|
| Synthetic sales lines | 10,000,000 |
| Five-line baskets | 2,000,000 |
| Stores / products / departments / days | 120 / 12,000 / 16 / 730 |
| Net sales | $265,337,159.70 |
| Cost amount | $184,974,911.56 |
| Units | 17,499,212 |
| Daily aggregate rows | 1,376,154 |
| Detail-to-aggregate row ratio | 7.267:1 |
| Validation checks | 18 passed; zero violations |
| Build and validation, client observed | 24.092 seconds |

The checks cover counts, uniqueness, referential integrity, financial
calculations, basket consistency, aggregate coverage and reconciliation, and
matching baseline/ordered full-row fingerprints. Fingerprints are practical
consistency checks, not a formal proof of row equality. The build duration
describes this run's generation and validation; it is not a baseline versus
optimized performance comparison. See [scale evidence](evidence/10m-scale.json).

## Measured SQL performance

Run on 2026-12-30 using Snowflake 10.44.109 and the same Gen1 X-Small single-cluster
warehouse. Four identical business workloads ran against three variants, with
one unmeasured warm-up for each combination followed by ten repetitions:
**120 timed queries plus 12 warm-ups**. Variant order rotated by repetition.
Persisted result reuse was disabled; warehouse data cache remained possible.
All measured ordered result fingerprints matched within each workload.

Client timings include SQL execution, network/connector overhead, and fetching
the complete result. They exclude result hashing. These are neither server-only
durations nor Power BI refresh/rendering times.

| Workload | Variant | Client median (ms) | Client p95 (ms) | Baseline median / variant median |
|---|---|---:|---:|---:|
| Week / store | Baseline | 168.43 | 257.29 | 1.00x |
| Week / store | Ordered | 145.29 | 312.24 | 1.16x |
| Week / store | Aggregate | 120.16 | 658.81 | 1.40x |
| Month / department | Baseline | 208.30 | 297.93 | 1.00x |
| Month / department | Ordered | 224.35 | 1,451.05 | 0.93x |
| Month / department | Aggregate | 222.28 | 778.45 | 0.94x |
| Quarter / region | Baseline | 278.26 | 705.90 | 1.00x |
| Quarter / region | Ordered | 352.23 | 411.94 | 0.79x |
| Quarter / region | Aggregate | 189.74 | 500.06 | 1.47x |
| Year over year | Baseline | 301.71 | 665.84 | 1.00x |
| Year over year | Ordered | 207.58 | 483.97 | 1.45x |
| Year over year | Aggregate | 143.53 | 482.17 | 2.10x |

The aggregate's year-over-year median was **52.4% lower** in this run. Results
are workload dependent: the month/department aggregate median was **6.7% higher**,
and the week/store and month/department aggregate tails were worse. Physical
ordering also failed to improve every workload. A smaller table is not a
universal latency improvement.

With ten samples, nearest-rank p95 is the maximum observation; treat these tail
values as exploratory. No cold-start or concurrency experiment was run. The
history collector requested partition/cache columns that this Information Schema
function does not expose, so no server-history rows were captured. Server time,
bytes scanned, partition pruning, and cache percentage remain unavailable. The
collector now requests supported fields for future runs; this measurement was
not rerun. [Sanitized evidence](evidence/10m-sql-benchmark.json) includes all
120 client samples and all 12 summary rows, with query identifiers removed.

## Credit controls and current state

The cumulative warehouse monitor stayed at **2 credits**, with NEVER reset,
80% notification, 90% suspend, and 100% immediate suspend. The warehouse retained
60-second auto-suspend and query acceleration disabled. No serverless ingestion,
automatic clustering, paid Power BI capacity, or larger warehouse was enabled.

The observed cumulative monitor reading moved from **0.13 to 0.15 credits**.
That is a 0.02-credit observed difference, not a final workload bill: reporting
can lag. The first immediate suspension poll did not confirm asynchronous
completion; a subsequent metadata-only check confirmed **SUSPENDED**, the
expected monitor assignment, and the unchanged two-credit quota. The runner now
polls for suspension completion. No further Snowflake workloads were run after
that verification. Storage continues to consume balance even with compute
suspended; warehouse resource monitors do not cap every account charge.

## Make Power BI fast and fresh

For the reported thirty-minute-load symptom, use the
[incident investigation runbook](performance-investigation.md) and its offline
interactive simulation. It turns this strategy into concrete capture steps,
falsifiable hypotheses, and a matched native validation procedure.

Treat four outcomes separately: source-to-visible freshness, interactive latency,
model refresh duration, and cold startup. Subsecond SQL cannot by itself prove
subsecond report interaction or real-time data visibility.

1. **Serve the right grain.** Import historical daily aggregates, keep SKU-level
   detail in DirectQuery, and use shared dimensions with appropriate Dual storage.
   Configure and prove aggregation mappings, filters, totals, and row-level
   security. Measure aggregation hits and detail fallback; these are not yet
   implemented or benchmarked in the native reports. See Microsoft's
   [aggregation guidance](https://learn.microsoft.com/en-us/power-bi/transform-model/aggregations-advanced).
2. **Refresh only changed history.** Use folded `RangeStart`/`RangeEnd` filters
   and incremental partitions. Reprocess a bounded overlap for late corrections;
   apply source keys, versions, and deletion handling to avoid duplicates or
   retained cancellations. A real-time DirectQuery partition requires supported
   Service licensing/capacity and a published refresh policy; Desktop alone is
   not that deployment. See
   [incremental refresh and real-time data](https://learn.microsoft.com/en-us/power-bi/connect-data/incremental-refresh-overview).
3. **Isolate a recent-data path.** Use an explicit watermark to separate closed
   imported history from a small recent DirectQuery slice. Prevent overlap and
   gaps, and prevent a stale imported aggregate from answering queries that must
   include new transactions. Track event time, ingestion time, and the published
   watermark; show the actual freshness timestamp in the report. Begin with
   bounded micro-batches. A production streaming option such as
   [Snowpipe Streaming](https://docs.snowflake.com/en/user-guide/snowpipe-streaming/data-load-snowpipe-streaming-overview)
   needs a separately reviewed cost and operations plan; it is not enabled here.
4. **Budget report work as carefully as warehouse work.** Profile the flagship's
   132 visible visuals, DAX, conditional formatting, and SVG-generating measures.
   Use [Performance Analyzer](https://learn.microsoft.com/en-us/power-bi/create-reports/performance-analyzer)
   to distinguish DAX, DirectQuery, display, and waiting. Tune expensive queries,
   reduce repeated calculations, and consider progressive navigation while
   preserving the design. Do not sum per-visual queued durations and call that
   page wall-clock latency.
5. **Choose refresh frequency with its deployment cost.** Automatic page refresh
   applies to supported DirectQuery scenarios. Published shared capacity has a
   30-minute minimum; shorter intervals depend on capacity and administrator
   settings. A public portfolio embed does not bypass those limits. A warm
   warehouse also trades lower resume latency for continuing compute cost. See
   [automatic page refresh](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-automatic-page-refresh).

Proposed next acceptance targets are warm interaction median below one second,
p95 below two seconds, and source-to-visible freshness p95 below 30 seconds for
a bounded recent-data demonstration on appropriate capacity. These are goals,
not achieved results or guarantees. Test the same report, filters, data, machine,
and warehouse before and after each change; record warm and cold results,
concurrency, refresh size/duration, aggregate routing, and credits separately.

## How close is this to SAP?

The data uses familiar retail analytics concepts: sales items, products, stores,
departments, quantities, prices, discounts, costs, and dates, with a conformed
star schema. That makes the analytical design transferable to SAP-sourced
reporting. It does **not** reproduce an SAP source schema, extraction interface,
document lifecycle, or enterprise master-data complexity.

To demonstrate SAP-like ingestion credibly, add document header/item keys,
material and plant/site identifiers, currency and unit conversions, pricing
conditions, returns and credit memos, cancellations, CDC operation/version,
and late corrections. Reconcile source documents to analytical totals. This
would strengthen the ingestion demonstration without claiming an SAP connection
that does not exist. SAP's
[billing analytics documentation](https://help.sap.com/docs/SAP_S4HANA_CLOUD/c0c54048d35849128be8e872df5bea6d/b9ce7242e18e413cb3672a6d6e956776.html)
provides business context; the studio data remains entirely synthetic.

## Reproduce deliberately

The new runner reuses the repository's deterministic SQL and creates missing
tables only inside `SCALE_10M`. It refuses unexpected tables in that schema,
validates existing tables rather than replacing them, verifies the original
one-million-row source, and suspends the warehouse in cleanup. The current
runner refuses a monitor quota greater than two credits. Existing local profiles
remain outside Git; credentials are prompted rather than written to source.

```powershell
# Optional cloud workload: review remaining credits before running.
.\.venv\Scripts\python.exe scripts/scale_studio.py --connection-name retail_lab --prompt-password --benchmark --reps 10

# Local-only verification; no Snowflake connection.
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Raw output defaults to ignored `.local/scale-10m/`. Keep connection identifiers,
query IDs, credentials, and unsanitized telemetry private. Reruns still consume
compute and storage; this command is documentation, not an automatic schedule.
