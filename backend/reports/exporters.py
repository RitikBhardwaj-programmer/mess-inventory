"""Report exporters: CSV, Excel (.xlsx) and PDF from a single `Report` table."""

import codecs
import csv
import io
import re
from decimal import Decimal
from xml.sax.saxutils import escape

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape, portrait
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from reports.tables import Report, Section, display_name, format_quantity

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_ILLEGAL_XLSX_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_SHEET_TITLE_BAD_RE = re.compile(r"[\\/*?:\[\]]")


def _generated_line() -> str:
    return timezone.localtime().strftime("%Y-%m-%d %H:%M %Z")


def _csv_text(value: object) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in _CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


def _xlsx_text(value: object) -> str:
    text = "" if value is None else str(value)
    return _ILLEGAL_XLSX_RE.sub("", text)


def _pdf_plain_text(value: object) -> str:
    text = "" if value is None else str(value)
    cleaned = _ILLEGAL_XLSX_RE.sub("", text)
    return cleaned.encode("cp1252", errors="replace").decode("cp1252")


def _pdf_rich_text(value: object) -> str:
    return escape(_pdf_plain_text(value))


def _cell_display(value: object, kind: str) -> str:
    if value is None:
        return ""
    if kind == "quantity":
        return format_quantity(value)
    if kind == "date":
        return value.isoformat()
    return str(value)


