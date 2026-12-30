# Project engineering standards

## Purpose and scope

Implement the independent synthetic retail analytics studio described in
`README.md`. The extended local brief is not part of the public checkout. Do not imply access to an employer's systems, company sponsorship,
or use of real customer data. Preserve working code and user-authored files.

## Safety and cost

- Keep credentials, account identifiers, private keys, connection files, local
  caches, raw datasets, and unsanitized telemetry out of Git and public artifacts.
- Use local credentials or environment variables. Never print secret values.
- Restrict Snowflake mutations to `RETAIL_ANALYTICS_LAB` and the dedicated
  `RETAIL_LAB_WH` warehouse; explicitly review any account-level administration.
- Target Azure, Standard Edition, Gen1 X-Small where available, auto-resume, and
  60-second auto-suspend. Verify actual configuration before executing workloads.
- The user has selected the AWS Enterprise trial for the current setup. Retain
  Gen1 X-Small and the verified cumulative 2-credit laboratory monitor; preserve
  the trial balance and require approval before increasing the quota or compute.
- Do not enable chargeable serverless features, enlarge warehouses, create paid
  infrastructure, or exceed an agreed credit budget without user approval.
- Start at 100,000 sales records, reconcile, then progress to one million.
  The 100-million-record stress test requires explicit approval.
- Do not deploy to the user's production website without approval of the
  completed demonstration.

## Implementation

### Current owner-authorized showcase

The owner approved 100-million-row generation, model enhancements, and additional
credits on December 30, 2026. The isolated PERFORMANCE_100M experiment may use
Gen1 Medium with up to ten additional credits. Its cumulative monitor ceiling is
twelve credits, preserving prior consumption and the existing stop thresholds.
This is the approved exception to the earlier X-Small/two-credit baseline.
Restore X-Small and suspend after source phases; preserve the earlier datasets.
The website publication and GitHub updates remain owner-authorized. Public
results must distinguish SQL, ingestion, native queries, and page rendering.

- Audit before changing implementation. Track work in `docs/IMPLEMENTATION_PLAN.md`.
- Use deterministic generation, explicit financial definitions, decimal-safe
  monetary calculations, referential integrity, and idempotent processing.
- Use Bronze, Silver, and Gold layers without unnecessary physical duplication.
- Make dependencies reproducible and verify supported Python versions before
  selecting an interpreter or installing the Snowflake connector.
- Implement account-compatible authentication; do not assume browser SSO works.
- Establish a least-privilege read-only reporting role.

## Evidence and validation

- Capture a functioning baseline before applying optimizations. Keep baseline
  and optimized datasets, filters, business definitions, and warehouse size equal.
- Distinguish result-cache behavior, warehouse-cache state, compilation, and
  execution. Record repetitions and the exact measurement procedure.
- Prove business-result equivalence and aggregation routing.
- Never invent timings, credit consumption, query profiles, or successful runs.
  Label targets, measurements, unexecuted checks, and limitations separately.
- Keep offline tests separate from live Snowflake checks and manual Power BI
  validation. Use meaningful checks for reproducibility, schema, relationships,
  financial correctness, reconciliation, idempotency, equivalence, and exports.
- Only describe PBIP/PBIR/TMDL/PBIX artifacts as functional after they open and
  operate correctly in Power BI Desktop.
- Review and sanitize evidence before committing. Use meaningful incremental
  commits, and do not publish private configuration or raw telemetry.

## Current repository state

See `docs/solution-status.md` for observed capabilities and implementation gaps. Update that status
when new evidence supersedes its findings; do not treat planned work as complete.
