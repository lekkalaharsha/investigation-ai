# 03 — Data Model (PostgreSQL 16, local)

All tables: `id UUID PK`, `created_at`, `updated_at` (UTC). `case_id` on everything case-scoped; row-level policies (RLS) restrict
to the session's current case for IO queries (defence in depth for FR-11.3).

## Identity & access
- **users** — username, password_hash, role ENUM(io, admin), active, failed_logins, locked_until, last_login
- **sessions** — user_id, computer_name, started_at, ended_at, locked BOOL (idle lock), model_release_id (FR-15.9)

## Cases & files
- **cases** — crime_no, incident_date, station, district, description, status, owner_id, evidence_folder (one), output_folder (system-managed, excluded from scans), last_activity_at
- **files** — case_id, rel_path, size, mtime, **sha256**, first_read_at, detected_type ENUM(cdr, ipdr, caf, bank, other, unknown), type_confirmed BOOL, type_corrected_by, status ENUM(ready, needs_ocr, unsupported, unreadable, parsed, failed), status_reason
- **import_runs** — file_id, rows_read, rows_ok, rows_rejected, warnings JSONB, started_at, finished_at, job_id
- **rejected_rows** — import_run_id, row_no, reason, raw_text   (FR-5.6; never silent)
- **layouts** — kind, name, header_signature, column_map JSONB, date_format, built_in BOOL   (operator/bank profiles; IO-confirmed mappings saved)

## Parsed records (every row: `file_id`, `row_no` (1-based data-row ordinal) or `page_no`)
- **cdr_records** — msisdn, other_party, direction, call_type, start_ts, duration_s, imei, imsi, cell_id, tower, raw JSONB
- **ipdr_sessions** — subscriber_id, private_ip, private_port, public_ip, public_port, dest_ip, dest_port, start_ts, end_ts, bytes_up, bytes_down
- **caf_subscribers** — msisdn, name, father_spouse, dob, address, id_type, id_number, iccid, imei_activation, activation_date, operator, circle
- **bank_transactions** — account_no, txn_ts, narration, debit, credit, balance, mode ENUM(upi, neft, imps, atm, cash, other), counterparty_name, counterparty_acct, counterparty_vpa, reference_no
- **other_documents** — text rows / pages for notes; FTS (`tsvector`) + trigram
- **ocr_pages** — file_id, page_no, text, confidence, flagged BOOL   (optional section 6; label "processed extract (OCR)")

## Cross-case index (FR-2.4)
- **entity_index** — owner_id, case_id, kind ENUM(phone, imei, account, name, ip, vpa), value_norm, file_id, row_no|page_no
  (query: same `(owner_id, kind, value_norm)` in ≥ 2 cases → link with both source records)

## Chat & memory (case-scoped)
- **chats** — case_id, session_id, started_at, model_release_id
- **messages** — chat_id, role, text, lang, tool_calls JSONB, citations JSONB, guard_result JSONB, created_at
- **summaries** — case_id, upto_message_id, text   (FR-11.2; never joined across cases)

## Documents
- **templates** — owner_id, name, kind ENUM(report, letter, email), body (docx bytes / text), placeholders JSONB, created_at   (stored on first use, offered for reuse)
- **documents** — case_id, kind, template_id, version INT, path, sha256, generated_by, generated_at, model_release_id, source_file_ids UUID[]   (new version each time)

## Jobs & audit
- **jobs** — case_id, kind, params JSONB, status ENUM(queued, running, done, failed, cancelled), checkpoint JSONB, attempts, error   (resume on start)
- **audit_log** — seq BIGSERIAL, ts, user_id, computer_name, action, case_id, file_id/ref, payload JSONB (**no case values**; ids/counts only), model_release_id, prev_hash, hash. App DB role: INSERT, SELECT only (+ trigger blocking UPDATE/DELETE/TRUNCATE).
- **model_releases** — name, version, sha256, base_model, licence, installed_at, active
- **anon_exports** — admin_id, scope, token_key_id, created_at, sha256   (FR-15.6)
