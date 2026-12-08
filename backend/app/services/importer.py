"""Lecture, aperçu, validation et traitement des imports CSV/XLSX."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Callable, Iterator
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from openpyxl import load_workbook
from sqlalchemy import insert, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.i18n import t
from app.models import Import, ImportRow, Organization, Reconciliation, Transaction
from app.models.base import utcnow
from app.rules.normalization import (
    NormalizedRow, RowError, clean_text, normalize_reference, parse_amount, parse_currency, parse_datetime,
    parse_fee, parse_status, parse_type,
)
from app.security.storage import get_storage
from app.services.org_settings import effective_settings

FIELDS = ("external_id", "occurred_at", "amount", "currency", "type", "status", "fee", "counterparty")
REQUIRED = ("occurred_at", "amount")
MAX_STORED_ROW_ISSUES = 10_000
BATCH = 1000

_HEADER_HINTS = {
    "external_id": ["external id", "external_id", "reference", "ref", "id", "transaction id", "txn id", "id transaction", "numero", "n transaction", "reference externe"],
    "occurred_at": ["transaction date", "date", "datetime", "date time", "occurred at", "horodatage", "date transaction", "date et heure", "timestamp", "date operation"],
    "amount": ["amount", "montant", "value", "valeur", "montant brut"],
    "currency": ["currency", "devise", "monnaie", "ccy"],
    "type": ["type", "type transaction", "nature", "sens", "transaction type"],
    "status": ["status", "statut", "etat", "state"],
    "fee": ["fee", "fees", "frais", "commission", "charges"],
    "counterparty": ["counterparty", "contrepartie", "msisdn", "phone", "telephone", "client", "payer", "beneficiaire", "party", "numero client"],
}


def _fold(v: str) -> str:
    s = unicodedata.normalize("NFKD", v)
    return re.sub(r"[\s_\-.]+", " ", "".join(c for c in s if not unicodedata.combining(c)).casefold()).strip()


@dataclass
class ImportOptions:
    encoding: str | None = None
    delimiter: str | None = None
    sheet: str | None = None
    header_row: int = 1
    date_format: str = "auto"
    timezone: str = "UTC"
    decimal_separator: str = "auto"
    thousands_separator: str | None = None
    mapping: dict[str, str] = field(default_factory=dict)
    defaults: dict[str, str] = field(default_factory=dict)
    value_maps: dict[str, dict[str, str]] = field(default_factory=dict)
    amount_sign: str = "as_is"  # as_is | debit_negative
    mask_counterparty: bool = True
    allow_partial: bool = True

    @classmethod
    def from_dict(cls, d: dict | None) -> "ImportOptions":
        d = d or {}
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        o = cls(**known)
        o.header_row = max(1, int(o.header_row or 1))
        o.mapping = {k: v for k, v in (o.mapping or {}).items() if k in FIELDS and v}
        o.defaults = {k: v for k, v in (o.defaults or {}).items() if k in ("currency", "type", "status") and v}
        return o

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}

    def missing_fields(self) -> list[str]:
        missing = [f for f in REQUIRED if f not in self.mapping]
        for f in ("currency", "type", "status"):
            if f not in self.mapping and f not in self.defaults:
                missing.append(f)
        return missing


# --------------------------------------------------------------------------- lecture de fichiers
@dataclass
class Table:
    kind: str
    headers: list[str]
    rows: Callable[[], Iterator[tuple[int, dict[str, Any]]]]
    encoding: str | None = None
    delimiter: str | None = None
    sheets: list[str] = field(default_factory=list)
    sheet: str | None = None
    notes: list[str] = field(default_factory=list)


def _unique_headers(raw: list) -> list[str]:
    seen: Counter = Counter()
    out = []
    for i, h in enumerate(raw):
        name = str(h).strip().lstrip("\ufeff") if h is not None else ""
        name = name or f"col_{i + 1}"
        seen[name] += 1
        out.append(name if seen[name] == 1 else f"{name}_{seen[name]}")
    return out


def decode_csv(data: bytes, encoding: str | None) -> tuple[str, str, list[str]]:
    notes: list[str] = []
    if encoding:
        return data.decode(encoding, errors="replace"), encoding, notes
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig", notes
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16"), "utf-16", notes
    try:
        return data.decode("utf-8"), "utf-8", notes
    except UnicodeDecodeError:
        notes.append("encoding_guess_cp1252")
        return data.decode("cp1252", errors="replace"), "cp1252", notes


def detect_delimiter(text: str) -> tuple[str, bool]:
    lines = [ln for ln in text.splitlines()[:20] if ln.strip()]
    best, best_score, scores = ",", -1, {}
    for d in (",", ";", "\t", "|"):
        counts = [next(csv.reader([ln], delimiter=d)).__len__() for ln in lines] or [1]
        mode = Counter(counts).most_common(1)[0][0]
        consistency = sum(1 for c in counts if c == mode) / len(counts)
        scores[d] = (mode - 1) * consistency if mode > 1 else 0
        if scores[d] > best_score:
            best, best_score = d, scores[d]
    ambiguous = sorted(scores.values(), reverse=True)[:2]
    return best, len(ambiguous) == 2 and ambiguous[0] > 0 and ambiguous[0] == ambiguous[1]


def open_table(data: bytes, kind: str, opts: ImportOptions) -> Table:
    if kind == "csv":
        text, enc, notes = decode_csv(data, opts.encoding)
        delim, ambiguous = (opts.delimiter, False) if opts.delimiter else detect_delimiter(text)
        if ambiguous:
            notes.append("delimiter_ambiguous")
        records = list(csv.reader(io.StringIO(text), delimiter=delim))
        idx = opts.header_row - 1
        if idx >= len(records):
            raise AppError(400, "FILE_UNREADABLE", detail="en-têtes introuvables / headers not found")
        headers = _unique_headers(records[idx])

        def rows() -> Iterator[tuple[int, dict]]:
            for n, rec in enumerate(records[idx + 1:], start=opts.header_row + 1):
                yield n, {h: (rec[i] if i < len(rec) else None) for i, h in enumerate(headers)}

        return Table("csv", headers, rows, encoding=enc, delimiter=delim, notes=notes)

    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - toute erreur de lecture est remontée proprement
        raise AppError(400, "FILE_UNREADABLE", detail=type(exc).__name__) from exc
    sheets = wb.sheetnames
    name = opts.sheet if opts.sheet in sheets else sheets[0]
    ws = wb[name]
    all_rows = list(ws.iter_rows(values_only=True))
    wb.close()
    idx = opts.header_row - 1
    if idx >= len(all_rows):
        raise AppError(400, "FILE_UNREADABLE", detail="en-têtes introuvables / headers not found")
    headers = _unique_headers(list(all_rows[idx]))

    def xrows() -> Iterator[tuple[int, dict]]:
        for n, rec in enumerate(all_rows[idx + 1:], start=opts.header_row + 1):
            yield n, {h: (rec[i] if i < len(rec) else None) for i, h in enumerate(headers)}

    return Table("xlsx", headers, xrows, sheets=sheets, sheet=name)


def suggest_mapping(headers: list[str]) -> dict[str, str]:
    folded = {h: _fold(h) for h in headers}
    out: dict[str, str] = {}
    for fld, hints in _HEADER_HINTS.items():
        for h, f in folded.items():
            if f in hints and h not in out.values():
                out[fld] = h
                break
    return out


# --------------------------------------------------------------------------- normalisation d'une ligne
def mask_value(value: Any) -> Any:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return s
    return "*" * 4 if len(s) <= 4 else "*" * (len(s) - 4) + s[-4:]


def _json_safe(v: Any) -> Any:
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


def is_empty_row(row: dict) -> bool:
    return all(v is None or (isinstance(v, str) and not v.strip()) for v in row.values())


def normalize_row(row: dict, opts: ImportOptions) -> NormalizedRow:
    m = opts.mapping

    def get(f: str):
        col = m.get(f)
        return row.get(col) if col else None

    occurred = parse_datetime(get("occurred_at"), opts.date_format, opts.timezone)
    amount = parse_amount(get("amount"), opts.decimal_separator, opts.thousands_separator)
    currency = parse_currency(get("currency") if "currency" in m else None, opts.defaults.get("currency"))
    ttype = parse_type(get("type"), opts.value_maps.get("type"), opts.defaults.get("type"))
    status = parse_status(get("status"), opts.value_maps.get("status"), opts.defaults.get("status"))
    fee = parse_fee(get("fee"), opts.decimal_separator) if "fee" in m else Decimal("0")
    if opts.amount_sign == "debit_negative" and ttype == "DEBIT" and amount > 0:
        amount = -amount
    raw_ref = get("external_id")
    if isinstance(raw_ref, float) and raw_ref.is_integer():
        raw_ref = int(raw_ref)
    counterparty = clean_text(get("counterparty"))
    if counterparty and opts.mask_counterparty:
        counterparty = mask_value(counterparty)
    return NormalizedRow(
        external_id=clean_text(raw_ref), ref_norm=normalize_reference(raw_ref), occurred_at=occurred.utc, amount=amount,
        currency=currency, type=ttype, status=status, fee=fee, counterparty=counterparty,
        meta={"original_tz": occurred.original_tz},
    )


def canonical_amount(a: Decimal) -> str:
    return format(a.normalize(), "f") if a != 0 else "0"


def compute_row_key(n: NormalizedRow) -> str | None:
    """Clé d'idempotence d'une ligne : uniquement quand une référence externe existe."""
    if not n.ref_norm:
        return None
    raw = "|".join([n.ref_norm, n.occurred_at.isoformat(), canonical_amount(n.amount), n.currency, n.type])
    return hashlib.sha256(raw.encode()).hexdigest()


def safe_raw(row: dict, opts: ImportOptions) -> dict:
    out = {k: _json_safe(v) for k, v in row.items()}
    col = opts.mapping.get("counterparty")
    if col and opts.mask_counterparty and col in out:
        out[col] = mask_value(out[col])
    return out


def error_message(code: str, params: dict, lang: str) -> str:
    return t(f"row.{code}", lang, **{k: v for k, v in params.items()})


# --------------------------------------------------------------------------- aperçu
def build_preview(data: bytes, kind: str, opts: ImportOptions, lang: str) -> dict:
    table = open_table(data, kind, opts)
    s = get_settings()
    suggested = suggest_mapping(table.headers)
    total = 0
    sample: list[dict] = []
    preview_rows: list[dict] = []
    summary = Counter()
    ready = not opts.missing_fields()
    ambiguities: Counter = Counter()
    for n, row in table.rows():
        if is_empty_row(row):
            continue
        total += 1
        if len(sample) < 10:
            sample.append({"row_number": n, "values": safe_raw(row, opts)})
        if not ready or len(preview_rows) >= s.preview_rows:
            continue
        item: dict = {"row_number": n, "raw": safe_raw(row, opts)}
        try:
            nr = normalize_row(row, opts)
            item.update(status="valid", normalized={
                "external_id": nr.external_id, "occurred_at": nr.occurred_at.isoformat(), "amount": str(nr.amount),
                "currency": nr.currency, "type": nr.type, "status": nr.status, "fee": str(nr.fee), "counterparty": nr.counterparty,
            })
            summary["valid"] += 1
        except RowError as exc:
            item.update(status="error", error={"code": exc.code, "params": exc.params, "message": error_message(exc.code, exc.params, lang)})
            summary["error"] += 1
            if exc.code.startswith("ROW_AMBIGUOUS"):
                ambiguities[exc.code] += 1
        preview_rows.append(item)
    return {
        "kind": kind, "encoding": table.encoding, "delimiter": table.delimiter, "sheets": table.sheets, "sheet": table.sheet,
        "notes": table.notes, "headers": table.headers, "total_rows": total, "sample": sample,
        "suggested_mapping": suggested, "missing_fields": opts.missing_fields(),
        "rows": preview_rows, "summary": dict(summary), "preview_limit": s.preview_rows,
        "ambiguities": dict(ambiguities), "options": opts.to_dict(),
    }


# --------------------------------------------------------------------------- traitement
def _closed_ranges(db: Session, org: Organization, source_id) -> list[tuple[datetime, datetime]]:
    zone = ZoneInfo(org.timezone)
    out = []
    for r in db.scalars(select(Reconciliation).where(
        Reconciliation.organization_id == org.id, Reconciliation.status == "closed",
        (Reconciliation.source_a_id == source_id) | (Reconciliation.source_b_id == source_id),
    )):
        out.append((datetime.combine(r.period_start, datetime.min.time(), zone),
                    datetime.combine(r.period_end + timedelta(days=1), datetime.min.time(), zone)))
    return out


def process_import(db: Session, import_id: UUID, progress: Callable[[], None] | None = None) -> dict:
    """Traite un import confirmé. Une seule transaction : tout ou rien (reprise sûre)."""
    from app.services import duplicates as dup_service  # import tardif (cycle)

    imp = db.get(Import, import_id)
    if imp is None:
        raise ValueError("import introuvable")
    org = db.get(Organization, imp.organization_id)
    assert org is not None
    opts = ImportOptions.from_dict(imp.options)
    settings = effective_settings(org.settings)
    # L'import partiel est un paramètre d'organisation ; l'option de l'import peut le restreindre.
    allow_partial = bool(settings["import"]["allow_partial"]) and opts.allow_partial
    started = time.perf_counter()
    imp.status, imp.started_at = "processing", utcnow()
    db.flush()

    kind = "xlsx" if imp.filename.lower().endswith(".xlsx") else "csv"
    data = get_storage().get(imp.storage_key)  # type: ignore[arg-type]
    table = open_table(data, kind, opts)
    closed = _closed_ranges(db, org, imp.source_id)
    counts = Counter()
    issues: list[ImportRow] = []

    def record_issue(n: int, raw: dict, status: str, code: str, params: dict, tx_id=None) -> None:
        if len(issues) < MAX_STORED_ROW_ISSUES:
            issues.append(ImportRow(import_id=imp.id, row_number=n, raw_payload=safe_raw(raw, opts), validation_status=status,
                                    error_code=code, error_params=params, transaction_id=tx_id))
        else:
            counts["issues_truncated"] = 1

    if not allow_partial:
        for n, row in table.rows():
            if is_empty_row(row):
                continue
            try:
                normalize_row(row, opts)
            except RowError as exc:
                counts["rejected"] += 1
                record_issue(n, row, "error", exc.code, exc.params)
        if counts["rejected"]:
            db.add_all(issues)
            imp.counts = {"total": 0, "imported": 0, "rejected": counts["rejected"], "duplicates_exact": 0, "duplicate_candidates": 0, "warnings": 0}
            imp.status, imp.error = "failed", "IMPORT_BLOCKING_ERRORS"
            imp.finished_at, imp.duration_ms = utcnow(), int((time.perf_counter() - started) * 1000)
            return imp.counts
        issues.clear()
        counts.clear()

    batch: list[tuple[int, dict, NormalizedRow]] = []
    seen_in_file: dict[tuple[str, str], int] = {}

    def flush_batch() -> None:
        if not batch:
            return
        refs = {nr.ref_norm for _, _, nr in batch if nr.ref_norm}
        existing: dict[tuple[str, str], UUID] = {}
        if refs:
            for tid, ref, key in db.execute(
                select(Transaction.id, Transaction.ref_norm, Transaction.row_key).where(
                    Transaction.organization_id == imp.organization_id, Transaction.source_id == imp.source_id, Transaction.ref_norm.in_(refs))
            ):
                if key:
                    existing[(ref, key)] = tid
        rows_to_insert: list[dict] = []
        pending_warnings: list[tuple] = []
        for n, raw, nr in batch:
            key = compute_row_key(nr)
            if key and (nr.ref_norm, key) in existing:
                counts["duplicates_exact"] += 1
                record_issue(n, raw, "duplicate_exact", "ROW_DUPLICATE_EXACT", {"ref": nr.external_id}, existing[(nr.ref_norm, key)])
                continue
            if key and (nr.ref_norm, key) in seen_in_file:
                counts["duplicates_exact"] += 1
                record_issue(n, raw, "duplicate_exact", "ROW_DUPLICATE_EXACT", {"ref": nr.external_id, "in_file_row": seen_in_file[(nr.ref_norm, key)]})
                continue
            tx_id = uuid4()
            rows_to_insert.append(dict(
                id=tx_id, organization_id=imp.organization_id, source_id=imp.source_id, import_id=imp.id, external_id=nr.external_id,
                ref_norm=nr.ref_norm, row_key=key, occurred_at=nr.occurred_at, amount=nr.amount, currency=nr.currency, type=nr.type,
                status=nr.status, fee=nr.fee, counterparty=nr.counterparty, raw_data=safe_raw(raw, opts),
                normalized_data={"original_tz": nr.meta.get("original_tz"), "row_number": n}, created_by=imp.created_by,
                is_manual=False, is_excluded=False, created_at=utcnow()))
            if key:
                seen_in_file[(nr.ref_norm, key)] = n
            counts["imported"] += 1
            if closed and any(a <= nr.occurred_at < b for a, b in closed):
                counts["warnings"] += 1
                pending_warnings.append((n, raw, tx_id))
        if rows_to_insert:
            db.execute(insert(Transaction), rows_to_insert)  # insertion en masse (Core) : bien plus rapide que l'ORM
        for n, raw, tx_id in pending_warnings:
            record_issue(n, raw, "warning", "ROW_CLOSED_PERIOD", {}, tx_id)
        batch.clear()
        if progress:
            progress()

    for n, row in table.rows():
        if is_empty_row(row):
            counts["empty"] += 1
            continue
        counts["total"] += 1
        try:
            batch.append((n, row, normalize_row(row, opts)))
        except RowError as exc:
            counts["rejected"] += 1
            record_issue(n, row, "error", exc.code, exc.params)
        if len(batch) >= BATCH:
            flush_batch()
    flush_batch()
    db.add_all(issues)
    db.flush()
    if counts["imported"] > 5000:
        db.execute(text("ANALYZE transactions"))  # statistiques à jour : évite un mauvais plan pour l'auto-jointure de détection de doublons

    candidates = dup_service.scan_import(db, org, imp.id) if counts["imported"] else 0
    imp.counts = {
        "total": counts["total"], "imported": counts["imported"], "rejected": counts["rejected"],
        "duplicates_exact": counts["duplicates_exact"], "duplicate_candidates": candidates, "warnings": counts["warnings"],
        "empty": counts["empty"], "issues_truncated": bool(counts["issues_truncated"]),
    }
    imp.status = "completed" if counts["rejected"] == 0 else ("partial" if counts["imported"] > 0 else "failed")
    imp.finished_at, imp.duration_ms = utcnow(), int((time.perf_counter() - started) * 1000)
    return imp.counts
