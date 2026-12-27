param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$backend = Join-Path $root "backend"
$distIndex = Join-Path $root "frontend\dist\index.html"

if (-not (Test-Path -LiteralPath $python)) {
    throw "Python virtual environment not found: $python. See README for setup."
}
if (-not (Test-Path -LiteralPath $distIndex)) {
    Write-Host "[DeepScope] Frontend bundle not found; building..." -ForegroundColor Yellow
    Push-Location (Join-Path $root "frontend")
    try {
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }
    } finally {
        Pop-Location
    }
}

$env:PYTHONUTF8 = "1"
Set-Location -LiteralPath $backend
Write-Host ""
Write-Host "  DeepScope - Automated Deep Research" -ForegroundColor Cyan
Write-Host "  App:  http://127.0.0.1:$Port/" -ForegroundColor Green
Write-Host "  Docs: http://127.0.0.1:$Port/docs" -ForegroundColor DarkGray
Write-Host "  Press Ctrl+C to stop." -ForegroundColor DarkGray
Write-Host ""
& $python -m uvicorn src.main:app --host 127.0.0.1 --port $Port
