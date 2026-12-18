# Starts the backend and the frontend locally and opens the website.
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

Write-Host "Site: http://127.0.0.1:5500"
Write-Host "API:  http://127.0.0.1:8000"
Write-Host "Docs: http://127.0.0.1:8000/docs"
Write-Host "Demo logins: backend\.env.demo-accounts"
Write-Host "Press Ctrl+C to stop."

Start-Job { Start-Sleep 2; Start-Process "http://127.0.0.1:5500" } | Out-Null
$site = Start-Process $python -ArgumentList '-m', 'http.server', '5500', '--bind', '127.0.0.1', '--directory', "`"$(Join-Path $PSScriptRoot 'frontend')`"" -PassThru -WindowStyle Hidden
Push-Location $backend
try { & $python -m uvicorn app.main:app --reload }
finally {
    Pop-Location
    Stop-Process -Id $site.Id -ErrorAction SilentlyContinue
}
