"""Écriture CSV/XLSX sûre : neutralise l'injection de formules (cellules commençant par = + - @)."""
from __future__ import annotations

import csv
import io
from typing import Any, Iterable

_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(v: Any) -> Any:
    if isinstance(v, str) and v and v[0] in _DANGEROUS:
        # Un nombre négatif exprimé en texte reste lisible ; le préfixe apostrophe empêche l'exécution dans Excel/LibreOffice.
        return "'" + v
    return v


def to_csv_bytes(header: list[str], rows: Iterable[list[Any]], preamble: list[list[Any]] | None = None) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    for p in preamble or []:
        w.writerow([safe_cell(c) for c in p])
    if preamble:
        w.writerow([])
    w.writerow([safe_cell(c) for c in header])
    for r in rows:
        w.writerow([safe_cell(c) for c in r])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")  # BOM : ouverture correcte des accents dans Excel
