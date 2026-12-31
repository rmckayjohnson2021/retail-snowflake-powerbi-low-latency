# Open the Power BI reports

The studio contains four editable native projects. Each project has a `.pbip`
file beside its `.Report` and `.SemanticModel` folders. Those folders belong
together; the PBIP file is the entry point rather than a complete report on its own.

The separate [100M connected comparison](../docs/100m-performance-showcase.md)
now also runs in Desktop: transaction DirectQuery, monthly DirectQuery, and
monthly Import were measured with matching values. Its current-source refresh
reconciled the external million-row delivery. The generator creates that
connection-specific copy locally; the four projects below remain portable
snapshots that open without a Snowflake account.

The matched store-decision query improved **123×**, from **1,718 ms baseline to
13.9 ms optimized**. Those are measured native model-query medians; the linked
comparison includes all four queries and their measurement conditions.

| Report | Open this project | Why use it? |
|---|---|---|
| Executive Retail Overview | [ExecutiveOverview.pbip](dashboards/executive-overview/ExecutiveOverview.pbip) | Find changes in sales, profit, and regional performance. |
| Store Operations | [StoreOperations.pbip](dashboards/store-operations/StoreOperations.pbip) | Compare stores, baskets, and margin with the chain. |
| Promotion & SKU Performance | [PromotionPerformance.pbip](dashboards/promotion-performance/PromotionPerformance.pbip) | Inspect promotional mix, discount costs, and products. |
| Retail Experiment Studio | [RetailExperimentStudio.pbip](reports/experiment-studio/RetailExperimentStudio.pbip) | Test assumptions, find break-even, and compare scenarios. |

## First open

1. Open a project in a current Power BI Desktop version that supports PBIP/PBIR.
2. Choose **Home → Refresh**. A fresh checkout has no cached model data, so the
   first refresh loads the embedded synthetic snapshot.
3. Use **View → Page view → Fit to page** to see the complete report canvas.
4. Save a working copy if you want to explore your own layout or measures.

These four refreshes reload their fixed snapshots. They require no Snowflake
account or gateway and do not ingest new source data. A separate
[connected proof](../docs/ingestion-validation-plan.md) demonstrates an actual
Snowflake refresh and a recent-only Desktop update.

## A quick check of the results

For the operational reports, select **2026**, all quarters, and the complete
store/region/department scope. Executive sales should be **$13,305,072.09** and
gross profit **$4,029,782.94**. Promotion sales should be **$2,633,279.53**.

For Experiment Studio, retain **2026 / Q4 / all regions and stores** and the
default assumptions. Projected sales are **$1,022,812.45** and incremental
contribution is **−$16,814.24**. The [Experiment Studio guide](reports/experiment-studio/README.md)
explains its controls and financial definitions. Buttons in Desktop edit mode
typically use Ctrl+click to run their action.

## Go deeper

- [Troubleshooting and optimization](../docs/troubleshooting/README.md)
- [Modeling and Snowflake refresh comparison](modeling-and-refresh.md)
- [Source model specification](model-spec.json)
- [Measures for the separate source comparison](measures.dax)
- [Native report screenshots and browser companion](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/)

The 10M-row SQL experiment is separate from these 1M-derived report snapshots.
Aggregation routing, Service incremental refresh, and native before/after
latency need their own connected-model measurements.
