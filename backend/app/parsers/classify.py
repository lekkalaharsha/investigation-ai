"""Decides from the content, not the name, what a file is and what it holds (FR-3.1, 3.4, 3.5).

Files are data: macros, formulas and scripts are never run.
"""

import io
import threading
import zipfile
import zlib
from dataclasses import dataclass
from typing import IO, Any

import openpyxl
import pypdfium2 as pdfium
import xlrd

from app.core.record_type import HEADER_SEARCH_ROWS, RecordType, detect_record_type
from app.parsers.text import DELIMITERS, decode, encoding_of, split_rows, table_delimiter

SAMPLE = 256 * 1024
MAX_UNPACKED = 1024**3
MAX_PART = 100 * 1024**2
MAX_PARTS = 2000
MAX_RATIO = 200  # real spreadsheets shrink 5 to 30 times
MIN_TEXT_PER_PAGE = 20
PDF_LOCK = threading.Lock()  # PDFium is not thread-safe

_IMAGES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"II*\x00", b"MM\x00*", b"BM", b"GIF87a", b"GIF89a")


@dataclass(frozen=True)
class Classified:
    kind: str  # csv, xlsx, xls, pdf, image, text, unsupported
    record_type: RecordType
    status: str  # ready, needs_ocr, unsupported, unreadable
    reason: str | None = None  # a fixed name; always set unless the file is ready


def _unsupported(reason: str) -> Classified:
    return Classified("unsupported", "unknown", "unsupported", reason)


def _unreadable(kind: str, reason: str) -> Classified:
    return Classified(kind, "unknown", "unreadable", reason)


def classify(f: IO[bytes]) -> Classified:
    f.seek(0)
    head = f.read(SAMPLE)
    if not head:
        return _unreadable("unsupported", "empty_file")
    if head.startswith(b"PK\x03\x04"):
        return _zip(f)
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return _old_office(f)
    if b"%PDF-" in head[:1024]:
        return _pdf(f)
    if (
        head.startswith(_IMAGES)
        or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")
        or head[4:12] == b"ftypheic"
    ):
        return Classified("image", "other", "needs_ocr", "image")
    return _text(head)


def _tables(kind: str, sheets: list[list[list[object]]]) -> Classified:
    for rows in sheets:
        record_type, header = detect_record_type(rows)
        if header is not None:
            return Classified(kind, record_type, "ready")
    if not any(cell not in (None, "") for rows in sheets for row in rows for cell in row):
        return _unreadable(kind, "empty_file")
    return Classified(kind, "other", "ready")


def zip_problem(f: IO[bytes], parts: list[zipfile.ZipInfo]) -> str | None:
    """Why a workbook must not be opened, or None. Parsers call this before they open one, too.

    The limits apply to every part alike: the reader finds parts by its own rules, so a part's name or
    declared type proves nothing about how it will be read.
    """
    packed = f.seek(0, 2)
    if (
        len(parts) > MAX_PARTS
        or sum(p.file_size for p in parts) > MAX_UNPACKED
        or any(
            p.file_size > MAX_PART
            or (p.file_size > 1024**2 and p.file_size > MAX_RATIO * max(p.compress_size, 1))
            for p in parts
        )
    ):
        return "too_large"
    if sum(p.compress_size for p in parts) > packed:  # entries that share the same bytes
        return "damaged_file"
    return None if all(_size_is_true(f, p) for p in parts) else "damaged_file"


def _size_is_true(f: IO[bytes], part: zipfile.ZipInfo) -> bool:
    """Unpacks a little at a time and compares with the declared size, which a crafted file can fake."""
    if part.compress_type == zipfile.ZIP_STORED:
        return part.compress_size == part.file_size
    if part.compress_type != zipfile.ZIP_DEFLATED:
        return False
    f.seek(part.header_offset)
    header = f.read(30)
    f.seek(int.from_bytes(header[26:28], "little") + int.from_bytes(header[28:30], "little"), 1)
    unpack = zlib.decompressobj(-zlib.MAX_WBITS)
    left, total = part.compress_size, 0
    while left and not unpack.eof and (chunk := f.read(min(65536, left))):
        left -= len(chunk)
        while not unpack.eof:
            out = unpack.decompress(chunk, 65536)
            total += len(out)
            chunk = unpack.unconsumed_tail
            if total > part.file_size:
                return False
            if not out and not chunk:
                break
    return unpack.eof and not left and not unpack.unused_data and total == part.file_size


