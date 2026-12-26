---
description: Run the QA evaluation and record results
---
1. `make bench-oracle` (scorer sanity, must PASS), then `make eval-qa` (product). Compare every metric with the gates in `docs/06_TEST_PLAN.md`.
2. Report per-language (EN/TA/Tanglish) and per-kind breakdown (`score_qa.py --show`).
3. Run `python benchmarks/qa/check_documents.py` on generated report/letter/email (FR-4.3/12.3/12.4).
4. Append results (model release id, prompt version, analysis.yaml version, date) to `benchmarks/RESULTS.md` and `docs/MODEL_CARD.md`.
5. If a gate fails, propose the top 3 fixes ranked by expected gain (usually: planner few-shots, tool coverage, glossary, bigger model tier).
