# Investigating a Power BI report that takes thirty minutes to load

**Approach:** reproduce one user action, locate the delay across the full path,
change the dominant cause, and measure the same action again with equivalent
results. A bigger warehouse, an imported table, or a faster query is a candidate
intervention; the evidence determines which one addresses the incident.

This is an independent retail-studio exercise inspired by a reported symptom.
We have no production telemetry, source model, capacity configuration, or diagnosis.
The studio has **not** been observed taking thirty minutes to open. The existing
[10M-row SQL experiment](scale-and-low-latency.md) is measured evidence; the
incident examples below are explicitly simulated.

The separate [advanced Snowflake experiment](advanced-snowflake-tuning.md)
now provides measured aggregate-maintenance evidence: a full rebuild, a journal
procedure, and a streamlined incremental MERGE on 10M facts. It includes actual
operator profiles and exact result checks. Those SQL results are separate from
the fictional incident durations below and from native Power BI latency.

## Try the incident walkthrough

Open [the hosted interactive walkthrough](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/performance/)
or generate an offline copy with the command below. Both replay the same
explicitly fictional incident inputs.

Choose the operation and an intervention. Inspect the dependency timeline and
the critical path. All three starting scenarios have the same deliberately
chosen thirty-minute duration:

| Fictional incident | Evidence we would seek | Controlled intervention |
|---|---|---|
| Import **data refresh** | Large full-history extract, ineffective date pushdown, substantial local transforms | Fold date/column restrictions, reuse source transformations, refresh changed partitions |
| DirectQuery **page opening** | Repeated expensive source queries plus model/display work across visual waves | Tune the captured query; then verify eligible aggregate routing and the remaining page work |
| Import **page interaction** | No external source call; model evaluation or display dominates | Profile and simplify the expensive DAX/visual path; retain the same financial results |

The replay is dependency arithmetic, not a workload benchmark or a Power BI
scheduler emulator. Its wave/lane barriers are chosen assumptions, unrelated to
actual connection defaults. It does not execute slow SQL, throttle Desktop, or
wait thirty minutes. Candidate durations are chosen inputs too: the modeled
125-second refresh, 30-second aggregate page, and 45-second Import page are
**neither achieved results nor performance forecasts**.

In the DirectQuery fixture, 30 visual tasks total 90 minutes of work but overlap
into 30 minutes of elapsed time. Reducing each source call from 120 to 30 seconds
still leaves a modeled fifteen-minute page because other work remains. In the
Import fixture, a SQL-only change leaves elapsed time unchanged. Those examples
explain why we must trace the user experience and its dependencies.

Reproduce instantly, offline:

```powershell
.\.venv\Scripts\python.exe scripts/simulate_performance_incident.py
Start-Process .local/performance-incident/index.html

# Optional: choose a different local output folder.
.\.venv\Scripts\python.exe scripts/simulate_performance_incident.py --out .local/incident-preview
```

The input is [a labeled scenario fixture](scenarios/performance-incidents.json).
Generated JSON and HTML retain the simulation classification. Five offline tests
check dependency overlap, invalid graphs, input validation, and the scenario
conclusions. They do not validate actual Power BI performance.

## 1. Establish exactly what the user waits for

Sit with an affected user and reproduce one action. Record the report/page,
filters, security role, time in UTC, client, and whether it is Desktop, Service,
or an embed. Identify whether “dashboard” means a report page or pinned tiles.

| Meaning of “load” | Start → finish | Primary evidence |
|---|---|---|
| Data refresh | Refresh requested → model updated | Service refresh history; Power Query and source traces; partition/model size |
| Report opening | Navigation → required visuals ready and controls usable | Wall-clock recording, Performance Analyzer, browser/client and capacity evidence |
| Slicer interaction | User applies selection → affected visuals settle | Performance Analyzer and matching model/source queries |
| Stale values | Source event → visible updated result | Source, ingestion, model, and tile/report watermarks |
| PBIX startup | Open local file → usable report | File size, storage, memory, model startup and client resources |

