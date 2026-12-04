$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path 'frontend/dist/index.html')) { throw 'Run setup.ps1 to build the console first.' }
if (-not $env:GULFCONNECT_PORT) { $env:GULFCONNECT_PORT = '8765' }
& .venv/Scripts/python.exe -m uvicorn gateway.main:app --host 127.0.0.1 --port $env:GULFCONNECT_PORT --no-proxy-headers
exit $LASTEXITCODE
