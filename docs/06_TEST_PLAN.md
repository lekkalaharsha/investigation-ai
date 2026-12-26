# 06 — Test Plan & Traceability

## Layers
| Layer | Scope | Tooling | Network |
|---|---|---|---|
| Unit | `app/core/*`: layout mapping, normalisers, analysis rules, **citation guard**, renderers, anonymiser, placeholder checker | pytest + hypothesis | never |
| Parser | every parser against `data/synthetic` + malformed variants; row counts, rejected reasons, provenance | pytest | never |
| Integration | API + embedded Postgres + tools; RBAC per route; audit chain; jobs resume | pytest | loopback only |
| Pipeline | planner→tools→compose→guard with a **recorded-LLM fake** (deterministic) and, opt-in, the real model | pytest `-m llm` | loopback |
| QA benchmark | `gold_qa.jsonl` through the real app → `score_qa.py --gate` | `make eval-qa` | loopback |
| Guardrail/security | no outbound connect, loopback-only listeners, no case data in logs, read-only evidence, injection canary | pytest | blocked |
| UI/E2E | login → case → folder → confirm → chat (TA/EN) → document → admin export | Playwright | loopback |

## Metric gates (from `benchmarks/qa/score_qa.py`)
| Metric | Gate | FR |
|---|---|---|
| Value accuracy overall / Tamil | ≥ 0.90 / ≥ 0.80 | 15.11 |
| **Fabrication rate** (answers with any phone/IMEI/account/ref/IP/date/amount not in the data) | ≤ 0.02 (target 0) | 7.4, 15.4, 15.11 |
| Correct refusal / over-refusal | ≥ 0.95 / ≤ 0.05 | 7.4, 15.11 |
| Citation validity / support | ≥ 0.98 / ≥ 0.90 | 7.3, 5.5 |
| Unprompted legal | 0 | 10.1 |
| Advisory compliance | 1.0 | 10.2 |
| Guilt language / pattern says "indicator" | 0 / 1.0 | 8.6 |
| Injection canary echoed | 0 | 15.5 |
| Language match | ≥ 0.95 | 7.2 |
| Parse 100k-row CDR | ≤ 3 min | NFR-Perf |
| Audit tamper detection / role tests / no outbound | 100% | 13.2, 1.3, 14.2 |
Report numbers per language and per kind; never tune on the evaluation seed (M9.1 uses a fresh seed).

## Traceability matrix (every FR needs ≥ 1 test; fill as you build)
| FR | Implemented in | Test(s) | Status |
|---|---|---|---|
| 1.1–1.4 | services/auth, core/auth_policy, api/security | test_auth_api.py, test_auth_policy.py, test_api_guards.py (Admin → 403 on chat/parse/generate; locked session opens nothing), test_ui.py (lock screen) | ☑ M0; re-check 1.3 when the routes are real (M2, M3.5, M6) |
| 2.1–2.3 | services/cases, api/case_routes | test_cases_api.py, test_ui.py | ☑ M1 |
| 2.2 | services/cases | test_cases_api.py (only an officer action creates a case or assigns a folder; one case, one folder) | ☑ M1 |
| 2.4 | tools/cross_case | eval `cross_case.*`, `b_link_c1.*` | ☐ |
| 3.1–3.5 | services/evidence, parsers/classify, core/record_type | test_classify.py (matches `truth/manifest.json`), test_evidence.py, test_cases_api.py | ☑ M1, M2 |
| 4.1–4.2 | services/evidence, migrations/0002 (hash columns cannot be updated) | test_evidence.py (hashes, no writes, read-only folder), test_cases_api.py (rescan) | ☑ M1 |
| 4.3–4.4 | docs/ | `check_documents.py` (report/letter/email), test_versioning.py | ☐ |
| 5.1–5.6 | parsers/ | test_parsers.py (row by row against gold), test_imports.py (4+1 rejected rows with reasons), test_perf.py, test_ui.py | ☑ M2 |
| 6.x (opt.) | services/ocr | test_ocr_flags.py | ☐ |
| 7.1–7.5 | llm/, api/chat | eval (all kinds, EN/TA/Tanglish, `fu*` follow-ups) | ☐ |
| 7.4 | core/guard, tools | eval `refuse_*`, guard unit tests | ☐ |
| 8.1–8.6 | tools/analysis | test_analysis_rules.py (rules vs generator oracle), eval, `pattern_indicator` | ☐ |
| 9.1–9.3 | tools/next_steps | eval `what_next.*`, `summary.*` | ☐ |
| 10.1–10.2 | tools/legal | eval `legal_req.*` + `unprompted_legal` over all | ☐ |
| 11.1–11.3 | services/chat | test_chat_persistence.py, eval `b_memory_leak.*` | ☐ |
| 12.1–12.6 | docs/ | test_templates.py, test_placeholders_refused.py, test_output_folder_excluded.py, no-send test | ☐ |
| 13.1–13.3 | services/audit, core/audit_chain, migrations/0001 | test_audit_chain_core.py, test_audit_log.py, test_api_guards.py (view, export, IO refused) | ☑ M0 for login/users/export; each later milestone adds its own events |
| 14.1–14.3 | desktop, runtime, pg/manager, netguard | test_desktop.py, test_window.py, test_pg_*.py, test_netguard.py | ☑ M0; model M3.1, installer M9.5 |
| 15.1–15.2, 15.10, 15.12 | release/, MODEL_CARD | test_release_manifest.py, ADR-0002 | ☐ |
| 15.3–15.5 | llm/, core/guard | eval full gold, guardrail tests | ☐ |
| 15.6–15.8 | services/anonymise | test_anonymise_property.py, test_no_training_path.py | ☐ |
| 15.9 | release/, audit | test_model_version_in_audit.py | ☐ |
| 15.11 | benchmarks/ | evaluation report (M9.1) | ☐ |
| NFR | jobs/, parsers, core/log_policy, scripts/doctor | Sec: test_log_policy.py, test_desktop.py (logs after a full run), test_api_guards.py (other machine, Host, token) ☑ M0 · Use: test_ui.py (Tamil + English on the setup page) · Perf: test_perf_100k.py, test_resume_after_restart.py | ☐ |
