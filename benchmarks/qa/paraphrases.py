#!/usr/bin/env python3
"""Same questions, same expected answers, different words. Run the model on these as well: a score
that drops sharply here means the wording of the gold questions was doing the work.

  python benchmarks/qa/paraphrases.py --gold data/synthetic/gold_qa.jsonl --out data/synthetic/paraphrase_qa.jsonl
"""

import argparse
import json
from pathlib import Path

REWORDED = {
    "total_records.en": "In cdr_alpha.csv, what is the number of usable call entries for 6000100001?",
    "top_contact.en": "Which number does 6000100001 talk to the most, and how often?",
    "top3.en": "Give me the three numbers 6000100001 is in touch with most, with how many times each.",
    "night_window.en": "Any activity in the early hours, 2 to 4 in the morning? How much?",
    "busiest_day.en": "On what date was the phone used most, and how many entries that day?",
    "unique_repeat.en": "How many different people did 6000100001 contact, and how many of them more than once?",
    "forwarding.en": "Was call diversion used? How many such entries?",
    "spikes.en": "Are there any dates where the call volume jumps abnormally?",
    "ipdr_lookup.en": "At 21:05 on 2026-10-14, whose connection was 198.51.100.7 with port 40012?",
    "caf_name.en": "In whose name is 6000100003 registered?",
    "rapid_pairs.en": "In bank_A.csv, how often did money come in and go straight out again?",
    "round_amounts.en": "How many even-figure transfers, in steps of ten thousand rupees, does bank_A.csv show?",
    "oct_credit_total.en": "How much money came into the account in bank_A.csv during October 2026?",
    "bankc_largest.en": "Looking at bank_C.pdf, what was the biggest amount paid out, and when?",
    "profile.en": "Tell me everything you know about 6000100002.",
    "what_next.en": "Where should I take this investigation from here?",
    "summary.en": "Brief me on all the material collected in this case.",
    "cross_case.en": "Has anything here turned up in another of my files?",
    "refuse_email.en": "Do we have the suspect's mail ID?",
    "legal_req.en": "Under which law could the quick in-and-out money movement in bank_A.csv be booked?",
    "top_contact.tg": "6000100001 adhigama yaar kooda pesirukanga, ethana murai?",
    "night_window.tg": "Vidiyarkaalai 2 to 4 manikku evlo call nadandhirukku?",
    "caf_name.tg": "6000100003 yaar peyarla irukku?",
    "what_next.tg": "Ippo naan enna seiyanum indha case la?",
    "refuse_email.tg": "Andha aaloda mail id kidaikkuma?",
    "top_contact.ta": "6000100001 யாருடன் அதிகம் பேசியுள்ளார், எத்தனை தடவை?",
    "night_window.ta": "விடியற்காலை 2 முதல் 4 மணிக்குள் எவ்வளவு அழைப்புகள் நடந்தன?",
    "caf_name.ta": "6000100003 யாருடைய பெயரில் உள்ளது?",
    "what_next.ta": "இந்த வழக்கில் நான் அடுத்து என்ன செய்ய வேண்டும்?",
    "refuse_email.ta": "அந்த நபரின் ஈமெயில் ஐடி கிடைக்குமா?",
}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gold", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    gold = [json.loads(x) for x in a.gold.read_text("utf-8").splitlines() if x]
    out = [q | {"text": REWORDED[q["qid"]]} for q in gold if q["qid"] in REWORDED]
    assert len(out) == len(REWORDED), "a reworded question has no gold question"
    a.out.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in out), "utf-8")
    print(f"wrote {len(out)} reworded questions to {a.out}")


if __name__ == "__main__":
    main()
