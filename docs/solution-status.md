# Implemented work and the next proof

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

The next proof is a repeatable external-source load and a captured Snowflake
connector refresh into Power BI, including a known incremental update and
source-to-visible timings. See the [acceptance plan](ingestion-validation-plan.md).

No SAP extraction, deployed incremental Service policy, verified composite
aggregation routing, or native before/after latency result is claimed.
