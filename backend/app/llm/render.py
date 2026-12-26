"""Answers written by code from tool results, in Tamil or English. Used when there is no model, and
when a model's draft fails the guard. Every value comes straight from the result."""

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

Values = dict[str, Any]
LIMIT = 20


def indian(value: Decimal | float | int) -> str:
    """1234567.5 -> '12,34,567.50'"""
    whole, _, paise = f"{Decimal(str(value)):.2f}".partition(".")
    sign, whole = ("-", whole[1:]) if whole.startswith("-") else ("", whole)
    head, tail = whole[:-3], whole[-3:]
    groups: list[str] = []
    while head:
        head, group = head[:-2], head[-2:]
        groups.insert(0, group)
    return sign + ",".join([*groups, tail]) + ("" if paise == "00" else f".{paise}")


def money(value: Decimal | float | int) -> str:
    return f"Rs {indian(value)}"


def when(value: datetime | date) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if isinstance(value, datetime) else value.isoformat()


def refusal(language: str) -> str:
    if language == "ta":
        return "இந்த வழக்கின் சேமிக்கப்பட்ட தரவில் இந்தத் தகவல் இல்லை."
    return "The stored data of this case does not contain this information."


def indicator_note(language: str) -> str:
    if language == "ta":
        return "இது நீங்கள் சரிபார்க்க வேண்டிய ஒரு குறிகாட்டி மட்டுமே."
    return "This is an indicator for you to verify."


def _listed(items: list[str], language: str) -> str:
    more = len(items) - LIMIT
    if more > 0:
        items = [*items[:LIMIT], f"(+{more} more)" if language != "ta" else f"(மேலும் {more})"]
    return "\n".join(f"- {x}" for x in items)


def _record_count(v: Values, ta: bool) -> str:
    return f"பொருந்தும் அழைப்புப் பதிவுகள்: {v['count']}." if ta else f"Matching call records: {v['count']}."


def _top(v: Values, ta: bool) -> str:
    unit = "பதிவுகள்" if ta else "records"
    head = "அதிகமுறை தொடர்பு கொண்ட எண்கள்:" if ta else "Most frequent contacts:"
    return (
        head
        + "\n"
        + _listed([f"{t['number']} - {t['count']} {unit}" for t in v["top"]], "ta" if ta else "en")
    )


def _night(v: Values, ta: bool) -> str:
    return (
        f"இரவு நேரச் சாளரத்தில் உள்ள பதிவுகள்: {v['count']}."
        if ta
        else f"Records in the night window: {v['count']}."
    )


def _busiest(v: Values, ta: bool) -> str:
    if ta:
        return f"அதிக பதிவுகள் உள்ள நாள் {when(v['date'])}; அன்றைய பதிவுகள் {v['count']}."
    return f"The busiest day was {when(v['date'])}, with {v['count']} records."


def _first_last(v: Values, ta: bool) -> str:
    if ta:
        return f"முதல் பதிவு: {when(v['first'])}. கடைசிப் பதிவு: {when(v['last'])}."
    return f"First record: {when(v['first'])}. Last record: {when(v['last'])}."


def _unique(v: Values, ta: bool) -> str:
    if ta:
        return f"தனித்த தொடர்பாளர்கள்: {v['unique']}. ஒன்றுக்கு மேற்பட்ட முறை தொடர்பு கொண்டவர்கள்: {v['repeat']}."
    return f"Unique contacts: {v['unique']}. Contacted more than once: {v['repeat']}."


def _forwarding(v: Values, ta: bool) -> str:
    return (
        f"அழைப்புத் திருப்பிவிடுதல் பதிவுகள்: {v['count']}." if ta else f"Call forwarding records: {v['count']}."
    )


def _spikes(v: Values, ta: bool) -> str:
    unit = "பதிவுகள்" if ta else "records"
    head = "செயல்பாடு வழக்கத்தை விட மிக அதிகமாக இருந்த நாட்கள்:" if ta else "Days with unusually high activity:"
    return (
        head
        + "\n"
        + _listed([f"{when(d['date'])} - {d['count']} {unit}" for d in v["days"]], "ta" if ta else "en")
    )


