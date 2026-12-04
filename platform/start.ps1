$ErrorActionPreference='Stop'
$env:AUTO_BP_PORT='8766'
Set-Location $PSScriptRoot
python stand.py serve
