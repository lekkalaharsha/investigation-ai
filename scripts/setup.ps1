# One-time dev setup (Windows 10/11, no Docker). Usage: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
function Say($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Need($cmd, $hint) { if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "Missing: $cmd - $hint" } }

Say "Prerequisites"
Need python "Python 3.11 or 3.12 from python.org (tick 'Add to PATH')"
$pyv = python -c "import sys;print('%d.%d'%sys.version_info[:2])"
if ([version]$pyv -lt [version]"3.11") { throw "Python 3.11+ required, found $pyv" }
Need node "Node 20 LTS (for the React UI)"

Say ".env"
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "created .env - set LLAMA_SERVER (PostgreSQL goes in vendor\pgsql, see docs\ENVIRONMENT.md)" }

Say "Python venv + backend deps (skipped until backend/app exists)"
if (Test-Path backend\app) {
  if (-not (Test-Path .venv)) { python -m venv .venv }
  .\.venv\Scripts\python -m pip install -U pip
  .\.venv\Scripts\python -m pip install -e "backend[dev]"
} else { Write-Host "backend/app not created yet (M0) - nothing to install" }

Say "Folders"
"data","models" | ForEach-Object { New-Item -ItemType Directory -Force -Path $_ | Out-Null }

Say "Synthetic data + scorer self-check (stdlib only)"
python benchmarks\qa\generate_cases.py --out data\synthetic
python benchmarks\qa\baselines.py --mode oracle --gold data\synthetic\gold_qa.jsonl --truth data\synthetic\truth --out data\synthetic\pred_oracle.jsonl
python benchmarks\qa\score_qa.py --gold data\synthetic\gold_qa.jsonl --truth data\synthetic\truth --pred data\synthetic\pred_oracle.jsonl --gate

Say "Doctor"
python scripts\doctor.py
Write-Host "`nDone. Next: PostgreSQL 16 zip binaries, llama.cpp release (llama-server.exe), candidate GGUF models (config/models.yaml) - see docs/ENVIRONMENT.md"
