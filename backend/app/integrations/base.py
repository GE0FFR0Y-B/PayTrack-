from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.models import Source


class ConnectorRateLimited(Exception):
    """Limite d'appels du fournisseur atteinte : le job est ré-essayé plus tard (file de tâches)."""


@dataclass
class FetchResult:
    items: list[dict]
    next_cursor: str | None
    partial: bool = False
    meta: dict = field(default_factory=dict)


class Connector(Protocol):
    provider: str

    def fetch(self, source: Source, cursor: str | None) -> FetchResult: ...
