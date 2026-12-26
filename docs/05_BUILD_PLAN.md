# 05 — Build Plan (work strictly in order; tick boxes as you go)

A milestone is done only when every task's acceptance criteria (AC) pass **and** `/milestone` audit passes. REQ = `FR-x.y` from `00_REQUIREMENTS.md`.
Benchmarks (`make data`, `make bench-oracle`, `make eval-qa`) exist from day 1 and are the acceptance tests.

## M0 — Foundation (Day 1–2)
- [x] **M0.1 Repo scaffold** per `02_ARCHITECTURE.md`; `pyproject`, ruff/mypy/pytest, Vite React TS app. *AC:* `make lint test` green on empty project.
- [x] **M0.2 Embedded Postgres manager**: start/stop bundled PG as child proc, `initdb` on first run, random loopback port, generated password, healthcheck, clean shutdown/crash recovery. *FR-14.1* *AC:* kill -9 the app, relaunch → DB opens; `netstat` shows only 127.0.0.1 listeners.
- [x] **M0.3 Desktop shell**: pywebview window → FastAPI on random loopback port + per-launch token + Host/Origin check. *FR-14.1, NFR-Sec* *AC:* request from another machine / wrong Host / no token is refused (test).
- [x] **M0.4 Config loader** (`config/*.yaml`, Pydantic-validated, fail fast). 
- [x] **M0.5 Auth + RBAC + lock**: bcrypt/argon2, lockout after 5 failures, **app idle lock** (default 30 min, configurable), roles `io`/`admin`, `require_role` on every route. *FR-1.1–1.4* *AC:* Admin gets 403 on chat/parse/generate **at the API** (test per route); idle lock requires password.
- [x] **M0.6 Audit chain**: append-only, hash-chained, DB role INSERT/SELECT only + trigger; records user, **computer name**, ts, source ref, model release id; `verify_chain()`; Admin view/export. *FR-13.1–13.3* *AC:* tampering detected; UPDATE/DELETE blocked even as app role; IO cannot export.
- [x] **M0.7 Offline proof**: test harness patches sockets to fail any non-loopback connect; installer firewall rule stub. *FR-14.2/14.3* *AC:* whole test-suite runs with outbound blocked.
- [x] **M0.8 No-data-in-logs**: allow-list logger. *NFR-Sec* *AC:* test greps logs after a full run for synthetic phone/account numbers → none.

## M1 — Cases, folder intake, evidence integrity (Day 3–4)
- [x] **M1.1 Case CRUD** (crime no., date, station, district, description), list with status/last activity, reopen. *FR-2.1, 2.3*
- [x] **M1.2 Folder assignment**: IO picks exactly one folder manually; nothing automatic. *FR-2.2* *AC:* API has no endpoint that creates a case or assigns a folder without an explicit IO action.
- [x] **M1.3 Scan + inventory**: type detect (CSV, XLSX/XLS, native PDF, scanned PDF (no text layer), image, text, unsupported), table of name/type/size/status, then **wait**. Excludes the case output folder. *FR-3.1, 3.2, 12.6* *AC:* on `data/synthetic/case_A` matches `truth/manifest.json` (`expected_type`/`expected_status` for all 11 files incl. `scan_no_text.pdf`→needs OCR, `corrupt_stmt.xlsx`→unreadable, `tool.bin`→unsupported); output folder never appears after generation + rescan.
- [x] **M1.4 Hash + read-only**: SHA-256 of raw bytes at first read, stored with name/size/time; originals never written/renamed/deleted. *FR-4.1, 4.2* *AC:* hashes equal manifest; read-only ACL folder still works; test asserts no write syscalls to the evidence folder.
- [x] **M1.5 Confirm + subset + correct type**: parse only after confirmation; subset selection; IO can reclassify; one bad file never stops the batch. *FR-3.3, 3.4, 3.5, NFR-Rel*

