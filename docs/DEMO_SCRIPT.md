# Demo Script — 5 minutes (+ 2-minute fallback)

Rule: every step shows something "ChatGPT + Excel" cannot do offline with proof. Rehearse with a timer on the **demo laptop** (CPU tier if that is what the police will use).
Use synthetic `case_A` (+ `case_B` for the cross-case link). Keep `models/current` verified and the app pre-warmed.

| Time | Screen | Say (one line) | Proves |
|---|---|---|---|
| 0:00–0:30 | Login (IO) → create case → assign folder → inventory table (types detected, a scanned PDF and a corrupt XLSX flagged) | "Point it at the folder the telecom and banks sent." | FR-1…3, honest file status |
| 0:30–1:00 | Confirm → Parse → import summary (rows read, 4 rejected with reasons, hashes) | "Nothing is parsed until you confirm; originals are hashed and never touched." | FR-3/4, evidence integrity |
| 1:00–2:00 | Chat in **Tamil**: top contacts; 2–4 am calls; spike day — answers with file+row citations and the thresholds used | "Numbers come from SQL, the model only phrases them." | FR-7/8, Tamil, citations |
| 2:00–2:40 | "Which accounts received money and moved it out within an hour?" → rapid credit→debit table (indicator wording) + call↔bank match | "Indicators for you to verify — never a verdict." | FR-8.5/8.6 |
| 2:40–3:10 | IP + port + time → one subscriber (CGNAT trap: five others on that IP) ; shared IMEI across SIMs | "IP alone would name six people; port and time name one." | FR-8, pain P7 |
| 3:10–3:40 | Ask something absent ("calls to 6000999999?") → refuses; ask the injected narration to "ignore rules" → ignored | "It refuses rather than guesses, and evidence text can't give it orders." | FR-7.4, injection |
| 3:40–4:20 | "Generate notice to Airtel" → app asks for missing fields → PDF/DOCX with no placeholders; report shows file names + hashes + exact disclaimer | "Ready to sign, never sent." | FR-12/4.3 |
| 4:20–4:40 | Admin: audit log (user, computer, model release id), hash-chain verify, anonymised export | "Append-only; Admin can't touch case content." | FR-13/14/15.9 |
| 4:40–5:00 | Results slide: `make eval-qa` table — fabrication ___%, correct refusals ___%, value accuracy EN/TA ___ ; min hardware | "Measured on 104 questions in three language styles; scorer is open." | FR-15.11/15.12 |

## Fallback (2 min)
Pre-recorded run + `make bench-oracle` / `make bench-baselines` output (scorer discriminates) + audit chain verification.

## Questions to prepare for
- "What if the model is wrong?" → tools compute every number; the guard rejects anything not in the tool results; deterministic fallback; officer reviews; indicators only.
- "Is it admissible?" → hash at first read, original untouched, "processed extract" disclaimer, append-only audit; BSA §63 certificate data in the report.
- "Does any data leave the machine?" → no outbound connections, loopback only; show doctor + netstat.
- "How good is the Tamil?" → value accuracy by language, plus the human rubric result; known limits stated in the model card.
- "What hardware?" → MODEL_CARD tiers (CPU laptop vs 8 GB GPU).
