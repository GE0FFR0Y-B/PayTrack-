from __future__ import annotations

import copy
from decimal import Decimal, InvalidOperation
from typing import Any

DEFAULTS: dict[str, Any] = {
    "matching": {
        "window_minutes": 720,
        "weights": {
            "ref_exact": 60, "amount_currency": 25, "time_window": 10, "type_status": 5,
            "composite_amount_currency": 40, "composite_time": 25, "composite_type": 10,
            "composite_status": 5, "composite_counterparty": 20,
        },
        "thresholds": {"strong": 90, "review": 70},
        "amount_tolerance": "0",
        "fee_rate_percent": None,
        "auto_confirm_strong": False,
    },
    "duplicates": {"strong_window_seconds": 300, "probable_window_seconds": 900, "probable_min_score": 60},
    "import": {"allow_partial": True},
    "retention": {"raw_files_days": 365, "exports_hours": 24, "audit_days": 2555},
    "notifications": {"high_anomalies_email": False},
    "severity": {"high_amount_threshold": "100000"},
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        elif k in out:
            out[k] = v
    return out


def effective_settings(org_settings: dict | None) -> dict:
    return _merge(DEFAULTS, org_settings or {})


def validate_settings(patch: dict) -> dict:
    """Valide un patch partiel ; retourne le patch nettoyé ou lève ValueError."""
    merged = _merge(DEFAULTS, patch)
    m = merged["matching"]
    if not (1 <= int(m["window_minutes"]) <= 60 * 24 * 14):
        raise ValueError("matching.window_minutes hors limites")
    th = m["thresholds"]
    if not (0 < int(th["review"]) <= int(th["strong"]) <= 100):
        raise ValueError("seuils invalides : 0 < review <= strong <= 100")
    for k, w in m["weights"].items():
        if not (0 <= int(w) <= 100):
            raise ValueError(f"poids {k} hors limites")
    try:
        if Decimal(str(m["amount_tolerance"])) < 0:
            raise ValueError("tolérance négative")
        if m["fee_rate_percent"] is not None and not (Decimal("0") <= Decimal(str(m["fee_rate_percent"])) <= Decimal("100")):
            raise ValueError("fee_rate_percent hors limites")
        Decimal(str(merged["severity"]["high_amount_threshold"]))
    except InvalidOperation as exc:
        raise ValueError("valeur décimale invalide") from exc
    d = merged["duplicates"]
    if not (1 <= int(d["strong_window_seconds"]) <= int(d["probable_window_seconds"]) <= 86400):
        raise ValueError("fenêtres de doublons invalides")
    if not (1 <= int(merged["retention"]["raw_files_days"]) <= 3650):
        raise ValueError("rétention hors limites")
    return merged
