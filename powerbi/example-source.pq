// Optional Advanced Editor example for FactSales.
// First create text parameters SnowflakeServer, WarehouseName and RoleName.
// Use Power BI's native Snowflake connector and set storage mode in the model.
// Baseline: change FACT_SALES to FACT_SALES_BASELINE.
let
    Source = Snowflake.Databases(SnowflakeServer, WarehouseName, [Role=RoleName]),
    Database = Source{[Name="RETAIL_ANALYTICS_LAB", Kind="Database"]}[Data],
    Schema = Database{[Name="ANALYTICS", Kind="Schema"]}[Data],
    Fact = Schema{[Name="FACT_SALES", Kind="Table"]}[Data]
in
    Fact
