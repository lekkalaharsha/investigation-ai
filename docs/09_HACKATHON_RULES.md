# 09 — Hackathon Rules, Format & Judging

Status as of 2026-12-03. Sources: the organiser poster (Instagram @tncybercrimeoff, seen 27 Nov 2026) and the three official problem-statement PDFs.

## A. Confirmed for 2026
- **TN Police Hackathon 2026**, hosted by the **Cyber Crime Wing, Tamil Nadu Police**. Theme: Agentic AI for cybercrime.
- Problem statements: (1) Agentic AI for Cybercrime Investigation ← **this kit** · (2) Agentic AI for Cyber Patrolling & Digital Intelligence · (3) Agentic AI-Powered Interactive Honeypots.
- **Abstract submission deadline: 27 Dec 2026. Event/finale: 29 Jan 2027.**
- Prizes: ₹1,00,000 / ₹75,000 / ₹50,000; mementos + certificates for the first 10 finalists.
- Registration: `https://bit.ly/TNPOLICEHACKATHON2026` · Problem statements: `https://bit.ly/TNPOLICECCWHACKATHON2026` (open the form and paste its rules in §E).

## B. Binding conditions for this problem (the PDF)
Local desktop app; PostgreSQL on the same machine; AI model local; no external API; works offline; roles IO/Admin; append-only audit; model release name+version+SHA-256 in the audit; evaluation report on held-out data with accuracy, Tamil/English/mixed quality, correct refusal and fabrication rate; model documentation; minimum hardware stated; anonymised-only export. Mapped to FR-1…FR-16 in `00_REQUIREMENTS.md`.

## C. How earlier editions ran (likely, not confirmed for 2026)
2024 edition: abstracts (315) → jury of IIT Madras + ELCOT shortlisted 54 on suitability, usability, technical and economic feasibility, scalability, deployment potential → 2-day presentation at the DGP office → 15 selected on alignment with police requirements, innovation, design durability. Expect abstract → shortlist → live presentation in Chennai.

## D. Judging criteria we design for
| Criterion | How the kit answers it |
|---|---|
| Suitability to police requirements | Every FR traced to a test (`06_TEST_PLAN.md`); Tamil-first; template-driven letters |
| Usability | Plain Tamil/English labels; confirm-before-parse; "what next?" |
| Technical feasibility | Runs offline on one laptop; measured benchmarks; open scorer |
| Economic feasibility | Open-licence model + open-source stack; no paid APIs |
| Scalability | 100k-row CDR; job queue; model tiers per hardware |
| Deployment potential | Single installer, per-user, no Docker, no admin server |
| Innovation | Tools-first answering + citation guard; published fabrication rate; injection-resistant |
| Design durability | Config-driven rules, versioned prompts, release manifests, CI |

## E. 2026 official rules (paste here)
```
<paste the registration form / rules text here>
```

## F. Unknowns to resolve now
- [ ] Eligibility, team size, IP/ownership of submitted code · [ ] Abstract format/length (prototype/video?) · [ ] Finale venue, demo time limit, hardware/internet provided
- [ ] Whether sample data (redacted CDR/IPDR/CAF/bank) will be shared · [ ] Whether evaluation will be on organiser-provided data (then keep layouts configurable)
