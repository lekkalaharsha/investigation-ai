# InvestigationAI — Claude Code Starter Kit

**TN Police Hackathon 2026 · Problem statement 1: AI Investigation Chat & CoWork System (Cyber Crime Wing, Tamil Nadu Police)**
Abstract due **27 Dec 2026** · finale **29 Jan 2027**.

Everything Claude Code needs to build the product: verified requirements, architecture, data model, the answer policy (tools compute, LLM phrases,
a code guard verifies), a milestone plan with acceptance criteria, test gates, guardrails, slash commands, reviewer agents, config, and a
**synthetic-case generator + gold Q&A + scorer** that works before any product code exists. It contains no application code; Claude Code writes it.

## What the product does
An offline Windows desktop app. The IO links a case to a folder of CDR / IPDR / CAF / bank records → the app hashes and parses them into a
local PostgreSQL → a local LLM answers in Tamil, English or mixed, every fact cited to file + row/page, refuses when the data lacks it, flags
patterns as *indicators*, suggests next steps, gives advisory legal pointers only on request, and drafts reports/letters/emails. Admin has audit
and anonymised export only. No cloud, no external API, no server.

## Quick start
1. `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1` (creates `.env`, folders, synthetic data, runs the scorer self-check).
2. `python scripts/doctor.py` — fix any FAIL.
3. `make ui`, then `make dev` — opens the app; the first run asks for an admin account.
4. `make bench-oracle` → PASS; `make bench-baselines` → each FAIL (proof the scorer works). See `benchmarks/RESULTS.md`.
5. Open this folder in Claude Code, paste **Session 1** from `KICKOFF.md`, then loop `/next`; close milestones with `/milestone M<n>`.

## Kit map
| Path | What |
|---|---|
| `CLAUDE.md` | Project memory: stack, rules, conventions, Definition of Done |
| `KICKOFF.md` | First prompts |
| `docs/00_REQUIREMENTS.md` | FR/NFR IDs (verified from the PDF) |
| `docs/01_PRD.md` · `02_ARCHITECTURE.md` · `03_DATA_MODEL.md` | Product, system, schema |
| `docs/04_ANSWER_POLICY.md` | The core: tool contract, citation guard, analysis rules, behaviour rules |
| `docs/05_BUILD_PLAN.md` · `06_TEST_PLAN.md` · `07_GUARDRAILS.md` | Milestones M0–M9, gates + traceability, MUST/MUST NOT |
| `docs/08_REVIEW.md` · `09_HACKATHON_RULES.md` · `10_LANDSCAPE.md` | Risks + organiser questions, event facts, prior art |
| `docs/DEMO_SCRIPT.md` · `MODEL_CARD.md` · `ENVIRONMENT.md` · `PROGRESS.md` · `adr/` | Demo, model doc, setup, log, decisions |
| `config/` | `analysis.yaml` (thresholds), `app.yaml`, `models.yaml` (M3.0 candidates) |
| `benchmarks/qa/` | Generator, scorer, baselines, document checker; `RESULTS.md` |
| `templates/` | Document template conventions (FR-12) |
| `.claude/` | Permissions, `code-reviewer` + `requirements-auditor` agents, `/next /verify /milestone /trace /eval` |

## Decisions in this kit (change via ADR)
- **Stack:** pywebview + FastAPI + bundled PostgreSQL 16 + bundled llama.cpp (no Docker) — ADR-0001.
- **Model:** chosen by benchmark at M3.0 among 3–4B (CPU tier) and 7–9B (8 GB GPU tier) candidates, not by preference.
- **Known gaps:** Tamil/Tanglish question phrasing needs native review; synthetic data is cleaner than real exports; ask the organisers for redacted samples (`docs/08_REVIEW.md`).

## Using and testing
- Manuals: `docs/manuals/` (officer, admin, deployment)
- What does not work yet: `docs/KNOWN_LIMITATIONS.md`
- Model evaluation on a GPU: `colab/InvestigationAI_GPU_eval.ipynb` (synthetic data only)
- Benchmark without a model: `make eval-oracle`
