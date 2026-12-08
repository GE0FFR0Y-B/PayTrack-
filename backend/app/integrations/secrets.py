import os
from pathlib import Path


def resolve_secret(reference: str) -> str | None:
    """Résout une référence de secret (env:NOM | file:/chemin). Le secret n'est jamais stocké en base."""
    kind, _, name = reference.partition(":")
    if kind == "env":
        return os.environ.get(name)
    if kind == "file":
        p = Path(name)
        return p.read_text().strip() if p.is_file() else None
    return None  # vault: à brancher selon l'infrastructure (non fourni)
