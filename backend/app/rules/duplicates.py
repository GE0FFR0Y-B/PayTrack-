"""Règles de détection de doublons (pures, testables).

Doublon fort : même référence normalisée + montant + devise + type, horodatage très proche.
Doublon probable : références absentes d'un côté au moins, mais montant/devise/date/type
et attributs complémentaires concordants. Le montant seul n'est JAMAIS une preuve.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class TxLite:
    id: str
    ref_norm: str | None
    amount: Decimal
    currency: str
    occurred_at: datetime
    type: str
    status: str
    counterparty: str | None
    fee: Decimal = Decimal("0")


@dataclass(frozen=True)
class DupConfig:
    strong_window_seconds: int = 300
    probable_window_seconds: int = 900
    probable_min_score: int = 60


@dataclass
class DupResult:
    level: str  # strong | probable
    score: int
    signals: dict


def classify_pair(a: TxLite, b: TxLite, cfg: DupConfig) -> DupResult | None:
    if a.currency != b.currency or a.amount != b.amount:
        return None
    dt = abs((a.occurred_at - b.occurred_at).total_seconds())
    both_refs = bool(a.ref_norm and b.ref_norm)
    items: list[dict] = []

    def add(name: str, matched: bool, weight: int, va=None, vb=None) -> int:
        items.append({"name": name, "matched": matched, "weight": weight if matched else 0, "max": weight,
                      "a": None if va is None else str(va), "b": None if vb is None else str(vb)})
        return weight if matched else 0

    if both_refs:
        if a.ref_norm != b.ref_norm or a.type != b.type or dt > cfg.strong_window_seconds:
            return None  # références différentes = transactions distinctes (R-06)
        score = add("reference", True, 50, a.ref_norm, b.ref_norm)
        score += add("amount_currency", True, 30, f"{a.amount} {a.currency}", f"{b.amount} {b.currency}")
        score += add("time", True, 15, a.occurred_at.isoformat(), b.occurred_at.isoformat())
        score += add("type", True, 5, a.type, b.type)
        add("status", a.status == b.status, 0, a.status, b.status)
        level = "strong"
    else:
        if dt > cfg.probable_window_seconds or a.type != b.type:
            return None
        if a.counterparty and b.counterparty and a.counterparty != b.counterparty:
            return None
        score = add("amount_currency", True, 30, f"{a.amount} {a.currency}", f"{b.amount} {b.currency}")
        score += add("time", True, 15 if dt <= cfg.strong_window_seconds else 8, a.occurred_at.isoformat(), b.occurred_at.isoformat())
        score += add("type", True, 10, a.type, b.type)
        score += add("status", a.status == b.status, 10, a.status, b.status)
        score += add("counterparty", bool(a.counterparty and b.counterparty and a.counterparty == b.counterparty), 25, a.counterparty, b.counterparty)
        add("reference", False, 0, a.ref_norm, b.ref_norm)
        if score < cfg.probable_min_score:
            return None
        level = "probable"
    signals = {
        "items": items,
        "common": [i["name"] for i in items if i["matched"]],
        "differing": [i["name"] for i in items if not i["matched"]],
        "delta_seconds": int(dt),
        "thresholds": {"strong_window_seconds": cfg.strong_window_seconds, "probable_window_seconds": cfg.probable_window_seconds,
                       "probable_min_score": cfg.probable_min_score},
    }
    return DupResult(level=level, score=min(score, 100), signals=signals)


def canonical_order(a: TxLite, b: TxLite) -> tuple[TxLite, TxLite]:
    """Ordre déterministe : le plus ancien en premier (puis par id)."""
    return (a, b) if (a.occurred_at, a.id) <= (b.occurred_at, b.id) else (b, a)
