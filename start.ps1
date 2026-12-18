# Starts the backend locally and opens the API docs page.
# Run from the project folder: .\start.ps1
$ErrorActionPreference = "Stop"
$backend = Join-Path $PSScriptRoot "backend"
$python = Join-Path $backend ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Write-Host "No virtual environment in backend\.venv. Create it first (see README > Setup)." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path (Join-Path $backend ".env"))) {
    Write-Host "backend\.env is missing. Copy .env.example to .env and fill in the values." -ForegroundColor Red
    exit 1
}

Write-Host "API:  http://127.0.0.1:8000"
Write-Host "Docs: http://127.0.0.1:8000/docs"
Write-Host "Demo logins: backend\.env.demo-accounts"
Write-Host "Press Ctrl+C to stop."

Start-Job { Start-Sleep 2; Start-Process "http://127.0.0.1:8000/docs" } | Out-Null
Push-Location $backend
try { & $python -m uvicorn app.main:app --reload }
finally { Pop-Location }
