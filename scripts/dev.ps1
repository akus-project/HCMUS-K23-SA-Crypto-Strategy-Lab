param(
    [switch]$SkipBootstrap
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$EnvFile = Join-Path $RepoRoot ".env"
$BackendDir = Join-Path $RepoRoot "backend"
$WebDir = Join-Path $RepoRoot "web"
$VenvActivate = Join-Path $BackendDir ".venv\Scripts\Activate.ps1"

if (-not (Test-Path $EnvFile)) {
    Write-Error "Missing .env at '$EnvFile'. Copy .env.example to .env and run make setup first."
    exit 1
}

if (-not (Test-Path $VenvActivate)) {
    Write-Error "Missing Python virtualenv at '$VenvActivate'. Create backend\.venv first."
    exit 1
}

Push-Location $RepoRoot
try {
    if ($SkipBootstrap) {
        Write-Host "Starting PostgreSQL (db)..." -ForegroundColor Cyan
        docker compose up -d db
    } else {
        Write-Host "Starting PostgreSQL (db + db-bootstrap)..." -ForegroundColor Cyan
        docker compose up -d db db-bootstrap
    }
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
} finally {
    Pop-Location
}

$LoadEnvSnippet = @"
Get-Content '$EnvFile' | ForEach-Object {
    if (`$_ -match '^\s*([^#][^=]+)=(.*)$') {
        [Environment]::SetEnvironmentVariable(`$matches[1].Trim(), `$matches[2].Trim(), 'Process')
    }
}
`$env:DATABASE_URL = "postgresql://lab_api:`$(`$env:DB_API_PASSWORD)@127.0.0.1:55432/crypto_strategy_lab"
`$env:LAB_WORKLOAD_ROLE = 'api'
"@

$ApiCommand = @"
`$Host.UI.RawUI.WindowTitle = 'Crypto Strategy Lab - API'
Set-Location '$BackendDir'
. '$VenvActivate'
$LoadEnvSnippet
python -c "import asyncio, uvicorn; asyncio.run(uvicorn.Server(uvicorn.Config('lab.api:app', host='127.0.0.1', port=8000)).serve(), loop_factory=asyncio.SelectorEventLoop)"
"@

$WorkerCommand = @"
`$Host.UI.RawUI.WindowTitle = 'Crypto Strategy Lab - Worker'
Set-Location '$BackendDir'
. '$VenvActivate'
$LoadEnvSnippet
`$env:DATABASE_URL = "postgresql://lab_search:`$(`$env:DB_SEARCH_PASSWORD)@127.0.0.1:55432/crypto_strategy_lab"
`$env:LAB_WORKLOAD_ROLE = 'search'
`$env:NEWS_COLLECTOR_ENABLED = '1'
python -m lab.worker
"@

$WebCommand = @"
`$Host.UI.RawUI.WindowTitle = 'Crypto Strategy Lab - Web'
Set-Location '$WebDir'
npm run dev
"@

function Start-ServiceWindow {
    param([string]$Script)
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($Script))
    Start-Process powershell -ArgumentList "-NoExit", "-EncodedCommand", $encoded
}

Write-Host "Launching Backend API, Backend Worker, and Frontend Dev Server..." -ForegroundColor Cyan
Start-ServiceWindow $ApiCommand
Start-ServiceWindow $WorkerCommand
Start-ServiceWindow $WebCommand

Write-Host ""
Write-Host "All services launched:" -ForegroundColor Green
Write-Host "  Frontend : http://localhost:5173"
Write-Host "  API      : http://127.0.0.1:8000"
