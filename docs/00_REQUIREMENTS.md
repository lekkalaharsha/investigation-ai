# 00 — Requirements (from the official PDF "AI Investigation Chat & CoWork System — Functional Requirements")

**IDs verified against `problem_statements/1_Cybercrime_Investigation.pdf`.** The `.txt` extraction scrambles the table
columns (IDs drift onto the wrong sentence in sections 1–5, 12, 15) — never cite from the .txt.
Priority: **M** = Mandatory · **O** = Optional (section 6, OCR). Users: **IO** (Investigating Officer), **Admin**.

**Scope.** Local desktop app on the IO's computer; links a case to a folder of records (CDR, IPDR, CAF, bank statements, other);
AI chat in Tamil/English; guidance; reports, letters, email drafts. Model runs locally; case data leaves the machine only
after an Admin anonymises it (FR-15.6).

## 1 Authentication & Access Control
- **FR-1.1 M** Login (username + password) before any case data.
- **FR-1.2 M** Two roles: IO and Admin.
- **FR-1.3 M** Roles enforced **at the backend**, not only by hiding UI. Admin **cannot** use chat, parse files or generate documents.
- **FR-1.4 M** Passwords hashed (bcrypt or equivalent). App locks its own screen after configurable inactivity (default 30 min) and needs the password to unlock (app only, not the OS screen).

## 2 Case Management
- **FR-2.1 M** Create any number of cases: crime number, incident date, station, district, description.
- **FR-2.2 M** Each case linked to **exactly one** folder (local/connected drive) chosen **manually**; never auto-create cases or auto-assign folders.
- **FR-2.3 M** List cases with status + most recent activity; reopen with full history.
- **FR-2.4 M** Chat history/memory **separate per case**; but identify data **common to more than one of the IO's cases** (phone, IMEI, account, name, IP) and show the connection **citing case and source record** for each match.

## 3 Folder Scanning & File Intake
- **FR-3.1 M** On assignment, scan folder; identify type of each file (CSV, XLSX/XLS, native PDF, scanned PDF, image, text, unsupported).
- **FR-3.2 M** Inventory table: name, detected record type, size, status (ready / needs OCR / unsupported); then **await instructions**.
- **FR-3.3 M** Parse nothing until the IO confirms; allow selecting a subset.
- **FR-3.4 M** Detect record type (CDR, IPDR, CAF, Bank Statement, Other) from headers/content; IO can correct misclassification.
- **FR-3.5 M** Unsupported/unreadable files reported with reason and skipped without stopping the rest.

## 4 Evidence Integrity
- **FR-4.1 M** SHA-256 of each file's raw bytes at first read, before processing; store with name, size, timestamp.
- **FR-4.2 M** Never modify, rename, re-encode or delete originals; open folder **read-only**.
- **FR-4.3 M** Every **report** has: case number, source file names + SHA-256, generating user, timestamp, and the exact disclaimer **"This document is a processed extract. Original files are preserved unaltered."** **Letters and email drafts** have case number, user, timestamp — but **not** source names/hashes/disclaimer.
- **FR-4.4 M** Generated documents are hashed and logged; regeneration creates a **new version**, never overwrites.

