"""Insertion idempotente de transactions déjà normalisées (connecteurs, webhooks)."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Organization, Source, Transaction
from app.rules.normalization import NormalizedRow
from app.services.duplicates import scan_transactions
from app.services.importer import compute_row_key


def ingest_rows(db: Session, org: Organization, source: Source, rows: list[tuple[NormalizedRow, dict]], created_by: UUID | None = None) -> tuple[int, int]:
    refs = {n.ref_norm for n, _ in rows if n.ref_norm}
    existing: set[tuple[str, str]] = set()
    if refs:
        existing = {(r, k) for r, k in db.execute(select(Transaction.ref_norm, Transaction.row_key).where(
            Transaction.organization_id == org.id, Transaction.source_id == source.id, Transaction.ref_norm.in_(refs))) if k}
    created: list[Transaction] = []
    skipped = 0
    for n, raw in rows:
        key = compute_row_key(n)
        if key and (n.ref_norm, key) in existing:
            skipped += 1
            continue
        tx = Transaction(organization_id=org.id, source_id=source.id, external_id=n.external_id, ref_norm=n.ref_norm, row_key=key, occurred_at=n.occurred_at,
                         amount=n.amount, currency=n.currency, type=n.type, status=n.status, fee=n.fee, counterparty=n.counterparty,
                         raw_data=raw, normalized_data={"original_tz": n.meta.get("original_tz"), "via": "connector"}, created_by=created_by)
        db.add(tx)
        created.append(tx)
        if key:
            existing.add((n.ref_norm, key))
    db.flush()
    if created:
        scan_transactions(db, org, [t.id for t in created])
    return len(created), skipped
