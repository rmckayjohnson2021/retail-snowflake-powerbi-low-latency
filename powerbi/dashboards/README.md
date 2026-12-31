# Retail operations in Power BI

Three saved Power BI projects cover the day-to-day retail questions. Their
visuals, filters, and calculations run in Power BI Desktop against embedded
synthetic snapshots.

| Report | Project | Main use |
|---|---|---|
| Executive Retail Overview | [ExecutiveOverview.pbip](executive-overview/ExecutiveOverview.pbip) | Sales and profit trends, departments, and regions |
| Store Operations | [StoreOperations.pbip](store-operations/StoreOperations.pbip) | Store comparison, basket value, and margin |
| Promotion & SKU Performance | [PromotionPerformance.pbip](promotion-performance/PromotionPerformance.pbip) | Promotions, discounts, and product performance |

[First-open instructions and expected totals](../README.md) explain how to load
the snapshot and check the result. The fourth report is the
[Retail Experiment Studio](../reports/experiment-studio/README.md), which explores
proposed promotions rather than only historical performance.

## The performance engineering behind the reports

The studio extends report design into a measured engineering comparison. A
separate connected Store Operations model uses a **100-million-line Snowflake
baseline** to test how reporting grain and storage choice affect the same retail
questions. Its current source contains **101 million lines** after a verified
external delivery.

![Measured performance across Snowflake and the connected Power BI model](../../docs/images/performance/performance-results.png)

The store-decision query improved in two stages:

| Design | Median native query time | What changed |
|---|---:|---|
| Transaction detail through DirectQuery | 1,718.0 ms | Snowflake calculates the answer from sales lines. |
| Monthly summaries through DirectQuery | 1,046.5 ms | Snowflake serves reusable monthly store totals. |
| Monthly summaries imported into Power BI | **13.9 ms** | Repeated comparisons run against a focused local model. |

That is **123× faster**, or **99.2% less query wait**, on the matched
store-decision query. All four tested business questions improved by roughly
**40–123×**. Ten measured runs per variant and **20,724 returned-value and label
comparisons** verify the native comparison; the local semantic cache was cleared
before every query, with variants measured in sequential blocks.

Source-side changes also produced a **6.7× faster regional Snowflake query**
and approximately **94% fewer partitions read** in a representative monthly
detail scan. Prepared totals represent the 100M-line baseline in **2,880 monthly
store rows**, keeping common comparisons small while retaining source detail.

These are measured source and model queries, rather than complete page-load
timings. The three downloadable projects above retain their portable snapshots;
the connected benchmark is a separate generated copy of Store Operations.

[Follow the optimization and measurement method](../../docs/100m-performance-showcase.md)
· [Explore the reports and results online](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/)
· [Troubleshoot a slow report](../../docs/troubleshooting/README.md)
