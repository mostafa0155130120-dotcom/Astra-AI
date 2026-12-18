$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

if (-not (Test-Path -LiteralPath ".env")) {
    $envText = Get-Content -LiteralPath ".env.example" -Raw
    $secretBytes = New-Object byte[] 48
    $randomGenerator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $randomGenerator.GetBytes($secretBytes)
    $localSecret = [Convert]::ToBase64String($secretBytes)
    $envText = $envText.Replace("SECRET_KEY=replace-with-a-long-random-secret", "SECRET_KEY=$localSecret")
    [System.IO.File]::WriteAllText((Join-Path $PSScriptRoot ".env"), $envText, [System.Text.UTF8Encoding]::new($false))
    Write-Host "Created a local .env file with a random secret. No paid provider keys were added."
}

$npmCommand = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $npmCommand) { throw "Node.js and npm are required. Install Node.js 20 or newer, then run this file again." }

$pythonCandidates = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"),
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"),
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python314\python.exe")
)
$pythonExe = $pythonCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $pythonExe) {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand) { $pythonExe = $pythonCommand.Source }
}
if (-not $pythonExe) { throw "Python is required. Install Python 3.11 or newer, then run this file again." }

$backendPath = Join-Path $PSScriptRoot "backend"
$frontendPath = Join-Path $PSScriptRoot "frontend"
$venvPython = Join-Path $backendPath ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Host "Creating Astra's private Python environment."
    & $pythonExe -m venv (Join-Path $backendPath ".venv")
    if ($LASTEXITCODE -ne 0) { throw "Could not create Astra's Python environment." }
}

Write-Host "Preparing the free local Python and Node dependencies."
& $venvPython -m pip install -r (Join-Path $backendPath "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Could not install the backend dependencies. Check the Python and network setup." }

Push-Location frontend
try {
    npm install --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw "Could not install the frontend dependencies. Check the Node.js and network setup." }
} finally { Pop-Location }

$backendCommand = "`$Host.UI.RawUI.WindowTitle = 'Astra API'; Set-Location -LiteralPath '$backendPath'; & '$venvPython' -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
$frontendCommand = "`$Host.UI.RawUI.WindowTitle = 'Astra Web'; Set-Location -LiteralPath '$frontendPath'; npm.cmd run dev -- --hostname 127.0.0.1"

$backendProcess = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-Command", $backendCommand) -PassThru
Start-Sleep -Seconds 2
$frontendProcess = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-Command", $frontendCommand) -PassThru
$processInfo = @{
    backend = $backendProcess.Id
    frontend = $frontendProcess.Id
    workspace = $PSScriptRoot
}
$processInfo | ConvertTo-Json | Set-Content -LiteralPath ".astra-local-processes.json" -Encoding UTF8

Write-Host "Astra API and frontend are starting in two visible PowerShell windows."
Write-Host "Open http://localhost:3000 after the frontend reports Ready."
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Warning "Ollama is not installed. Install it and run 'ollama run qwen3.5:4b' for local agent responses; there is no paid fallback."
} else {
    Write-Host "If the model is not installed yet, run: ollama run qwen3.5:4b"
}
