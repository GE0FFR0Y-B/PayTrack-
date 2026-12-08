"""Moteur de rapprochement déterministe et explicable (fonctions pures, sans accès base).

Ordre d'application (cahier des charges §7.2) :
  1. identifiant externe unique de part et d'autre ;
  2. même référence mais plusieurs occurrences : référence + devise + montant, plus proche dans le temps ;
  3. correspondance composite si la référence est absente d'un côté (montant exact, devise, fenêtre, type) ;
  4. score pondéré pour ordonner les suggestions, cas ambigus plafonnés en revue manuelle ;
  5. frais, remboursements/annulations ;
  6. résultat détaillé (règle, version, éléments comparés) laissé à l'appelant pour persistance.
Un montant différent ne produit jamais un rapprochement silencieux : un écart est créé.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.core.constants import RULE_VERSION


@dataclass(frozen=True)
class MTx:
    id: str
    side: str  # "A" | "B"
    ref: str | None
    ref_raw: str | None
    amount: Decimal
    currency: str
    occurred_at: datetime
    type: str
    status: str
    fee: Decimal
    counterparty: str | None
    in_period: bool = True


@dataclass
class MatchParams:
    window_minutes: int = 720
    weights: dict[str, int] = field(default_factory=lambda: {
        "ref_exact": 60, "amount_currency": 25, "time_window": 10, "type_status": 5,
        "composite_amount_currency": 40, "composite_time": 25, "composite_type": 10,
        "composite_status": 5, "composite_counterparty": 20,
    })
    strong: int = 90
    review: int = 70
    amount_tolerance: Decimal = Decimal("0")
    fee_rate_percent: Decimal | None = None
    auto_confirm_strong: bool = False
    high_amount_threshold: Decimal = Decimal("100000")
    a_label: str = "A"
    b_label: str = "B"

    @classmethod
    def from_settings(cls, s: dict, a_label: str = "A", b_label: str = "B") -> "MatchParams":
        m = s["matching"]
        fee = m.get("fee_rate_percent")
        return cls(
            window_minutes=int(m["window_minutes"]), weights={k: int(v) for k, v in m["weights"].items()},
            strong=int(m["thresholds"]["strong"]), review=int(m["thresholds"]["review"]),
            amount_tolerance=Decimal(str(m["amount_tolerance"])), fee_rate_percent=None if fee in (None, "") else Decimal(str(fee)),
            auto_confirm_strong=bool(m["auto_confirm_strong"]), high_amount_threshold=Decimal(str(s["severity"]["high_amount_threshold"])),
            a_label=a_label, b_label=b_label,
        )

    def snapshot(self) -> dict:
        return {
            "window_minutes": self.window_minutes, "weights": self.weights, "thresholds": {"strong": self.strong, "review": self.review},
            "amount_tolerance": str(self.amount_tolerance), "fee_rate_percent": None if self.fee_rate_percent is None else str(self.fee_rate_percent),
            "auto_confirm_strong": self.auto_confirm_strong, "high_amount_threshold": str(self.high_amount_threshold), "rule_version": RULE_VERSION,
        }


@dataclass
class AnomalySpec:
    type: str
    a_id: str | None
    b_id: str | None
    explanation_key: str
    params: dict[str, Any]
    rule_code: str
    severity: str
    confidence: int | None = None
    compared: list[dict] = field(default_factory=list)
    related: list[str] = field(default_factory=list)
    amount_value: Decimal | None = None
    currency: str | None = None
    pair: tuple[str, str] | None = None  # relie l'anomalie à la correspondance (a_id, b_id)


@dataclass
class PairResult:
    a: MTx
    b: MTx
    score: int
    level: str  # strong | review
    stage: str
    signals: dict
    ambiguous: bool = False
    has_anomaly: bool = False


@dataclass
class EngineResult:
    matches: list[PairResult]
    anomalies: list[AnomalySpec]
    stats: dict


def fmt(d: Decimal) -> str:
    return format(d.normalize(), "f") if d != 0 else "0"


def _minutes(a: datetime, b: datetime) -> float:
    return abs((a - b).total_seconds()) / 60.0


def _compared(a: MTx, b: MTx) -> list[dict]:
    rows = [
        ("reference", a.ref_raw, b.ref_raw, a.ref == b.ref),
        ("amount", fmt(a.amount), fmt(b.amount), a.amount == b.amount),
        ("currency", a.currency, b.currency, a.currency == b.currency),
        ("date", a.occurred_at.isoformat(), b.occurred_at.isoformat(), a.occurred_at == b.occurred_at),
        ("type", a.type, b.type, a.type == b.type),
        ("status", a.status, b.status, a.status == b.status),
        ("fee", fmt(a.fee), fmt(b.fee), a.fee == b.fee),
    ]
    return [{"field": f, "a": va, "b": vb, "equal": eq} for f, va, vb, eq in rows]


def severity_for(kind: str, p: MatchParams, amount: Decimal | None = None, status: str | None = None, linked: bool = True) -> str:
    if kind in ("AMOUNT_MISMATCH", "CURRENCY_MISMATCH"):
        return "high"
    if kind in ("MISSING_INTERNAL", "MISSING_PROVIDER"):
        if status in ("FAILED", "REVERSED"):
            return "low"
        return "high" if amount is not None and abs(amount) >= p.high_amount_threshold else "medium"
    if kind in ("STATUS_MISMATCH", "DUPLICATE_CANDIDATE"):
        return "medium"
    if kind == "REFUND_OR_REVERSAL":
        return "low" if linked else "medium"
    return "low"  # DATE_MISMATCH, FEE_VARIANCE


def explain_fee(a: MTx, b: MTx, diff: Decimal, p: MatchParams) -> tuple[str, Decimal] | None:
    """Un écart est « expliqué » seulement s'il égale un frais documenté (donnée du fichier ou règle de l'organisation)."""
    gap = abs(diff)
    tol = p.amount_tolerance
    candidates: list[tuple[str, Decimal]] = []
    if b.fee > 0:
        candidates.append((f"fee {p.b_label}", b.fee))
    if a.fee > 0:
        candidates.append((f"fee {p.a_label}", a.fee))
    if p.fee_rate_percent is not None:
        base = max(abs(a.amount), abs(b.amount))
        candidates.append((f"{p.fee_rate_percent}%", (base * p.fee_rate_percent / Decimal(100)).quantize(Decimal("0.0001"))))
    for label, fee in candidates:
        if abs(gap - fee) <= tol:
            return label, fee
    return None


class Engine:
    def __init__(self, params: MatchParams, rejected_pairs: set[tuple[str, str]] | None = None):
        self.p = params
        self.rejected = rejected_pairs or set()
        self.matches: list[PairResult] = []
        self.anomalies: list[AnomalySpec] = []
        self.used_a: set[str] = set()
        self.used_b: set[str] = set()

    # ------------------------------------------------------------------ étapes 1 et 2
    def _ref_pair(self, a: MTx, b: MTx, stage: str) -> None:
        p, w = self.p, self.p.weights
        self.used_a.add(a.id)
        self.used_b.add(b.id)
        ref = a.ref_raw or a.ref
        if a.currency != b.currency:
            self.anomalies.append(AnomalySpec(
                "CURRENCY_MISMATCH", a.id, b.id, "explain.CURRENCY_MISMATCH",
                {"ref": ref, "currency_a": a.currency, "currency_b": b.currency}, "currency_blocking", "high", None, _compared(a, b),
                amount_value=abs(a.amount), currency=a.currency))
            return
        diff = a.amount - b.amount
        amt_ok = abs(diff) <= p.amount_tolerance
        fee = None if amt_ok else explain_fee(a, b, diff, p)
        dt = _minutes(a.occurred_at, b.occurred_at)
        in_window = dt <= p.window_minutes
        status_ok, type_ok = a.status == b.status, a.type == b.type
        items = [
            {"name": "reference", "matched": True, "weight": w["ref_exact"], "max": w["ref_exact"]},
            {"name": "amount_currency", "matched": amt_ok or fee is not None, "weight": w["amount_currency"] if (amt_ok or fee) else 0, "max": w["amount_currency"]},
            {"name": "time_window", "matched": in_window, "weight": w["time_window"] if in_window else 0, "max": w["time_window"]},
            {"name": "type_status", "matched": status_ok and type_ok, "weight": w["type_status"] if status_ok and type_ok else 0, "max": w["type_status"]},
        ]
        score = min(100, sum(i["weight"] for i in items))
        new: list[AnomalySpec] = []
        base = dict(a_id=a.id, b_id=b.id, compared=_compared(a, b), pair=(a.id, b.id), confidence=score, currency=a.currency)
        if not amt_ok and fee is not None:
            new.append(AnomalySpec("FEE_VARIANCE", explanation_key="explain.FEE_VARIANCE", rule_code="fee_documented", severity=severity_for("FEE_VARIANCE", p),
                                   params={"diff": fmt(abs(diff)), "currency": a.currency, "fee_source": fee[0], "amount_a": fmt(a.amount), "amount_b": fmt(b.amount)},
                                   amount_value=abs(diff), **base))
        elif not amt_ok:
            new.append(AnomalySpec("AMOUNT_MISMATCH", explanation_key="explain.AMOUNT_MISMATCH", rule_code="amount_differs", severity=severity_for("AMOUNT_MISMATCH", p),
                                   params={"ref": ref, "amount_a": fmt(a.amount), "amount_b": fmt(b.amount), "currency": a.currency, "diff": fmt(abs(diff))},
                                   amount_value=abs(diff), **base))
        if not in_window:
            new.append(AnomalySpec("DATE_MISMATCH", explanation_key="explain.DATE_MISMATCH", rule_code="date_outside_window", severity=severity_for("DATE_MISMATCH", p),
                                   params={"ref": ref, "delta": _human(dt), "window": _human(p.window_minutes)}, amount_value=abs(a.amount), **base))
        if not status_ok:
            new.append(AnomalySpec("STATUS_MISMATCH", explanation_key="explain.STATUS_MISMATCH", rule_code="status_differs", severity=severity_for("STATUS_MISMATCH", p),
                                   params={"ref": ref, "status_a": a.status, "status_b": b.status}, amount_value=abs(a.amount), **base))
        self.anomalies.extend(new)
        level = "strong" if score >= p.strong and not new else "review"
        self.matches.append(PairResult(a, b, score, level, stage, {
            "items": items, "compared": _compared(a, b), "delta_minutes": round(dt, 1), "window_minutes": p.window_minutes,
            "thresholds": {"strong": p.strong, "review": p.review}, "rule": stage}, has_anomaly=bool(new)))

    def _stage_reference(self, A: list[MTx], B: list[MTx]) -> None:
        ia, ib = defaultdict(list), defaultdict(list)
        for t in A:
            if t.ref:
                ia[t.ref].append(t)
        for t in B:
            if t.ref:
                ib[t.ref].append(t)
        for ref in sorted(ia.keys() & ib.keys()):
            la, lb = ia[ref], ib[ref]
            if len(la) == 1 and len(lb) == 1:
                if (la[0].id, lb[0].id) not in self.rejected:
                    self._ref_pair(la[0], lb[0], "ref_unique")
                continue
            cands = sorted(
                ((_minutes(a.occurred_at, b.occurred_at), a.id, b.id, a, b) for a in la for b in lb
                 if a.currency == b.currency and abs(a.amount - b.amount) <= self.p.amount_tolerance and (a.id, b.id) not in self.rejected),
                key=lambda c: c[:3])
            for _, _, _, a, b in cands:
                if a.id not in self.used_a and b.id not in self.used_b:
                    self._ref_pair(a, b, "ref_amount_window")

    # ------------------------------------------------------------------ étapes 3 et 4
    def _stage_composite(self, A: list[MTx], B: list[MTx]) -> None:
        p, w = self.p, self.p.weights
        buckets: dict[tuple[str, Decimal], list[MTx]] = defaultdict(list)
        for b in B:
            if b.id not in self.used_b:
                buckets[(b.currency, b.amount)].append(b)
        times: dict[tuple[str, Decimal], list[float]] = {}
        for k, lst in buckets.items():
            lst.sort(key=lambda t: (t.occurred_at, t.id))
            times[k] = [t.occurred_at.timestamp() for t in lst]
        win = p.window_minutes * 60
        cands: list[tuple[int, float, str, str, MTx, MTx, dict]] = []
        for a in A:
            if a.id in self.used_a:
                continue
            key = (a.currency, a.amount)
            lst = buckets.get(key)
            if not lst:
                continue
            ts = a.occurred_at.timestamp()
            lo, hi = bisect_left(times[key], ts - win), bisect_right(times[key], ts + win)
            for b in lst[lo:hi]:
                if (a.ref and b.ref) or a.type != b.type or (a.id, b.id) in self.rejected:
                    continue  # références présentes des deux côtés mais différentes : conflit bloquant
                if a.counterparty and b.counterparty and a.counterparty != b.counterparty:
                    continue
                dt = abs(b.occurred_at.timestamp() - ts) / 60
                t_pts = round(w["composite_time"] * max(0.0, 1 - dt / p.window_minutes))
                cp = bool(a.counterparty and b.counterparty and a.counterparty == b.counterparty)
                st = a.status == b.status
                items = [
                    {"name": "amount_currency", "matched": True, "weight": w["composite_amount_currency"], "max": w["composite_amount_currency"]},
                    {"name": "time_window", "matched": True, "weight": t_pts, "max": w["composite_time"]},
                    {"name": "type", "matched": True, "weight": w["composite_type"], "max": w["composite_type"]},
                    {"name": "status", "matched": st, "weight": w["composite_status"] if st else 0, "max": w["composite_status"]},
                    {"name": "counterparty", "matched": cp, "weight": w["composite_counterparty"] if cp else 0, "max": w["composite_counterparty"]},
                ]
                score = min(100, sum(i["weight"] for i in items))
                if score >= p.review:
                    cands.append((score, dt, a.id, b.id, a, b, {"items": items, "delta_minutes": round(dt, 1)}))
        cands.sort(key=lambda c: (-c[0], c[1], c[2], c[3]))
        by_a, by_b = defaultdict(list), defaultdict(list)
        for c in cands:
            by_a[c[2]].append(c)
            by_b[c[3]].append(c)
        for score, _dt, aid, bid, a, b, info in cands:
            if aid in self.used_a or bid in self.used_b:
                continue
            rivals = [c for c in by_a[aid] + by_b[bid] if (c[2], c[3]) != (aid, bid) and c[2] not in self.used_a and c[3] not in self.used_b and c[0] >= score - 5]
            ambiguous = bool(rivals)
            final = min(score, p.strong - 1) if ambiguous else score
            self.used_a.add(aid)
            self.used_b.add(bid)
            new: list[AnomalySpec] = []
            if a.status != b.status:
                new.append(AnomalySpec(
                    "STATUS_MISMATCH", a.id, b.id, "explain.STATUS_MISMATCH", {"ref": a.ref_raw or b.ref_raw or a.id[:8], "status_a": a.status, "status_b": b.status},
                    "status_differs", severity_for("STATUS_MISMATCH", p), final, _compared(a, b), amount_value=abs(a.amount), currency=a.currency, pair=(a.id, b.id)))
            self.anomalies.extend(new)
            self.matches.append(PairResult(a, b, final, "strong" if final >= p.strong and not new else "review", "composite", {
                **info, "compared": _compared(a, b), "ambiguous": ambiguous, "alternatives": len(rivals), "window_minutes": p.window_minutes,
                "thresholds": {"strong": p.strong, "review": p.review}, "rule": "composite"}, ambiguous=ambiguous, has_anomaly=bool(new)))

    # ------------------------------------------------------------------ étape 5 : annulations et manquants
    def _link_origin(self, tx: MTx, pool: list[MTx]) -> MTx | None:
        best = None
        for o in pool:
            if o.id == tx.id or o.currency != tx.currency or o.type not in ("CREDIT", "DEBIT") or o.occurred_at > tx.occurred_at:
                continue
            if o.amount == -tx.amount or (tx.amount > 0 and o.amount == tx.amount):
                if best is None or o.occurred_at > best.occurred_at:
                    best = o
        return best

    def _leftovers(self, A: list[MTx], B: list[MTx]) -> None:
        p = self.p
        for side, items, used, pool in (("A", A, self.used_a, A), ("B", B, self.used_b, B)):
            for tx in items:
                if tx.id in used or not tx.in_period:
                    continue
                ref = tx.ref_raw or tx.id[:8]
                a_id, b_id = (tx.id, None) if side == "A" else (None, tx.id)
                if tx.type in ("REVERSAL", "REFUND"):
                    origin = self._link_origin(tx, pool)
                    key = "explain.REFUND_OR_REVERSAL" if origin else "explain.REFUND_UNLINKED"
                    self.anomalies.append(AnomalySpec(
                        "REFUND_OR_REVERSAL", a_id, b_id, key,
                        {"ref": ref, "amount": fmt(abs(tx.amount)), "currency": tx.currency, "origin_ref": (origin.ref_raw or origin.id[:8]) if origin else ""},
                        "reversal_linked" if origin else "reversal_unlinked", severity_for("REFUND_OR_REVERSAL", p, linked=bool(origin)), None,
                        [{"field": "reference", "a": tx.ref_raw, "b": origin.ref_raw if origin else None, "equal": False}],
                        related=[origin.id] if origin else [], amount_value=abs(tx.amount), currency=tx.currency))
                    continue
                kind = "MISSING_PROVIDER" if side == "A" else "MISSING_INTERNAL"
                self.anomalies.append(AnomalySpec(
                    kind, a_id, b_id, f"explain.{kind}",
                    {"ref": ref, "amount": fmt(tx.amount), "currency": tx.currency, "date": tx.occurred_at.date().isoformat(), "a_label": p.a_label, "b_label": p.b_label},
                    "no_counterpart", severity_for(kind, p, tx.amount, tx.status), None,
                    [{"field": "reference", "a": tx.ref_raw if side == "A" else None, "b": tx.ref_raw if side == "B" else None, "equal": False}],
                    amount_value=abs(tx.amount), currency=tx.currency))

    def run(self, A: list[MTx], B: list[MTx]) -> EngineResult:
        self._stage_reference(A, B)
        self._stage_composite(A, B)
        self._leftovers(A, B)
        elig_a = sum(1 for t in A if t.in_period)
        elig_b = sum(1 for t in B if t.in_period)
        stats = {
            "eligible_a": elig_a, "eligible_b": elig_b, "matches": len(self.matches),
            "strong": sum(1 for m in self.matches if m.level == "strong"), "review": sum(1 for m in self.matches if m.level == "review"),
            "anomalies": len(self.anomalies), "rule_version": RULE_VERSION,
        }
        return EngineResult(self.matches, self.anomalies, stats)


def _human(minutes: float) -> str:
    m = int(round(minutes))
    if m >= 1440 and m % 1440 == 0:
        return f"{m // 1440} j"
    if m >= 60:
        return f"{m // 60} h {m % 60:02d} min" if m % 60 else f"{m // 60} h"
    return f"{m} min"


def run_engine(A: list[MTx], B: list[MTx], params: MatchParams, rejected_pairs: set[tuple[str, str]] | None = None) -> EngineResult:
    return Engine(params, rejected_pairs).run(A, B)
