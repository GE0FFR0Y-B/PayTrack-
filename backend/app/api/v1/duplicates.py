from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.api.common import Page, get_owned, paged
from app.deps import Ctx, require
from app.models import DuplicateCandidate, Import, ImportRow, Source, Transaction, User
from app.services import duplicates as svc
from app.services.importer import error_message
from app.services.serializers import tx_out

router = APIRouter(tags=["duplicates"])


class DecisionIn(BaseModel):
    decision: Literal["confirmed_duplicate", "distinct", "to_review"]
    comment: str | None = Field(default=None, max_length=1000)
    keep: Literal["a", "b"] = "a"


def cand_out(d: DuplicateCandidate, ta: Transaction, tb: Transaction, label: str, by: str | None) -> dict:
    return {"id": str(d.id), "level": d.level, "score": d.score, "signals": d.signals, "decision": d.decision, "comment": d.comment,
            "decided_by": by, "decided_at": d.decided_at, "detected_at": d.detected_at, "source_id": str(d.source_id), "source_label": label,
            "tx_a": tx_out(ta, label), "tx_b": tx_out(tb, label)}


@router.get("/duplicates")
def list_duplicates(level: str | None = None, decision: str | None = None, source_id: UUID | None = None,
                    page: Page = Depends(), ctx: Ctx = Depends(require("tx.view"))):
    A, B = aliased(Transaction), aliased(Transaction)
    stmt = (select(DuplicateCandidate, A, B, Source.label, User.email)
            .join(A, A.id == DuplicateCandidate.tx_a_id).join(B, B.id == DuplicateCandidate.tx_b_id)
            .join(Source, Source.id == DuplicateCandidate.source_id).outerjoin(User, User.id == DuplicateCandidate.decided_by)
            .where(DuplicateCandidate.organization_id == ctx.org_id).order_by(DuplicateCandidate.score.desc(), DuplicateCandidate.detected_at.desc()))
    if level:
        stmt = stmt.where(DuplicateCandidate.level == level)
    if decision:
        stmt = stmt.where(DuplicateCandidate.decision == decision)
    if source_id:
        stmt = stmt.where(DuplicateCandidate.source_id == source_id)
    return paged(ctx.db, stmt, page, lambda r: cand_out(*r))


@router.get("/duplicates/exact")
def exact_duplicates(import_id: UUID | None = None, page: Page = Depends(), ctx: Ctx = Depends(require("tx.view"))):
    """Lignes ignorées à l'import car identiques à une transaction déjà présente (idempotence)."""
    stmt = (select(ImportRow, Import.filename, Import.source_id, Transaction).join(Import, Import.id == ImportRow.import_id)
            .outerjoin(Transaction, Transaction.id == ImportRow.transaction_id)
            .where(Import.organization_id == ctx.org_id, ImportRow.validation_status == "duplicate_exact").order_by(Import.created_at.desc(), ImportRow.row_number))
    if import_id:
        stmt = stmt.where(ImportRow.import_id == import_id)
    return paged(ctx.db, stmt, page, lambda r: {
        "id": str(r[0].id), "import_id": str(r[0].import_id), "filename": r[1], "row_number": r[0].row_number, "raw": r[0].raw_payload,
        "message": error_message(r[0].error_code, r[0].error_params or {}, ctx.lang), "original": tx_out(r[3]) if r[3] else None})


@router.post("/duplicates/{dup_id}/decision")
def decide_duplicate(dup_id: UUID, body: DecisionIn, ctx: Ctx = Depends(require("duplicates.decide"))):
    d = get_owned(ctx.db, DuplicateCandidate, dup_id, ctx.org_id)
    old = d.decision
    svc.decide(ctx.db, ctx.org, d, body.decision, ctx.user.id, body.comment, body.keep)
    ctx.audit("duplicate.decided", "duplicate_candidate", d.id, {"old": old, "new": body.decision, "keep": body.keep, "comment": body.comment})
    ctx.db.commit()
    return {"id": str(d.id), "decision": d.decision}


@router.post("/sources/{source_id}/duplicates/scan")
def scan_source(source_id: UUID, ctx: Ctx = Depends(require("duplicates.decide"))):
    get_owned(ctx.db, Source, source_id, ctx.org_id)
    n = svc.rescan_source(ctx.db, ctx.org, source_id)
    ctx.audit("duplicate.scan", "source", source_id, {"new_candidates": n})
    ctx.db.commit()
    return {"new_candidates": n}
