"""M1.3 - what kind of file is it, and what does it hold? (FR-3.1, 3.4, 3.5)"""

import io
import json
import zipfile
import zlib
from pathlib import Path

import openpyxl
import pytest
from PIL import Image

from app.core.record_type import detect_record_type
from app.parsers.classify import classify

DATA = Path(__file__).resolve().parents[2] / "data" / "synthetic"
MANIFEST = json.loads((DATA / "truth" / "manifest.json").read_text(encoding="utf-8"))["files"]
TYPE = {
    "CDR": "cdr",
    "IPDR": "ipdr",
    "CAF": "caf",
    "Bank Statement": "bank",
    "Other": "other",
    "Unknown": "unknown",
}
STATUS = {
    "ready": "ready",
    "needs OCR": "needs_ocr",
    "unsupported": "unsupported",
    "unreadable": "unreadable",
}


@pytest.mark.parametrize("f", MANIFEST, ids=lambda f: f["file"])
def test_every_synthetic_file_matches_the_manifest(f: dict[str, str]) -> None:
    with (DATA / f"case_{f['case']}" / f["file"]).open("rb") as handle:
        c = classify(handle)
    assert (c.record_type, c.status) == (TYPE[f["expected_type"]], STATUS[f["expected_status"]])
    assert (c.reason is None) == (c.status == "ready")


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("Target No,B Party No,Call Date,Dur(s),Call Type,First CGI", "cdr"),
        ("A Number;B Number;Date;Duration;IMEI", "cdr"),
        ("MSISDN,Other Party,Direction,Call Type", "cdr"),
        ("MSISDN,Source IP,Source Port,Translated IP,Translated Port,Start Time", "ipdr"),
        ("Customer Name,Father Name,Date of Birth,Address,ID Proof", "caf"),
        ("Tran Date,Particulars,Chq No,Withdrawals,Deposits,Balance", "bank"),
        ("Date,Remarks,Amount,Balance", "bank"),
        ("Item,Quantity,Place of seizure", "other"),
    ],
)
def test_headers_from_other_operators_and_banks(header: str, expected: str) -> None:
    delimiter = ";" if ";" in header else ","
    assert detect_record_type([["Some title"], [], header.split(delimiter)])[0] == expected


def run(data: bytes) -> tuple[str, str, str, str | None]:
    c = classify(io.BytesIO(data))
    return c.kind, c.record_type, c.status, c.reason


def test_content_decides_and_not_the_file_name() -> None:
    header = "Calling Party,Called Party,Duration,Call Type\n6000100001,6000100002,5,MOC\n"
    assert run(header.encode("utf-16"))[:3] == ("csv", "cdr", "ready")
    assert run(b"\xef\xbb\xbf" + header.encode())[:3] == ("csv", "cdr", "ready")
    assert run(header.replace(",", "\t").encode())[:3] == ("csv", "cdr", "ready")


def test_text_with_tamil_is_text() -> None:
    assert run("விசாரணைக் குறிப்பு: சாட்சி, நேற்று வந்தார்.\nஇரண்டாம் வரி.".encode())[:3] == ("text", "other", "ready")


def picture() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (4, 4)).save(b, "PNG")
    return b.getvalue()


def archive(name: str) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(name, "x")
    return b.getvalue()


def workbook(rows: list[list[str]]) -> bytes:
    b = io.BytesIO()
    w = openpyxl.Workbook()
    w.active.title = "Cover"
    s = w.create_sheet("Data")
    for r in rows:
        s.append(r)
    w.save(b)
    return b.getvalue()


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"", ("unsupported", "unknown", "unreadable", "empty_file")),
        (picture(), ("image", "other", "needs_ocr", "image")),
        (archive("word/document.xml"), ("unsupported", "unknown", "unsupported", "word_document")),
        (archive("a.csv"), ("unsupported", "unknown", "unsupported", "archive")),
        (b"MZ" + bytes(200), ("unsupported", "unknown", "unsupported", "unknown_format")),
        (b"%PDF-1.7 broken", ("pdf", "unknown", "unreadable", "damaged_file")),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600), ("xls", "unknown", "unreadable", "damaged_file")),
        (b"<html><table><tr><td>Balance</td></tr></table></html>",
         ("unsupported", "unknown", "unsupported", "web_page")),
    ],
)  # fmt: skip
def test_problems_come_with_a_reason(data: bytes, expected: tuple[str, str, str, str]) -> None:
    assert run(data) == expected


