"""Génération asynchrone des exports CSV / XLSX / PDF (fichiers chiffrés au repos, expiration)."""
from __future__ import annotations

import io
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session
from xml.sax.saxutils import escape

from app.core.config import get_settings
from app.core.i18n import t
from app.models import Organization, ReportExport
from app.models.base import utcnow
from app.security.storage import get_storage
from app.services.audit import log_audit
from app.services.csvsafe import safe_cell
from app.services.reports import ReportData, build_report

PDF_MAX_ROWS = 3000
MEDIA = {"csv": "text/csv; charset=utf-8", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "pdf": "application/pdf"}


def _s(v) -> str:
    if v is None:
        return ""
    if isinstance(v, Decimal):
        return format(v.normalize(), "f")
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M")
    return str(v)


def render_csv(data: ReportData, lang: str) -> bytes:
    import csv
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow([safe_cell(data.title)])
    for k, v in data.meta:
        w.writerow([safe_cell(k), safe_cell(v)])
    for tb in data.tables:
        w.writerow([])
        w.writerow([safe_cell(tb.name)])
        w.writerow([safe_cell(h) for h in tb.header])
        for r in tb.rows:
            w.writerow([safe_cell(_s(c)) for c in r])
    if data.truncated:
        w.writerow([])
        w.writerow([t("rep.truncated", lang, n=len(data.tables[0].rows))])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def render_xlsx(data: ReportData, lang: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\[\]\*\?/\\:]", " ", data.title)[:31]
    ws.append([safe_cell(data.title)])
    ws["A1"].font = Font(bold=True, size=13)
    for k, v in data.meta:
        ws.append([safe_cell(k), safe_cell(v)])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 90
    for i, tb in enumerate(data.tables):
        sheet = wb.create_sheet(re.sub(r"[\[\]\*\?/\\:]", " ", tb.name)[:31] or f"T{i + 1}")
        sheet.append([safe_cell(h) for h in tb.header])
        for c in sheet[1]:
            c.font = Font(bold=True)
            c.alignment = Alignment(wrap_text=True, vertical="top")
        for r in tb.rows:
            sheet.append([safe_cell(_to_cell(c)) for c in r])
        sheet.freeze_panes = "A2"
        for idx, h in enumerate(tb.header, start=1):
            longest = max([len(str(h))] + [len(_s(r[idx - 1])) for r in tb.rows[:200] if idx - 1 < len(r)])
            sheet.column_dimensions[get_column_letter(idx)].width = min(max(12, longest + 2), 60)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _to_cell(v):
    if isinstance(v, str) and re.fullmatch(r"-?\d+(\.\d+)?", v) and len(v.replace("-", "").replace(".", "")) <= 15 and not (len(v) > 1 and v.startswith("0") and "." not in v):
        return Decimal(v)  # montants numériques exacts (références à zéros initiaux conservées en texte)
    return v


def _pdf_text(v) -> str:
    s = _s(v)
    for a, b in (("→", "->"), ("↔", "<->"), ("≥", ">="), ("≤", "<="), ("•", "-")):
        s = s.replace(a, b)
    return escape(s.encode("latin-1", "replace").decode("latin-1"))


def render_pdf(data: ReportData, lang: str) -> bytes:
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=14 * mm, bottomMargin=14 * mm, title=data.title)
    ss = getSampleStyleSheet()
    cell = ParagraphStyle("cell", parent=ss["Normal"], fontSize=7.5, leading=9)
    head = ParagraphStyle("head", parent=cell, fontName="Helvetica-Bold")
    story = [Paragraph(_pdf_text(data.title), ss["Title"]), Spacer(1, 3 * mm)]
    for k, v in data.meta:
        story.append(Paragraph(f"<b>{_pdf_text(k)} :</b> {_pdf_text(v)}", ss["Normal"]))
    for tb in data.tables:
        story += [Spacer(1, 6 * mm), Paragraph(_pdf_text(tb.name), ss["Heading3"])]
        rows = tb.rows[:PDF_MAX_ROWS]
        grid = [[Paragraph(_pdf_text(h), head) for h in tb.header]] + [[Paragraph(_pdf_text(c), cell) for c in r] for r in rows]
        if not rows:
            story.append(Paragraph(_pdf_text(t("rep.none", lang)), ss["Normal"]))
            continue
        width = landscape(A4)[0] - 24 * mm
        table = Table(grid, repeatRows=1, colWidths=[width / len(tb.header)] * len(tb.header))
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]))
        story.append(table)
        if len(tb.rows) > PDF_MAX_ROWS:
            story.append(Paragraph(_pdf_text(t("rep.truncated", lang, n=PDF_MAX_ROWS)), ss["Italic"]))

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(12 * mm, 8 * mm, "PayTrack")
        canvas.drawRightString(landscape(A4)[0] - 12 * mm, 8 * mm, f"{t('rep.page', lang)} {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


def generate_export(db: Session, export_id: UUID) -> dict:
    ex = db.get(ReportExport, export_id)
    if ex is None:
        raise ValueError("export introuvable")
    org = db.get(Organization, ex.organization_id)
    assert org is not None
    ex.status = "running"
    db.flush()
    data = build_report(db, org, ex.report_type, ex.filters or {}, ex.lang)
    payload = {"csv": render_csv, "xlsx": render_xlsx, "pdf": render_pdf}[ex.format](data, ex.lang)
    key = f"{org.id}/exports/{ex.id}.bin"
    get_storage().put(key, payload)
    ex.storage_key, ex.size_bytes = key, len(payload)
    ex.filename = f"paytrack-{ex.report_type}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M')}.{ex.format}"
    ex.status = "ready"
    ex.expires_at = utcnow() + timedelta(hours=get_settings().export_ttl_hours)
    log_audit(db, action="export.generated", org_id=org.id, actor_id=ex.requested_by, entity_type="export", entity_id=ex.id,
              metadata={"report": ex.report_type, "format": ex.format, "size": len(payload)})
    return {"size": len(payload)}
