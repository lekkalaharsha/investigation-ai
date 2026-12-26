"""Reads text and delimited files in the encodings that operators and banks use."""

import codecs
import csv
import re
from collections import Counter

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0e-\x1f]")
_BOMS = [(codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16")]
DELIMITERS = ",;\t|"
_STRAY = b"\x00\x1a"  # an end-of-file mark or a padding byte some exports leave behind
csv.field_size_limit(10 * 1024**2)


def encoding_of(sample: bytes) -> str | None:
    """None when this is not text. `sample` may end in the middle of a character."""
    for bom, name in _BOMS:
        if sample.startswith(bom):
            return name
    if sum(sample.count(b) for b in _STRAY) <= max(2, len(sample) // 1000):
        sample = sample.translate(None, _STRAY)
    for name in ("utf-8", "cp1252"):
        try:
            decoded = codecs.getincrementaldecoder(name)().decode(sample)
        except UnicodeDecodeError:
            continue
        return None if _CONTROL.search(decoded) else name
    return None


def clean(text: str) -> str:
    return text.replace("\x00", "").replace("\x1a", "")


def decode(sample: bytes, encoding: str) -> str:
    return clean(codecs.getincrementaldecoder(encoding)(errors="replace").decode(sample))


def split_rows(text: str, delimiter: str, limit: int | None = None) -> list[list[str]]:
    lines = text.splitlines()
    return [[cell.strip() for cell in row] for row in csv.reader(lines[:limit], delimiter=delimiter)]


def table_delimiter(text: str) -> str | None:
    """The delimiter that gives most lines the same three or more columns, or None for running text."""
    best: tuple[float, str | None] = (0.0, None)
    for delimiter in DELIMITERS:
        widths = [len(r) for r in split_rows(text, delimiter, 200) if any(r)]
        if len(widths) < 2:
            continue
        width, count = Counter(widths).most_common(1)[0]
        share = count / len(widths)
        if width >= 3 and share >= 0.6 and share * width > best[0]:
            best = (share * width, delimiter)
    return best[1]
