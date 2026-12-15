param([ValidateSet('Download','Compare','Compress','Verify','ESPAssets','AnomalyV2','Review','Statistics')][string]$Stage='Compare')
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$python=Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
  python -m venv (Join-Path $root '.venv')
  & $python -m pip install -r (Join-Path $root 'requirements-lock.txt')
  if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
}
function Run-Script([string]$name) {
  & $python -u (Join-Path $root "scripts\$name")
  if ($LASTEXITCODE -ne 0) { throw "Stopped at $name" }
}
switch ($Stage) {
  'Download' { Run-Script 'download_dalton.py' }
  'Compare' { Run-Script 'prepare_experiment.py'; Run-Script 'train_forecast_candidates.py'; Run-Script 'train_anomaly_candidates.py'; Run-Script 'train_rca_candidates.py'; Write-Host 'Review reports/*_candidates.csv and *_selection.json before Compress.' }
  'Compress' { Run-Script 'compress_forecast_selected.py'; Run-Script 'compress_selected.py' }
  'Verify' { Run-Script 'generate_golden_rings.py'; Run-Script 'verify_features_c.py'; Run-Script 'export_esp_assets.py'; Run-Script 'verify_edge_bundle.py'; Run-Script 'verify_cloud_export.py'; Run-Script 'verify_alert_policy.py'; Run-Script 'verify_ai_levels.py' }
  'ESPAssets' { Run-Script 'export_esp_assets.py' }
  'AnomalyV2' { Run-Script 'diagnose_anomaly_quality.py'; Run-Script 'train_anomaly_v2.py'; Run-Script 'train_anomaly_v21.py'; Run-Script 'benchmark_anomaly_v2.py'; Run-Script 'verify_alert_policy.py'; Write-Host 'V2 models remain experimental. See reports/anomaly_v21/release_decision.json before changing active files.' }
  'Review' { Run-Script 'audit_anomaly_labels_v2.py'; Run-Script 'prepare_anomaly_review.py' }
  'Statistics' { Run-Script 'evaluate_anomaly_statistics.py'; Run-Script 'summarize_anomaly_bootstrap.py'; Run-Script 'prepare_continuous_anomaly_evaluation.py'; Run-Script 'evaluate_continuous_alarm_rates.py'; Run-Script 'verify_alert_policy.py'; Run-Script 'verify_ai_levels.py'; Run-Script 'build_anomaly_statistics_report.py' }
}
