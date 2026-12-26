# Windows: run under Git Bash / WSL / `make` from choco. Targets marked (M#) call scripts built in that milestone.
# Project venv (created by scripts/setup.ps1), never the global tools.
ROOT := $(CURDIR)
PY = "$(ROOT)/.venv/Scripts/python.exe"
QA = benchmarks/qa
GEN = data/synthetic
PRED ?= data/preds.jsonl

.PHONY: setup doctor data bench-oracle bench-baselines eval-qa bench-llm test lint ui dev package

setup:           ## one-time (Windows): python venv, deps, folders
	powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
doctor:
	$(PY) scripts/doctor.py
data:            ## synthetic cases + gold (BIG=1 adds 100k-row CDR)
	$(PY) $(QA)/generate_cases.py --out $(GEN) $(if $(BIG),--big)
bench-oracle: data   ## scorer self-check: MUST pass every gate
	$(PY) $(QA)/baselines.py --mode oracle --gold $(GEN)/gold_qa.jsonl --truth $(GEN)/truth --out $(GEN)/pred_oracle.jsonl
	$(PY) $(QA)/score_qa.py --gold $(GEN)/gold_qa.jsonl --truth $(GEN)/truth --pred $(GEN)/pred_oracle.jsonl --gate
bench-baselines: data  ## refuse / hallucinate / grep: each MUST fail the gates (scorer discriminates)
	@for m in refuse hallucinate grep; do \
	  $(PY) $(QA)/baselines.py --mode $$m --gold $(GEN)/gold_qa.jsonl --truth $(GEN)/truth --out $(GEN)/pred_$$m.jsonl; \
	  echo "== $$m (expected: FAIL)"; \
	  $(PY) $(QA)/score_qa.py --gold $(GEN)/gold_qa.jsonl --truth $(GEN)/truth --pred $(GEN)/pred_$$m.jsonl --gate || true; \
	done
eval-qa:         ## (M9) product headless over gold questions -> predictions -> scorer
	cd backend && $(PY) -m app.eval.qa --gold ../$(GEN)/gold_qa.jsonl --cases ../$(GEN) --out ../$(PRED)
	$(PY) $(QA)/score_qa.py --gold $(GEN)/gold_qa.jsonl --truth $(GEN)/truth --pred $(PRED) --gate
bench-llm:       ## (M3.0) each candidate in config/models.yaml over gold_qa
	cd backend && $(PY) -m app.eval.bench_llm --models ../config/models.yaml --gold ../$(GEN)/gold_qa.jsonl
test: frontend/dist/index.html
	cd backend && $(PY) -m pytest -q
lint:
	cd backend && $(PY) -m ruff check . && $(PY) -m ruff format --check . && $(PY) -m mypy app
	cd frontend && npm run lint
frontend/dist/index.html: $(wildcard frontend/src/* frontend/*.json frontend/*.ts frontend/index.html)
	$(MAKE) ui
ui:              ## build the React UI that the desktop window loads
	cd frontend && npm ci && npm run build
dev:             ## (M0) backend + vite + pywebview
	cd backend && $(PY) -m app.desktop --dev
package:         ## (M9) PyInstaller + bundled PG + llama-server + model release -> installer
	powershell -ExecutionPolicy Bypass -File scripts/package.ps1
