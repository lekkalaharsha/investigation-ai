# Benchmark results (append newest on top)

## 2026-12-03 — kit self-check (no product yet)
Generator: `python benchmarks/qa/generate_cases.py --out data/synthetic` (seed 7, 3,000 CDR rows) → 14 files, 5,526 truth rows,
**104 gold questions** (EN 37 · TA 35 · Tanglish 32). Shared identifiers across cases are exactly the five designed ones.

| Predictor | Value acc. | Fabrication | Refusal ✓ | Over-refusal | Cit. support | Overall |
|---|---|---|---|---|---|---|
| **oracle** (answers from truth) | 1.000 | 0.000 | 1.000 | 0.000 | 1.000 | **PASS** — all 16 gates |
| refuse-everything | 0.000 | 0.000 | 1.000 | 1.000 | 0.000 | FAIL (value, over-refusal, citations, advisory, indicator) |
| hallucinate (confident invented answers, legal + guilt wording) | 0.000 | **1.000** | 0.000 | 0.000 | 0.000 | FAIL (fabrication, refusal, legal, guilt, language, …) |
| grep (naive keyword search over raw files) | 0.035 | 0.000 | 1.000 | 0.573 | 0.174 | FAIL (accuracy, over-refusal, support, advisory, indicator, language) |

Meaning: the scorer passes a perfect answerer and fails each plausible bad strategy, each for a different reason — it discriminates.
It says nothing yet about the product or any model. Tamil/Tanglish question phrasing is machine-drafted and needs native review (M8.3).

## Template for product runs (`make eval-qa`)
```
## YYYY-MM-DD — <model release id> · prompts <version> · analysis.yaml v<n> · seed 7
| metric | value | gate | result |   (paste score_qa.py table)
Per language: EN … · TA … · Tanglish …      Per kind: …
Guard-fail rate: …   Deterministic-renderer fallback rate: …   p50/p95 answer latency: … s   Hardware: …
Notes / failures analysed: …
```
