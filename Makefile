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
eval-qa: data    ## model over the gold questions: make eval-qa LLAMA=path MODEL=path [NGL=99]
	$(PY) $(QA)/run_eval.py --mode llm --llama-bin "$(LLAMA)" --model-file "$(MODEL)" --gpu-layers $(or $(NGL),0)
bench-llm: eval-qa  ## (M3.0) run once per candidate model; record the choice in docs/adr/0002-model.md
test: frontend/dist/index.html
	cd backend && $(PY) -m pytest -q
eval-oracle: data  ## tools, guard and templates against the gold questions, no model
	$(PY) $(QA)/run_eval.py --mode oracle
colab-zip:       ## the committed code as a zip for the Colab notebook
	git archive --format=zip -o investigation-ai-colab.zip HEAD
lint:
	cd backend && $(PY) -m ruff check . && $(PY) -m ruff format --check . && $(PY) -m mypy app
	cd frontend && npm run lint
frontend/dist/index.html: $(wildcard frontend/src/* frontend/*.json frontend/*.ts frontend/index.html)
	$(MAKE) ui
ui:              ## build the React UI that the desktop window loads
	cd frontend && npm ci && npm run build
dev:             ## (M0) backend + vite + pywebview
	cd backend && $(PY) -m app.desktop --dev
package: ui      ## the Windows app folder in dist/InvestigationAI (needs vendor/pgsql)
	$(PY) -m PyInstaller --noconfirm --clean deploy/InvestigationAI.spec
