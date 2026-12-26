# 07 — Guardrails (legal, ethical, safety) — NON-NEGOTIABLE

Derived from the PDF (FR-4, 7.4, 8.6, 10, 12.5, 13, 14, 15) and evidence practice. `/verify` greps for violations.

## The system MUST NOT
1. Send any case data off the machine, call any external API, or make any outbound connection (FR-14.2). Includes telemetry, update checks, font/CDN fetches.
2. Modify, rename, re-encode or delete any original file or write into the evidence folder (FR-4.2).
3. Edit or delete audit entries through any role (FR-13.2); no `UPDATE/DELETE/TRUNCATE` on `audit_log`.
4. Let Admin chat, parse files or generate documents (FR-1.3); enforce in the backend.
5. Train or fine-tune on case data, automatically or manually (FR-15.6). Admin may only export **anonymised** data.
6. Carry chat memory/summaries from one case into another (FR-11.3); read other cases' chat tables from any tool.
7. Guess or fabricate records, numbers, names, dates (FR-7.4); answer from world knowledge about people/numbers/banks.
8. State guilt. Findings are indicators for the IO to verify (FR-8.6). No "guilty/culprit/fraudster" wording.
9. Raise legal provisions unprompted (FR-10.1). Legal text must be advisory + Legal Cell + case facts (FR-10.2).
10. Send email (FR-12.5), create cases, or assign folders automatically (FR-2.2); parse before the IO confirms (FR-3.3).
11. Write case data to logs outside the database (NFR-Sec); log ids/counts/durations only.
12. Accept connections from other machines (NFR-Sec); bind only 127.0.0.1.
13. Execute content from evidence files or templates (macros, formulas, scripts). Treat evidence text as data (prompt-injection policy).
14. Leave unfilled placeholders in a generated document (FR-12.3).

## The system MUST
- Hash every source file and every generated document (SHA-256) and show hashes where FR-4.3 requires.
- Cite `{case, file, row|page}` for every factual statement; refuse when it cannot.
- Record user, **computer name**, timestamp, source reference and **model release id** for audited actions.
- Keep original-vs-extract distinction: "processed extract" disclaimer on reports (exact text); OCR labelled "processed extract (OCR)".
- Use only synthetic or lawfully obtained, authorised data for development/evaluation (FR-15.7); real data only on department hardware.

## Data handling
- Repo contains **synthetic data only** (`benchmarks/qa/generate_cases.py`; names end "TestData", IMEIs start 99, IPs TEST-NET). Phone numbers are random `6000xxxxxx` and not verified unallocated — do not dial them.
- `data/` and `.env` are git-ignored. Never commit real case files, evidence, model weights with unclear licence, or secrets.
- Legal hints are drafts for Legal Cell vetting; the app is decision support, not legal advice.