def to_csv(report: Report, user) -> bytes:
    """Serialize `report` as UTF-8 CSV with BOM and formula-injection protection."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow([_csv_text(report.title)])
    writer.writerow(
        ["Date range", f"{report.date_from.isoformat()} to {report.date_to.isoformat()}"]
    )
    for flt in report.filters:
        writer.writerow([_csv_text(flt["label"]), _csv_text(flt["value"])])
    writer.writerow(["Generated on", _generated_line()])
    writer.writerow(["Exported by", _csv_text(display_name(user))])
    writer.writerow([])

    for section in report.sections:
        if section.title:
            writer.writerow([_csv_text(section.title)])
        writer.writerow([_csv_text(col.label) for col in section.columns])
        for row in section.rows:
            cells = []
            for col in section.columns:
                raw = row.get(col.key)
                if col.kind == "quantity":
                    cells.append(format_quantity(raw))
                elif col.kind == "date":
                    cells.append(raw.isoformat() if raw is not None else "")
                else:
                    cells.append(_csv_text(raw))
            writer.writerow(cells)
        writer.writerow([])

    for note in report.notes:
        writer.writerow(["Note", _csv_text(note)])

    return codecs.BOM_UTF8 + buf.getvalue().encode("utf-8")


def _sheet_title(raw_title: str, used: set[str]) -> str:
    base = _SHEET_TITLE_BAD_RE.sub(" ", _xlsx_text(raw_title)).strip() or "Report"
    candidate = base[:31]
    suffix = 2
    while candidate in used:
        tag = f" ({suffix})"
        candidate = f"{base[: 31 - len(tag)]}{tag}"
        suffix += 1
    used.add(candidate)
    return candidate


def _write_xlsx_text_cell(ws, row_idx: int, col_idx: int, value: object, *, bold: bool = False):
    cell = ws.cell(row=row_idx, column=col_idx)
    cell.value = _xlsx_text(value)
    cell.data_type = "s"
    if bold:
        cell.font = Font(bold=True)
    return cell


def to_xlsx(report: Report, user) -> bytes:
    """Serialize `report` as an Excel workbook, one sheet per section."""
    wb = Workbook()
    used_titles: set[str] = set()
    header_fill = PatternFill(start_color="E8EEF5", end_color="E8EEF5", fill_type="solid")
    generated_at = _generated_line()
    exporter = display_name(user)

    sections = report.sections or [Section(title=report.title, columns=[], rows=[])]
    for index, section in enumerate(sections):
        ws = wb.active if index == 0 else wb.create_sheet()
        ws.title = _sheet_title(section.title or report.title, used_titles)

        row_idx = 1
        _write_xlsx_text_cell(ws, row_idx, 1, report.title, bold=True)
        row_idx += 1
        _write_xlsx_text_cell(ws, row_idx, 1, "Date range")
        _write_xlsx_text_cell(
            ws, row_idx, 2, f"{report.date_from.isoformat()} to {report.date_to.isoformat()}"
        )
        row_idx += 1
        for flt in report.filters:
            _write_xlsx_text_cell(ws, row_idx, 1, flt["label"])
            _write_xlsx_text_cell(ws, row_idx, 2, flt["value"])
            row_idx += 1
        _write_xlsx_text_cell(ws, row_idx, 1, "Generated on")
        _write_xlsx_text_cell(ws, row_idx, 2, generated_at)
        row_idx += 1
        _write_xlsx_text_cell(ws, row_idx, 1, "Exported by")
        _write_xlsx_text_cell(ws, row_idx, 2, exporter)
        row_idx += 2

        header_row = row_idx
        col_widths = [max(12, len(col.label) + 4) for col in section.columns]
        for col_idx, col in enumerate(section.columns, start=1):
            cell = _write_xlsx_text_cell(ws, header_row, col_idx, col.label, bold=True)
            cell.fill = header_fill
            if col.kind == "quantity":
                cell.alignment = Alignment(horizontal="right")
        if section.columns:
            ws.freeze_panes = f"A{header_row + 1}"

        row_idx += 1
        for row in section.rows:
            for col_idx, col in enumerate(section.columns, start=1):
                raw = row.get(col.key)
                cell = ws.cell(row=row_idx, column=col_idx)
                if col.kind == "quantity":
                    if raw is not None:
                        cell.value = Decimal(raw)
                        cell.number_format = "0.###"
                        cell.alignment = Alignment(horizontal="right")
                elif col.kind == "date":
                    if raw is not None:
                        cell.value = raw
                        cell.number_format = "yyyy-mm-dd"
                else:
                    cell.value = _xlsx_text(raw)
                    cell.data_type = "s"
                col_widths[col_idx - 1] = min(
                    45, max(col_widths[col_idx - 1], len(_cell_display(raw, col.kind)) + 3)
                )
            row_idx += 1

        if report.notes:
            row_idx += 1
            for note in report.notes:
                _write_xlsx_text_cell(ws, row_idx, 1, "Note")
                _write_xlsx_text_cell(ws, row_idx, 2, note)
                row_idx += 1

        for col_idx, width in enumerate(col_widths, start=1):
            ws.column_dimensions[get_column_letter(col_idx)].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _column_widths(section: Section, available_width: float) -> list[float]:
    weights = []
    for col in section.columns:
        if col.key in ("unit_code", "entry_number"):
            weights.append(1.0)
        elif col.kind == "date":
            weights.append(1.5)
        elif col.kind == "quantity":
            weights.append(1.5)
        elif col.key in ("item_name", "reason", "other_side", "recorded_by"):
            weights.append(2.4)
        else:
            weights.append(1.9)
    total = sum(weights) or 1.0
    return [available_width * (w / total) for w in weights]


def build_pdf_story(report: Report, user):
    """Build the ReportLab pagesize, story and list of `LongTable`s for `report`."""
    max_cols = max((len(sec.columns) for sec in report.sections), default=0)
    pagesize = landscape(A4) if max_cols > 7 else portrait(A4)
    margin = 14 * mm
    available_width = pagesize[0] - 2 * margin

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=14,
        spaceAfter=4,
    )
    meta_style = ParagraphStyle(
        "ReportMeta", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=12
    )
    section_style = ParagraphStyle(
        "SectionTitle",
        parent=styles["Heading3"],
        fontName="Helvetica-Bold",
        fontSize=11,
        spaceBefore=8,
        spaceAfter=4,
    )
    header_left = ParagraphStyle(
        "TblHeadLeft",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=10.5,
        alignment=TA_LEFT,
    )
    header_right = ParagraphStyle("TblHeadRight", parent=header_left, alignment=TA_RIGHT)
    cell_left = ParagraphStyle(
        "TblCellLeft",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=10.5,
        alignment=TA_LEFT,
    )
    cell_right = ParagraphStyle("TblCellRight", parent=cell_left, alignment=TA_RIGHT)

    story: list[object] = [
        Paragraph(_pdf_rich_text(report.title), title_style),
        Paragraph(
            f"<b>Date range:</b> {report.date_from.isoformat()} to {report.date_to.isoformat()}",
            meta_style,
        ),
    ]
    for flt in report.filters:
        story.append(
            Paragraph(
                f"<b>{_pdf_rich_text(flt['label'])}:</b> {_pdf_rich_text(flt['value'])}",
                meta_style,
            )
        )
    story.append(Paragraph(f"<b>Generated on:</b> {_generated_line()}", meta_style))
    story.append(Paragraph(f"<b>Exported by:</b> {_pdf_rich_text(display_name(user))}", meta_style))
    story.append(Spacer(1, 6 * mm))

    tables: list[LongTable] = []
    table_raw_rows: list[list[list[str]]] = []

    for section in report.sections:
        if section.title:
            story.append(Paragraph(_pdf_rich_text(section.title), section_style))

        raw_rows: list[list[str]] = [[col.label for col in section.columns]]
        header_cells = [
            Paragraph(
                _pdf_rich_text(col.label),
                header_right if col.kind == "quantity" else header_left,
            )
            for col in section.columns
        ]
        table_data = [header_cells]

        for row in section.rows:
            raw_line = []
            para_line = []
            for col in section.columns:
                display = _cell_display(row.get(col.key), col.kind)
                raw_line.append(display)
                style = cell_right if col.kind == "quantity" else cell_left
                para_line.append(Paragraph(_pdf_rich_text(display), style))
            raw_rows.append(raw_line)
            table_data.append(para_line)

        if section.columns:
            table = LongTable(
                table_data,
                colWidths=_column_widths(section, available_width),
                repeatRows=1,
            )
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF5")),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ("LEFTPADDING", (0, 0), (-1, -1), 5),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            tables.append(table)
            table_raw_rows.append(raw_rows)
            story.append(table)

        if not section.rows:
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph("No entries for this period.", meta_style))
        story.append(Spacer(1, 4 * mm))

    for note in report.notes:
        story.append(Paragraph(f"<b>Note:</b> {_pdf_rich_text(note)}", meta_style))

    story.append(Spacer(1, 10 * mm))
    sig_style = ParagraphStyle(
        "SigBlock", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=16
    )
    sig_table = Table(
        [
            [
                Paragraph(
                    "<b>Prepared by</b><br/>"
                    "Name: ___________________________<br/>"
                    "Signature: _______________________<br/>"
                    "Date: ____________________________",
                    sig_style,
                ),
                Paragraph(
                    "<b>Checked by</b><br/>"
                    "Name: ___________________________<br/>"
                    "Signature: _______________________<br/>"
                    "Date: ____________________________",
                    sig_style,
                ),
            ]
        ],
        colWidths=[available_width / 2, available_width / 2],
    )
    sig_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(sig_table)

    return pagesize, margin, story, tables, table_raw_rows


def to_pdf(report: Report, user) -> bytes:
    """Serialize `report` as an A4 PDF with repeating headers, page numbers and sign-off."""
    pagesize, margin, story, _, _ = build_pdf_story(report, user)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=18 * mm,
        title=_pdf_plain_text(report.title),
    )
    footer_title = _pdf_plain_text(report.title)

    def draw_footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#475569"))
        y = 10 * mm
        canvas.drawString(margin, y, footer_title)
        canvas.drawRightString(pagesize[0] - margin, y, f"Page {canvas.getPageNumber()}")
        canvas.restoreState()

    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return buf.getvalue()
