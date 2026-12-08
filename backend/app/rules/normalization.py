"""Normalisation des valeurs importées : montants (Decimal), dates (UTC), références, types, statuts.

Principes : jamais de float binaire pour les montants ; les valeurs ambiguës sont signalées
au lieu d'être devinées ; la valeur brute est toujours conservée par l'appelant.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.constants import CURRENCIES, TX_STATUSES, TX_TYPES

MAX_DECIMALS = 4


class RowError(Exception):
    """Erreur de validation d'une ligne ; code stable + paramètres pour le message localisé."""

    def __init__(self, code: str, **params):
        self.code = code
        self.params = params
        super().__init__(code)


# --------------------------------------------------------------------------- références
def normalize_reference(raw) -> str | None:
    """Supprime les espaces (tous types) et met en majuscules ; conserve -, _, /, . significatifs."""
    if raw is None:
        return None
    if isinstance(raw, float) and raw.is_integer():
        raw = int(raw)  # cellule Excel numérique : 1001.0 -> 1001
    s = re.sub(r"\s+", "", str(raw)).upper()
    return s or None


def clean_text(raw, limit: int = 200) -> str | None:
    if raw is None:
        return None
    s = re.sub(r"\s+", " ", str(raw)).strip()
    return s[:limit] if s else None


# --------------------------------------------------------------------------- montants
_SPACES = re.compile(r"[\s\u00a0\u202f\u2009']")
_CUR_TOKENS = re.compile(r"(FCFA|F\s?CFA|XOF|XAF|CFA|EUR|USD|GBP|NGN|GHS|€|\$|£)", re.I)


def parse_amount(raw, decimal_sep: str = "auto", thousands_sep: str | None = None) -> Decimal:
    """Convertit un montant texte/numérique en Decimal exact (au plus 4 décimales).

    decimal_sep : "." | "," | "auto". En mode auto, un séparateur unique suivi de 3 chiffres
    (« 1,234 ») est ambigu et rejeté ; l'utilisateur doit alors préciser le séparateur.
    """
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raise RowError("ROW_MISSING_FIELD", field="amount")
    if isinstance(raw, bool):
        raise RowError("ROW_BAD_AMOUNT", value=str(raw))
    if isinstance(raw, Decimal):
        value = raw
        return _check_precision(value, str(raw))
    if isinstance(raw, int):
        return Decimal(raw)
    if isinstance(raw, float):
        # repr() redonne la représentation décimale la plus courte qui reconstitue le float.
        return _check_precision(Decimal(repr(raw)), repr(raw))
    original = str(raw)
    s = original.strip().replace("\u2212", "-")  # signe moins typographique
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    s = _CUR_TOKENS.sub("", s)
    s = _SPACES.sub("", s)
    if s.endswith("-"):
        neg, s = True, s[:-1]
    if s.startswith("-"):
        neg, s = True, s[1:]
    elif s.startswith("+"):
        s = s[1:]
    if not s or not re.fullmatch(r"[0-9.,]+", s):
        raise RowError("ROW_BAD_AMOUNT", value=original)

    if decimal_sep == ".":
        s = s.replace(",", "")
        number = s
    elif decimal_sep == ",":
        s = s.replace(".", "")
        number = s.replace(",", ".")
    else:
        number = _auto_separators(s, original, thousands_sep)
    if not re.fullmatch(r"\d+(\.\d+)?", number):
        raise RowError("ROW_BAD_AMOUNT", value=original)
    try:
        value = Decimal(number)
    except InvalidOperation as exc:
        raise RowError("ROW_BAD_AMOUNT", value=original) from exc
    value = _check_precision(value, original)
    return -value if neg else value


def _check_precision(value: Decimal, original: str) -> Decimal:
    exp = value.as_tuple().exponent
    if isinstance(exp, int) and -exp > MAX_DECIMALS:
        # Les zéros de fin (« 10.50000 ») sont acceptés ; une vraie précision supplémentaire est refusée.
        norm = value.normalize()
        nexp = norm.as_tuple().exponent
        if isinstance(nexp, int) and -nexp > MAX_DECIMALS:
            raise RowError("ROW_AMOUNT_PRECISION", value=original)
        return norm if nexp <= 0 else value
    return value


