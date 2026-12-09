# Windows equivalent of `make seed`: enters the demo seed data through a running API.
#   ./scripts/seed.ps1                      # uses SEED_API_URL or http://localhost:8000
#   ./scripts/seed.ps1 -ApiUrl http://localhost:8001
#   ./scripts/seed.ps1 -ApiUrl inprocess      # throwaway in-process API, offline models (CI check)
param([string]$ApiUrl = $(if ($env:SEED_API_URL) { $env:SEED_API_URL } else { "http://localhost:8000" }))

$ErrorActionPreference = "Stop"
$env:SEED_API_URL = $ApiUrl
Push-Location (Join-Path $PSScriptRoot "..\apps\api")
try {
    uv run pytest -m seed -rs
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
