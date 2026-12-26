# PROGRESS (living log — newest on top)

Format per entry:
```
## YYYY-MM-DD — <task id> <title>
- Changed: …
- Tests: … (pass/fail counts)
- FR covered: …
- Known limitations / follow-ups: …
```

## 2026-12-26 — M0 Foundation
- Changed: embedded PostgreSQL 16.16 manager, config loader, allow-list logger, outbound block, accounts/roles/lockout/idle lock, hash-chained audit log, desktop window, setup/login/lock/admin screens in Tamil + English, `doctor` checks for BitLocker and WebView2.
- Order: M0.1, .4, .8, .7, .2, .6, .5, .3 (later ones needed the earlier ones).
- Tests: 191 passed, 0 skipped (full run). `make lint` and `make bench-oracle` pass.
- FR covered: 1.1–1.4, 13.1–13.3, 14.1–14.3 (M0 share), NFR-Sec.
- Found in the real window, not by unit tests: WebView2 contacted a Microsoft address in 3 of 5 runs. SmartScreen is the likely cause, inferred from on/off runs (the host was never identified): with it switched off, 0 of 7 runs. The app now switches it off before the first page loads and refuses to load the page otherwise; `test_window.py` checks both.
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