## 5 Record Parsing
- **FR-5.1 M** CDR in CSV and XLSX/XLS, including **metadata lines above the header**; store calling/called number, date-time, duration, call type, IMEI, IMSI, cell ID, tower location.
- **FR-5.2 M** IPDR: source/destination IP, ports, session start/end, data volume, public IP/NAT details where present.
- **FR-5.3 M** CAF from CSV/XLSX/**text-layer PDF**: name, father/spouse, DOB, address, ID type+number, SIM/ICCID, IMEI at activation, activation date, operator, circle.
- **FR-5.4 M** Bank statements CSV/XLSX/**PDF** → transactions (date, narration, debit, credit, balance, mode, counterparty, UPI/reference no.); handle **different banks' layouts**.
- **FR-5.5 M** Every parsed row keeps a link to source file + row/page.
- **FR-5.6 M** Import summary: rows read, rows rejected **with reasons**, warnings. Never discard silently.

## 6 OCR for Scanned Documents (all Optional)
- **FR-6.1 O** Mark PDFs/images with no text layer "needs OCR".
- **FR-6.2 O** OCR local, page by page, only when the IO starts it; confidence per page.
- **FR-6.3 O** OCR output stored separately, labelled "processed extract (OCR)".
- **FR-6.4 O** Below a configurable confidence threshold, flag fields for IO review before use.
- **FR-6.5 O** Answers using OCR text say so and show the confidence.

## 7 Chat Interface
- **FR-7.1 M** Chat window in the desktop app, free-form questions about the active case.
- **FR-7.2 M** Tamil, English or mixed input; respond **in the language used**.
- **FR-7.3 M** Answers from the case's stored data + common data linked from the IO's other cases; **every factual answer cites source (case, file, row/page)**.
- **FR-7.4 M** If the data lacks the answer, say so; **never guess or fabricate** records, numbers, names, dates.
- **FR-7.5 M** Follow-ups that refer to earlier questions ("and the same number last month?").

## 8 Analysis & Correlation
- **FR-8.1 M** Number profile: CDR activity, IPDR sessions, CAF details, bank links where available.
- **FR-8.2 M** Top contacts, busiest days, calls in a time window (e.g. 2–4 am), first/last call per day, unique vs repeat contacts.
- **FR-8.3 M** Match calls with bank transactions within a **configurable time window**; match IPDR IPs against other case data.
- **FR-8.4 M** Detect call forwarding, night-time activity, activity spikes.
- **FR-8.5 M** Detect rapid credit-then-debit sequences and round-amount transfers.
- **FR-8.6 M** Present findings as **indicators for the IO to verify, not conclusions of guilt**; AI-produced findings must cite records.

## 9 Investigation Guidance
- **FR-9.1 M** "What next?" → suggested steps from gaps and leads (e.g. request CDR of a frequent contact, verify a CAF address, trace a recipient account).
- **FR-9.2 M** Each step states the finding that prompted it and the record it came from.
- **FR-9.3 M** On request, structured case summary of all evidence so far.

## 10 Legal Guidance
- **FR-10.1 M** Suggest provisions (BNS/IPC, IT Act, PMLA, TRAI, BSA/BNSS) **only when asked**; never unprompted.
- **FR-10.2 M** Every suggestion marked **advisory, subject to Legal Cell verification**, and referencing the supporting case facts.

## 11 Memory & Persistence
- **FR-11.1 M** All chat messages stored per case in local PostgreSQL; restored on reopen.
- **FR-11.2 M** AI can access earlier conversation in the same case, using stored **summaries** beyond the context limit.
- **FR-11.3 M** Memory **never** carried from one case to another.

## 12 Document Generation
- **FR-12.1 M** Request documents via chat any time, Tamil or English ("generate notice to Airtel").
- **FR-12.2 M** Reports, official letters (telecom operators, banks), email drafts in the format of a **template the IO supplies at generation time**; each template is stored and offered for reuse.
- **FR-12.3 M** Populate from case data; **no placeholder text left unfilled**; first ask the IO for missing mandatory fields.
- **FR-12.4 M** Reports/letters as **PDF and DOCX**; email drafts as **plain text**.
- **FR-12.5 M** Never send email; drafts only.
- **FR-12.6 M** Documents saved in a system-managed **output folder per case**, separate from the evidence folder, listed with version/author/timestamp; output folder **excluded from all scans/rescans**.

## 13 Audit Trail
- **FR-13.1 M** Log every login, case access, folder assignment, file scan, parse, OCR run, analysis query, document generation, export — with user, **computer name**, timestamp, source file reference.
- **FR-13.2 M** Append-only; no role (incl. Admin) can edit/delete through the app.
- **FR-13.3 M** Admin can view and export the audit log.

## 14 Local Deployment & Offline Operation
- **FR-14.1 M** Desktop app on the IO's own computer; structured data (cases, parsed records, chat, audit) in **PostgreSQL on that computer**; **no separate server**.
- **FR-14.2 M** Model runs locally; **no external API calls**, no automatic transmission of case data.
- **FR-14.3 M** Fully functional **without internet**.

## 15 Local AI Model
- **FR-15.1 M** Model selected, configured, tested by the dev team; no third-party hosted model.
- **FR-15.2 M** Open-licence model as supplied or adapted; **record base model, version, licence** and every prompt/rule/retrieval/tool component added.
- **FR-15.3 M** Performs sections 7, 9, 10, 12 in Tamil, English, mixed, including telecom, banking, legal terms.
- **FR-15.4 M** Answers **only from case data supplied at query time**, cites each fact, says when absent. Counts/totals/rankings/dates may come from the model **or** DB queries/code; if from the model, cite the rows.
- **FR-15.5 M** Behaviour rules (answer only from data, cite, legal only on request + advisory, indicators not guilt) are **built into config, prompts and checks and tested** — not UI-only.
- **FR-15.6 M** **No automatic training/fine-tuning on case data.** Admin may export, **anonymise** (redact personal/identifying details) and send to the dev team; **no un-anonymised data sent**. Otherwise case info reaches the model only at query time, only active case + FR-2.4 linked data.
- **FR-15.7 M** Training/adaptation/evaluation data must be synthetic or lawfully obtained (authorised if real persons).
- **FR-15.8 M** Training/adaptation/evaluation sends nothing to external services; final model + everything it needs shipped as a **self-contained offline package**.
- **FR-15.9 M** Each model release has **name, version, SHA-256 of its files**; **model version recorded in the audit log for every chat session and generated document**.
- **FR-15.10 M** Written model documentation: base model, configuration, adaptation, languages, intended use, limitations.
- **FR-15.11 M** Pre-acceptance evaluation on **held-out** data: accuracy vs known records, Tamil/English/mixed quality, **correct refusal when data absent**, **rate of fabricated statements**.
- **FR-15.12 M** Model sized for the IO's computer; **minimum hardware spec stated** by the team.

## 16 Non-Functional (summary table)
- **NFR-Perf** Parse a **100,000-row CDR in a few minutes**; structured chat queries answer **in seconds**.
- **NFR-Rel** One failed file/OCR page never halts a batch; IO can resume; **long jobs resume after app restart**.
- **NFR-Use** Designed for non-technical officers; main actions labelled in plain Tamil + English.
- **NFR-Sec** Data **encrypted at rest where supported**; app **accepts no connections from other machines**; **no case data written to logs outside the DB**.
