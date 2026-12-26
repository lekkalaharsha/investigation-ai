# 02 — Architecture

## Shape (FR-14: desktop, no separate server, offline)
```
┌────────────────────────── one installer, one Windows user session ──────────────────────────┐
│ pywebview window (WebView2) ──HTTP 127.0.0.1:<rand> + bearer token──► FastAPI (Python)       │
│   React UI (Tamil/English)                                              ├─ auth/RBAC/lock    │
│                                                                         ├─ intake+parsers    │
│                                      PostgreSQL 16 (bundled child proc) ◄┤ jobs (resumable)  │
│                                      127.0.0.1:<rand>, generated pw     ├─ tools (SQL/code)  │
│                                                                         ├─ answer pipeline   │
│                  llama-server (bundled child proc) 127.0.0.1:<rand> ◄───┤ docs (docx/pdf/txt)│
│                  GGUF + prompts + config = "model release"              └─ audit chain       │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
No outbound sockets. No Docker. No Redis. Everything under %LOCALAPPDATA%\InvestigationAI\.
```
Why not the problem-2 kit's Docker Compose: FR-14.1 says *no separate server* and FR-15.8 demands a self-contained offline
package; Docker Desktop on police PCs is an install/licence/WSL risk. See `adr/0001`.

## Answer pipeline (the heart; details in `04_ANSWER_POLICY.md`)
```
question (Tamil/English/mixed, + conversation state of THIS case)
  1 language detect (script ratio) → response language
  2 resolve follow-up: LLM rewrites to a standalone query using this case's recent turns/summary
  3 plan: LLM picks 1–5 tools + arguments (JSON-schema constrained decoding); read-only tools only
  4 execute tools (SQL/Python, parameterised) → results = rows WITH source refs (file,row|page) + computed values
  5 compose: LLM writes the answer from tool results only, using [S#] source markers
  6 CITATION GUARD (pure code): every phone/IMEI/account/ref/IP/date/amount in the draft ∈ tool results ∪ question;
    every [S#] resolves; required disclaimers present; no unprompted legal; no verdict wording
  7 pass → render with citations   fail → regenerate once with the violations listed   fail → deterministic renderer
  8 audit entry (ids, counts, tool names, model release id, prompt version — no case text) + chat row saved (full text stays in the DB only)
Empty tool results ⇒ refusal template (FR-7.4). Legal tool is only reachable when the user asks (intent classifier + keyword gate).
```
Cross-case links (FR-2.4): tools query a materialised `entity_index` for identifiers; matches in other cases return
`(case, file, row)` + identifier only. Their chat history/summaries are never read (FR-11.3).

## Components
| Module | Responsibility |
|---|---|
| `api` | FastAPI routers; every route depends on `require_role(...)`; Host/Origin check; token |
| `core` | Pure logic: header mapping, normalisers, analysis rules, citation guard, renderers, anonymiser, placeholder checker |
| `parsers` | cdr, ipdr, caf, bank (csv/xlsx/pdf layouts), classify_file; each returns rows + rejected + warnings |
| `jobs` | `jobs` table + worker thread; checkpoint per batch; resume on start |
| `tools` | `profile_number`, `top_contacts`, `calls_in_window`, `first_last_per_day`, `activity_spikes`, `forwarding`, `bank_patterns`, `call_bank_match`, `ipdr_lookup`, `caf_lookup`, `cross_case_matches`, `case_summary`, `next_steps`, `legal_hints`(gated) |
| `llm` | llama-server client, prompts (versioned), JSON-schema grammars, guard integration, deterministic renderer (EN/TA) |
| `docs` | template store, placeholder filler, DOCX/PDF/TXT writers, versioning, hashing |
| `audit` | hash-chained append-only log, `verify_chain()` |
| `release` | model release manifest + SHA-256 (weights + prompts + config) |

## Security model
- Loopback-only: Postgres `listen_addresses='127.0.0.1'`, `pg_hba` `scram-sha-256` for 127.0.0.1/32 only; API + llama-server bind 127.0.0.1; **test** asserts no non-loopback listener (`netstat`) and no outbound connect (socket patch in tests; installer adds a Windows Firewall *block outbound* rule for the app executables).
- Auth: Argon2/bcrypt, lockout after 5 failures, app idle lock (default 30 min), RBAC dependency on every route; Admin role cannot call chat/parse/generate (403).
- Audit: DB role `app_audit` has INSERT/SELECT only; `prev_hash` chain computed under `pg_advisory_xact_lock`.
- Evidence: files opened `rb`; folder access validated (no writes in assigned folder — test with read-only ACL); output folder `…/outputs/<case>/` is excluded by path from scans.
- Encryption at rest: BitLocker required/checked by `doctor`; optional app-level `pgcrypto` for chat text and extracted PII columns (stretch). Documented as "where supported".
- No case data in logs: structured logger with an allow-list of fields (ids, counts, durations); test greps log output for synthetic phone numbers.
- Prompt-injection defence: evidence text is only ever passed inside a clearly delimited **data block** to the *compose* step, never to *plan* as instructions; tool arguments are validated against schemas; tools are read-only; the guard blocks output containing canaries/instructions echo (see benchmark `injection`).
- Admin anonymised export: the only export path for Admin; implemented as a function that **cannot** emit raw values (tokenises phones/accounts/names/IPs/addresses/IDs consistently with HMAC per export); property test proves no synthetic identifier survives.

## Model release (FR-15.9)
`release/<name>-<version>/` = `model.gguf` + `prompts/` + `config/analysis.yaml` + `MANIFEST.json`.
`release_sha256 = sha256(sorted "path:sha256" lines)`. The app refuses to start the model if the manifest hash mismatches.
Audit rows for `chat_session_start` and `document_generated` store `release_name`, `version`, `release_sha256`.

## Performance targets
100k-row CDR parse ≤ 3 min (COPY into PG, vectorised normalisation); structured tool query ≤ 1 s; end-to-end answer ≤ 10 s on the
reference machine (model-dependent; measured in M3.0/M9.3).
