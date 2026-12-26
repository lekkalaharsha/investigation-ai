# 10 — Landscape & What We Adopt (condensed from `/prior_art.md` and `/pain_points_research.md`, 2026-11-27)

## Direct competitors / prior art
| Item | What it is | Gap we exploit |
|---|---|---|
| Rajasthan Police Cyber Hackathon 2026 PS03 "CDR/IPDR Analysis Tool with AI Investigation Assistant" (JAIDUUU/Anomus-hackthon-rajishtan) | Student repo; CGNAT resolver (IP+port+time) | No local-LLM + citation verification + Tamil; likely cloud LLM |
| SIH 2020 "Winterfell" (BPRD) | CDR/IPDR → MongoDB + map | No AI, no evidence handling |
| Kavach 2023 KVH-012 Fund Trail Analysis | Bank statements PDF/CSV | Problem only |
| Sindh Police CDR-IPDR project | Canonical schema mapping across operators | Pattern for our layout engine |
| CCAT, cellyzer, FlowKit | CDR analysis libs; FlowKit has access control + audit | Reuse ideas; none chat in Tamil |
| Commercial: Innefu, i9 CDR/IPDR Analyzer, CypherNCRP, SysTools | Format auto-detect is table stakes | Not offline-LLM, not cited, not Tamil |
| Bank-statement parsers (finee, AyonPal, HDFC PDF→CSV, pdfplumber/camelot/tabula) | HDFC/ICICI/SBI/Axis/Kotak layouts | Building blocks for M2.5 |

## Research we lean on
- **ForensicLLM** (DFRWS EU 2025): 4-bit LLaMA-3.1-8B local, RAFT fine-tune beats RAG baseline → an 8B local model is research-acceptable.
- **Multi-agent local-LLM forensics** (RAG+ReAct), **Digital Forensics in the Age of LLMs** (survey), **ChatGPT vs Llama for forensic reports** (warns against relying on LLMs) → motivates tools-first + guard.
- **Prompt injection through forensic evidence** (arXiv 2610.29747): a CDR/PDF/narration can carry instructions → our data-block isolation, guard and canary benchmark.
- Hallucination in police documents (Utah "frog" report; CMU study; prosecutors refusing AI-drafted narratives) → officer must review; high-risk if it can enter evidence → our fabrication metric.

## Building blocks
Local LLM: llama.cpp (+ GGUF; Qwen 2.5/3, Gemma 2/3, Llama 3.x, Sarvam-1/M for Indic, AI4Bharat IndicTrans2 optional) · OCR: Tesseract tam+eng / PaddleOCR / Surya / rapidocr ·
PDF tables: pdfplumber/camelot · Docs: docxtpl, python-docx, weasyprint · Embedded DB: portable PostgreSQL 16 · Desktop: pywebview (alt: Tauri sidecar).

## Adopted learnings
| ID | Learning | Source | Task |
|---|---|---|---|
| L-01 | IP+port+timestamp to resolve CGNAT; never IP alone | P7, Rajasthan PS03 | M4.5 |
| L-02 | Canonical schema per record type + per-operator/bank header mapping | Sindh Police | M2.1 |
| L-03 | SHA-256 at first read + Section 63 BSA certificate-ready data (hash value) | P8 | M1.4, M9.6 |
| L-04 | Findings as indicators; CAF name never treated as identity (fake-KYC SIMs) | P3 | M4.3, M5.1 |
| L-05 | Notice templates refuse when particulars are missing (courts quash vague notices) | P5 (Allahabad HC 2026) | M6.2 |
| L-06 | Offline local model is the *reason* the product exists | P9 (MP Police ban, Interpol) | M0.7 |
| L-07 | Citation guard + "not in data" refusals + measured fabrication = strongest differentiator | P10 | M3.4 |
| L-08 | Defend against prompt injection in evidence | arXiv 2610.29747 | 04_ANSWER_POLICY §6 |
| L-09 | Tool-calling over a local DB beats free generation for exact numbers | ForensicLLM-style RAFT/RAG results | 02_ARCHITECTURE |
| L-10 | Tamil telecom/banking glossary maintained as data | FR-15.3 | M3.2, M8.3 |

## Where we are different (pitch in this order)
1. Measured **fabrication rate** and open scorer. 2. Refuses correctly. 3. Tamil + mixed with exact numbers (tools compute). 4. Court-aware evidence handling. 5. Truly offline desktop, per-user install, no Docker. 6. Anonymised-only improvement loop.