def _imei(v: Values, ta: bool) -> str:
    if ta:
        return (
            f"IMEI {v['imei']} முதலில் தோன்றிய நேரம் {when(v['first'])}; கடைசியாக {when(v['last'])};"
            f" மொத்தப் பதிவுகள் {v['count']}."
        )
    return f"IMEI {v['imei']} first appears on {when(v['first'])}, last on {when(v['last'])}, in {v['count']} records."


def _tower(v: Values, ta: bool) -> str:
    head = "அன்று பதிவான கோபுர இடங்கள்:" if ta else "Tower locations recorded that day:"
    return head + "\n" + _listed([f"{t['tower']} - {t['count']}" for t in v["towers"]], "ta" if ta else "en")


def _ipdr(v: Values, ta: bool) -> str:
    if not v["port_given"]:
        if ta:
            return (
                f"அந்த நேரத்தில் இந்தப் பொது IP-ஐப் பகிர்ந்த சந்தாதாரர்கள்: {v['candidates']}."
                " ஒருவரை அடையாளம் காண போர்ட் எண் தேவை (CGNAT)."
            )
        return (
            f"{v['candidates']} subscribers were sharing this public IP at that time (CGNAT)."
            " The port number is needed to identify one."
        )
    listed = ", ".join(v["subscribers"])
    return f"பயன்படுத்திய சந்தாதாரர்: {listed}." if ta else f"Subscriber using that IP and port then: {listed}."


def _subscriber(v: Values, ta: bool) -> str:
    names = ", ".join(v["names"])
    if ta:
        return f"{v['number']} எண்ணுக்குப் பதிவு செய்யப்பட்ட சந்தாதாரர்: {names}."
    return f"Registered subscriber of {v['number']}: {names}."


def _shared(v: Values, ta: bool) -> str:
    what = {"imei": "IMEI", "id": "அடையாள ஆவணம்" if ta else "ID document"}
    head = "ஒரே கருவி அல்லது அடையாள ஆவணத்தைப் பகிரும் எண்கள்:" if ta else "Numbers sharing a handset or document:"
    items = [f"{what[g['kind']]} {g['value']}: {', '.join(g['numbers'])}" for g in v["groups"]]
    return head + "\n" + _listed(items, "ta" if ta else "en")


def _profile(v: Values, ta: bool) -> str:
    lines = [f"எண் {v['number']}" if ta else f"Number {v['number']}"]
    if v.get("names"):
        lines.append(("பெயர்: " if ta else "Name: ") + ", ".join(v["names"]))
    lines.append(f"{'அழைப்புப் பதிவுகள்' if ta else 'Call records'}: {v['call_records']}")
    if "first" in v:
        lines.append(
            f"{'முதல்' if ta else 'First'}: {when(v['first'])}; {'கடைசி' if ta else 'last'}: {when(v['last'])}"
        )
    if v.get("own_records"):
        lines.append(
            f"{'இந்த எண்ணின் சொந்தப் பதிவுகள்' if ta else 'Records in its own call list'}: {v['own_records']}"
        )
    lines.append(f"{'இணைய அமர்வுகள்' if ta else 'Internet sessions'}: {v['internet_sessions']}")
    return "\n".join(lines)


def _rapid(v: Values, ta: bool) -> str:
    unit = "நிமிடங்களில்" if ta else "minutes later"
    head = (
        f"பணம் வந்து விரைவில் அனுப்பப்பட்ட தொடர்கள்: {v['count']}."
        if ta
        else f"Credits that were quickly sent on: {v['count']}."
    )
    items = [
        f"{when(p['at'])}: {money(p['credit'])} -> {money(p['debit'])}, {p['minutes']} {unit}"
        for p in v["pairs"]
    ]
    out = head + "\n" + _listed(items, "ta" if ta else "en")
    if v.get("day_level"):
        out += "\n" + _day_note(ta)
    return out


