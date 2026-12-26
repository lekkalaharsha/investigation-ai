# Model Card — InvestigationAI local LLM (fill at M3.0 / M9; required by FR-15.9–15.12)

- **Release id:** `<name>-<version>-<release_sha256[:12]>` (from `MANIFEST.json`; written to every audit entry)
- **Release contents:** `model.gguf` + `prompts/` (versioned) + `config/analysis.yaml` + `MANIFEST.json` (`path:sha256` lines; `release_sha256` over the sorted lines). The app refuses to start the model on any mismatch.
- **Base model / version / licence / SHA-256 of weights / quantisation:**
- **Runtime:** llama.cpp `llama-server` build ___, context 8192, temperature 0
- **Used for:** (1) routing the question to typed tools (JSON-schema constrained), (2) phrasing the answer in the user's language from tool results only, (3) "what next?" and summary prose, (4) drafting report/letter/email text from case facts
- **Not used for:** computing counts/sums/rankings/matches (SQL/Python tools do), grading its own output (code guard does), legal provisions (curated advisory list), anything outside the machine
- **Training / tuning:** none on case data (FR-15.6). Any future tuning uses admin-exported **anonymised** data only.
- **Evaluation (date · gold set · result):** paste `score_qa.py` table + per-language breakdown + guard-fail rate + fallback rate (FR-15.11)
  - Value accuracy EN / TA / Tanglish:
  - Fabrication rate · correct-refusal rate · over-refusal:
  - Human Tamil rubric (20 questions, native reviewer): fluency / term correctness / tone:
- **Candidates compared at M3.0** (`config/models.yaml`): results table, chosen model and why (ADR-0002)
- **Known limitations:** Tamil term accuracy; names not covered by the fabrication check; real file layouts differ from synthetic; bank statements without times degrade call↔bank matching to day level
- **Minimum hardware (FR-15.12):** CPU tier ___ (CPU, RAM, tokens/s, p95 answer s) · GPU tier ___ (VRAM)
