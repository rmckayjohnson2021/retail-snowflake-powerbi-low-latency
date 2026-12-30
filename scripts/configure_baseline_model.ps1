# Configures a local Power BI source-comparison model and saves its prior metadata.
# Connector-derived types retain the Snowflake folding behavior checked in Desktop.
param(
    [Parameter(Mandatory = $true)][ValidateRange(1, 65535)][int]$Port,
    [string]$LibraryDirectory = 'C:\Program Files\DAX Studio\bin',
    [switch]$Apply
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
[void][Reflection.Assembly]::LoadFrom((Join-Path $LibraryDirectory 'Microsoft.AnalysisServices.Core.dll'))
[void][Reflection.Assembly]::LoadFrom((Join-Path $LibraryDirectory 'Microsoft.AnalysisServices.Tabular.dll'))
$server = New-Object Microsoft.AnalysisServices.Tabular.Server
try {
    $server.Connect("Data Source=localhost:$Port")
    if ($server.Databases.Count -ne 1) { throw 'Expected exactly one local Desktop model.' }
    $database = $server.Databases[0]
    $model = $database.Model
    $tableNames = [ordered]@{
        DIM_DATE = 'DimDate'; DIM_DEPARTMENT = 'DimDepartment'
        DIM_PRODUCT = 'DimProduct'; DIM_STORE = 'DimStore'
        FACT_SALES_BASELINE = 'FactSales'
    }
    if ($model.Tables.Count -ne 5) { throw 'Expected only the five baseline lab tables.' }
    foreach ($entry in $tableNames.GetEnumerator()) {
        $table = $model.Tables.Find($entry.Key)
        if ($null -eq $table) { $table = $model.Tables.Find($entry.Value) }
        if ($null -eq $table -or $table.Partitions.Count -ne 1) { throw 'Baseline table/partition mismatch.' }
        $partition = $table.Partitions[0]
        if ($partition.Mode.ToString() -ne 'DirectQuery') { throw 'All baseline partitions must use DirectQuery.' }
        $expression = $partition.Source.Expression
        if ($expression -notmatch 'RETAIL_ANALYTICS_LAB' -or
            $expression -notmatch 'Role\s*=\s*"RETAIL_LAB_REPORTER"') {
            throw 'Only the dedicated lab source with its reporting role is supported.'
        }
    }
    if (-not $Apply) {
        [PSCustomObject]@{Tables = $model.Tables.Count; DirectQueryOnly = $true; ReportingRoleVerified = $true; Applied = $false} | ConvertTo-Json
        return
    }

    # The local backup records the original model settings, including source identifiers.
    $backupDirectory = Join-Path $repoRoot '.local\powerbi\backups'
    New-Item -ItemType Directory -Path $backupDirectory -Force | Out-Null
    $backup = Join-Path $backupDirectory ('before-baseline-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.json')
    [Microsoft.AnalysisServices.Tabular.JsonSerializer]::SerializeDatabase($database) |
        Set-Content -LiteralPath $backup -Encoding UTF8

    foreach ($entry in $tableNames.GetEnumerator()) {
        $table = $model.Tables.Find($entry.Key)
        if ($null -ne $table) { $table.Name = $entry.Value }
    }
    $integerColumns = @('LINE_ID','BASKET_ID','STORE_KEY','DEPARTMENT_KEY','PRODUCT_KEY',
        'QUANTITY','PROMO_FLAG','LINE_COUNT','CALENDAR_YEAR','MONTH_NUMBER','ISO_DAY_OF_WEEK','COST_PERCENT')
    $moneyColumns = @('GROSS_SALES','DISCOUNT_AMOUNT','NET_SALES','COST_AMOUNT','PROMO_NET_SALES','BASE_PRICE')
    foreach ($table in $model.Tables) {
        foreach ($column in $table.Columns) {
            if ($integerColumns -contains $column.Name) {
                # Preserve connector types: changing only TOM types broke
                # Snowflake DirectQuery folding in the verified Desktop build.
                $column.FormatString = '#,0'
                if ($column.Name -match '_KEY$|_ID$|CALENDAR_YEAR|MONTH_NUMBER|ISO_DAY_OF_WEEK|PROMO_FLAG|COST_PERCENT') {
                    $column.SummarizeBy = [Microsoft.AnalysisServices.Tabular.AggregateFunction]::None
                }
            }
            if ($moneyColumns -contains $column.Name) {
                $column.FormatString = '$#,0.00;($#,0.00);$0.00'
            }
            if ($column.Name -match '_KEY$|_ID$' -or $table.Name -eq 'FactSales') { $column.IsHidden = $true }
            if ($column.Name -in @('SALE_DATE','MONTH_START')) { $column.FormatString = 'yyyy-MM-dd' }
        }
    }
    $date = $model.Tables['DimDate']
    $date.DataCategory = 'Time'
    $date.Columns['SALE_DATE'].IsKey = $true
    $model.Relationships.Clear()
    foreach ($item in @(@('DimDate','SALE_DATE'),@('DimStore','STORE_KEY'),
                        @('DimDepartment','DEPARTMENT_KEY'),@('DimProduct','PRODUCT_KEY'))) {
        $relationship = New-Object Microsoft.AnalysisServices.Tabular.SingleColumnRelationship
        $relationship.Name = 'FactSales_' + $item[0]
        $relationship.FromColumn = $model.Tables['FactSales'].Columns[$item[1]]
        $relationship.ToColumn = $model.Tables[$item[0]].Columns[$item[1]]
        $relationship.FromCardinality = [Microsoft.AnalysisServices.Tabular.RelationshipEndCardinality]::Many
        $relationship.ToCardinality = [Microsoft.AnalysisServices.Tabular.RelationshipEndCardinality]::One
        $relationship.CrossFilteringBehavior = [Microsoft.AnalysisServices.Tabular.CrossFilteringBehavior]::OneDirection
        $relationship.IsActive = $true
        $model.Relationships.Add($relationship)
    }
    $dax = Get-Content -LiteralPath (Join-Path $repoRoot 'powerbi\measures.dax') -Raw
    $dax = [regex]::Replace($dax, '(?m)^\s*//[^\r\n]*', '')
    foreach ($block in ($dax -split '\r?\n\s*\r?\n')) {
        if ($block.Trim() -eq '') { continue }
        if ($block.Trim() -notmatch '^(?<name>[^=\r\n]+?)\s*=\s*(?<expression>[\s\S]+)$') { throw 'Invalid measure definition.' }
        $name = $Matches.name.Trim()
        $expression = $Matches.expression.Trim()
        $measure = $model.Tables['FactSales'].Measures.Find($name)
        if ($null -eq $measure) {
            $measure = New-Object Microsoft.AnalysisServices.Tabular.Measure
            $measure.Name = $name
            $model.Tables['FactSales'].Measures.Add($measure)
        }
        $measure.Expression = $expression
        $measure.DisplayFolder = if ($name -match 'Promo|Discount') {'Promotion'} elseif ($name -match 'Year|YoY') {'Time intelligence'} else {'Retail KPIs'}
        $measure.FormatString = if ($name -like '*%') {'0.0%;(0.0%);0.0%'} elseif ($name -in @('Units Sold','Line Items','Distinct Baskets')) {'#,0'} else {'$#,0.00;($#,0.00);$0.00'}
    }
    $model.SaveChanges() | Out-Null
    [PSCustomObject]@{Tables = $model.Tables.Count; Relationships = $model.Relationships.Count;
        Measures = $model.Tables['FactSales'].Measures.Count; DirectQueryOnly = $true;
        ReportingRoleVerified = $true; Applied = $true} | ConvertTo-Json
}
finally { if ($server.Connected) { $server.Disconnect() } }
