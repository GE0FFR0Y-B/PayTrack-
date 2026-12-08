"""Validation stricte des fichiers téléversés (liste blanche, taille, signature, zip bombs)."""
from __future__ import annotations

import io
import zipfile
from pathlib import PurePath

from app.core.config import get_settings
from app.core.errors import AppError

_ALLOWED = {".csv": "csv", ".xlsx": "xlsx"}
_FORBIDDEN_MAGIC = (b"MZ", b"\x7fELF", b"#!", b"%PDF", b"\xca\xfe\xba\xbe", b"\xcf\xfa\xed\xfe", b"Rar!", b"\x1f\x8b", b"7z\xbc\xaf")


def safe_filename(name: str) -> str:
    base = PurePath(name.replace("\\", "/")).name.strip()
    cleaned = "".join(c for c in base if c.isprintable() and c not in '<>:"|?*')
    return cleaned[:200] or "upload"


def validate_upload(filename: str, data: bytes) -> str:
    """Retourne 'csv' ou 'xlsx' ou lève une AppError."""
    s = get_settings()
    ext = PurePath(filename.lower()).suffix
    kind = _ALLOWED.get(ext)
    if kind is None:
        raise AppError(400, "FILE_TYPE_NOT_ALLOWED")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise AppError(413, "FILE_TOO_LARGE", limit=s.max_upload_mb)
    if not data:
        raise AppError(400, "FILE_UNSAFE")
    if any(data.startswith(m) for m in _FORBIDDEN_MAGIC if not (kind == "xlsx" and m == b"PK")):
        raise AppError(400, "FILE_UNSAFE")
    if kind == "csv":
        if data[:4] == b"PK\x03\x04":
            raise AppError(400, "FILE_UNSAFE")
        utf16 = data[:2] in (b"\xff\xfe", b"\xfe\xff")
        if not utf16 and b"\x00" in data[:65536]:
            raise AppError(400, "FILE_UNSAFE")
    else:
        _check_xlsx(data)
    return kind


def _check_xlsx(data: bytes) -> None:
    s = get_settings()
    if data[:4] != b"PK\x03\x04" or not zipfile.is_zipfile(io.BytesIO(data)):
        raise AppError(400, "FILE_UNSAFE")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            names = {i.filename for i in infos}
            if len(infos) > 2000 or "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise AppError(400, "FILE_UNSAFE")
            total = 0
            for i in infos:
                n = i.filename
                if n.startswith("/") or ".." in PurePath(n).parts or "vbaProject" in n or n.lower().endswith((".exe", ".dll", ".bat", ".js")):
                    raise AppError(400, "FILE_UNSAFE")
                total += i.file_size
                if i.compress_size and i.file_size / max(i.compress_size, 1) > 500:
                    raise AppError(400, "FILE_UNSAFE")  # ratio de compression suspect (zip bomb)
            if total > s.max_uncompressed_mb * 1024 * 1024:
                raise AppError(400, "FILE_UNSAFE")
    except zipfile.BadZipFile as exc:
        raise AppError(400, "FILE_UNSAFE") from exc
