# 08 — Review of this Kit (read before M0)

## Verdict
Problem 1 is the hardest of the three to *get right* and the easiest to *prove*: the PDF itself demands measured accuracy,
Tamil quality, correct refusal and fabrication rate (FR-15.11). The kit therefore ships the measurement first
(`benchmarks/qa`: synthetic cases, computed gold, deterministic scorer) and designs the product around the one idea that makes the
numbers good: **tools compute, the LLM phrases, a code guard verifies**.

## Decisions made (and why)
| # | Decision | Why |
|---|---|---|
| 1 | Desktop = pywebview + local FastAPI + **bundled** PostgreSQL + **bundled** llama.cpp | FR-14.1 "no separate server", FR-15.8 self-contained offline package; Docker Desktop on police PCs is a liability |
| 2 | Not the problem-2 Docker Compose design | Same team skills (Python/FastAPI/React) reused, deployment model replaced |
| 3 | Model chosen by benchmark (M3.0), 3–4B **and** 7–9B candidates | Tamil is where small models fail; FR-15.12 lets us state the hardware the winner needs |
| 4 | Gold answers **computed** from generated data, never hand-written | Hand-written gold drifts; rules in one place (`analysis.yaml` ↔ generator) |
| 5 | Scorer is deterministic and stdlib-only | Runs before the app exists; judges can re-run it |
| 6 | Requirement IDs taken from the **PDF**, not the .txt | The .txt scrambles table columns (verified) |
| 7 | Dates in answers are ISO | The guard can verify them; avoids Tamil month-name parsing |
| 8 | Legal hints from a curated YAML, not model memory | Statute recall from a small model is a fabrication risk |

## Self-check performed on this kit
- Generator runs (seeded): 14 files, 5,526 truth rows, 104 gold questions (37 EN / 35 TA / 32 Tanglish); asserts: unique top-3 contact counts, unique IPDR ip+port+time match; cross-case shared identifiers are **exactly** the 5 designed ones.
- Scorer: **oracle passes every gate**; `refuse`, `hallucinate` and `grep` baselines **fail** (see `benchmarks/RESULTS.md`).
- Requirement IDs re-read from the PDF tables (all FR-1.1 … FR-15.12 + NFR rows present in `00_REQUIREMENTS.md`).

## Known limitations of the benchmark (say so to judges)
1. **Tamil/Tanglish phrasing is machine-drafted by the kit author** — needs native-speaker review (M8.3). Tamil answer *quality* beyond value-match + script ratio needs a human rubric (see `benchmarks/README.md`).
2. Fabrication check covers phone/IMEI/account/ref numbers, IPs, dates, currency-marked amounts. It does **not** detect a wrong *name* or a wrong plain count — value accuracy catches the latter; names are checked only where gold expects them.
3. Synthetic data is cleaner than real exports: real operators add quirks (merged cells, `'` prefixed numbers, mixed date formats in one column, IST/UTC confusion, scanned bank PDFs). Get redacted samples from the organisers.
4. Bank statements in the kit carry timestamps; many real ones carry dates only → call↔bank matching degrades to day-level (the app must say so).
5. Synthetic phone numbers are random `6000xxxxxx` and could coincide with real subscribers; never dial them.

## Remaining risks
| Risk | Impact | Mitigation |
|---|---|---|
| Small local model weak in Tamil | Wrong/empty answers | Tools-first design: the LLM only routes + phrases; deterministic renderer fallback; bigger model on better hardware |
| Planner picks wrong tool | Wrong numbers | Constrained schema; `eval-qa` per kind; planner few-shots from the glossary; fallback "which of these did you mean?" |
| 100k-row parse too slow | NFR miss | COPY into PG, vectorised normalisation, M2.8 benchmark |
| Embedded PG/installer friction on locked-down PCs | Demo risk | Portable PG zip, no admin rights needed (per-user install), doctor checks; fallback: dev-mode run |
| Real PDFs (bank statements) vary wildly | Parser misses | Text-layer table extraction + layout profiles + IO mapping UI; unknown layout → "needs mapping", never guess |
| Prompt injection via narration/notes | Policy bypass | Data-block isolation + guard + canary benchmark |
| Event format unknown (abstract vs prototype) | Timing | Abstract due 27 Dec 2026; ask organisers (below) |

## Open questions for the organisers
1. Abstract format/length; is a working prototype or video required at abstract stage? Eligibility (students only? firms? team size)? IP terms for submitted source?
2. Finale format: pre-built product accepted? Demo hardware (do we bring our own laptop with the model)? Internet available?
3. Can you share **redacted samples** of real CDR/IPDR/CAF/bank files (even header rows) from 2–3 operators/banks? Which operators/banks are most common in TN?
4. Minimum hardware of the investigators' computers (RAM, GPU? Windows version? admin rights for install)?
5. Is the Tamil expected as Tamil script only, or also Tanglish (romanised)? Preferred glossary of telecom/banking terms?
6. Is Legal Cell willing to review the `legal_hints.yaml` list and the Section-63 BSA certificate data sheet?
7. Which file formats does the department actually receive bank statements in (PDF scans vs native)?

## What should win it
1. **A published fabrication rate** with the scorer and data open to the judges (nobody else will have one).
2. Correct refusals — it says "not in the data" and shows why.
3. Tamil that works on exact numbers (tools compute, so the model's Tamil only has to phrase).
4. Evidence handling that a court-facing officer recognises: hash at first read, read-only folder, append-only audit with model release id, exact disclaimer.
5. Privacy story: loopback-only, no outbound, anonymised-export-only path for improving the model.
