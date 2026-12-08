"""Connecteur de démonstration : données synthétiques déterministes (aucun accès réseau).

Chaque appel reprend 3 éléments déjà livrés (chevauchement) afin d'exercer l'idempotence :
les doublons exacts sont ignorés à l'insertion.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.integrations.base import FetchResult
from app.models import Source

PAGE = 25
OVERLAP = 3
BASE = datetime(2026, 9, 1, 8, 0, tzinfo=timezone.utc)


class DemoConnector:
    provider = "DEMO"

    def fetch(self, source: Source, cursor: str | None) -> FetchResult:
        pos = int(cursor) if cursor else 0
        start, end = max(0, pos - OVERLAP), pos + PAGE
        items = []
        for i in range(start, end):
            items.append({
                "external_id": f"DEMO-{i + 1:06d}",
                "occurred_at": (BASE + timedelta(minutes=17 * i)).isoformat(),
                "amount": str(1000 + (i * 137) % 9000),
                "currency": "XOF",
                "type": "CREDIT" if i % 5 else "DEBIT",
                "status": "SUCCESS" if i % 11 else "PENDING",
                "fee": str((i * 7) % 50),
                "counterparty": f"2290197{i:06d}"[-11:],
            })
        return FetchResult(items=items, next_cursor=str(end))
