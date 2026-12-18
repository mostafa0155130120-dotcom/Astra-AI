$ErrorActionPreference = "Stop"

function Find-OllamaExecutable {
    $command = Get-Command ollama -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }

    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"),
        (Join-Path $env:LOCALAPPDATA "Ollama\ollama.exe"),
        (Join-Path $env:ProgramFiles "Ollama\ollama.exe")
    )
    return $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}

$ollamaExe = Find-OllamaExecutable
if (-not $ollamaExe) {
    Write-Host "Installing the free local Ollama runtime. This downloads software from ollama.com."
    try {
        $installerScript = Invoke-RestMethod -Uri "https://ollama.com/install.ps1"
        Invoke-Expression $installerScript
    } catch {
        Write-Warning "Ollama installation did not finish: $($_.Exception.Message). Astra will still start, but AI replies need Ollama."
        exit 0
    }
    $ollamaExe = Find-OllamaExecutable
}

if (-not $ollamaExe) {
    Write-Warning "Ollama is not available yet. Restart Astra after Ollama finishes installing."
    exit 0
}

# Keep inference local and prevent Ollama's optional cloud features from being used.
$env:OLLAMA_NO_CLOUD = "1"
$ollamaHost = "http://127.0.0.1:11434"
$tags = $null
try { $tags = Invoke-RestMethod -Uri "$ollamaHost/api/tags" -TimeoutSec 3 } catch { }

if (-not $tags) {
    Write-Host "Starting the local Ollama service."
    try { Start-Process -FilePath $ollamaExe -ArgumentList @("serve") -WindowStyle Hidden } catch { }
    for ($attempt = 0; $attempt -lt 45 -and -not $tags; $attempt++) {
        Start-Sleep -Seconds 1
        try { $tags = Invoke-RestMethod -Uri "$ollamaHost/api/tags" -TimeoutSec 2 } catch { }
    }
}

if (-not $tags) {
    Write-Warning "Ollama did not become ready. Astra will start; local AI replies will work once Ollama is available."
    exit 0
}

$model = "qwen3.5:4b"
$envFile = Join-Path $PSScriptRoot ".env"
if (Test-Path -LiteralPath $envFile) {
    $modelLine = Get-Content -LiteralPath $envFile | Where-Object { $_ -match '^OLLAMA_MODEL=' } | Select-Object -First 1
    if ($modelLine) {
        $configuredModel = ($modelLine -split "=", 2)[1].Trim()
        if ($configuredModel) { $model = $configuredModel }
    }
}

$installedModels = @($tags.models | ForEach-Object { $_.name })
if ($installedModels -notcontains $model) {
    Write-Host "Downloading the free local model $model (first setup only; several gigabytes)."
    & $ollamaExe pull $model
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "The model download did not finish. Rerun start-local.ps1 to resume setup."
    }
} else {
    Write-Host "Local model $model is ready."
}
