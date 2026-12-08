"""Stockage de fichiers chiffrés au repos (local ; S3 compatible en option)."""
from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path
from typing import Protocol

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _fernet() -> Fernet:
    s = get_settings()
    if s.file_encryption_key:
        return Fernet(s.file_encryption_key.encode())
    # Dérivation déterministe : acceptable en développement uniquement (la production l'interdit).
    digest = hashlib.sha256(("files:" + s.secret_key).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


class Storage(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def exists(self, key: str) -> bool: ...


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:  # protection contre la traversée de répertoire
            raise ValueError("invalid storage key")
        return p

    def put(self, key: str, data: bytes) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(_fernet().encrypt(data))
        os.replace(tmp, p)

    def get(self, key: str) -> bytes:
        try:
            return _fernet().decrypt(self._path(key).read_bytes())
        except InvalidToken as exc:
            raise ValueError("stored file cannot be decrypted") from exc

    def delete(self, key: str) -> None:
        try:
            self._path(key).unlink()
        except FileNotFoundError:
            pass

    def exists(self, key: str) -> bool:
        return self._path(key).exists()


def get_storage() -> Storage:
    return LocalStorage(get_settings().storage_dir)