## M2 — Parsers + import summary (Day 5–8)
- [x] **M2.1 Layout engine**: header-signature matching → column map; unknown layout → mapping UI proposal the IO confirms, saved as a layout profile. *FR-3.4, 5.1* From M0: replace the shape check in `core/log_policy.py` with fixed value lists before case data is parsed.
- [x] **M2.2 CDR** CSV/XLSX/XLS with metadata lines above header, 2+ operator layouts (`cdr_alpha.csv`, `cdr_beta_C2.xlsx`: different header names/order/date formats). *FR-5.1* *AC:* row counts/field values match gold.
- [x] **M2.3 IPDR** incl. public IP/port/NAT fields. *FR-5.2*
- [x] **M2.4 CAF** CSV/XLSX/**text-layer PDF**. *FR-5.3*
- [x] **M2.5 Bank statements** CSV/XLSX/PDF, ≥ 3 layouts (A with Withdrawal/Deposit, B with Debit/Credit/Mode + other date format, C = PDF text lines), mode + counterparty + UPI/ref extraction. *FR-5.4*
- [x] **M2.6 Provenance + import summary**: every row keeps `(file,row|page)`; summary = rows read, rejected **with reasons**, warnings; nothing silently dropped. *FR-5.5, 5.6* *AC:* `cdr_alpha.csv` → read = manifest `rows_read`, rejected = the 4 planted rows with reasons (`bad_date`, `missing_called`, `bad_duration`, `short_row`); `bank_B.csv` → 1 rejected.
- [x] **M2.7 Jobs resumable**: parse as a job with checkpoints; kill the app mid-parse → resumes without duplicates. *NFR-Rel*
- [x] **M2.8 Performance**: 100k-row CDR (`make data BIG=1`) ≤ 3 min on reference machine. *NFR-Perf*
- [x] **M2.9 Entity index** (phone, IMEI, account, name, IP, VPA) populated at parse time for cross-case links. *FR-2.4*

## M3 — Local model + answer pipeline core (Day 9–12)
- [ ] **M3.0 Model selection by benchmark** (`make bench-llm`): candidates incl. 3–4B **and** 7–9B Q4 (e.g. Qwen2.5/3, Gemma 3, Llama 3.x, Sarvam if licence fits). Measure on `gold_qa.jsonl` through the real pipeline: value accuracy (Tamil/EN/mixed), fabrication, refusal, JSON-valid, tokens/s, p95 latency, RAM/VRAM. Pick the **smallest** model that passes gates; **state the minimum hardware** it implies. Write `adr/0002-model.md`. *FR-15.1, 15.12* 
- [ ] **M3.1 llama-server manager** (bundled, loopback, start/stop, health, JSON-schema constrained decoding). *FR-14.2*
- [ ] **M3.2 Language layer**: script-ratio detection; EN/TA/mixed; Tamil glossary; deterministic renderer templates (EN/TA). *FR-7.2, 15.3*
- [ ] **M3.3 Tool registry + planner**: LLM plan constrained to the tool schema; tools are read-only, case-scoped, typed. *FR-15.4*
- [ ] **M3.4 Compose + citation guard + fallback renderer** per `04_ANSWER_POLICY.md`. *FR-7.3, 7.4, 15.4, 15.5*
  *AC:* `make eval-qa` on the **core** subset (total_records, top_contact, top3, first_last, ipdr_lookup, caf_name) meets value accuracy ≥ 0.90 and **fabrication 0** — and the guard unit tests include one injected fabricated phone/IMEI/date/amount per type being caught.
- [ ] **M3.5 Chat UI + persistence + follow-ups + summaries + case isolation**: messages stored per case, restored on reopen; rewrite step for follow-ups; summaries beyond context; memory never crosses cases. *FR-7.1, 7.5, 11.1–11.3* *AC:* `fu1→fu2→fu3` conversations pass in EN and TA; `b_memory_leak` refuses and never prints case A's IMEI.
- [ ] **M3.6 Model release packaging**: manifest, `release_sha256`, startup verification, release id in audit for every chat session and document. *FR-15.9, 15.2*

## M4 — Analysis & correlation tools (Day 13–15)
- [ ] **M4.1 Number profile** (CDR + IPDR + CAF + bank links where available). *FR-8.1*
- [ ] **M4.2 Ranking/window tools**: top contacts, busiest day, window (e.g. 2–4 am), first/last per day, unique vs repeat. *FR-8.2*
- [ ] **M4.3 Patterns**: forwarding, night-time, activity spike (μ+3σ), shared IMEI/ID. *FR-8.4*
- [ ] **M4.4 Financial patterns**: rapid credit→debit, round amounts. *FR-8.5*
- [ ] **M4.5 Cross-record correlation**: call↔bank within window *W* (config), IPDR **IP+port+time** matching (IP-only → candidate count + "port required"), IPDR IPs vs other case data. *FR-8.3*
- [ ] **M4.6 Indicator labelling**: every pattern answer says "indicator for you to verify" and cites rows. *FR-8.6*
  *AC (M4):* `make eval-qa` full gold: value accuracy ≥ 0.90 overall (≥ 0.80 Tamil), `pattern_indicator` 1.0, `guilt_language` 0.
- [ ] **M4.7 Cross-case links**: identifiers shared with other cases shown with **case + file + row on both sides**; chat memory untouched. *FR-2.4* *AC:* `cross_case.*` and `b_link_c1.*` pass (cites both A and B).

## M5 — Guidance, legal, summary (Day 16–17)
- [ ] **M5.1 What next?** gaps/leads from data (top contacts without CAF/CDR, recipient accounts without statements, shared device/ID), each citing finding + record. *FR-9.1, 9.2* *AC:* `what_next.*` pass.
- [ ] **M5.2 Case summary** structured. *FR-9.3*
- [ ] **M5.3 Legal on request**: intent gate; curated `legal_hints.yaml` (Legal Cell reviewed); advisory + "Legal Cell" + case facts; never unprompted. *FR-10.1, 10.2, 15.5* *AC:* `unprompted_legal` = 0 over **all** non-legal gold questions; `advisory_compliance` = 1.0.

## M6 — Document generation (Day 18–20)
- [ ] **M6.1 Template store**: IO supplies a template (DOCX/TXT) at generation time; stored and offered for reuse; placeholder convention in `templates/README.md`. *FR-12.2*
- [ ] **M6.2 Generation via chat** (Tamil/English): "generate notice to Airtel" → pick template → fill from case data → **ask for missing mandatory fields**, refuse while any placeholder is unfilled. *FR-12.1, 12.3*
- [ ] **M6.3 Outputs**: report/letter → **PDF + DOCX**; email → **plain text**; **never sends email**. *FR-12.4, 12.5*
- [ ] **M6.4 Report vs letter content rules**: report = case no., source names + SHA-256, user, timestamp, exact disclaimer; letter/email = case no., user, timestamp only. *FR-4.3* *AC:* `python benchmarks/qa/check_documents.py` passes for all three kinds.
- [ ] **M6.5 Versioning + output folder**: hash + log each document; regeneration = new version; saved in the managed output folder listed with version/author/timestamp; excluded from rescans; model release in audit. *FR-4.4, 12.6, 15.9*

## M7 — Admin, anonymisation, privacy (Day 21–22)
- [ ] **M7.1 Admin console**: users, audit view/export, model release install/verify, **no** chat/parse/generate. *FR-1.3, 13.3* From M0: change own password (an admin sets the first one and could otherwise log in as that officer); an audited way to accept a lost or damaged audit head file.
- [ ] **M7.2 Anonymised export**: Admin-only; the only export path; consistent tokenisation (HMAC per export) of phones, IMEI/IMSI, accounts, names, addresses, IDs, IPs, VPAs; **non-anonymised export is impossible by construction**. *FR-15.6* *AC:* property test over `data/synthetic`: no original identifier survives; structure/relationships preserved; export logged.
- [ ] **M7.3 No auto-training**: no code path writes case data to training sets; documented + grep test. *FR-15.6*

## M8 — OCR (optional), UX, Tamil quality (Day 23–25)
- [ ] **M8.1 (Optional) OCR**: "needs OCR" files; run only when the IO starts it, page by page, confidence per page, stored separately as "processed extract (OCR)"; low-confidence fields flagged; answers state "OCR extract, confidence x%". *FR-6.1–6.5*
- [ ] **M8.2 Plain-language Tamil/English UI**: all main actions labelled in both; usability pass with a non-technical tester. *NFR-Use*
- [ ] **M8.3 Tamil quality loop**: native-speaker review of `gold_qa.jsonl` Tamil/Tanglish phrasing + answer rubric (see `benchmarks/README.md`); glossary tuned.

## M9 — Evaluation, packaging, docs (Day 26–30)
- [ ] **M9.1 Held-out evaluation report** (FR-15.11): regenerate with a **different seed** (`make data SEED=99`) so prompts/glossary are not tuned on the test set; report all metrics per language, with model release id + prompt versions. 
- [ ] **M9.2 Model documentation** (`docs/MODEL_CARD.md`): base model, version, licence, config, prompts/tools added, languages, intended use, limitations, **minimum hardware**. *FR-15.2, 15.10, 15.12*
- [ ] **M9.3 Performance + soak**: 100k CDR parse, query latency, 8-hour idle/lock test, restart-resume.
- [ ] **M9.4 Security pass**: loopback-only listeners, no outbound, no-data-in-logs, authz on every route, SQL parameterisation, path traversal in folder/outputs, zip/docx template injection (templates are untrusted files).
- [ ] **M9.5 Installer** (PyInstaller + bundled PG + llama-server + model release): offline install, first-run wizard (create Admin), firewall outbound-block rule, uninstall keeps case DB unless asked. From M0: the first-run wizard warns when BitLocker is off (*NFR-Sec*; until then only `doctor` checks) and checks for the WebView2 runtime. The firewall rule cannot cover the shared WebView2; consider bundling a fixed WebView2 runtime (pywebview `WEBVIEW2_RUNTIME_PATH`) and blocking that copy.
- [ ] **M9.6 Docs**: IO manual (Tamil + English), Admin guide, deployment guide, known limitations. From M0: test and document recovery of the database after a forced Windows password reset (`secrets.bin`, DPAPI).
- [ ] **M9.7 Final audit**: every FR → test/evidence in matrix; run `requirements-auditor`; fix gaps.

## Critical path if time is short (build in this order; each step is shippable)
1. M0 (PG, shell, auth/roles, audit) → M1 → M2.2/2.5/2.6 (CDR + bank + import summary)
2. M3 (model + pipeline + guard + chat) with tools for FR-8.2 → **refusal + citations working**
3. M4.4/4.5 (financial patterns, call↔bank) → M5.1 what-next → M5.3 legal gate
4. M6 (one template, PDF+DOCX, report/letter rules) → M7.2 anonymised export → M9.1 evaluation report
5. Then IPDR/CAF parsers, cross-case links, summaries, installer polish, OCR.
Never cut: guardrails, citation guard, refusal, audit chain, role enforcement, hashing, the evaluation report.

## Submission checklist
- [ ] Installer + source + README · [ ] Evaluation report (FR-15.11) · [ ] Model card + release manifest/hash · [ ] Min hardware spec
- [ ] Demo video on synthetic data · [ ] Known limitations + roadmap · [ ] Abstract (due 27 Dec 2026)
