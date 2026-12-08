from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import Select, or_, select

from app.api.common import Page, day_range_utc, get_owned, ilike_escape, paged
from app.core.constants import CURRENCIES
from app.core.errors import AppError
from app.deps import Ctx, require
from app.models import DuplicateCandidate, Import, Match, Source, Transaction, TransactionCorrection, User
from app.rules.normalization import normalize_reference
from app.services.duplicates import period_is_closed
from app.services.serializers import dec, tx_out

router = APIRouter(tags=["transactions"])


class ManualTxIn(BaseModel):
    source_id: UUID
    external_id: str | None = Field(default=None, max_length=200)
    occurred_at: datetime
    amount: Decimal = Field(max_digits=20, decimal_places=4)
    currency: str = Field(min_length=3, max_length=3)
    type: Literal["CREDIT", "DEBIT", "REVERSAL", "REFUND", "FEE", "ADJUSTMENT"]
    status: Literal["SUCCESS", "PENDING", "FAILED", "REVERSED"]
    fee: Decimal = Field(default=Decimal("0"), ge=0, max_digits=20, decimal_places=4)
    counterparty: str | None = Field(default=None, max_length=200)
    justification: str = Field(min_length=3, max_length=1000)


class CorrectionIn(BaseModel):
    justification: str = Field(min_length=3, max_length=1000)
    amount: Decimal | None = Field(default=None, max_digits=20, decimal_places=4)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    type: Literal["CREDIT", "DEBIT", "REVERSAL", "REFUND", "FEE", "ADJUSTMENT"] | None = None
    status: Literal["SUCCESS", "PENDING", "FAILED", "REVERSED"] | None = None
    occurred_at: datetime | None = None
    fee: Decimal | None = Field(default=None, ge=0, max_digits=20, decimal_places=4)


def tx_filters(stmt: Select, ctx: Ctx, *, q=None, date_from=None, date_to=None, source_id=None, status=None, type_=None, currency=None,
               import_id=None, min_amount=None, max_amount=None, excluded=None) -> Select:
    if q:
        like = f"%{ilike_escape(q.strip())}%"
        conds = [Transaction.external_id.ilike(like, escape="\\"), Transaction.counterparty.ilike(like, escape="\\")]
        try:
            conds.append(Transaction.amount == Decimal(q.strip().replace(",", ".")))
        except InvalidOperation:
            pass
        stmt = stmt.where(or_(*conds))
    lo, hi = day_range_utc(ctx.org, date_from, date_to)
    if lo:
        stmt = stmt.where(Transaction.occurred_at >= lo)
    if hi:
        stmt = stmt.where(Transaction.occurred_at < hi)
    for col, val in ((Transaction.source_id, source_id), (Transaction.status, status), (Transaction.type, type_),
                     (Transaction.currency, currency.upper() if currency else None), (Transaction.import_id, import_id)):
        if val:
            stmt = stmt.where(col == val)
    if min_amount is not None:
        stmt = stmt.where(Transaction.amount >= min_amount)
    if max_amount is not None:
        stmt = stmt.where(Transaction.amount <= max_amount)
    if excluded is not None:
        stmt = stmt.where(Transaction.is_excluded.is_(excluded))
    return stmt


@router.get("/transactions")
def list_transactions(
    q: str | None = None, date_from: date | None = None, date_to: date | None = None, source_id: UUID | None = None,
    status: str | None = None, type: str | None = None, currency: str | None = None, import_id: UUID | None = None,
    min_amount: Decimal | None = None, max_amount: Decimal | None = None, excluded: bool | None = None,
    sort: Literal["occurred_at", "amount", "created_at"] = "occurred_at", order: Literal["asc", "desc"] = "desc",
    page: Page = Depends(), ctx: Ctx = Depends(require("tx.view")),
):
    stmt = select(Transaction, Source.label).join(Source, Source.id == Transaction.source_id).where(Transaction.organization_id == ctx.org_id)
    stmt = tx_filters(stmt, ctx, q=q, date_from=date_from, date_to=date_to, source_id=source_id, status=status, type_=type, currency=currency,
                      import_id=import_id, min_amount=min_amount, max_amount=max_amount, excluded=excluded)
    col = getattr(Transaction, sort)
    stmt = stmt.order_by(col.desc() if order == "desc" else col.asc(), Transaction.id)
    return paged(ctx.db, stmt, page, lambda r: tx_out(r[0], r[1]))


