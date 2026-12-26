# Model card (draft: no model selected yet)

| Item | Value |
|---|---|
| Base model, version | **Not selected.** Candidates: Qwen3-4B-Instruct Q4_K_M, Qwen2.5-7B-Instruct Q4_K_M |
| Licence | Both publishers state Apache 2.0; confirm before shipping weights |
| Fine-tuning | None. No case data is used for training |
| Runtime | llama.cpp `llama-server`, on this computer only, temperature 0 |
| What the model does | Chooses one of 24 fixed analyses and their arguments; rewords the result |
| What it cannot do | Read files or the database, run SQL, send anything, add identifiers (checked by code) |
| Languages | Tamil, English; Tamil written in English letters is answered in English |
| Intended use | Aid to an investigating officer who verifies every finding |
| Not for | Conclusions of guilt, legal advice, use without source checking |
| Measured accuracy, latency | **Not measured.** Fill from `colab/` results |
| Minimum hardware | **Not established.** Target 16 GB RAM, no GPU |
| Release id | `file name:first 16 hex of SHA-256`, recorded in the audit log |
