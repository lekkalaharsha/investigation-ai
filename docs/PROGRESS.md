# PROGRESS (living log — newest on top)

Format per entry:
```
## YYYY-MM-DD — <task id> <title>
- Changed: …
- Tests: … (pass/fail counts)
- FR covered: …
- Known limitations / follow-ups: …
```

## 2026-12-26 — M2 Parsers and import
- Changed: CDR, IPDR, subscriber (CAF) and bank parsers with per-row source; column picker for unknown layouts, remembered for next time; imports run as resumable jobs in a memory-limited reader process; import summary with rejected rows and reasons; index of numbers, accounts, IMEIs and names for later cross-case links; the log accepts only listed words.
- Tests: parsed rows match the synthetic gold data; 100,000 call records listed and imported in 16.6 s on this PC.
- Also fixed: findings of the independent M1 review and two automated security reviews (an odd file date or name no longer aborts a scan; an unfinished scan is shown and blocks import; a folder swapped for a link is not followed; one bad file no longer stops a job).
- FR covered: 2.4 (index only), 3.4, 3.5, 5.1–5.6, NFR-Rel, NFR-Perf (import).
- Known limitations:
  - Only one sheet of a workbook is imported; the summary says how many others were not read.
  - Layouts were tested on synthetic files only. Real operator and bank exports may need the column picker or new column names.
  - A closed case still finishes an import that was already confirmed.
  - If a file changes after the officer corrected its record type, the correction must be made again.

## 2026-12-26 — M1 Cases, folder intake, evidence integrity
- Changed: cases (create, edit, close, reopen, history), one hand-picked evidence folder per case, read-only scan with SHA-256, inventory, type correction, confirmation of a subset (stored as a queued job; M2 runs it).
- Tests: 282 passed, 0 skipped, plus 1 non-strict expected failure (the browser component check, see below). `make lint` and `make bench-oracle` pass.
- FR covered: 2.1–2.3, 3.1–3.5 (parsing part in M2), 4.1, 4.2, 12.6 (exclusion from scans).
- Beyond the plan: network folders and links are refused before anything touches them; cloud-only files are not opened, because Windows would download them; a changed file gets a new row and the first hash stays; the database hides other officers' cases (row-level security).
- Commit security review (4 rounds), all fixed with tests: first hashes are kept per folder and never deleted; a file that cannot be read is "could not be checked", not unchanged; links are refused without being followed; every workbook part has one size limit, checked against its real unpacked size.
- Known limitations:
  - The window's browser component (Microsoft's shared WebView2) sometimes connects to Microsoft from its own main process: 1 of 8 watched runs. See the M0 correction below.
  - While listing a folder, Office files and PDFs are still opened inside the app process (imports use a separate, memory-limited process since M2).
  - An XLSX with a single part over 100 MB unpacked is refused; save it as CSV.
  - Fixed in M2: after a drive letter changes, the case can be pointed at the same files (matched by hash).
  - Two officers may pick the same folder without being told.

## 2026-12-26 — M3 to M9
- Built: 24 analysis tools, Tamil/English templates, citation guard, local-model client and host, chat, documents (DOCX, PDF,
  email text), anonymised export, password change, model manifest check, Colab evaluation notebook, manuals, packaged app folder.
- Evaluation with hand-written plans (no model): all gates pass, value accuracy 1.000 on 104 synthetic questions. This tests
  tools, guard and templates. It says nothing about whether a model understands the questions.
- Independent review: 18 findings, fixed (tests for all but the number-profile own-records line). Automated security
  review: export could repeat cell text, fixed. A final check found and fixed lost line breaks in Word files, "from" or
  "first" turning one day into a range, a port written as ip:port being dropped, and follow-ups about a number from the
  previous answer being discarded.
- Model mode checked with a stand-in server (benchmarks/qa/stub_model.py): HTTP client, identifier rules, guard, fallback.
- Not done: model selection and any model measurement (M3.0, M9.1); run of the Colab notebook; installer and its checks
  (M9.5); OCR (M8.1); native-speaker Tamil review (M8.3); Legal Cell review (M5.3); soak test (M9.3); full security pass
  and requirement-by-requirement audit (M9.4, M9.7); database recovery procedure and audit head recovery.

## 2026-12-26 — M0 Foundation
- Changed: embedded PostgreSQL 16.16 manager, config loader, allow-list logger, outbound block, accounts/roles/lockout/idle lock, hash-chained audit log, desktop window, setup/login/lock/admin screens in Tamil + English, `doctor` checks for BitLocker and WebView2.
- Order: M0.1, .4, .8, .7, .2, .6, .5, .3 (later ones needed the earlier ones).
- Tests: 191 passed, 0 skipped (full run). `make lint` and `make bench-oracle` pass.
- FR covered: 1.1–1.4, 13.1–13.3, 14.1–14.3 (M0 share), NFR-Sec.
- Found in the real window, not by unit tests: WebView2 contacted a Microsoft address in 3 of 5 runs. SmartScreen is the likely cause, inferred from on/off runs (the host was never identified): with it switched off, 0 of 7 runs. The app now switches it off before the first page loads and refuses to load the page otherwise; `test_window.py` checks both.
- **Correction (M1):** that conclusion was wrong. With SmartScreen off, a connection to a Microsoft address was seen again (main browser process, outside its own network log). `oneds.dll`, Microsoft's telemetry uploader, is loaded there, and none of the browser settings tried stops it loading. No setting is known to prevent the connection; the host and what is sent are not known. The app's own processes and PostgreSQL have made none. Fix: bundle a fixed-version WebView2 with the app and block it in the firewall (M9.5, needs a download and admin rights).
- Review (two fresh reviewers): 5 important findings, all fixed with tests — slow recovery left PostgreSQL running, a deleted audit head file hid a cut, a power cut could look like tampering, the lock screen failed open, Internet Explorer fallback without WebView2.
- Choices to confirm: lockout 15 min; password at least 10 characters; a new login ends the same user's other session; failed logins with unknown names are logged without the name.
- Known limitations:
  - Someone with this Windows account can read the database password and rewrite the whole audit log. The chain detects edits, it does not prevent them.
  - The outbound block covers Python. The browser is limited by its settings, and tests watch it only for short periods. The firewall rule covers our own programs only, not WebView2, and needs admin rights that the per-user installer does not have (M9.5).
  - If PostgreSQL dies while the app is open, the page locks and the app must be reopened; it does not restart the database.
  - The database passwords are tied to the Windows account (DPAPI). A forced Windows password reset may make them unreadable; there is no recovery procedure yet (M9.6).
  - After a crash PostgreSQL may run (loopback only, password-protected) until the next start.
  - BitLocker state is shown by `doctor` only, not in the app (M9.5).
  - The UI texts name 15 minutes and 10 characters even if the config is changed.
  - Tamil texts need review by a native speaker (M8.3).

## 2026-12-03 — Kickoff
- Starter kit created: docs, configs, benchmark generator + scorer + baselines (oracle PASS; refuse/hallucinate/grep FAIL — see `benchmarks/RESULTS.md`).
- Next: **M0.1**.
