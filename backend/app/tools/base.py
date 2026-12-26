"""What every analysis tool gets and returns (04_ANSWER_POLICY.md section 2).

Tools are read-only, take typed arguments, never accept SQL text and always filter on one case.
Row-level security separates officers; the case filter here is what separates their cases.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Connection, text

from app.core.config import AnalysisConfig


@dataclass(frozen=True)
class Row:
    """Where a value came from: enough to open the file at that place."""

    case_id: str
    file: str
    row: int
    page: int | None
    fields: dict[str, Any]


@dataclass
class Result:
    values: dict[str, Any] = field(default_factory=dict)
    rows: list[Row] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return not self.rows


@dataclass(frozen=True)
class Context:
    conn: Connection
    case_id: str
    owner_id: str
    rules: AnalysisConfig

    @property
    def tz(self) -> str:
        return self.rules.display_tz

    def records(
        self,
        table: str,
        columns: str,
        where: Sequence[str] = (),
        args: dict[str, Any] | None = None,
        order: str = "",
    ) -> list[Any]:
        """Rows of one record table for the active case. `table`, `columns`, `where` and `order` are
        written in this package; only `args` carries what came from outside."""
        clause = " AND ".join(["r.case_id = CAST(:case AS uuid)", *where])
        sql = (
            f"SELECT f.rel_path AS file, r.row_no, r.page_no, {columns} FROM {table} r"  # noqa: S608
            f" JOIN files f ON f.id = r.file_id WHERE {clause}"
            f" ORDER BY {order or 'f.rel_path, r.row_no'}"
        )
        return list(
            self.conn.execute(text(sql), {"case": self.case_id, "tz": self.tz, **(args or {})}).mappings()
        )

    def row(self, record: Any, *names: str) -> Row:
        return Row(
            self.case_id,
            record["file"],
            record["row_no"],
            record["page_no"],
            {n: record[n] for n in names if record.get(n) is not None},
        )
