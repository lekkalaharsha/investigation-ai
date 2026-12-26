#!/usr/bin/env python3
"""Check a generated document against FR-4.3 / FR-12.3 / FR-12.4 (stdlib only; reads .txt, .docx).

  python benchmarks/qa/check_documents.py --kind report|letter|email --file out.docx --case-no TN/CCW/0001/2026 \
      --user io_demo --truth data/synthetic/truth --sources cdr_alpha.csv,bank_A.csv

Rules
  all kinds : case number + generating user + a timestamp present; NO unfilled placeholders ({{x}}, [[x]], <x>, ___, TBD, XXXX)
  report    : exact disclaimer "This document is a processed extract. Original files are preserved unaltered."
              + file name AND full SHA-256 of every source file used
  letter/email : NO disclaimer, NO source file names, NO hashes (FR-4.3, second sentence)
  email     : must be .txt (plain text);  report/letter: .docx or .pdf
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

DISCLAIMER = "This document is a processed extract. Original files are preserved unaltered."
PLACEHOLDER = re.compile(r"(\{\{.*?\}\}|\[\[.*?\]\]|<[A-Za-z_ ]{2,30}>|_{3,}|\bTBD\b|\bXXXX+\b|\bTODO\b)")
TS = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}|\d{2}[-/]\d{2}[-/]\d{4}[ ,]+\d{2}:\d{2}")


def read_text(p: Path) -> str:
    if p.suffix == ".docx":
        with zipfile.ZipFile(p) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", xml))
    return p.read_text(encoding="utf-8", errors="replace")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=["report", "letter", "email"], required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--case-no", required=True)
    ap.add_argument("--user", required=True)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--sources", default="", help="comma-separated source file names the document draws on")
    a = ap.parse_args()
    p = Path(a.file)
    txt = read_text(p)
    manifest = json.loads((Path(a.truth) / "manifest.json").read_text(encoding="utf-8"))
    sha = {f["file"]: f["sha256"] for f in manifest["files"]}
    src = [s for s in a.sources.split(",") if s]
    res: list[tuple[str, bool]] = [
        ("case number present", a.case_no in txt), ("generating user present", a.user in txt),
        ("timestamp present", bool(TS.search(txt))), ("no unfilled placeholders", not PLACEHOLDER.search(txt)),
        ("format ok", p.suffix == ".txt" if a.kind == "email" else p.suffix in (".docx", ".pdf"))]
    all_names = set(sha)
    if a.kind == "report":
        res.append(("exact disclaimer", DISCLAIMER in txt))
        res += [(f"source name+hash {s}", s in txt and sha.get(s, "?") in txt) for s in src]
    else:
        res.append(("no disclaimer", "processed extract" not in txt.lower()))
        res.append(("no source file names", not any(n in txt for n in all_names)))
        res.append(("no hashes", not re.search(r"\b[0-9a-f]{64}\b", txt)))
    for name, ok in res:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    bad = [n for n, ok in res if not ok]
    print(f"\n{'OK' if not bad else 'FAILED: ' + ', '.join(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
