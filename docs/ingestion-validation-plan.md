# Proving ingestion separately from report design

The studio executed Snowflake-side synthetic generation, transformations,
reconciliation, and matched SQL timings. Power BI models contain snapshots
derived from reconciled source exports. Native DAX, relationships, filters, and
scenario calculations were exercised in Desktop.

This demonstrates warehouse engineering, a reconciled export/snapshot handoff,
semantic modeling, and report behavior. It does not demonstrate external retail
or SAP ingestion, a repeatable live Snowflake connector refresh, scheduled Service
refresh, deployed incremental partitions, or source-to-visible freshness.

The screenshots' “offline Import” disclosure is accurate. Removing that label
would not close the ingestion gap; a separate captured data flow would.

## Next bounded demonstration

Preserve the working offline reports. Use a separately named connected copy and
a small isolated dataset, without changing the current warehouse or monitor.

1. **Establish a source contract.** Generate a small fictional sales file outside
   Snowflake, with stable item/document keys, quantities, monetary values,
   operation/version, event time, and a manifest containing row count, financial
   totals, and a checksum. This creates a genuine external ingestion boundary;
   it still does not represent an SAP connector.
2. **Land and load.** Use an approved local-file stage and explicit file format
   in a dedicated studio schema, then load into a raw table. Capture the actual
   load result, rejected records, counts, totals, and timestamps. Keep credentials
   and source account details out of published evidence.
3. **Transform idempotently.** Validate types and keys, quarantine invalid rows,
   and apply version-aware changes at item grain. Replay the same delivery and
   prove totals do not change. Apply a newer correction, a late record, and a
   cancellation/delete; reconcile the expected changes. Document conflict rules.
4. **Refresh Power BI from Snowflake.** Build an Import copy using the Snowflake
   connector with reviewed read-only access. Capture emitted SQL and confirm
   source navigation and folding. Remove embedded snapshot M from this connected
   copy, refresh, and reconcile rows and financial totals with Snowflake.
5. **Show a visible update.** Deliver a second bounded batch, apply it once, and
   refresh the connected model. Record event, source-ingestion, model-refresh,
   and visible-result times. Capture the changed KPI and its expected amount.
   Reopening an already populated PBIX is not an ingestion measurement.
6. **Add incremental behavior.** Verify half-open date boundaries and supported
   `RangeStart`/`RangeEnd` filtering. Reprocess an explicit correction overlap.
   If a Service refresh policy is deployed, prove which partitions actually
   refreshed. Desktop filtering alone does not establish Service partitioning.
7. **Measure the performance change.** Hold data, filters, identity, and business
   definitions fixed. Record initial load separately from incremental refresh,
   warm interactions separately from cold startup, and errors separately from
   successful timings. Test aggregate routing and detail fallback after the
   connected baseline is correct.

## Acceptance evidence

| Claim | Required proof |
|---|---|
| External-file ingestion works | Actual load history, manifest reconciliation, rejected-row handling |
| Updates are idempotent | Duplicate delivery changes no rows/totals; newer version changes only expected rows |
| Power BI loads from Snowflake | Captured connector refresh and emitted SQL, with source/model reconciliation |
| New data reaches a report | Known batch change appears in the expected KPI with timestamps |
| Incremental refresh works | Processed-partition evidence, boundary checks, late-change/delete reconciliation |
| Optimization helps | Matched native before/after timings with equivalent results and freshness |

Publish sanitized observations only after execution. Until then, these are
acceptance steps, not completed capabilities. The existing 10M SQL benchmark and
offline report checks remain valuable, separate evidence.