def _auto_separators(s: str, original: str, thousands_sep: str | None) -> str:
    has_dot, has_comma = "." in s, "," in s
    if has_dot and has_comma:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        thou = "," if dec == "." else "."
        if s.count(dec) != 1:
            raise RowError("ROW_BAD_AMOUNT", value=original)
        return s.replace(thou, "").replace(dec, ".")
    if not has_dot and not has_comma:
        return s
    sep = "." if has_dot else ","
    count = s.count(sep)
    if count > 1:
        if not re.fullmatch(rf"\d{{1,3}}(\{sep}\d{{3}})+", s):
            raise RowError("ROW_BAD_AMOUNT", value=original)
        return s.replace(sep, "")
    before, after = s.split(sep)
    if before == "":
        raise RowError("ROW_BAD_AMOUNT", value=original)
    if len(after) == 3 and before != "0" and len(before) <= 3:
        if thousands_sep == sep:
            return before + after
        raise RowError("ROW_AMBIGUOUS_AMOUNT", value=original)
    return f"{before}.{after}"


# --------------------------------------------------------------------------- dates
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?)?(Z|[+-]\d{2}:?\d{2})?$")
_SLASH = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?$")
_YMD_SLASH = re.compile(r"^(\d{4})[/.](\d{1,2})[/.](\d{1,2})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?$")


@dataclass
class ParsedDate:
    utc: datetime
    original_tz: str  # fuseau/offset d'origine (information conservée)


