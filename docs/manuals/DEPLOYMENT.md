# Deployment guide

## Requirements
Windows 11 x64, 16 GB RAM, about 2 GB free plus evidence and model files, Microsoft Edge WebView2 runtime.
**Turn BitLocker on** before using real case data: the database is encrypted only by the disk.

## Packaged folder
`make ui` then `make package` writes `dist/InvestigationAI/` (about 330 MB). Copy the whole folder to the PC and start
`InvestigationAI.exe`. Check a build with `python scripts/smoke_packaged.py dist/InvestigationAI/InvestigationAI.exe`
(synthetic data). It still needs the WebView2 runtime.

## From source
1. Python 3.11, Node 20, PostgreSQL 16 program files in `vendor/pgsql` (see `docs/ENVIRONMENT.md`).
2. `make ui`, then `python -m app.desktop` from `backend/`.

## Adding a model (optional; without one, analyses are picked from a list)
1. Put llama.cpp's `llama-server.exe` and its DLLs in `vendor/llama/`.
2. Put one `.gguf` model file in `%LOCALAPPDATA%\InvestigationAI\models\`. A split model: keep all parts together.
3. Check the SHA-256 against the model's own page, then run `python scripts/model_manifest.py <models folder>`.
   The app starts a model only if the files match this manifest.
4. Restart the app. The audit log records which file (name and SHA-256 prefix) answered each question.

## Data and backup
Everything is under `%LOCALAPPDATA%\InvestigationAI\`: database, `secrets.bin`, documents, logs, models.
`secrets.bin` is tied to the Windows account (DPAPI). A forced Windows password reset can make the database
unreadable. Back up the whole folder with the app closed and keep the Windows account's password recoverable.

## Network
The app's own code refuses outbound connections. The window uses Microsoft's shared WebView2 component,
which has been seen contacting Microsoft on its own. On a machine that must never talk to the network,
disconnect it, or block `msedgewebview2.exe` in the firewall.