def test_zip_bomb_is_refused_before_it_is_opened(monkeypatch: pytest.MonkeyPatch) -> None:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", "<x/>")
        z.writestr("xl/sharedStrings.xml", bytes(30_000_000))
    monkeypatch.setattr(openpyxl, "load_workbook", lambda *a, **k: pytest.fail("opened"))
    assert run(b.getvalue()) == ("xlsx", "unknown", "unreadable", "too_large")


@pytest.mark.parametrize("name", ["xl/sharedStrings.xml", "xl/worksheets/sheet9.xml", "anything.bin"])
def test_every_part_of_a_workbook_has_the_same_size_limit(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """The reader finds parts by its own rules, so no part is trusted because of its name or type."""
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/workbook.xml", "<x/>")
        z.writestr(name, bytes(200_000))
    monkeypatch.setattr("app.parsers.classify.MAX_PART", 100_000)
    monkeypatch.setattr(openpyxl, "load_workbook", lambda *a, **k: pytest.fail("opened"))
    assert run(b.getvalue()) == ("xlsx", "unknown", "unreadable", "too_large")


def test_a_part_that_is_larger_than_it_claims_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sizes and checksum are forged to match the first 10 bytes of a part that unpacks to 5 MB."""
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", "<x/>")
        z.writestr("xl/sharedStrings.xml", b"a" * 5_000_000)
    data = bytearray(b.getvalue())
    for signature, crc_at, size_at in ((b"PK\x03\x04", 14, 22), (b"PK\x01\x02", 16, 24)):
        start = data.rindex(signature)  # the record of the second part
        data[start + crc_at : start + crc_at + 4] = zlib.crc32(b"a" * 10).to_bytes(4, "little")
        data[start + size_at : start + size_at + 4] = (10).to_bytes(4, "little")
    monkeypatch.setattr(openpyxl, "load_workbook", lambda *a, **k: pytest.fail("opened"))
    assert run(bytes(data)) == ("xlsx", "unknown", "unreadable", "damaged_file")


def test_table_on_a_later_sheet_is_found() -> None:
    data = workbook(
        [["Bank of Test"], ["Date", "Narration", "Debit", "Credit", "Balance"], ["1", "x", "2", "", "3"]]
    )
    assert run(data)[:3] == ("xlsx", "bank", "ready")


def test_a_workbook_that_makes_the_check_itself_slow_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/workbook.xml", "<x/>")
        for n in range(30):
            z.writestr(f"{n}.bin", "x")
    monkeypatch.setattr("app.parsers.classify.MAX_PARTS", 20)
    monkeypatch.setattr(openpyxl, "load_workbook", lambda *a, **k: pytest.fail("opened"))
    assert run(b.getvalue()) == ("xlsx", "unknown", "unreadable", "too_large")


def test_compressed_data_after_the_end_of_a_part_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every entry could carry megabytes that are read and never used."""
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", "<x/>")
    data = bytearray(b.getvalue())
    local, central = data.index(b"PK\x03\x04"), data.index(b"PK\x01\x02")
    size = int.from_bytes(data[central + 20 : central + 24], "little")
    for at in (local + 18, central + 20):
        data[at : at + 4] = (size + 1000).to_bytes(4, "little")
    data[central:central] = bytes(1000)
    end = data.index(b"PK\x05\x06")
    data[end + 16 : end + 20] = (central + 1000).to_bytes(4, "little")
    monkeypatch.setattr(openpyxl, "load_workbook", lambda *a, **k: pytest.fail("opened"))
    assert run(bytes(data)) == ("xlsx", "unknown", "unreadable", "damaged_file")
