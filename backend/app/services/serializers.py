from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.core.i18n import t
from app.models import Anomaly, Transaction


def dec(v: Decimal | None) -> str | None:
    """Les montants sont sérialisés en chaîne décimale exacte (jamais en float)."""
    if v is None:
        return None
    return format(v.normalize(), "f") if v != 0 else "0"


def tx_out(tx: Transaction, source_label: str | None = None, detail: bool = False) -> dict[str, Any]:
    out = {
        "id": str(tx.id), "source_id": str(tx.source_id), "source_label": source_label, "external_id": tx.external_id,
        "occurred_at": tx.occurred_at, "amount": dec(tx.amount), "currency": tx.currency, "type": tx.type, "status": tx.status,
        "fee": dec(tx.fee), "counterparty": tx.counterparty, "is_manual": tx.is_manual, "is_excluded": tx.is_excluded,
        "import_id": str(tx.import_id) if tx.import_id else None,
    }
    if detail:
        out["raw_data"] = tx.raw_data
        out["normalized_data"] = tx.normalized_data
        out["ref_norm"] = tx.ref_norm
    return out


def anomaly_texts(a: Anomaly, lang: str) -> dict[str, str]:
    params = dict(a.explanation_params or {})
    return {
        "type_label": t(f"enum.anomaly.{a.type}", lang),
        "explanation": t(a.explanation_key, lang, **params),
        "suggested_action": t(a.suggested_action_key, lang),
        "severity_label": t(f"enum.severity.{a.severity}", lang),
        "status_label": t(f"enum.astatus.{a.status}", lang),
    }


def anomaly_out(a: Anomaly, lang: str) -> dict[str, Any]:
    return {
        "id": str(a.id), "reconciliation_id": str(a.reconciliation_id), "type": a.type, "severity": a.severity, "status": a.status,
        "tx_a_id": str(a.tx_a_id) if a.tx_a_id else None, "tx_b_id": str(a.tx_b_id) if a.tx_b_id else None,
        "related_tx_ids": a.related_tx_ids or [], "match_id": str(a.match_id) if a.match_id else None,
        "duplicate_id": str(a.duplicate_id) if a.duplicate_id else None, "rule_code": a.rule_code, "confidence": a.confidence,
        "explanation_key": a.explanation_key, "explanation_params": a.explanation_params, "compared_fields": a.compared_fields,
        "amount_value": dec(a.amount_value), "currency": a.currency, "assigned_to": str(a.assigned_to) if a.assigned_to else None,
        "resolution": a.resolution, "detected_at": a.detected_at, "resolved_at": a.resolved_at,
        **anomaly_texts(a, lang),
    }