def _day_note(ta: bool) -> str:
    if ta:
        return "சில பதிவுகளில் நேரம் இல்லை: அவை ஒரே நாள் என்ற அளவில் மட்டும் ஒப்பிடப்பட்டன."
    return "Some entries have no time of day: these were compared by date only."


def _round(v: Values, ta: bool) -> str:
    return f"வட்டத் தொகைப் பரிமாற்றங்கள்: {v['count']}." if ta else f"Round-amount transfers: {v['count']}."


def _total(v: Values, ta: bool) -> str:
    if ta:
        kind = "வரவு" if v["kind"] == "credit" else "செலவு"
        out = f"மொத்த {kind}த் தொகை {money(v['total'])} ({v['count']} பரிவர்த்தனைகள்)."
        return out + (f" கணக்குகள்: {v['accounts']}." if v.get("accounts") else "")
    out = f"Total {v['kind']}ed: {money(v['total'])} across {v['count']} transactions."
    return out + (f" This adds up {v['accounts']} accounts." if v.get("accounts") else "")


def _largest(v: Values, ta: bool) -> str:
    if ta:
        kind = "வரவு" if v["kind"] == "credit" else "செலவு"
        return f"மிகப்பெரிய {kind}த் தொகை {money(v['amount'])}, தேதி {when(v['date'])}."
    return f"The largest {v['kind']} was {money(v['amount'])} on {when(v['date'])}."


def _on(v: Values, ta: bool) -> str:
    head = f"பரிவர்த்தனைகள்: {v['count']}." if ta else f"Transactions: {v['count']}."
    items = []
    for t in v["transactions"]:
        kind, amount = ("credit", t["credit"]) if t["credit"] else ("debit", t["debit"] or 0)
        word = {"credit": "வரவு", "debit": "செலவு"}[kind] if ta else kind
        left = ""
        if t["balance"] is not None:
            left = f"; {'இருப்பு' if ta else 'balance'} {money(t['balance'])}"
        items.append(f"{when(t['at'])}: {word} {money(amount)}{left}")
    return head + "\n" + _listed(items, "ta" if ta else "en")


def _call_credit(v: Values, ta: bool) -> str:
    head = (
        f"அழைப்புக்குப் பிறகு விரைவில் வந்த பெரிய வரவுகள்: {v['count']}."
        if ta
        else f"Large credits shortly after a call: {v['count']}."
    )
    return (
        head
        + "\n"
        + _listed([f"{when(m['at'])}: {money(m['credit'])}" for m in v["matches"]], "ta" if ta else "en")
    )


def _step(s: Values, ta: bool) -> str:
    if s["kind"] == "frequent_contact":
        names = {
            "subscriber_form": ("சந்தாதாரர் படிவம் (CAF)", "subscriber form (CAF)"),
            "call_records": ("அழைப்புப் பதிவு (CDR)", "call records (CDR)"),
        }
        missing = ", ".join(names[m][0 if ta else 1] for m in s["missing"])
        if ta:
            return f"{s['number']}: {s['count']} பதிவுகள் உள்ளன; {missing} கோரவும்."
        return f"{s['number']} appears in {s['count']} records: request its {missing}."
    if s["kind"] == "recipient_account":
        total = indian(s["total"])
        if ta:
            return f"கணக்கு {s['account']}-க்கு {total} ரூபாய் அனுப்பப்பட்டுள்ளது; அதன் அறிக்கையைக் கோரவும்."
        return f"Account {s['account']} received {total} rupees: request its statement."
    numbers = ", ".join(s["numbers"])
    if ta:
        return f"{numbers} ஆகிய எண்கள் ஒரே {s['value']}-ஐப் பகிர்கின்றன; உரிமையைச் சரிபார்க்கவும்."
    return f"{numbers} share {s['value']}: verify who holds them."


def _next(v: Values, ta: bool) -> str:
    head = "அடுத்த விசாரணை நடவடிக்கைகள்:" if ta else "Suggested next steps, each from a gap or link in the data:"
    return head + "\n" + _listed([_step(s, ta) for s in v["steps"]], "ta" if ta else "en")


