# Benchmark methodology and acceptance targets

## Warehouse experiment

Compare the exact same four SQL workloads against baseline detail, physically date/store-organized detail, and aggregated data. All use identical filters, joins, sums and sorts. The Python runner compares ordered result hashes before collecting timings and on every measured run; aggregate tables are separately reconciled at full grain. Treat failures as blockers.

1. Use an isolated lab account/warehouse. Start with a 100k-row baseline smoke test,
   then one million rows for the initial benchmark. Ten million is an optional
   extension; 100 million requires explicit approval and available credits.
   Validate each scale, preserve baseline evidence, and review actual consumption.
2. Keep warehouse size fixed and note account/cloud/region privately. Don't run unrelated workloads during testing. Document Snowflake version, size, row count, aggregate row count and run timestamp.
3. The runner disables persisted-query-result reuse but does **not** eliminate warehouse data cache. It warms each query/variant once and rotates variant order for each repetition. Record percentage scanned from cache. Do not call this cold benchmarking.
4. Run 10+ repetitions for exploratory p50 and nearest-rank p95. More runs are needed for a reliable tail estimate. Record individual query IDs, row counts, hashes, server elapsed and execution time, compilation time, scanned bytes and partitions, and cache percentage.
5. For a cold comparison, separately suspend and resume between samples using the same warehouse, and label both provisioning and cache effects; repeated resume has cost. Do not mix with the warm run.
6. Keep query-history results as evidence. Snowflake server time is not Power BI visual time; client time includes transfer and fetching. If Query History is unavailable, retain the client timing and label the missing telemetry.
7. Use Snowsight Query Profile to examine pruning, spills and expensive operators. Compare both costs of the optimization (initial sorted load, extra storage, rollup build) and savings. A sorted one-time load is not automatic clustering or a guarantee of retained order under future writes.
8. Publish a redacted summary only. Exact query IDs and query-history exports may identify your account internals; keep raw output private unless you review it.

## Proposed acceptance criteria (targets, not results)

| Metric | Goal |
|---|---|
| Generated detail | 1,000,000 rows for the initial benchmark; 100M is a separately approved stress test |
| Correctness | Zero violations; identical workload result hashes |
| Daily aggregate | At least 10x fewer rows than full detail at 100M |
| Selective date query | Fewer bytes/partitions scanned on ordered detail than baseline |
| Aggregate SQL | Lower median server duration and bytes scanned for eligible workloads |
| Power BI overview | Aim for under 2 seconds for median interactive view; report p95 and measured scope |
| SKU-level drill | Correct fallback to DirectQuery; record actual latency |
| Cost | Record aggregate refresh duration, warehouse size, credits if available |

At 100M, the theoretical maximum rollup cardinality is 730 × 120 × 16 = 1,401,600 rows, so the aggregate should be at least 71x smaller if all 100M facts are present. At 100k, the rollup will not necessarily be 10x smaller. Cardinality reduction does not mean the same speedup. There are no timing guarantees.

## Reporting template

Fill in measured values only. Compare baseline to ordered detail, and independently baseline to rollup. Speedup = baseline p50 / candidate p50. Bytes reduction = 1 - candidate scanned bytes / baseline scanned bytes.

| Workload | Variant | Rows | p50 (server ms) | p95 (client ms) | Median bytes scanned | Median partitions scanned | Cache % |
|---|---|---|---|---|---|---|---|
| week_store | baseline | — | — | — | — | — | — |
| week_store | ordered | — | — | — | — | — | — |
| week_store | aggregate | — | — | — | — | — | — |

Repeat for month_department, quarter_region and year_over_year.

## Power BI experiment

For an incident-driven investigation, follow the
[thirty-minute-load runbook](performance-investigation.md). It distinguishes
refresh, page opening, interaction, and freshness, and provides a blank capture
worksheet and prepared source diagnostics. Its replayed incident durations are
explicitly simulated and must never be included as measured benchmark results.

Use the instructions in `powerbi/README.md`. Measure independently:
- DirectQuery baseline (unorganized detail).
- DirectQuery ordered detail (optional intermediate copy).
- Composite model (ordered DirectQuery + imported daily aggregate + dual dimensions).

For each record the page, filter state, visual count, refresh timing, per-visual DAX duration and display duration, total measured interaction time and whether Snowflake received a detail query. Report aggregate refresh size and duration separately. Browser/network/cloud capacity and Power BI Desktop hardware are confounders.

## Official references

- [Snowflake GENERATOR](https://docs.snowflake.com/en/sql-reference/functions/generator)
- [Micro-partitions and data clustering](https://docs.snowflake.com/en/user-guide/tables-clustering-micropartitions)
- [Persisted query results](https://docs.snowflake.com/en/user-guide/querying-persisted-results)
- [Query History](https://docs.snowflake.com/en/user-guide/ui-snowsight-activity)
- [Microsoft Snowflake connector](https://learn.microsoft.com/en-us/power-bi/connect-data/desktop-connect-snowflake)
- [Power BI user-defined aggregations](https://learn.microsoft.com/en-us/power-bi/transform-model/aggregations-advanced)
- [Composite model guidance](https://learn.microsoft.com/en-us/power-bi/guidance/composite-model-guidance)