def _zip(f: IO[bytes]) -> Classified:
    try:
        f.seek(0)
        with zipfile.ZipFile(f) as z:
            names = set(z.namelist())
            problem = zip_problem(f, z.infolist()) if "xl/workbook.xml" in names else None
    except (zipfile.BadZipFile, zlib.error, OSError, ValueError, NotImplementedError):
        return _unreadable("unsupported", "damaged_file")
    if "word/document.xml" in names:
        return _unsupported("word_document")
    if "xl/workbook.xml" not in names:
        return _unsupported("archive")
    if problem:
        return _unreadable("xlsx", problem)
    try:
        f.seek(0)
        book = openpyxl.load_workbook(f, read_only=True, data_only=True, keep_links=False)
        sheets = []
        for s in book.worksheets:
            s.reset_dimensions()  # some writers state a wrong size, which would cut off columns
            sheets.append([list(r) for r in s.iter_rows(max_row=HEADER_SEARCH_ROWS, values_only=True)])
    except Exception:  # openpyxl raises many kinds of errors for damaged workbooks
        return _unreadable("xlsx", "damaged_file")
    return _tables("xlsx", sheets)


def _old_office(f: IO[bytes]) -> Classified:
    f.seek(0)
    data = f.read()
    if "EncryptedPackage".encode("utf-16-le") in data:
        return _unreadable("xlsx", "password_protected")
    if "WordDocument".encode("utf-16-le") in data:
        return _unsupported("word_document")
    try:
        book = xlrd.open_workbook(file_contents=data, on_demand=True, logfile=io.StringIO())
        sheets: list[list[list[object]]] = [
            [list(s.row_values(i)) for i in range(min(s.nrows, HEADER_SEARCH_ROWS))] for s in book.sheets()
        ]
    except xlrd.XLRDError as e:
        return _unreadable("xls", "password_protected" if "encrypted" in str(e).lower() else "damaged_file")
    except Exception:  # xlrd fails in many ways on damaged files
        return _unreadable("xls", "damaged_file")
    return _tables("xls", sheets)


def _pdf(f: IO[bytes]) -> Classified:
    f.seek(0)
    with PDF_LOCK:
        try:
            pdf = pdfium.PdfDocument(f)
        except pdfium.PdfiumError as e:
            return _unreadable(
                "pdf", "password_protected" if "password" in str(e).lower() else "damaged_file"
            )
        try:
            if len(pdf) == 0:
                return _unreadable("pdf", "empty_file")
            lengths, lines = [], []
            for number in range(len(pdf)):
                page = pdf[number]
                text_page: Any = page.get_textpage()
                lengths.append(text_page.count_chars())
                if number < 3:
                    lines += [[line] for line in text_page.get_text_bounded().splitlines()]
                text_page.close()
                page.close()
        except pdfium.PdfiumError:
            return _unreadable("pdf", "damaged_file")
        finally:
            pdf.close()
    without_text = sum(n < MIN_TEXT_PER_PAGE for n in lengths)
    if without_text == len(lengths):
        return Classified("pdf", "other", "needs_ocr", "scanned_pdf")
    record_type, _ = detect_record_type(lines)
    # Pages without text inside a readable PDF are reported by the import summary.
    return Classified("pdf", record_type, "ready")


def _text(head: bytes) -> Classified:
    encoding = encoding_of(head)
    if encoding is None:
        return _unsupported("unknown_format")
    text = decode(head, encoding)
    start = text.lstrip()[:200].lower()
    if start.startswith(("<html", "<!doctype html", "<table")):
        return _unsupported("web_page")
    for delimiter in DELIMITERS:
        rows = split_rows(text, delimiter, HEADER_SEARCH_ROWS)
        record_type, header = detect_record_type([r if len(r) > 2 else [] for r in rows])
        if header is not None:
            return Classified("csv", record_type, "ready")
    return Classified("csv" if table_delimiter(text) else "text", "other", "ready")
