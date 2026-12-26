"""A request to make a document, recognised by code: it needs no model and must not be guessed at."""

import re

# An instruction starts with the verb (or "please ..."); a question that merely mentions a report does not.
_ENGLISH = re.compile(
    r"^\s*(?:please\s+|kindly\s+)?(?:generate|draft|prepare|write|create|make)\b"
    r"[^?]*?\b(notice|letter|e-?mail|report)\b(?:[^?]*?\bto\s+(?P<to>[^?]+?))?[.\s]*$",
    re.I,
)
_TAMIL = re.compile(r"(நோட்டீஸ்|அறிவிப்பு|கடிதம்|மின்னஞ்சல்|ஈமெயில்|அறிக்கை)[^?]*(?:தயார்|உருவாக்க|உருவாக்கு|எழுது|எழுத)")
_KINDS = {
    "notice": "letter", "letter": "letter", "email": "email", "e-mail": "email", "report": "report",
    "நோட்டீஸ்": "letter", "அறிவிப்பு": "letter", "கடிதம்": "letter",
    "மின்னஞ்சல்": "email", "ஈமெயில்": "email", "அறிக்கை": "report",
}  # fmt: skip


def document_request(question: str) -> dict[str, str] | None:
    """{"kind", "addressee"} or None. Nothing is created here: the officer still fills the form and confirms."""
    if found := _ENGLISH.match(question):
        return {"kind": _KINDS[found[1].lower()], "addressee": (found["to"] or "").strip()}
    if found := _TAMIL.search(question):
        return {"kind": _KINDS[found[1]], "addressee": ""}
    return None
