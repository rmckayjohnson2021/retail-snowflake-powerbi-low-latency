# Power BI models and reports

[Explore the four reports](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/#native-reports)
or open the [final Experiment Studio project](reports/experiment-lab/README.md).

The native reports use imported snapshots derived from reconciled Snowflake
exports. They demonstrate model relationships, DAX, filter behavior, and report
interactions. They do not establish a repeatable live connector refresh.

The connected baseline and composite-model steps below describe how to build
and validate that next comparison. See the
[ingestion validation plan](../docs/ingestion-validation-plan.md) for its evidence.

## 1. Connect the baseline

1. Launch Power BI Desktop and disable auto date/time for the current file.
2. Home > Get data > Snowflake. Enter your Snowflake server hostname, warehouse `RETAIL_LAB_WH`, and the authorized lab role. Authenticate locally.
3. Select DirectQuery. In Navigator select `RETAIL_ANALYTICS_LAB.ANALYTICS` tables `DIM_DATE`, `DIM_STORE`, `DIM_DEPARTMENT`, `DIM_PRODUCT`, and `FACT_SALES_BASELINE`. Load them without nonfolding transformations.
4. Rename them `DimDate`, `DimStore`, `DimDepartment`, `DimProduct`, and `FactSales` exactly.
5. Use Model view to set four active 1:* single-direction relationships from the dimensions to the matching fact columns. Use uppercase keys as listed in [model-spec.json](model-spec.json). Remove unwanted auto-detected relationships, including any direct link between product and department.
6. Mark DimDate as the date table using SALE_DATE. Verify matching date-key types. Keep the connector's verified numeric types for this DirectQuery baseline: changing only TOM numeric types to Int64/Decimal broke live Snowflake folding, and restoring the connector types resolved it. Format monetary values to two decimal places and reconcile rounded financial results. A fixed-decimal or integer type conversion needs its own folding/correctness validation. Do not add fact calculated columns.
7. Add each measure in [measures.dax](measures.dax) individually, placing it on FactSales. Format currency, percentages and whole-number values appropriately. Hide technical keys and raw numeric columns from report consumers (not the measures). Import [retail-theme.json](retail-theme.json).
8. Build the report below and save locally. If enabled in your Power BI Desktop version, save in Power BI Project (.pbip) format to version-control the report and semantic model; keep credential/cache files out of Git.

## 2. Build the optimized model

Create a copy of the baseline report first. In Power Query, switch FactSales navigation from FACT_SALES_BASELINE to FACT_SALES; keep table name and columns unchanged. Confirm storage mode remains DirectQuery. Add AGG_SALES_DAILY from the same server, warehouse, role, and database; name it AggSalesDaily.

In Model view switch the four dimensions to **Dual** and AggSalesDaily to **Import**. This is a composite model. If a storage-mode change is not available in your Desktop version, build the model in a fresh report using the same sources and names. The detail table must remain DirectQuery.

Create the three additional active single-direction 1:* relationships from DimDate, DimStore and DimDepartment to AggSalesDaily. Do not relate AggSalesDaily to DimProduct.

Right-click AggSalesDaily > Manage aggregations. For each row configure:

| Aggregate column | Summarization | Detail table | Detail column |
|---|---|---|---|
| SALE_DATE | GroupBy | FactSales | SALE_DATE |
| STORE_KEY | GroupBy | FactSales | STORE_KEY |
| DEPARTMENT_KEY | GroupBy | FactSales | DEPARTMENT_KEY |
| QUANTITY | Sum | FactSales | QUANTITY |
| LINE_COUNT | Sum | FactSales | LINE_COUNT |
| GROSS_SALES | Sum | FactSales | GROSS_SALES |
| DISCOUNT_AMOUNT | Sum | FactSales | DISCOUNT_AMOUNT |
| NET_SALES | Sum | FactSales | NET_SALES |
| COST_AMOUNT | Sum | FactSales | COST_AMOUNT |
| PROMO_NET_SALES | Sum | FactSales | PROMO_NET_SALES |

Confirm that data types match the corresponding detail columns (whole number for keys/counts and fixed decimal or matching numeric type for money). Power BI may require an appropriate explicit conversion on the aggregate columns; verify precision and folding behavior. The table should be hidden after applying aggregation mappings. All measures continue to reference FactSales; the engine can transparently redirect compatible queries to imported data. AggSalesDaily is refreshed with the dimensions after every rebuild; don't present stale rollups as live detail.

## 3. Three report pages

Use the same visual types, columns, filters and format in both reports.

| Page | Visuals | Filters |
|---|---|---|
| Executive overview | Net Sales, Gross Profit, Gross Margin %, Units, Sales YoY % cards; monthly sales trend; region bar chart; department gross-profit bar chart | Year, Region, Department |
| Store operations | Store ranking; daily trend; region/store matrix with sales and margin | Date, Region, Store |
| Promotion and SKU detail | Promo Sales %, Discount %, promo trend and product top-10 sales table; optional distinct baskets | Month, Store, Department; product filter on detail visuals only |

Set dashboard date periods to 2026. Overview and store pages deliberately use only date/store/department grain and additive measures. Product detail and distinct baskets are intended to fall back to DirectQuery. Do not add product slicers to the aggregate-focused pages.

## 4. Demonstrate working aggregation and performance

- Run the two queries from [dax-query-validation.dax](dax-query-validation.dax) separately in DAX Query View; compare results across the files.
- Use View/Optimize > Performance Analyzer (location depends on Desktop version). Start recording and Refresh visuals; export the trace. Repeat identical page actions at least five times in each report with matching filters. Record visual display, DAX query and other durations; distinguish whole-page completion from sum of concurrent visual durations.
- Check the Snowflake query history at the corresponding timestamps. A successful aggregation hit should avoid returning to Snowflake for compatible queries, whereas a SKU-level query should use detail. Power BI's own caches can suppress source queries too: start fresh Desktop sessions, repeat with a new filter, and if available use DAX Studio Server Timings/aggregation rewrite events to confirm.
- Confirm report data totals against the Snowflake reconciliation output. Save trace exports and screenshots with account names and other identifiers removed. Only publish measured results.
- Record model size, import refresh time and the warehouse size alongside response times; fast interactive visuals should not conceal expensive refresh.

This demonstration has no RLS configuration. For a production extension, enforce region/store entitlements consistently across detail and aggregate paths and test both before publishing. Import mode does not automatically preserve dynamic source-user security.
