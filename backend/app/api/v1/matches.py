from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.api.common import get_owned
from app.core.errors import AppError
from app.deps import Ctx, require
from app.models import Anomaly, Match, Reconciliation, Transaction
from app.models.base import utcnow
from app.services.reconciliation import create_missing_after_reject
from app.services.serializers import tx_out

router = APIRouter(tags=["reconciliations"])


class MatchDecisionIn(BaseModel):
    decision: Literal["confirmed", "rejected", "proposed"]
    comment: str | None = Field(default=None, max_length=1000)


def match_out(m: Match, ta: Transaction | None = None, tb: Transaction | None = None) -> dict:
    return {"id": str(m.id), "reconciliation_id": str(m.reconciliation_id), "score": m.score, "level": m.level, "stage": m.stage,
            "rule_version": m.rule_version, "signals": m.signals, "decision": m.decision, "comment": m.comment, "decided_at": m.decided_at,
            "tx_a_id": str(m.tx_a_id), "tx_b_id": str(m.tx_b_id), "tx_a": tx_out(ta) if ta else None, "tx_b": tx_out(tb) if tb else None}


def ensure_open(recon: Reconciliation) -> None:
    if recon.status == "closed":
        raise AppError(409, "PERIOD_CLOSED")


@router.get("/matches/{match_id}")
def get_match(match_id: UUID, ctx: Ctx = Depends(require("recon.view"))):
    m = get_owned(ctx.db, Match, match_id, ctx.org_id)
    return match_out(m, ctx.db.get(Transaction, m.tx_a_id), ctx.db.get(Transaction, m.tx_b_id))


@router.post("/matches/{match_id}/decision")
def decide_match(match_id: UUID, body: MatchDecisionIn, ctx: Ctx = Depends(require("recon.decide"))):
    m = get_owned(ctx.db, Match, match_id, ctx.org_id)
    recon = ctx.db.get(Reconciliation, m.reconciliation_id)
    assert recon is not None
    ensure_open(recon)
    attached = list(ctx.db.scalars(select(Anomaly).where(Anomaly.match_id == m.id, Anomaly.status != "resolved")))
    if body.decision == "confirmed" and attached and not (body.comment and body.comment.strip()):
        raise AppError(400, "COMMENT_REQUIRED")  # confirmer malgré un écart exige une justification
    old = m.decision
    if old == "rejected" and body.decision != "rejected":
        # On annule les écarts « manquant » créés par le rejet précédent.
        ctx.db.execute(delete(Anomaly).where(Anomaly.reconciliation_id == recon.id, Anomaly.rule_code == "match_rejected",
                                             (Anomaly.tx_a_id == m.tx_a_id) | (Anomaly.tx_b_id == m.tx_b_id)))
    m.decision, m.decided_by, m.decided_at, m.comment = body.decision, ctx.user.id, utcnow(), body.comment
    if body.decision == "confirmed":
        for a in attached:
            a.status, a.resolution, a.resolved_at, a.resolved_by = "resolved", "match_confirmed", utcnow(), ctx.user.id
    elif body.decision == "rejected":
        for a in attached:
            a.status, a.resolution, a.resolved_at, a.resolved_by = "resolved", "match_rejected", utcnow(), ctx.user.id
        if old != "rejected":
            create_missing_after_reject(ctx.db, ctx.org, recon, m)
    ctx.audit("match.confirmed" if body.decision == "confirmed" else ("match.rejected" if body.decision == "rejected" else "match.reset"),
              "match", m.id, {"old": old, "score": m.score, "comment": body.comment, "reconciliation_id": str(recon.id)})
    ctx.db.commit()
    return match_out(m)
