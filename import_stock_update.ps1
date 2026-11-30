param(
  [Parameter(Position=0)]
  [string]$StockFile
)

$ErrorActionPreference = 'Stop'
$invokeArgs = @('-X', 'utf8', (Join-Path $PSScriptRoot 'import_stock_update.py'))
if ($StockFile) { $invokeArgs += $StockFile }
& python @invokeArgs
if ($LASTEXITCODE -ne 0) { throw 'WMS stock import failed.' }
