# Document templates (FR-12)
Templates are `.docx` or `.txt` files with `{{ name }}` placeholders, replaced as plain text (nothing in a template is executed). Add the real department templates here (M6.1).

Placeholder convention: `{{ field_name }}` — values come from the case record, the tool results, or are asked from the IO.
**If any placeholder has no value, the app asks for it and refuses to generate** (FR-12.3). Output must never contain `{{`, `[ ]`, `XXXX` or `<...>`.

Fields normally required for a bank/operator notice: case number, police station, officer name + rank, date, addressee (bank/operator),
the specific account/number/IP+port+time requested, period, and the legal basis as supplied by the IO.
Reports carry the exact disclaimer text from `docs/00_REQUIREMENTS.md` (FR-4.3) and list source file names with SHA-256.
Letters and emails carry **no** disclaimer, file names or hashes (FR-12.3/12.4) — `benchmarks/qa/check_documents.py` verifies this.
