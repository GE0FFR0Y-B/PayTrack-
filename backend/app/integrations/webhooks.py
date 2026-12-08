"""Vérification de webhooks entrants : HMAC-SHA256, horodatage borné, protection contre le rejeu."""
from __future__ import annotations

import hashlib
import hmac
import time

TOLERANCE_SECONDS = 300


def sign(secret: str, body: bytes, timestamp: int | None = None) -> str:
    ts = timestamp if timestamp is not None else int(time.time())
    mac = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v1={mac}"


def verify(secret: str, body: bytes, header: str | None, now: float | None = None) -> str | None:
    """Retourne l'empreinte de la signature (clé de rejeu) si valide, sinon None."""
    if not header:
        return None
    try:
        parts = dict(p.split("=", 1) for p in header.split(","))
        ts, given = int(parts["t"]), parts["v1"]
    except (KeyError, ValueError):
        return None
    if abs((now if now is not None else time.time()) - ts) > TOLERANCE_SECONDS:
        return None
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, given):
        return None
    return hashlib.sha256(header.encode()).hexdigest()
