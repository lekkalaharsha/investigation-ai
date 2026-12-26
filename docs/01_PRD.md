# 01 — Product Requirements: InvestigationAI

## One-line
Point the app at a case folder of CDR/IPDR/CAF/bank records, then **ask in Tamil or English** — get exact, cited answers, leads and
ready-to-sign drafts, on the officer's own laptop, with no data leaving it.

## Users
| Role | Who | Needs |
|---|---|---|
| **Investigating Officer (IO)** | Inspector/SI/constable, often not technical, often short-staffed (pain point P6) | Confirm files → ask questions → see exact numbers with sources → "what next?" → draft notices; Tamil in/out |
| **Administrator** | CCW tech officer | Users, audit view/export, model install/verify, **anonymised export**; cannot touch case content |

## Core workflows
1. **Login** → case list (status, last activity) → create case (crime no., date, station, district, description).
2. **Assign folder** (manual) → **inventory table** (name, detected type, size, status) → IO corrects types / selects files → **Parse** → **import summary** (rows read, rejected with reasons, warnings).
3. **Chat** (TA/EN/mixed): profile a number, top contacts, 2–4 am calls, spikes, rapid credit→debit, call↔bank matches, IP+port lookups, shared IMEI/IDs; follow-ups; every answer cites file+row/page; "not in the data" when absent.
4. **Cross-case links**: "this number also appears in case TN/CCW/0002/2026 (cdr_alpha_B.csv row 41)" — nothing else crosses.
5. **What next?** / **Summary** / **Legal (on request, advisory)**.
6. **Documents**: "generate notice to Airtel" → pick/supply template → app asks for missing fields → PDF + DOCX (report/letter) or TXT (email draft) → versioned, hashed, listed. Never sent.
7. **Admin**: audit view/export, user management, model release check, anonymised export for the dev team.

## Why this beats "ChatGPT + Excel" (pain points → features; see `/pain_points_research.md`)
P1 CDR too big for Excel → DB-backed analysis · P2 every operator/bank differs → layout engine + mapping UI · P3 SIM holder ≠ user → CAF anomalies as indicators ·
P4 mule layering → rapid credit→debit, round amounts, call↔bank · P5 notice grind → template drafts that refuse when particulars are missing ·
P6 staffing → Tamil, plain language, "what next?" · P7 CGNAT → IP+port+time only · P8 evidence rejected → hash at first read, audit, report disclaimer ·
P9 officers can't use ChatGPT → fully offline · **P10 hallucination → tools-first answers + citation guard + measured fabrication rate**.

## Scope (all Mandatory FRs) / Non-goals
In: FR-1…FR-5, 7…15 + NFR. Optional: FR-6 (OCR) after M7. Non-goals (MVP): sending email/notices, contacting suspects, cloud sync, multi-user LAN server,
training on case data, voice input, maps/graph UI beyond a simple link table.

## Success metrics (measured on synthetic gold, then on a department sample if provided)
Value accuracy ≥ 0.90 (Tamil ≥ 0.80) · **fabrication ≤ 2% of answers (target 0)** · correct refusal ≥ 95% · citation validity ≥ 98% ·
0 unprompted legal · 0 guilt wording · 100k-row CDR ≤ 3 min · answer ≤ 10 s · IO time for "profile this number" from ~hours in Excel to < 1 min.

## Minimum hardware (to be fixed by M3.0 benchmark; working assumption)
8-core CPU, 16 GB RAM, 50 GB SSD, GPU optional. Target tiers: **CPU-only** laptop (3–4B Q4 model, slower) and **8 GB VRAM** (7–9B Q4). Stated in `MODEL_CARD.md` (FR-15.12).