_KIND_NAMES = {
    "call_records": ("அழைப்புப் பதிவுகள்", "call records"),
    "internet_sessions": ("இணைய அமர்வுகள்", "internet sessions"),
    "subscriber_forms": ("சந்தாதாரர் படிவங்கள்", "subscriber forms"),
    "bank_transactions": ("வங்கிப் பரிவர்த்தனைகள்", "bank transactions"),
    "text_lines": ("உரை வரிகள்", "lines of text"),
}


def _summary(v: Values, ta: bool) -> str:
    lines = ["இதுவரை சேகரிக்கப்பட்ட ஆதாரங்கள்:" if ta else "Evidence gathered so far:"]
    by_kind: dict[str, list[int]] = {}
    for f in v["files"]:
        by_kind.setdefault(f["kind"], []).append(f["count"])
    for kind, counts in by_kind.items():
        each = ", ".join(str(c) for c in counts)
        label = _KIND_NAMES[kind][0 if ta else 1]
        files = f"{len(counts)} {'கோப்புகள்' if ta else 'file(s)'}"
        lines.append(f"- {label}: {each} ({files})")
    if v.get("top"):
        unit = "பதிவுகள்" if ta else "records"
        lines.append(("முக்கியத் தொடர்புகள்: " if ta else "Main contacts: ")
                     + ", ".join(f"{t['number']} ({t['count']} {unit})" for t in v["top"]))  # fmt: skip
    if v.get("rapid_transfers"):
        lines.append(
            f"விரைவாக அனுப்பப்பட்ட வரவுகள்: {v['rapid_transfers']}."
            if ta
            else f"Credits quickly sent on: {v['rapid_transfers']}."
        )
    return "\n".join(lines)


def _cross(v: Values, ta: bool) -> str:
    kinds = {"phone": "எண்", "account": "கணக்கு", "ip": "IP", "imei": "IMEI", "name": "பெயர்", "vpa": "VPA"}
    head = "உங்கள் மற்ற வழக்குகளிலும் காணப்படும் அடையாளங்கள்:" if ta else "Identifiers also found in your other cases:"
    items = [
        f"{kinds[x['kind']] if ta else x['kind']} {x['value']} - {'வழக்கு' if ta else 'case'} {', '.join(x['cases'])}"
        for x in v["links"]
    ]
    return head + "\n" + "\n".join(f"- {x}" for x in items)


def _legal(v: Values, ta: bool) -> str:
    head = (
        f"இது ஆலோசனை (advisory) மட்டுமே; Legal Cell உறுதிப்படுத்த வேண்டும். பொருந்தும் பதிவுத் தொடர்கள்: {v['count']}."
        " பரிசீலிக்கக்கூடிய சட்டப் பிரிவுகள்:"
        if ta
        else "This is advisory only and must be confirmed by the Legal Cell."
        f" Matching findings in the case data: {v['count']}. Provisions to consider:"
    )
    items = [f"{p['act']}, {p['section']}: {p['title']}" for p in v["provisions"]]
    return head + "\n" + "\n".join(f"- {x}" for x in items)


_RENDERERS: dict[str, Callable[[Values, bool], str]] = {
    "record_count": _record_count,
    "top_contacts": _top,
    "night_activity": _night,
    "busiest_day": _busiest,
    "first_last": _first_last,
    "unique_repeat": _unique,
    "forwarding": _forwarding,
    "spikes": _spikes,
    "imei_seen": _imei,
    "tower_on": _tower,
    "ipdr_lookup": _ipdr,
    "subscriber": _subscriber,
    "shared_identity": _shared,
    "number_profile": _profile,
    "rapid_transfers": _rapid,
    "round_amounts": _round,
    "amount_total": _total,
    "largest_transaction": _largest,
    "transactions_on": _on,
    "call_before_credit": _call_credit,
    "next_steps": _next,
    "case_summary": _summary,
    "cross_case": _cross,
    "legal_hints": _legal,
}


def render(tool: str, values: Values, language: str, *, pattern: bool = False) -> str:
    out = _RENDERERS[tool](values, language == "ta")
    return f"{out}\n{indicator_note(language)}" if pattern else out
