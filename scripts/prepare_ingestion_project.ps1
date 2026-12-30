param([Parameter(Mandatory=$true)][string]$ProjectPath)
$ErrorActionPreference='Stop'
# Power BI Desktop and the existing DAX Studio TOM libraries are prerequisites.
# Run once on a newly generated project before opening it in Desktop.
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
# Retain the source outside the SemanticModel folder: Desktop must see one format.
Move-Item -LiteralPath $source -Destination (Join-Path $project 'model-source.bim')
Write-Output 'Validated two-table connected TMDL project.'
