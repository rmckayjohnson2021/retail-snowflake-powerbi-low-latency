# Prepares the connected ingestion project's semantic model for Desktop.
param([Parameter(Mandatory=$true)][string]$ProjectPath)
$ErrorActionPreference='Stop'
# Converts a newly generated BIM model to TMDL with the installed DAX Studio
# TOM libraries, ready for Power BI Desktop to open.
$project=(Resolve-Path -LiteralPath $ProjectPath).Path
$model=Join-Path $project 'RetailIngestionProof.SemanticModel'
if(Test-Path -LiteralPath (Join-Path $model '.pbi')){throw 'Close Desktop and use a newly generated project; existing cache found.'}
if(Test-Path -LiteralPath (Join-Path $model 'definition')){throw 'TMDL already exists; conversion refused.'}
foreach($part in @('Core','Tabular')){[void][Reflection.Assembly]::LoadFrom("C:\Program Files\DAX Studio\bin\Microsoft.AnalysisServices.$part.dll")}
$source=Join-Path $model 'model.bim'
$database=[Microsoft.AnalysisServices.Tabular.JsonSerializer]::DeserializeDatabase([IO.File]::ReadAllText($source))
if($database.Model.Annotations['RetailIngestionProof'].Value -ne 'true' -or $database.Model.Tables.Count -ne 2){throw 'Unexpected model.'}
[Microsoft.AnalysisServices.Tabular.TmdlSerializer]::SerializeDatabaseToFolder($database,(Join-Path $model 'definition'))
$roundtrip=[Microsoft.AnalysisServices.Tabular.TmdlSerializer]::DeserializeDatabaseFromFolder((Join-Path $model 'definition'))
if($roundtrip.Model.Tables.Count -ne 2){throw 'TMDL round trip failed.'}
# The BIM source stays beside the project so Desktop sees only the TMDL definition.
Move-Item -LiteralPath $source -Destination (Join-Path $project 'model-source.bim')
Write-Output 'Validated two-table connected TMDL project.'
