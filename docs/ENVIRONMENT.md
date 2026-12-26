# Environment Setup (Windows 10/11, no Docker)

## Reference machines
| | Dev laptop (minimum) | Deployment (recommended) |
|---|---|---|
| CPU | 8 cores | 8–16 cores |
| RAM | 16 GB | 32 GB |
| GPU | none (CPU tier, 3–4B Q4 model) | NVIDIA 8 GB+ → 7–9B Q4 |
| Disk | 50 GB free SSD | 500 GB SSD |
| OS | Windows 10/11 with WebView2 runtime (preinstalled on 11) | same |

## Install prerequisites
1. Python 3.11/3.12 (python.org, "Add to PATH"), Node 20 LTS, Git, `make` (Git Bash/choco) — or run the commands in the Makefile by hand.
2. **PostgreSQL 16 zip binaries** (EnterpriseDB "binaries" zip, 16.16 used for M0; check its SHA-256) → unpack into `vendor/`, so that `vendor/pgsql/bin/postgres.exe` exists (git-ignored). Kept elsewhere? Set the environment variable `PG_BIN_DIR`.
3. **llama.cpp release** for Windows (CPU build, or CUDA build for NVIDIA) → set `LLAMA_SERVER` to `llama-server.exe`.
4. GGUF models for the candidates in `config/models.yaml` (check each licence) → put in `models/candidates/`.
5. Claude Code: `npm i -g @anthropic-ai/claude-code`.

## One command
`powershell -ExecutionPolicy Bypass -File scripts\setup.ps1` → `.env`, folders, synthetic data, scorer self-check, doctor.
Then `make ui` (builds the window's pages; needed once and after UI changes) and `make dev` (window with live reload). On Windows `make` can be MinGW's `mingw32-make`, run from Git Bash.
To run without live reload: `cd backend && ../.venv/Scripts/python.exe -m app.desktop` (add `--data-dir <folder>` to keep test data apart).
The app stores its database and logs in `%LOCALAPPDATA%\InvestigationAI`. Turn on BitLocker for that drive before any real case data (NFR-Sec).
`python scripts/doctor.py` lists what is missing (WARN until M0/M3 need it).

## Model release (FR-15.9)
`models/current/` = `model.gguf` + `prompts/` + `config/analysis.yaml` + `MANIFEST.json`. M3.6 builds `MANIFEST.json`; the app verifies it at start.

## Privacy while developing
Only synthetic data under `data/synthetic/`. Real data stays on department hardware under `data/real/` (git-ignored, denied to Claude Code in `.claude/settings.json`).
