"""Turns each file format into rows of text, one list per sheet or page. Nothing in a file is executed."""

import csv
import datetime as dt
import io
import zipfile
from collections.abc import Iterable
from typing import IO, Any

import openpyxl
import pypdfium2 as pdfium
import xlrd

from app.parsers.classify import PDF_LOCK, zip_problem
from app.parsers.text import DELIMITERS, clean, encoding_of, table_delimiter

# Far above any real evidence file. They stop a crafted file before it is turned into rows.
MAX_ROWS = 1_000_000
MAX_CELLS = 15_000_000
MAX_COLUMNS = 200
MAX_SHEETS = 50
MAX_PDF_PAGES = 3000
Rows = list[list[str]]


class ReadError(Exception):
    """The reason is a fixed name shown to the officer."""


def cell(value: object) -> str:
    """One text form for every format: whole numbers without .0, dates in ISO order."""
    if value is None:
        return ""
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() and abs(value) < 1e18 else repr(value)
    if isinstance(value, dt.datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, dt.date | dt.time):
        return value.isoformat()
    return str(value).strip()


class _Budget:
    """One allowance for the whole file, however many sheets it has."""

    def __init__(self) -> None:
        self.rows = self.cells = 0

    def take(self, rows: Iterable[list[str]]) -> Rows:
        out = []
        for row in rows:
            self.rows += 1
            self.cells += len(row)
            if self.rows > MAX_ROWS or self.cells > MAX_CELLS or len(row) > MAX_COLUMNS:
                raise ReadError("too_many_rows")
            out.append(row)
        return out


def sheets(f: IO[bytes]) -> list[Rows]:
    """Tables of a CSV, XLSX or XLS file."""
    f.seek(0)
    head = f.read(8)
    if not head:
        raise ReadError("empty_file")
    f.seek(0)
    if head.startswith(b"PK\x03\x04"):
        return _xlsx(f)
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return _xls(f.read())
    return [_delimited(f.read())]


def _xlsx(f: IO[bytes]) -> list[Rows]:
    try:
        with zipfile.ZipFile(f) as z:
            problem = zip_problem(f, z.infolist())
        if problem:
            raise ReadError(problem)
        f.seek(0)
        book = openpyxl.load_workbook(f, read_only=True, data_only=True, keep_links=False)
        if len(book.worksheets) > MAX_SHEETS:
            raise ReadError("too_many_rows")
        budget = _Budget()
        tables = []
        for sheet in book.worksheets:
            sheet.reset_dimensions()  # some writers state a wrong size, which would cut off columns
            rows = budget.take([cell(v) for v in r] for r in sheet.iter_rows(values_only=True))
            width = max(map(len, rows), default=0)
            tables.append([row + [""] * (width - len(row)) for row in rows])
        return tables
    except ReadError:
        raise
    except Exception as e:  # openpyxl raises many kinds of errors for damaged workbooks
        raise ReadError("damaged_file") from e


def _xls(data: bytes) -> list[Rows]:
    try:
        book = xlrd.open_workbook(file_contents=data, logfile=io.StringIO())

        def value(c: Any) -> str:
            if c.ctype == xlrd.XL_CELL_DATE:
                return cell(xlrd.xldate_as_datetime(c.value, book.datemode))
            return cell(c.value)

        if book.nsheets > MAX_SHEETS:
            raise ReadError("too_many_rows")
        budget = _Budget()
        return [budget.take([value(c) for c in row] for row in s.get_rows()) for s in book.sheets()]
    except ReadError:
        raise
    except Exception as e:  # xlrd fails in many ways on damaged files
        raise ReadError("damaged_file") from e


def _delimited(data: bytes) -> Rows:
    encoding = encoding_of(data[: 256 * 1024])
    if encoding is None:
        raise ReadError("unknown_format")
    text = clean(data.decode(encoding, errors="replace"))
    delimiter = table_delimiter(text[: 256 * 1024]) or max(DELIMITERS, key=text[:4096].count)
    source = io.StringIO(text, newline=None)  # one line at a time, so the limit stops the work early
    return _Budget().take([c.strip() for c in row] for row in csv.reader(source, delimiter=delimiter))


def lines(f: IO[bytes]) -> list[str]:
    """Lines of a text file."""
    f.seek(0)
    data = f.read()
    encoding = encoding_of(data[: 256 * 1024])
    if encoding is None:
        raise ReadError("unknown_format")
    out = data.decode(encoding, errors="replace").splitlines()
    if len(out) > MAX_ROWS:
        raise ReadError("too_many_rows")
    return out


def pdf_pages(f: IO[bytes]) -> list[list[str]]:
    """The text lines of each page."""
    f.seek(0)
    with PDF_LOCK:
        try:
            pdf = pdfium.PdfDocument(f)
        except pdfium.PdfiumError as e:
            raise ReadError("password_protected" if "password" in str(e).lower() else "damaged_file") from e
        try:
            pages = []
            if len(pdf) > MAX_PDF_PAGES:
                raise ReadError("too_many_rows")
            for number in range(len(pdf)):
                page = pdf[number]
                text_page = page.get_textpage()
                pages.append(text_page.get_text_bounded().splitlines())
                text_page.close()
                page.close()
            return pages
        except pdfium.PdfiumError as e:
            raise ReadError("damaged_file") from e
        finally:
            pdf.close()
