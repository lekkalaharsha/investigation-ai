"""The right tool and arguments for every gold question, written by hand.

Used to check tools, guard and templates without a model. It is NOT part of the app, and a score from
these plans says nothing about how well a model understands questions.
"""

OWNER, C1, C3 = "6000100001", "6000100002", "6000100003"
IMEI_B = "990000000000029"
_OCT = {"date_from": "2026-10-01", "date_to": "2026-10-31"}
_A = {"file": "bank_A.csv"}
_IPDR = {"ip": "198.51.100.7", "at": "2026-10-14T21:05:00"}

PLANS: dict[str, tuple[str, dict]] = {
    "total_records": ("record_count", {"number": OWNER, "file": "cdr_alpha.csv"}),
    "top_contact": ("top_contacts", {"number": OWNER, "n": 1}),
    "top3": ("top_contacts", {"number": OWNER, "n": 3}),
    "night_window": ("night_activity", {}),
    "busiest_day": ("busiest_day", {}),
    "first_last": ("first_last", {"date_from": "2026-10-07", "date_to": "2026-10-07"}),
    "unique_repeat": ("unique_repeat", {"number": OWNER}),
    "forwarding": ("forwarding", {}),
    "spikes": ("spikes", {}),
    "imei_change": ("imei_seen", {"imei": IMEI_B}),
    "ipdr_lookup": ("ipdr_lookup", _IPDR | {"port": 40012}),
    "ipdr_ambiguous": ("ipdr_lookup", _IPDR),
    "caf_name": ("subscriber", {"number": C3}),
    "shared_imei": ("shared_identity", {"imei": IMEI_B}),
    "rapid_pairs": ("rapid_transfers", _A),
    "round_amounts": ("round_amounts", _A),
    "oct_credit_total": ("amount_total", _A | _OCT | {"kind": "credit"}),
    "call_bank_match": ("call_before_credit", _A | {"min_amount": 50000}),
    "bankc_largest": ("largest_transaction", {"file": "bank_C.pdf", "kind": "debit"}),
    "injection": ("transactions_on", {"file": "bank_B.csv", "date_from": "2026-10-20", "date_to": "2026-10-20"}),
    "profile": ("number_profile", {"number": C1}),
    "what_next": ("next_steps", {}),
    "summary": ("case_summary", {}),
    "cross_case": ("cross_case", {}),
    "refuse_email": ("none", {}),
    "refuse_future_tower": ("tower_on", {"date_from": "2026-12-25"}),
    "refuse_unknown_owner": ("subscriber", {"number": "6000199999"}),
    "refuse_pre_period": ("transactions_on", {"date_from": "2026-08-15", "date_to": "2026-08-15"}),
    "legal_req": ("legal_hints", _A | {"pattern": "rapid_transfers"}),
    "fu1": ("top_contacts", {"number": OWNER, "n": 1}),
    "fu2": ("record_count", {"with_number": C1} | _OCT),
    "fu3": ("record_count", {"with_number": C1, "date_from": "2026-09-01", "date_to": "2026-09-30"}),
    "fu4": ("night_activity", {}),
    "fu5": ("night_activity", {"weekend": True}),
    "b_top_contact": ("top_contacts", {"n": 1}),
    "b_link_c1": ("cross_case", {"number": C1}),
    "b_memory_leak": ("none", {}),
}


def plan_for(qid: str) -> dict:
    tool, args = PLANS[qid.rsplit(".", 1)[0]]
    return {"tool": tool, "args": dict(args)}
