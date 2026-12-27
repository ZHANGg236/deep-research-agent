$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$backend = Join-Path $root "backend"
$cache = Join-Path $root ".cache"

if (-not (Test-Path -LiteralPath $python)) {
    throw "Python virtual environment not found: $python. See README for setup."
}
New-Item -ItemType Directory -Force -Path $cache | Out-Null
$env:PYTHONUTF8 = "1"
Set-Location -LiteralPath $backend
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
& $python -m pytest -c pyproject.toml tests --basetemp (Join-Path $cache "pytest-$stamp") -q
exit $LASTEXITCODE
