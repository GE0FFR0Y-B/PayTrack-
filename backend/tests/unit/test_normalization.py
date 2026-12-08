from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.rules.normalization import (
    RowError, normalize_reference, parse_amount, parse_currency, parse_datetime, parse_fee, parse_status, parse_type,
)


@pytest.mark.parametrize("raw,expected", [
    ("1 500,50", "1500.50"), ("1.234,56", "1234.56"), ("1,234.56", "1234.56"), ("-15000", "-15000"), ("(2 000)", "-2000"),
    ("12 000 FCFA", "12000"), ("0,500", "0.500"), ("1.234.567", "1234567"), ("1,5", "1.5"), ("100-", "-100"), ("10\u202f000", "10000"),
    (12.5, "12.5"), (15000, "15000"),
])
def test_amounts_auto(raw, expected):
    assert parse_amount(raw) == Decimal(expected)


def test_amount_is_decimal_exact_not_float():
    assert parse_amount("0.1") + parse_amount("0.2") == Decimal("0.3")


@pytest.mark.parametrize("raw", ["1,234", "1.234"])
def test_ambiguous_amount_rejected_in_auto(raw):
    with pytest.raises(RowError) as e:
        parse_amount(raw)
    assert e.value.code == "ROW_AMBIGUOUS_AMOUNT"


def test_explicit_separator_resolves_ambiguity():
    assert parse_amount("1,234", decimal_sep=",") == Decimal("1.234")
    assert parse_amount("1,234", decimal_sep=".") == Decimal("1234")


@pytest.mark.parametrize("raw,code", [("abc", "ROW_BAD_AMOUNT"), ("1.2.3,4,5", "ROW_BAD_AMOUNT"), ("", "ROW_MISSING_FIELD"), (None, "ROW_MISSING_FIELD"),
                                      ("1.23456", "ROW_AMOUNT_PRECISION"), ("1e5", "ROW_BAD_AMOUNT")])
def test_bad_amounts(raw, code):
    with pytest.raises(RowError) as e:
        parse_amount(raw)
    assert e.value.code == code


def test_dates_iso_offset_converted_to_utc():
    d = parse_datetime("2026-10-01T10:15:00+01:00", "auto", "Africa/Porto-Novo")
    assert d.utc == datetime(2026, 10, 1, 9, 15, tzinfo=timezone.utc)


def test_naive_date_uses_source_timezone():
    assert parse_datetime("2026-10-01 08:00", "auto", "Africa/Porto-Novo").utc == datetime(2026, 10, 1, 7, 0, tzinfo=timezone.utc)


def test_ambiguous_date_flagged_not_guessed():
    with pytest.raises(RowError) as e:
        parse_datetime("03/04/2026", "auto", "UTC")
    assert e.value.code == "ROW_AMBIGUOUS_DATE"


def test_explicit_date_format_resolves_ambiguity():
    assert parse_datetime("03/04/2026", "dmy").utc.month == 4
    assert parse_datetime("03/04/2026", "mdy").utc.month == 3


def test_unambiguous_slash_dates_auto():
    assert parse_datetime("13/10/2026", "auto", "UTC").utc.day == 13
    assert parse_datetime("10/13/2026", "auto", "UTC").utc.day == 13


def test_bad_date():
    with pytest.raises(RowError) as e:
        parse_datetime("31/02/2026", "dmy")
    assert e.value.code == "ROW_BAD_DATE"


def test_reference_normalization_keeps_significant_characters():
    assert normalize_reference(" txn-10 01/a ") == "TXN-1001/A"
    assert normalize_reference(1001.0) == "1001"
    assert normalize_reference("   ") is None


def test_types_statuses_synonyms_fr_en():
    assert parse_type("Retrait") == "DEBIT" and parse_type("Cash in") == "CREDIT" and parse_type("Annulation") == "REVERSAL"
    assert parse_status("Succès") == "SUCCESS" and parse_status("en attente") == "PENDING" and parse_status("Échec") == "FAILED"


def test_custom_value_map_and_unknown_value():
    assert parse_type("XYZ", {"xyz": "FEE"}) == "FEE"
    with pytest.raises(RowError) as e:
        parse_status("bizarre")
    assert e.value.code == "ROW_BAD_STATUS"


def test_currency_validation():
    assert parse_currency("xof") == "XOF"
    assert parse_currency(None, "EUR") == "EUR"
    with pytest.raises(RowError):
        parse_currency("FCFA")


def test_fee_defaults_zero_and_absolute():
    assert parse_fee("") == Decimal(0) and parse_fee("-5") == Decimal(5)
