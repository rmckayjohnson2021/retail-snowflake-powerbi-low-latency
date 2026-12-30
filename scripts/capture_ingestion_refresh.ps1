# Records actual Desktop values and partition processing observations after refresh.
# Expected totals distinguish a fresh source result from cached mashup data.
param(
 [Parameter(Mandatory=$true)][int]$Port,
 [ValidateSet('baseline','delta','replay')][string]$ExpectedPhase='delta',
 [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Label='snapshot',
 [string]$PreviousCapture
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$output=Join-Path $root '.local\ingestion-proof'
New-Item -ItemType Directory -Path $output -Force | Out-Null
foreach($part in @('Core','Tabular','AdomdClient')){[void][Reflection.Assembly]::LoadFrom("C:\Program Files\DAX Studio\bin\Microsoft.AnalysisServices.$part.dll")}
$server=New-Object Microsoft.AnalysisServices.Tabular.Server
$connection=New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$Port")
function Read-Times($model){
 $records=@()
 foreach($table in $model.Tables){if($table.Name -in @('HistorySales','RecentSales')){foreach($partition in $table.Partitions){$records+=@{table=$table.Name;partition=$partition.Name;refreshedAt=$partition.RefreshedTime.ToString('o');dateTimeKind=$partition.RefreshedTime.Kind.ToString();state=$partition.State.ToString()}}}}
 return $records
}
try{
 $server.Connect("Data Source=localhost:$Port")
 $model=$server.Databases[0].Model
 if($null -eq $model.Tables.Find('HistorySales') -or $null -eq $model.Tables.Find('RecentSales') -or $model.Annotations['RetailIngestionProof'].Value -ne 'true'){throw 'Unexpected model; refresh refused.'}
 foreach($table in $model.Tables){
  if($table.Name -notin @('HistorySales','RecentSales')){
   if(-not $table.IsHidden -or $table.Name -notmatch '^(LocalDateTable_|DateTableTemplate_)' -or @($table.Partitions|Where-Object {$_.Source.GetType().Name -ne 'CalculatedPartitionSource'}).Count){throw 'Unexpected additional table; refresh refused.'}
   continue
  }
  foreach($partition in $table.Partitions){if($partition.Mode.ToString() -ne 'Import' -or $partition.Source.Expression -notmatch 'INGESTION_PROOF' -or $partition.Source.Expression -notmatch 'Snowflake.Databases' -or $partition.Source.Expression -match 'Binary.Decompress|File.Contents|Web.Contents'){throw 'Only the connected proof model is supported.'}}
 }
 $before=Read-Times $model
 # Desktop can advance a processing timestamp while reusing cached mashup data.
 # The successful source test used Schema and data refresh; this capture checks
 # exact totals so a newer clock cannot conceal an unchanged snapshot.
 $record=@{kind='Actual local Power BI Import model';action='Inspect';expectedPhase=$ExpectedPhase;observedAtUtc=[DateTime]::UtcNow.ToString('o');before=$before}
 $server.Refresh()
 $model=$server.Databases[0].Model
 $record['after']=Read-Times $model
 $connection.Open()
 $command=$connection.CreateCommand()
 $command.CommandText='EVALUATE ROW("Rows",[Active Sales Lines],"NetSales",[Net Sales],"GrossProfit",[Gross Profit],"HistoryRows",[History Rows],"RecentRows",[Recent Rows],"LatestVersion",[Latest Source Version],"Units",[Units])'
 $command.CommandTimeout=60
 $reader=$command.ExecuteReader();if(-not $reader.Read()){throw 'No native result.'}
 $values=@{}
 for($i=0;$i -lt $reader.FieldCount;$i++){$values[$reader.GetName($i).Trim('[',']')]=$reader.GetValue($i)}
 $reader.Close();$command.Dispose();$record['values']=$values
 $expected=if($ExpectedPhase -eq 'baseline'){@{Rows=100;NetSales=6050;GrossProfit=2420;HistoryRows=50;RecentRows=50;LatestVersion=1;Units=200}}else{@{Rows=101;NetSales=6313;GrossProfit=2525.2;HistoryRows=50;RecentRows=51;LatestVersion=2;Units=202}}
 foreach($key in $expected.Keys){if([decimal]$values[$key] -ne [decimal]$expected[$key]){throw ('Native/source reconciliation failed: '+$key)}}
 $record['reconciled']=$true
 if($PreviousCapture){
  $previous=Get-Content -LiteralPath $PreviousCapture -Raw | ConvertFrom-Json
  $historyBefore=@($previous.after|Where-Object table -eq 'HistorySales')[0].refreshedAt
  $historyAfter=@($record['after']|Where-Object table -eq 'HistorySales')[0].refreshedAt
  if(-not $historyBefore -or $historyBefore -ne $historyAfter){throw 'History was reprocessed during selective refresh.'}
  $recentBefore=@($previous.after|Where-Object table -eq 'RecentSales')[0].refreshedAt
  $recentAfter=@($record['after']|Where-Object table -eq 'RecentSales')[0].refreshedAt
  if(-not $recentBefore -or $recentBefore -eq $recentAfter){throw 'Recent table has no newer processing observation.'}
  $record['historyRefreshTimeUnchanged']=$true
  $record['recentRefreshTimeChanged']=$true
 }
 $record|ConvertTo-Json -Depth 10|Set-Content -LiteralPath (Join-Path $output ($Label+'-native.json')) -Encoding UTF8
 $record|ConvertTo-Json -Depth 10
}catch{
 $_|Out-String|Set-Content -LiteralPath (Join-Path $output ($Label+'-native-error-private.txt')) -Encoding UTF8
 throw 'Native capture failed; private diagnostic saved under .local/ingestion-proof.'
}finally{
 if($connection.State.ToString() -eq 'Open'){$connection.Close()}
 if($server.Connected){$server.Disconnect()}
}
