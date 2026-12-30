// Reads FactSales through the native Snowflake connector.
// Text parameters supply the server, warehouse, and reporting role.
// FACT_SALES is the ordered detail; FACT_SALES_BASELINE supplies the comparison.
// The model controls the table's Import or DirectQuery storage mode.
let
    Source = Snowflake.Databases(SnowflakeServer, WarehouseName, [Role=RoleName]),
    Database = Source{[Name="RETAIL_ANALYTICS_LAB", Kind="Database"]}[Data],
    Schema = Database{[Name="ANALYTICS", Kind="Schema"]}[Data],
    Fact = Schema{[Name="FACT_SALES", Kind="Table"]}[Data]
in
    Fact
