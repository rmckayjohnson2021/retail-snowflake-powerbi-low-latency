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
13.9 ms optimized**—a **99.2% reduction in query wait**. Across all four tested
business questions, the measured improvement ranged from approximately **40×
to 123×**.

![Measured native Power BI and Snowflake improvements over the 100M-line baseline](../docs/images/performance/performance-results.png)

## What made it faster?

The comparison first moves repeated calculations into **monthly Snowflake
summaries**, then imports those summaries into a **focused Power BI model**.
The underlying business calculations stay equivalent through each change.

| Business question | Detail DirectQuery | Summary DirectQuery | Imported summary | Speedup |
|---|---:|---:|---:|---:|
| Chain totals | 292.7 ms | 192.0 ms | **7.4 ms** | **40×** |
| Regional performance by year | 533.4 ms | 292.5 ms | **7.4 ms** | **72×** |
| Store performance by year | 540.3 ms | 323.9 ms | **11.3 ms** | **48×** |
| Store-decision comparison | 1,718.0 ms | 1,046.5 ms | **13.9 ms** | **123×** |

These are native model-query medians from ten measured runs per query and
variant, rounded for display. Ratios use unrounded values. The local semantic
cache was cleared before every query; variants ran in sequential blocks.
All **20,724 returned-value and label comparisons** matched. Page rendering is
a separate measurement.

The same engineering work improved the broad regional Snowflake query **6.7×**
and reduced a representative monthly detail scan from **64 partitions to 4**.
The imported model uses **2,880 monthly facts**, plus calendar and store tables;
full transaction history remains in Snowflake. The
[performance walkthrough](../docs/100m-performance-showcase.md) explains the
source measurements, native refresh, and reporting-grain tradeoffs.

## Choose a report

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

The four portable projects use snapshots derived from the original 1M source.
The separate connected comparison has measured native query medians and a
reconciled refresh representing 101M current sales lines. Earlier 10M SQL
experiments remain documented separately. Automatic composite aggregation
routing, Service incremental refresh, page rendering, and production concurrency
remain additional validation work.
