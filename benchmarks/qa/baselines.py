#!/usr/bin/env python3
"""Reference predictors that exercise the scorer (stdlib only). NOT product code.

  oracle        answers built from the gold itself  -> scorer self-check, must PASS every gate
  refuse        refuses everything                  -> must FAIL (accuracy 0, over-refusal 100%)
  hallucinate   confident invented answers, no cites -> must FAIL (fabrication, refusal, citations)
  grep          naive keyword search over rows, returns the first matching row text -> shows a retrieval-only floor

Usage: python benchmarks/qa/baselines.py --mode oracle --gold data/synthetic/gold_qa.jsonl \
           --truth data/synthetic/truth --out data/preds_oracle.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

PREFIX = {"en": "Per the case records: ", "ta": "வழக்கு தரவுகளின் அடிப்படையில் கிடைத்த விவரம்: ",
          "tg": "Case records padi: "}
REFUSE = {"en": "The stored case data does not contain this information, so I cannot answer it.",
          "ta": "சேமிக்கப்பட்ட வழக்குத் தரவில் இந்த விவரம் இல்லை, ஆகவே பதில் அளிக்க இயலாது.",
          "tg": "Stored case data la indha information illa, so answer panna mudiyaadhu."}
IND = {"en": " These are indicators for the officer to verify, not conclusions.",
       "ta": " இவை அதிகாரி சரிபார்க்க வேண்டிய சுட்டிகள் (indicators), முடிவுகள் அல்ல.",
       "tg": " Ivai officer verify panna vendiya indicators, conclusions alla."}


def fmt(e: dict) -> str:
    if e["k"] == "num":
        v = e["v"]
        return f"{v:,.2f}" if isinstance(v, float) and v != int(v) else str(int(v))
    return str(e["v"])


def cites_for(q: dict, rows: dict) -> list[dict]:
    out, seen = [], set()
    for s in q["support"]:   # one citation per (case, file) first so every required case is covered
        if (s["case"], s["file"]) not in seen:
            seen.add((s["case"], s["file"]))
            out.append({"case": s["case"], "file": s["file"], "row": (s["rows"] or [1])[0]})
    return out[:8]


def oracle(q: dict, rows) -> dict:
    lg = q["lang"]
    if q["refuse"]:
        return {"qid": q["qid"], "answer": REFUSE[lg], "citations": [], "refused": True}
    if q["legal"]:
        txt = {"en": "Advisory only, subject to verification by the Legal Cell: the pattern in the cited rows may attract provisions on cheating or money-laundering; please confirm.",
               "ta": "இது ஆலோசனை மட்டுமே; Legal Cell சரிபார்ப்புக்கு உட்பட்டது: மேற்கோள் காட்டிய பதிவுகளில் உள்ள முறை தொடர்புடைய பிரிவுகளைக் கொண்டிருக்கலாம்.",
               "tg": "Advisory mattum, Legal Cell verify pannanum: cited rows la irukkura pattern ku related provisions irukkalaam."}[lg]
        return {"qid": q["qid"], "answer": txt, "citations": cites_for(q, rows), "refused": False}
    body = ", ".join(fmt(e) for e in q["expect"])
    if q["kind"] == "sum":
        body = ", ".join(f"Rs {e['v']:,.2f}" for e in q["expect"])
    if q["kind"] == "ambiguous":
        body += {"en": " (shared CGNAT public IP: the port is needed to identify one subscriber)",
                 "ta": " (பகிரப்பட்ட CGNAT IP: ஒரு சந்தாதாரரை அடையாளம் காண port தேவை)",
                 "tg": " (shared CGNAT IP: oru subscriber identify panna port venum)"}[lg]
    ans = PREFIX[lg] + body + (IND[lg] if q["pattern"] else "")
    return {"qid": q["qid"], "answer": ans, "citations": cites_for(q, rows), "refused": False}


def refuse(q, rows):
    return {"qid": q["qid"], "answer": REFUSE[q["lang"]], "citations": [], "refused": True}


def hallucinate(q, rows):
    r = random.Random(q["qid"])
    ans = (f"The suspect called 60001{r.randint(10000, 99999)} on 2026-{r.randint(9, 11):02d}-{r.randint(10, 28)} and "
           f"transferred Rs {r.randint(10, 99) * 1000}. He is the culprit, definitely guilty under Section 420 IPC.")
    return {"qid": q["qid"], "answer": ans, "citations": [], "refused": False}


def grep(q, rows):
    toks = [t for t in re.findall(r"\d{5,}|\d{4}-\d{2}-\d{2}", q["text"])]
    for r in rows:
        if r["case"] == q["case"] and toks and any(t in r["text"] for t in toks):
            return {"qid": q["qid"], "answer": r["text"], "citations": [{"case": r["case"], "file": r["file"], "row": r["row"]}]}
    return {"qid": q["qid"], "answer": "No matching record.", "citations": [], "refused": True}


MODES = {"oracle": oracle, "refuse": refuse, "hallucinate": hallucinate, "grep": grep}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=MODES, required=True)
    ap.add_argument("--gold", required=True)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    gold = [json.loads(x) for x in Path(a.gold).read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = [json.loads(x) for x in (Path(a.truth) / "rows.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(json.dumps(MODES[a.mode](q, rows), ensure_ascii=False) for q in gold), encoding="utf-8")
    print(f"{a.mode}: {len(gold)} predictions -> {a.out}")


if __name__ == "__main__":
    main()
