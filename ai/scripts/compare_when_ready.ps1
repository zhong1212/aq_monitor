$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$python=Join-Path $root '.venv\Scripts\python.exe'
while (-not (Test-Path -LiteralPath (Join-Path $root 'data\dalton\data_summary.json'))) { Start-Sleep -Seconds 5 }
foreach ($script in @('prepare_experiment.py','train_forecast_candidates.py','train_anomaly_candidates.py','train_rca_candidates.py')) {
  Write-Output "START_STAGE $script $(Get-Date -Format o)"
  & $python -u (Join-Path $PSScriptRoot $script)
  if ($LASTEXITCODE -ne 0) { throw "Comparison stopped at $script" }
  Write-Output "DONE_STAGE $script $(Get-Date -Format o)"
}
Write-Output 'CANDIDATE_TABLES_READY. Review before running compression.'