def get_zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def parse_datetime(raw, fmt: str = "auto", tz: str = "UTC") -> ParsedDate:
    """fmt : auto | iso | dmy | mdy | ymd | motif strftime explicite."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raise RowError("ROW_MISSING_FIELD", field="date")
    zone = get_zone(tz)
    if isinstance(raw, datetime):
        return _localize(raw, zone, tz)
    if isinstance(raw, date):
        return _localize(datetime(raw.year, raw.month, raw.day), zone, tz)
    s = str(raw).strip()
    try:
        if fmt not in ("auto", "iso", "dmy", "mdy", "ymd"):
            return _localize(datetime.strptime(s, fmt), zone, tz)
        if fmt in ("auto", "iso") and _ISO.match(s):
            return _localize(datetime.fromisoformat(s.replace("Z", "+00:00")), zone, tz)
        if fmt == "iso":
            raise ValueError
        m = _YMD_SLASH.match(s) if fmt in ("auto", "ymd") else None
        if m:
            y, mo, d, hh, mi, ss = m.groups()
            return _localize(datetime(int(y), int(mo), int(d), int(hh or 0), int(mi or 0), int(ss or 0)), zone, tz)
        m = _SLASH.match(s)
        if m:
            a, b, y, hh, mi, ss = m.groups()
            a, b = int(a), int(b)
            if fmt == "dmy":
                day, month = a, b
            elif fmt == "mdy":
                day, month = b, a
            elif a > 12:
                day, month = a, b
            elif b > 12:
                day, month = b, a
            elif a == b:
                day, month = a, b
            else:
                raise RowError("ROW_AMBIGUOUS_DATE", value=s)
            return _localize(datetime(int(y), month, day, int(hh or 0), int(mi or 0), int(ss or 0)), zone, tz)
    except RowError:
        raise
    except (ValueError, OverflowError) as exc:
        raise RowError("ROW_BAD_DATE", value=s) from exc
    raise RowError("ROW_BAD_DATE", value=s)


def _localize(dt: datetime, zone: ZoneInfo, tz_name: str) -> ParsedDate:
    if dt.tzinfo is None:
        local = dt.replace(tzinfo=zone)
        return ParsedDate(local.astimezone(timezone.utc), tz_name)
    offset = dt.utcoffset()
    label = "UTC" + _fmt_offset(offset) if offset is not None else tz_name
    return ParsedDate(dt.astimezone(timezone.utc), label)


def _fmt_offset(offset) -> str:
    if offset is None:
        return ""
    total = int(offset.total_seconds() // 60)
    sign = "+" if total >= 0 else "-"
    total = abs(total)
    return f"{sign}{total // 60:02d}:{total % 60:02d}"


# --------------------------------------------------------------------------- devise / type / statut
def parse_currency(raw, default: str | None = None) -> str:
    value = clean_text(raw)
    if value is None:
        if default:
            return default.upper()
        raise RowError("ROW_MISSING_FIELD", field="currency")
    code = value.upper()
    if code not in CURRENCIES:
        raise RowError("ROW_BAD_CURRENCY", value=value)
    return code


def _fold(value: str) -> str:
    s = unicodedata.normalize("NFKD", value)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[\s_\-]+", " ", s.casefold()).strip()


_TYPE_SYNONYMS: dict[str, tuple[str, ...]] = {
    "CREDIT": ("credit", "cr", "in", "cash in", "cashin", "deposit", "depot", "encaissement", "collecte", "paiement recu",
               "payment received", "received", "vente", "sale", "sales"),
    "DEBIT": ("debit", "dr", "out", "cash out", "cashout", "withdrawal", "retrait", "decaissement", "payment sent", "paiement emis"),
    "REVERSAL": ("reversal", "reverse", "annulation", "reversement", "storno", "chargeback"),
    "REFUND": ("refund", "remboursement", "refunded"),
    "FEE": ("fee", "fees", "frais", "commission", "charge"),
    "ADJUSTMENT": ("adjustment", "ajustement", "correction"),
}
_STATUS_SYNONYMS: dict[str, tuple[str, ...]] = {
    "SUCCESS": ("success", "successful", "succes", "reussi", "reussie", "completed", "complete", "termine", "ok", "paid", "paye", "valide", "settled"),
    "PENDING": ("pending", "en attente", "attente", "processing", "en cours", "initiated", "initie"),
    "FAILED": ("failed", "failure", "echec", "echoue", "rejected", "rejete", "error", "erreur", "declined", "refuse"),
    "REVERSED": ("reversed", "annule", "cancelled", "canceled", "inverse"),
}
_TYPE_LOOKUP = {s: k for k, syns in _TYPE_SYNONYMS.items() for s in syns} | {k.casefold(): k for k in TX_TYPES}
_STATUS_LOOKUP = {s: k for k, syns in _STATUS_SYNONYMS.items() for s in syns} | {k.casefold(): k for k in TX_STATUSES}


def parse_type(raw, value_map: dict[str, str] | None = None, default: str | None = None) -> str:
    return _parse_enum(raw, value_map, default, _TYPE_LOOKUP, TX_TYPES, "ROW_BAD_TYPE", "type")


def parse_status(raw, value_map: dict[str, str] | None = None, default: str | None = None) -> str:
    return _parse_enum(raw, value_map, default, _STATUS_LOOKUP, TX_STATUSES, "ROW_BAD_STATUS", "status")


def _parse_enum(raw, value_map, default, lookup, allowed, code, field_name) -> str:
    value = clean_text(raw)
    if value is None:
        if default:
            return default.upper()
        raise RowError("ROW_MISSING_FIELD", field=field_name)
    folded = _fold(value)
    if value_map:
        custom = {_fold(k): v.upper() for k, v in value_map.items()}
        if folded in custom and custom[folded] in allowed:
            return custom[folded]
    if folded in lookup:
        return lookup[folded]
    raise RowError(code, value=value)


def parse_fee(raw, decimal_sep: str = "auto") -> Decimal:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return Decimal("0")
    try:
        return abs(parse_amount(raw, decimal_sep))
    except RowError as exc:
        if exc.code in ("ROW_BAD_AMOUNT", "ROW_AMBIGUOUS_AMOUNT", "ROW_AMOUNT_PRECISION"):
            raise RowError("ROW_BAD_FEE", value=str(raw)) from exc
        raise


@dataclass
class NormalizedRow:
    external_id: str | None
    ref_norm: str | None
    occurred_at: datetime
    amount: Decimal
    currency: str
    type: str
    status: str
    fee: Decimal
    counterparty: str | None
    meta: dict = field(default_factory=dict)