@router.get("/transactions/{tx_id}")
def get_transaction(tx_id: UUID, ctx: Ctx = Depends(require("tx.view"))):
    tx = get_owned(ctx.db, Transaction, tx_id, ctx.org_id)
    src = ctx.db.get(Source, tx.source_id)
    out = tx_out(tx, src.label if src else None, detail=True)
    imp = ctx.db.get(Import, tx.import_id) if tx.import_id else None
    out["import"] = {"id": str(imp.id), "filename": imp.filename, "created_at": imp.created_at} if imp else None
    corr = ctx.db.execute(select(TransactionCorrection, User.email).outerjoin(User, User.id == TransactionCorrection.user_id)
                          .where(TransactionCorrection.transaction_id == tx.id).order_by(TransactionCorrection.created_at.desc())).all()
    out["corrections"] = [{"id": str(c.id), "changes": c.changes, "justification": c.justification, "by": e, "at": c.created_at} for c, e in corr]
    out["duplicates"] = [
        {"id": str(d.id), "level": d.level, "score": d.score, "decision": d.decision, "other_id": str(d.tx_b_id if d.tx_a_id == tx.id else d.tx_a_id)}
        for d in ctx.db.scalars(select(DuplicateCandidate).where(or_(DuplicateCandidate.tx_a_id == tx.id, DuplicateCandidate.tx_b_id == tx.id)))]
    out["matches"] = [
        {"id": str(m.id), "reconciliation_id": str(m.reconciliation_id), "score": m.score, "decision": m.decision, "level": m.level,
         "other_id": str(m.tx_b_id if m.tx_a_id == tx.id else m.tx_a_id)}
        for m in ctx.db.scalars(select(Match).where(or_(Match.tx_a_id == tx.id, Match.tx_b_id == tx.id)))]
    return out


@router.post("/transactions", status_code=201)
def create_manual(body: ManualTxIn, ctx: Ctx = Depends(require("tx.edit"))):
    src = get_owned(ctx.db, Source, body.source_id, ctx.org_id)
    if src.status != "active":
        raise AppError(409, "SOURCE_DISABLED")
    cur = body.currency.upper()
    if cur not in CURRENCIES:
        raise AppError(422, "VALIDATION_ERROR", details=[{"field": "currency", "message": "unknown currency"}])
    if period_is_closed(ctx.db, ctx.org, [src.id], body.occurred_at):
        raise AppError(409, "PERIOD_CLOSED")
    occurred = body.occurred_at if body.occurred_at.tzinfo else body.occurred_at.replace(tzinfo=__import__("zoneinfo").ZoneInfo(ctx.org.timezone))
    tx = Transaction(
        organization_id=ctx.org_id, source_id=src.id, external_id=body.external_id, ref_norm=normalize_reference(body.external_id), occurred_at=occurred,
        amount=body.amount, currency=cur, type=body.type, status=body.status, fee=body.fee, counterparty=body.counterparty, is_manual=True,
        raw_data={"manual_entry": True, "justification": body.justification}, normalized_data={}, created_by=ctx.user.id)
    ctx.db.add(tx)
    ctx.db.flush()
    from app.services.duplicates import scan_transactions
    scan_transactions(ctx.db, ctx.org, [tx.id])
    ctx.audit("transaction.created_manual", "transaction", tx.id, {"amount": dec(tx.amount), "currency": cur, "justification": body.justification})
    ctx.db.commit()
    return tx_out(tx, src.label, detail=True)


@router.patch("/transactions/{tx_id}")
def correct_transaction(tx_id: UUID, body: CorrectionIn, ctx: Ctx = Depends(require("tx.edit"))):
    tx = get_owned(ctx.db, Transaction, tx_id, ctx.org_id)
    if period_is_closed(ctx.db, ctx.org, [tx.source_id], tx.occurred_at):
        raise AppError(409, "PERIOD_CLOSED")
    changes: dict = {}
    for f in ("amount", "currency", "type", "status", "occurred_at", "fee"):
        new = getattr(body, f)
        if new is None:
            continue
        if f == "currency":
            new = new.upper()
            if new not in CURRENCIES:
                raise AppError(422, "VALIDATION_ERROR", details=[{"field": "currency", "message": "unknown currency"}])
        if f == "occurred_at" and new.tzinfo is None:
            new = new.replace(tzinfo=__import__("zoneinfo").ZoneInfo(ctx.org.timezone))
        old = getattr(tx, f)
        if old != new:
            changes[f] = {"old": dec(old) if isinstance(old, Decimal) else (old.isoformat() if isinstance(old, datetime) else old),
                          "new": dec(new) if isinstance(new, Decimal) else (new.isoformat() if isinstance(new, datetime) else new)}
            setattr(tx, f, new)
    if not changes:
        return tx_out(tx, detail=True)
    ctx.db.add(TransactionCorrection(organization_id=ctx.org_id, transaction_id=tx.id, user_id=ctx.user.id, changes=changes, justification=body.justification))
    ctx.audit("transaction.corrected", "transaction", tx.id, {"changes": changes, "justification": body.justification})
    ctx.db.commit()  # la valeur brute importée (raw_data) n'est jamais modifiée
    return tx_out(tx, detail=True)
