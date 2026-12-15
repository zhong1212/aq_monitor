$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
& (Join-Path $root '.venv\Scripts\python.exe') (Join-Path $root 'scripts\build_esp_project.py')
if ($LASTEXITCODE -ne 0) { throw 'ESP build failed; see AI_E9/logs/firmware_build.log' }
