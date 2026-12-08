"""Limitation de débit en mémoire (par processus) — fenêtre glissante d'une minute."""
import time
from collections import defaultdict, deque

from app.core.config import get_settings

_hits: dict[str, deque] = defaultdict(deque)


def allow(key: str, limit: int | None = None) -> bool:
    limit = limit or get_settings().rate_limit_per_minute
    now = time.monotonic()
    q = _hits[key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True


def reset() -> None:
    _hits.clear()
