"""Shared table dataclasses and cell formatting for JSON, CSV, Excel and PDF."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Literal

ColumnKind = Literal["text", "date", "quantity"]


def format_quantity(value: Decimal | int | str | None) -> str:
    """Format a quantity for CSV and PDF without trailing zeros or scientific notation."""
    if value is None:
        return ""
    number = value if isinstance(value, Decimal) else Decimal(str(value))
    if number == 0:
        return "0"
    return format(number.normalize(), "f")


def json_quantity(value: Decimal | int | str | None) -> str | None:
    """Format a quantity as a 3-decimal string for JSON responses."""
    if value is None:
        return None
    number = value if isinstance(value, Decimal) else Decimal(str(value))
    if number == 0:
        number = Decimal("0")
    return f"{number:.3f}"


def display_name(user) -> str:
    """User's full name, or their role label; never the email."""
    return user.get_full_name() or user.get_role_display()


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    kind: ColumnKind = "text"


@dataclass
class Section:
    title: str
    columns: list[Column]
    rows: list[dict[str, Any]]


@dataclass
class Report:
    title: str
    slug: str
    date_from: date
    date_to: date
    filters: list[dict[str, str]]
    notes: list[str]
    sections: list[Section]
    extra: dict[str, Any] = field(default_factory=dict)

    def to_json_dict(self) -> dict[str, Any]:
        sections_data = []
        for section in self.sections:
            serialized_rows = []
            for row in section.rows:
                item = {}
                for col in section.columns:
                    value = row.get(col.key)
                    if col.kind == "quantity":
                        item[col.key] = json_quantity(value)
                    elif col.kind == "date":
                        item[col.key] = value.isoformat() if value is not None else None
                    else:
                        item[col.key] = "" if value is None else str(value)
                serialized_rows.append(item)
            sections_data.append(
                {
                    "title": section.title,
                    "columns": [
                        {"key": col.key, "label": col.label, "kind": col.kind}
                        for col in section.columns
                    ],
                    "rows": serialized_rows,
                }
            )

        payload: dict[str, Any] = {
            "title": self.title,
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "filters": self.filters,
            "notes": self.notes,
            "sections": sections_data,
        }
        payload.update(self.extra)
        return payload
