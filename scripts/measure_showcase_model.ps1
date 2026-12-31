# Measures native DAX over the same Store Operations model and Snowflake views.
param(
 [Parameter(Mandatory=$true)][ValidateRange(1,65535)][int]$Port,
 [ValidateSet('Inspect','Benchmark','Summary','Import','Current','Restore')][string]$Action='Inspect',
 [ValidateRange(10,20)][int]$Repetitions=10
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$out=Join-Path $root '.local/showcase-100m'
foreach($part in @('Core','Tabular','AdomdClient')){
 [void][Reflection.Assembly]::LoadFrom("C:\Program Files\DAX Studio\bin\Microsoft.AnalysisServices.$part.dll")
}
$server=New-Object Microsoft.AnalysisServices.Tabular.Server
$connection=New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$Port")
function Query-Table([string]$dax){
 $command=$connection.CreateCommand();$command.CommandText=$dax;$command.CommandTimeout=180
 try{
  $reader=$command.ExecuteReader();$rows=@()
  try{
   while($reader.Read()){
    $row=[ordered]@{}
    for($i=0;$i -lt $reader.FieldCount;$i++){
     $value=$reader.GetValue($i)
     $row[$reader.GetName($i)]=if($value -is [DBNull]){$null}else{$value}
    }
    $rows+=,[pscustomobject]$row
   }
  }finally{$reader.Close()}
  return ,$rows
 }finally{$command.Dispose()}
}
function Clear-ModelCache($database){
 $id=[Security.SecurityElement]::Escape($database.ID)
 $response=$server.Execute('<ClearCache xmlns="http://schemas.microsoft.com/analysisservices/2003/engine"><Object><DatabaseID>'+$id+'</DatabaseID></Object></ClearCache>')
 foreach($entry in $response){foreach($message in $entry.Messages){if($message -is [Microsoft.AnalysisServices.XmlaError]){throw 'Native cache clear failed.'}}}
}
try{
 $server.Connect("Data Source=localhost:$Port")
 if($server.Databases.Count -ne 1){throw 'Expected exactly one local model.'}
 $database=$server.Databases[0];$model=$database.Model
 if($model.Tables.Count -ne 3 -or $null -eq $model.Annotations['Retail100MShowcase']){throw 'Only an annotated three-table showcase model is supported.'}
 foreach($name in @('DimDate','DimStore','StoreMonthly')){
  $table=$model.Tables.Find($name)
  if($null -eq $table -or $table.Partitions.Count -ne 1){throw 'Unexpected showcase tables or partitions.'}
  $expression=$table.Partitions[0].Source.Expression
  if($expression -notmatch 'Snowflake.Databases' -or $expression -notmatch 'PERFORMANCE_100M' -or $expression -notmatch 'RETAIL_LAB_REPORTER' -or $expression -match 'Binary.Decompress|File.Contents|Web.Contents'){
   throw 'Unexpected source; local model mutation refused.'
  }
 }
 $variant=$model.Annotations['Retail100MShowcase'].Value
 if($Action -in @('Summary','Import','Current','Restore')){
  $backup=Join-Path $out ('before-native-'+$variant+'-'+[DateTime]::UtcNow.ToString('yyyyMMddHHmmss')+'.json')
  [Microsoft.AnalysisServices.Tabular.JsonSerializer]::SerializeDatabase($database)|Set-Content -LiteralPath $backup -Encoding UTF8
  $targetView=switch($Action){Summary{'REPORT_MONTHLY'} Import{'REPORT_MONTHLY'} Current{'REPORT_CURRENT_MONTHLY'} Restore{'REPORT_DETAIL'}}
  $targetMode=if($Action -in @('Import','Current')){[Microsoft.AnalysisServices.Tabular.ModeType]::Import}else{[Microsoft.AnalysisServices.Tabular.ModeType]::DirectQuery}
  $fact=$model.Tables['StoreMonthly'].Partitions[0]
  if($fact.Source.Expression -notmatch 'Name="REPORT_(?:DETAIL|MONTHLY|CURRENT_MONTHLY)"'){
   throw 'Only the measured detail and monthly views can be rebound.'
  }
  $fact.Source.Expression=[regex]::Replace($fact.Source.Expression,'Name="REPORT_(?:DETAIL|MONTHLY|CURRENT_MONTHLY)"','Name="'+$targetView+'"')
  foreach($table in $model.Tables){$table.Partitions[0].Mode=$targetMode}
  $model.DefaultMode=$targetMode
  $model.Annotations['Retail100MShowcase'].Value=switch($Action){Summary{'summary'} Import{'import'} Current{'current'} Restore{'detail'}}
  $timer=[Diagnostics.Stopwatch]::StartNew()
  $model.RequestRefresh([Microsoft.AnalysisServices.Tabular.RefreshType]::Full)
  $model.SaveChanges()|Out-Null;$timer.Stop()
  $variant=$model.Annotations['Retail100MShowcase'].Value
  @{variant=$variant;mode=$targetMode.ToString();nativeProcessingMs=$timer.Elapsed.TotalMilliseconds;observedAtUtc=[DateTime]::UtcNow.ToString('o')}|
   ConvertTo-Json|Set-Content -LiteralPath (Join-Path $out ('native-processing-'+$variant+'.json')) -Encoding UTF8
 }
 $connection.Open()
 $totals=Query-Table 'EVALUATE ROW("Lines",[Line Items],"Baskets",[Distinct Baskets],"NetSales",[Net Sales],"Cost",[Cost of Goods],"GrossProfit",[Gross Profit],"Units",[Units Sold],"ModelFactRows",COUNTROWS(StoreMonthly),"ModelDateRows",COUNTROWS(DimDate),"ModelStoreRows",COUNTROWS(DimStore))'
 $expectedPath=Join-Path $out 'build-summary.json'
 $expected=(Get-Content -LiteralPath $expectedPath -Raw|ConvertFrom-Json).sources.REPORT_DETAIL
 if($variant -eq 'current'){$expected=(Get-Content -LiteralPath (Join-Path $out 'ingestion-summary.json') -Raw|ConvertFrom-Json).after}
 $check=@{Lines='LINE_COUNT';Baskets='BASKETS';NetSales='NET_SALES';Cost='COST_AMOUNT';Units='QUANTITY'}
 foreach($key in $check.Keys){if([math]::Abs([double]$totals[0].("[$key]")-[double]$expected.($check[$key])) -gt .005){throw ('Native source reconciliation failed: '+$key)}}
 $result=@{variant=$variant;mode=$model.DefaultMode.ToString();tables=$model.Tables.Count;measures=$model.Tables['StoreMonthly'].Measures.Count;totals=$totals;reconciled=$true;observedAtUtc=[DateTime]::UtcNow.ToString('o')}
 if($Action -eq 'Benchmark'){
  $queries=[ordered]@{
   all_totals='EVALUATE ROW("Lines",[Line Items],"Sales",[Net Sales],"Profit",[Gross Profit],"Basket",[Average Basket Value])'
   year_region='EVALUATE SUMMARIZECOLUMNS(DimStore[REGION],TREATAS({2026},DimDate[CALENDAR_YEAR]),"Sales",[Net Sales],"Profit",[Gross Profit],"Margin",[Gross Margin %],"Basket",[Average Basket Value]) ORDER BY DimStore[REGION]'
   year_store='EVALUATE SUMMARIZECOLUMNS(DimStore[STORE_NAME],TREATAS({2026},DimDate[CALENDAR_YEAR]),"Sales",[Net Sales],"Profit",[Gross Profit],"Margin",[Gross Margin %],"Basket",[Average Basket Value]) ORDER BY DimStore[STORE_NAME]'
   store_decisions='EVALUATE ROW("ActiveStores",[Active Stores],"BelowChain",[Stores Below Chain Margin],"Top24Share",[Top 24 Store Sales Share %],"SalesYoY",CALCULATE([Sales YoY %],TREATAS({2026},DimDate[CALENDAR_YEAR])))'
  }
  $samples=@();$reference=@{}
  for($repeat=-1;$repeat -lt $Repetitions;$repeat++){
   foreach($name in $queries.Keys){
    Clear-ModelCache $database
    $watch=[Diagnostics.Stopwatch]::StartNew();$values=Query-Table $queries[$name];$watch.Stop()
    if($repeat -eq -1){$reference[$name]=$values}
    $samples+=@{repetition=$repeat;query=$name;clientMs=$watch.Elapsed.TotalMilliseconds;rows=$values.Count;values=$values}
   }
   Write-Output ('Native '+$variant+' repetition '+($repeat+1)+'/'+$Repetitions)
   $samples|ConvertTo-Json -Depth 12|Set-Content -LiteralPath (Join-Path $out ('native-'+$variant+'-samples.json')) -Encoding UTF8
  }
  $result['samples']=$samples
  $result['method']='Native ADOMD query round trips; local semantic cache cleared before each query; one warm-up and ten measured repetitions. Not page rendering.'
 }
 $result|ConvertTo-Json -Depth 14|Set-Content -LiteralPath (Join-Path $out ('native-'+$variant+'-'+$Action.ToLower()+'.json')) -Encoding UTF8
 @{variant=$variant;mode=$result.mode;reconciled=$result.reconciled;totals=$totals}|ConvertTo-Json -Depth 5
}catch{
 $_|Out-String|Set-Content -LiteralPath (Join-Path $out 'native-model-error-private.txt') -Encoding UTF8
 throw 'Native showcase action failed; private diagnostic saved under .local/showcase-100m.'
}finally{
 if($connection.State.ToString() -eq 'Open'){$connection.Close()}
 if($server.Connected){$server.Disconnect()}
}
