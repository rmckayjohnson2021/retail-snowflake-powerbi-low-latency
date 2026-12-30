# Connected ingestion: executed proof and reproduction

**An external sales file now reaches a working Power BI report through Snowflake.**
Executed December 30, 2026, using a separate native Import report and a small
isolated dataset. The original four reports retain their offline snapshots.

![Actual Power BI Desktop report after the update](images/reports/connected-ingestion.jpg)

## What changed

| Observation | Initial delivery | Four-event update | Duplicate replay |
|---|---:|---:|---:|
| CSV events loaded | 100 | 4 | 4 |
| State rows inserted / updated | 100 / 0 | 2 / 2 | 0 / 0 |
| Active sales lines | 100 | 101 | 101 |
| Net sales | $6,050.00 | $6,313.00 | $6,313.00 |
| Gross profit | $2,420.00 | $2,525.20 | $2,525.20 |
| Units | 200 | 202 | 202 |
| Historical active lines | 50 | 50 | 50 |

The update corrected one sale by $100, canceled a $62 sale, and added sales of
$150 and $75: **+$263 net sales**. The canceled item retains a versioned tombstone,
so a stale delivery cannot resurrect it. The state table has 102 physical rows;
the reporting view exposes 101 active rows. Replay deliberately forces COPY to
load the same events again, exercising the merge rather than relying on file
load-history suppression.

The files contain only 104 distinct synthetic events, totaling about 6 KB.
This small fixture makes every financial change inspectable and keeps compute
cost low. The separate 10M-row SQL experiment addresses scale.

## Evidence from both systems

[Selected machine-readable evidence](evidence/connected-ingestion.json) includes
file checksums, load counts, merge results, financial totals, native DAX results,
table processing observations, and the three actual connector SELECT statements.

- The first Desktop refresh retrieved 50 historical and 50 recent rows.
- After the update, Desktop retrieved 51 recent rows. Its emitted SQL contained
  `SALE_DATE >= '2026-12-30'` and `SALE_DATE < '2026-12-31'` date predicates.
- History's engine processing value stayed at `2026-12-30T22:22:29.1066670`.
  Recent data advanced to `2026-12-30T22:24:35.7533330`. The engine exposes these
  as `DateTimeKind.Unspecified`; they are compared as returned, without a
  timezone conversion. Source query timestamps are normalized to UTC separately.
- Native DAX reconciled all seven captured measures with the expected source
  state. Source history fingerprints stayed unchanged across all deliveries.
- Duplicate replay changed zero state rows and left the target fingerprint
  unchanged. Power BI was already consistent with that unchanged target; an
  additional source refresh was unnecessary.

One useful failure emerged: TOM Full processing and Desktop's **Data** refresh
advanced processing timestamps while reusing stale mashup results. Neither
passed reconciliation. **RecentSales → Refresh → Schema and data** fetched the
new source state successfully. A newer processing clock alone is insufficient
evidence that new source data reached a report. The capture helper therefore
only inspects the model and checks exact expected values.

The initial ingestion watermark used session-local Snowflake NTZ time. The
delta writer was corrected to explicit UTC, and the published screenshot shows
that delta watermark. The baseline watermark is excluded from public evidence.
Manual delivery and refresh gaps make these observations unsuitable as an
automated source-to-visible latency benchmark.

## Cost

The existing Gen1 X-Small, single-cluster warehouse and cumulative two-credit
monitor were preserved. Monitor readings rose from **0.15 to 0.24 credits**, an
observed increase of **0.09 credits**, including ingestion, connector refreshes,
and query-history capture. The warehouse was explicitly suspended afterward.
These are rounded cumulative observations; metering can lag, and warehouse
monitor readings exclude storage. No warehouse enlargement or paid serverless
feature was needed.

## Reproduce in a local connected project

Prerequisites: the studio's existing Snowflake setup, named connection
`retail_lab`, Python dependencies, current Power BI Desktop with PBIP/PBIR
support, and the installed DAX Studio TOM/ADOMD libraries. The PowerShell helpers
use the default DAX Studio install path. The source runner grants schema usage
and SELECT on the current-sales view to the existing reporting role.

```powershell
# Local fixture and model checks: no cloud execution.
python -m unittest discover -s tests -v
python scripts/ingestion_proof.py files

# Each cloud phase uses the existing dedicated warehouse and suspends it.
python scripts/ingestion_proof.py baseline --prompt-password

# Supply your hostname and a fresh ignored local folder.
python scripts/connected_proof_report.py --server YOUR_ACCOUNT.snowflakecomputing.com --out .local/ingestion-proof/new-report
powershell -NoProfile -File scripts/prepare_ingestion_project.ps1 -ProjectPath .local/ingestion-proof/new-report
```

Open `RetailIngestionProof.pbip` from that folder, authenticate to Snowflake,
and choose Home → Refresh. Reconcile 100 rows, $6,050 sales, and $2,420 gross profit.
With the Desktop model's local analysis-services port, capture its actual state:

```powershell
# Replace 12345 with the port for this proof model, visible in DAX Studio.
powershell -NoProfile -File scripts/capture_ingestion_refresh.ps1 -Port 12345 -ExpectedPhase baseline -Label baseline
python scripts/ingestion_proof.py delta --prompt-password
```

In Desktop, right-click **RecentSales → Refresh → Schema and data**. Check
101 active rows, $6,313 sales, 51 recent rows, and version 2. Then inspect:

```powershell
powershell -NoProfile -File scripts/capture_ingestion_refresh.ps1 -Port 12345 -ExpectedPhase delta -Label delta-verified -PreviousCapture .local/ingestion-proof/baseline-native.json
python scripts/ingestion_proof.py replay --prompt-password
```

The capture reconciles seven measures and checks that history did not reprocess
while recent data did. Review warehouse state after Desktop refreshes; its
60-second auto-suspend remains enabled. The source runner explicitly suspends
after every cloud phase. Baseline refuses to reset an already advanced dataset;
repeated delta/replay deliveries preserve the established target state.

## What remains

This implements external synthetic CSV ingestion, a captured Snowflake-to-Power BI
refresh, a known incremental source update, selective Desktop processing, and an
idempotent replay. It demonstrates the mechanism at small scale.

Production work would add source-specific keys, currency and unit rules, durable
delivery orchestration, rejection quarantine, and operational monitoring. Here,
COPY aborts on malformed input and merge validation rejects conflicting payloads
at the same item/version. A quarantine workflow was not exercised.

SAP extraction, automated CDC, scheduled Service refresh, a deployed
`RangeStart`/`RangeEnd` incremental policy, aggregation routing, and matched native
refresh benchmarks remain additional work. This proof does not establish a fix
for a thirty-minute production dashboard or convert the four original reports
into live-connected models.