Keep time to **first meaningful visual** separate from **fully interactive**.
Count errors, failed visuals, retries, and timeouts; a page with fast cards and
failed charts is not a successful load. A long refresh is not evidence that
every report interaction also takes that long. Pinned tiles introduce their own
refresh behavior. Microsoft documents a four-minute Service timeout per
DirectQuery query; investigate failures and multiple requests instead of assuming
one successful thirty-minute query. See [DirectQuery behavior](https://learn.microsoft.com/en-us/power-bi/connect-data/desktop-directquery-about).

Record the baseline before changing anything. Agree on the freshness needed for
each business decision: a historical financial overview and an intraday exception
monitor need different data paths.

## 2. Capture and correlate the full path

```mermaid
flowchart LR
    U[User action and wall clock] --> C[Browser or Desktop]
    C --> M[Semantic model and DAX]
    M --> I[Imported data]
    M --> N[Connector and network; gateway if used]
    N --> W[Snowflake queue, provision and execution]
    W --> R[Results returned]
    I --> V[Visual display]
    R --> V
    V --> F[Usable page and freshness watermark]
```

**Power BI:** On an isolated copy, open **Optimize → Performance Analyzer**,
start recording, reproduce one action, and export the trace. Inspect slow
visuals and copy their queries. DAX, DirectQuery, display, and Other durations
are diagnostic categories with nesting/waiting; do not add them across visuals
and call that page elapsed time. A high Other value is a clue to investigate,
not a diagnosis of gateway or DAX delay. See
[Performance Analyzer](https://learn.microsoft.com/en-us/power-bi/create-reports/performance-analyzer).

**Refresh path:** Use Query Diagnostics to inspect the actual source statements.
Check that the date restriction and needed column projection reach Snowflake.
An unavailable View Native Query menu alone is not conclusive; validate emitted
SQL and source activity. Separate preview/authoring evaluations from the full
refresh. See [folding diagnostics](https://learn.microsoft.com/en-us/power-query/query-diagnostics-folding).

**Snowflake:** Correlate the narrow UTC incident window, warehouse, role/session
where visible, and captured SQL shape with private query IDs. A separate worksheet
query tag does not automatically tag Power BI sessions. Split source waiting
into provision, overload, blocking, compilation, and execution. Use profiles to
investigate scans, join expansion, spills, and result volume.

Prepared [read-only SQL](../sql/10_performance_diagnostics.sql) separates recent
Information Schema history from enriched Account Usage metrics. It has not been
executed. Replace its UTC placeholders before use and obtain existing approved
monitoring access. Recent history is end-time bounded and capped; Account Usage
is start-time bounded and can lag up to 45 minutes. Missing or unauthorized
history is not proof that a source call never happened. Pruning/cache/spill
fields are selected only from the view that exposes them. See
[recent history](https://docs.snowflake.com/en/sql-reference/functions/query_history)
and [Account Usage fields and latency](https://docs.snowflake.com/en/sql-reference/account-usage/query_history).

**Environment:** Compare Desktop and Service with the same model, filters, and
identity. Inspect capacity pressure/throttling, refresh overlap, client CPU and
memory, and network/authentication/retry traces. Inspect a gateway only if this
deployment actually uses one. Follow Microsoft's
[report troubleshooting guidance](https://learn.microsoft.com/en-us/power-bi/guidance/report-performance-troubleshoot).

Keep raw traces and correlation IDs under ignored `.local/`. A
[blank capture worksheet](templates/performance-capture.csv) records repeatable
actions; copy it there before adding environment-specific information. Unknown
values stay blank, not zero. Publish sanitized summaries rather than raw traces.

## 3. Let the observed bottleneck choose the change

| Evidence | Hypothesis to test | First change | Proof required |
|---|---|---|---|
| Full history returned for a small refresh window | Filter/transform path does not push down | Apply half-open date filters and needed columns before local transforms; verify emitted SQL | Smaller returned volume, correct boundaries, equivalent totals |
| Every refresh rebuilds unchanged history | Full reload dominates | Incremental partitions with bounded correction overlap | Actual partitions processed, refresh duration, late-update/delete reconciliation |
| High scanned partitions for a selective predicate | Poor pruning or mismatched physical layout | Test direct date ranges and suitable source organization | Query Profile, fewer scanned partitions/bytes, equivalent results |
| Large join expansion or remote spill | Grain/key problem or expensive intermediate | Correct join grain/keys; pre-aggregate at the right grain | Explain/profile before and after; no lost or duplicated sales |
| Source overload queue dominates | Competing workloads or excessive request fan-out | Reduce duplicate requests and schedule competing work separately | Queue time and representative multi-user test improve |
| Provisioning delay dominates only on first use | Cold warehouse | Measure cold versus warm explicitly; review a limited warm-window option if needed | Resume delay and continuing credit tradeoff documented |
| Fast source queries, slow DAX | Model or measure evaluation | Simplify proven hotspots and relationships; avoid repeated high-cardinality iteration | Same DAX output and filters, lower measured evaluation time |
| Large display/Other time, fast queries | Visual density, client work, or waiting | Isolate expensive SVG/formatting/maps; reduce rendered detail or use drill navigation | Wall-clock and display measurements improve; decision functionality retained |
| Desktop works, Service is slow | Capacity, connection path, security, or concurrency | Compare the same action/identity and isolate the differing layer | Correlated traces; representative users still get correct secured results |

Raise compute or capacity only after identifying a resource bottleneck and
reviewing the cost. Changing connection concurrency can increase downstream
contention. Sorting data is not a guarantee of pruning, and clustering services
have maintenance costs. We enabled none for this exercise.

## 4. Apply the approach to our own reports

### Slow historical overview

Create separately named baseline and candidate copies; preserve all existing
reports. For the hypothetical connected baseline, capture the actual visual SQL
and model, not just a hand-written equivalent. Restrict the source projection
and filters to the required business grain. Reuse the existing
`SCALE_10M.AGG_SALES_DAILY` where day/store/department is sufficient, and retain
`FACT_SALES` for product detail. Do not answer SKU questions from a department
aggregate or average percentages instead of recomputing ratios of sums.

In a candidate composite model, define explicit aggregate mappings and suitable
shared dimensions. Prove an eligible overview hit and an ineligible product
drill fallback under the same security identity; merely importing a rollup does
not prove automatic routing. The new schema also needs reviewed read-only grants
before reporting use. See [user-defined aggregations](https://learn.microsoft.com/en-us/power-bi/transform-model/aggregations-advanced).

For a refresh problem, test a bounded date partition first. A source filter can
use `SALE_DATE >= start_date AND SALE_DATE < end_date`, with parameters and types
matching the source grain. For this DATE source, use day-aligned boundaries.
Configure `RangeStart`/`RangeEnd` and verify partition behavior after publication;
do not infer it from a quick Desktop preview. Handle late updates, deletions,
and canceled sales through an explicit correction policy. The first full load
and subsequent incremental loads are separate benchmarks. See
[incremental refresh](https://learn.microsoft.com/en-us/power-bi/connect-data/incremental-refresh-overview).

### Slow Experiment Studio interaction

The current flagship imports 2,880 monthly store aggregates derived from the
original one-million-row source. Normal scenario interactions do not call
Snowflake. Rebuilding the 10M source or resizing its warehouse would not address
a slow interaction in that model.

Profile the frontier, driver bridge, sensitivity cells, store ranking, repeated
measures, conditional formatting, and display work. It has 132 visible native
visuals, many of which are labels/buttons rather than source queries; do not
equate visual count with SQL count. Begin with one expensive visual in a copy.
Only simplify repeated calculations when the trace supports it. Preserve
assumptions, bookmarks, synchronized scope, live/A/B independence, and the
existing financial checks. If necessary, offer a concise overview with detailed
analysis on demand, then document that navigation change separately from a
same-page speed comparison. See the
[Power BI optimization guide](https://learn.microsoft.com/en-us/power-bi/guidance/power-bi-optimization).

### Fresh intraday data

Freshness is a separate acceptance test. A cached overview can be responsive and
stale. Record event, ingestion, model, and visible watermarks. If a recent
DirectQuery slice is needed, make history/hot boundaries nonoverlapping and stop
stale aggregates answering recent-data questions. Confirm supported licensing,
refresh behavior, and cost before deploying. This exercise implements no
streaming or real-time Service architecture.

## 5. Prove the improvement and prevent recurrence

Use the [capture worksheet](templates/performance-capture.csv) for a matched
native experiment. Hold data snapshot/watermark, filters, calculations, user
role, machine, capacity, source warehouse size, and report functionality fixed.
Record any deliberate design or freshness change rather than hiding it in a
performance percentage.

1. Record one isolated representative action per trace. Include initial page,
   an important slicer change, a product drill, and the flagship scenario change
   as separate tests where supported.
2. Warm up, then alternate baseline/candidate order. Start with at least ten
   repetitions per action for exploratory medians; with ten observations,
   nearest-rank p95 is the maximum. Use more samples for stable tails. Record
   timeouts and failures, not just successful fast runs.
3. Test cold startup separately. Distinguish persisted result reuse, warehouse
   data cache, and semantic-model/visual caching. Do not attribute a warm-cache
   benefit entirely to a schema change.
4. Verify financial totals and filter behavior across full, regional, store,
   date, and empty selections. Verify RLS per identity, aggregate hits, and
   detail fallback. A row-count reduction is not evidence of latency reduction.
5. Repeat with representative concurrent users and refresh overlap after an
   isolated test passes and a cloud budget is agreed. A single-user improvement
   can become source or capacity contention under load.
6. Record refresh duration, processed rows/partitions, model size, source query
   count, bytes/partitions when available, and cost separately. Compare equivalent
   freshness and functional scope. Preserve a rollback copy.

Proposed acceptance gates, to agree with the business: first meaningful overview
within three seconds; fully interactive overview p95 below five seconds; warm
routine interactions median below one second and p95 below two seconds. Refresh
and source-to-visible freshness need separately agreed SLAs. These are **targets**,
not measured studio outcomes or promises for any retailer.

| Measurement | Current evidence | Next native before/after result |
|---|---|---|
| Ten-million-row data correctness | 18 checks passed | Preserve under every source change |
| Warm year-over-year SQL client median | Baseline 301.71 ms; aggregate 143.53 ms | Recapture the real visual query if different |
| Other SQL workloads | Mixed results; all 120 samples published | Investigate the actual expensive workload |
| Page opening / interactions | Functional UI verified; no timing benchmark | Not yet measured |
| Refresh / incremental partitions | Imported snapshots work; live incremental policy not deployed | Not yet measured |
| Native aggregate routing / detail fallback | Proposed composite architecture | Not yet verified |
| End-to-end freshness / concurrency | Not benchmarked | Not yet measured |

Our existing SQL results show why matched measurement matters: the year-over-year
aggregate median improved 52.4%, while the month/department aggregate median was
6.7% slower. Those results cannot be extrapolated into a thirty-minute dashboard
fix. The outcome of this exercise is a runnable diagnostic walkthrough, prepared
capture tools, and a defensible plan for closing that native evidence gap.

For an employer discussion: **“I built a reproducible incident investigation for
the reported thirty-minute symptom, separating refresh, DirectQuery, model, and
display bottlenecks. The studio includes measured SQL comparisons and a concrete
native validation plan; I would use your traces to identify and prove the right
fix.”**
