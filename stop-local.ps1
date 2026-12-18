$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$statePath = Join-Path $PSScriptRoot ".astra-local-processes.json"
if (Test-Path -LiteralPath $statePath) {
    $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    foreach ($processId in @($state.backend, $state.frontend)) {
        if (-not $processId) { continue }
        $process = Get-CimInstance Win32_Process -Filter "ProcessId = $processId" -ErrorAction SilentlyContinue
        if ($process -and $process.CommandLine -like "*$PSScriptRoot*") {
            & taskkill.exe /PID $processId /T /F | Out-Null
        }
    }
    Remove-Item -LiteralPath $statePath -Force
}

if ((Get-Command docker -ErrorAction SilentlyContinue) -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot "docker-compose.yml"))) {
    docker compose down
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "Stopped Astra local processes. Your workspace and local database files were kept."
