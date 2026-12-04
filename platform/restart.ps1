[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$port = 8766
$url = "http://127.0.0.1:$port/api/state"
$listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
$python = (Get-Command python -CommandType Application | Select-Object -First 1).Source
if ($listener) {
    $server = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    $state = Invoke-RestMethod $url -TimeoutSec 10
    if ($server.Name -ne 'python.exe' -or $server.CommandLine -notmatch '(?:^|[\\/\s"])stand\.py"?\s+serve\s*$' -or !$state.runs) {
        throw 'Порт 8766 занят другим приложением.'
    }
    foreach ($run in $state.runs.PSObject.Properties.Value) {
        if ($run.tasks | Where-Object { $_.status -in 'active','ready' }) {
            throw 'В графе есть работающие или готовые к запуску этапы. Дождись их завершения.'
        }
    }
    $python = $server.ExecutablePath
    $process = Get-Process -Id $server.ProcessId
    Stop-Process -InputObject $process -ErrorAction Stop
    $process.WaitForExit(10000) | Out-Null
}
$env:AUTO_BP_PORT = [string]$port
Remove-Item Env:CODEX_WINDOWS_REGISTERED_CORE -ErrorAction SilentlyContinue
$newServer = Start-Process -FilePath $python -ArgumentList 'stand.py','serve' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $PSScriptRoot 'server.stdout.log') -RedirectStandardError (Join-Path $PSScriptRoot 'server.stderr.log')
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    if ($newServer.HasExited) { throw 'Стенд завершился при запуске. Подробности в platform/server.stderr.log.' }
    try { $state = Invoke-RestMethod $url -TimeoutSec 2 } catch { Start-Sleep -Milliseconds 500; continue }
    Write-Output "Auto BP запущен: http://127.0.0.1:$port/"
    return
}
throw 'Стенд не ответил на проверку запуска.'
