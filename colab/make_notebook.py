"""Writes InvestigationAI_GPU_eval.ipynb. Edit the cells here, then run this file."""

import json
from pathlib import Path


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}


def code(text: str) -> dict:
    return {
        "cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
        "source": text.strip("\n").splitlines(keepends=True),
    }  # fmt: skip


CELLS = [
    md("""
# InvestigationAI: model evaluation on a GPU

**Synthetic data only. Never upload real case files, evidence or records to Colab.**

This runs the app's own import and answer pipeline with a local model and scores it on the benchmark
(FR-15.11). The desktop window is Windows-only and is not tested here.

Before you start: *Runtime → Change runtime type → GPU*. Then run the cells in order.
"""),
    md("## 1. Upload the code\nOn your PC, `make colab-zip` writes `investigation-ai-colab.zip`. Upload it when asked."),
    code("""
from google.colab import files
up = files.upload()
!rm -rf /content/iai && mkdir -p /content/iai && unzip -q -o "{next(iter(up))}" -d /content/iai
%cd /content/iai
!nvidia-smi
"""),
    md("## 2. PostgreSQL 16 (a throw-away server inside this Colab machine)"),
    code("""
!apt-get -qq install -y postgresql-common >/dev/null
!/usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y >/dev/null
!apt-get -qq install -y postgresql-16 >/dev/null
!pg_createcluster 16 iai --port=5440 --start
!su postgres -c "psql -p 5440 -c \\"ALTER USER postgres PASSWORD 'throwaway-colab-only'\\""
import os
os.environ["PGPASSWORD_EVAL"] = "throwaway-colab-only"
"""),
    md("## 3. Python packages and synthetic cases"),
    code("""
!python --version
!pip -q install --ignore-requires-python -e backend huggingface_hub
!python benchmarks/qa/generate_cases.py --out data/synthetic
!python benchmarks/qa/paraphrases.py --gold data/synthetic/gold_qa.jsonl --out data/synthetic/paraphrase_qa.jsonl
"""),
    md("## 4. Check the pipeline without a model\nAll gates should pass. If not, stop here."),
    code("!python benchmarks/qa/run_eval.py --mode oracle --pg-port 5440 --out /content/preds_oracle.jsonl"),
    md("""
## 5. Build llama-server with CUDA
The same program the desktop app uses, so results carry over. Takes several minutes.
Set `LLAMA_REF` to a release tag to pin it; the commit used is printed for the report.
"""),
    code("""
LLAMA_REF = "master"
!git clone -q https://github.com/ggml-org/llama.cpp /content/llama.cpp
!cd /content/llama.cpp && git checkout -q {LLAMA_REF} && git log -1 --format='llama.cpp commit %H %ad'
!cmake -S /content/llama.cpp -B /content/llama.cpp/build -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release >/dev/null
!cmake --build /content/llama.cpp/build --target llama-server -j 4 2>&1 | tail -3
BIN = "/content/llama.cpp/build/bin/llama-server"
"""),
    md("""
## 6. Download the models
Both are published by Qwen under Apache 2.0. Check the licence on each model page before shipping weights.
"""),
    code("""
from huggingface_hub import hf_hub_download
MODELS = {
    "qwen3-4b": [("Qwen/Qwen3-4B-GGUF", "Qwen3-4B-Q4_K_M.gguf")],
    "qwen2.5-7b": [("Qwen/Qwen2.5-7B-Instruct-GGUF", f"qwen2.5-7b-instruct-q4_k_m-0000{i}-of-00002.gguf") for i in (1, 2)],
}
PATHS = {name: [hf_hub_download(r, f, local_dir="/content/models") for r, f in parts][0] for name, parts in MODELS.items()}
!sha256sum /content/models/*.gguf
"""),
    md("""
## 7. Evaluate each model
Gold questions first, then the reworded ones. A large drop on the reworded set matters more than a
high score on the gold set. `drafts rejected by guard` shows how often the model tried to state
something that was not in the data.
"""),
    code("""
for name, path in PATHS.items():
    for label, questions in (("gold", "data/synthetic/gold_qa.jsonl"), ("reworded", "data/synthetic/paraphrase_qa.jsonl")):
        print(f"\\n===== {name} / {label} =====")
        !python benchmarks/qa/run_eval.py --mode llm --pg-port 5440 --llama-bin {BIN} --model-file {path} --gpu-layers 99 --questions {questions} --out /content/preds_{name}_{label}.jsonl | tee /content/score_{name}_{label}.txt | grep -v "^ *[0-9]*/"
"""),
    md("""
## 8. Optional: CPU only
The target is a 16 GB PC without a GPU, so GPU timings say nothing about it. This pass is slow and gives a
rough idea only: Colab's CPU is not the target PC.
"""),
    code("""
name = "qwen3-4b"
!python benchmarks/qa/run_eval.py --mode llm --pg-port 5440 --llama-bin {BIN} --model-file {PATHS[name]} --gpu-layers 0 --questions data/synthetic/paraphrase_qa.jsonl --out /content/preds_{name}_cpu.jsonl | grep -v "^ *[0-9]*/"
"""),
    md("## 9. Download the results\nSend these back to finish the model decision (ADR-0002) and the model card."),
    code("""
!cd /content && zip -q results.zip score_*.txt preds_*.jsonl
files.download("/content/results.zip")
"""),
]

notebook = {
    "cells": CELLS,
    "metadata": {"accelerator": "GPU", "kernelspec": {"name": "python3", "display_name": "Python 3"}},
    "nbformat": 4,
    "nbformat_minor": 5,
}
out = Path(__file__).with_name("InvestigationAI_GPU_eval.ipynb")
out.write_text(json.dumps(notebook, indent=1, ensure_ascii=False), encoding="utf-8")
print(out)
