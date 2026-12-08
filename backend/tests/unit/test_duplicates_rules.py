from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.rules.duplicates import DupConfig, TxLite, classify_pair

T0 = datetime(2026, 10, 1, 10, tzinfo=timezone.utc)


def tx(i, ref, amt, dt=0, **k):
    return TxLite(i, ref, Decimal(amt), k.get("cur", "XOF"), T0 + timedelta(seconds=dt), k.get("type", "CREDIT"), k.get("status", "SUCCESS"), k.get("cp"))


def test_strong_same_reference_close_in_time():
    r = classify_pair(tx("a", "T1", "5000"), tx("b", "T1", "5000", 60), DupConfig())
    assert r and r.level == "strong" and "reference" in r.signals["common"]


def test_same_amount_different_reference_is_not_duplicate():
    assert classify_pair(tx("a", "T1", "5000"), tx("b", "T2", "5000", 10), DupConfig()) is None


def test_amount_alone_is_never_enough():
    assert classify_pair(tx("a", None, "5000", 0, cp="x1"), tx("b", None, "5000", 5, cp="x2"), DupConfig()) is None
    assert classify_pair(tx("a", None, "5000"), tx("b", None, "5000", 5000), DupConfig()) is None
    assert classify_pair(tx("a", None, "5000"), tx("b", None, "5000", 5, type="DEBIT"), DupConfig()) is None


def test_probable_without_reference_needs_complementary_attributes():
    r = classify_pair(tx("a", None, "5000", cp="***9"), tx("b", None, "5000", 60, cp="***9"), DupConfig())
    assert r and r.level == "probable" and r.score >= 80
    assert "counterparty" in r.signals["common"]


def test_signals_expose_common_and_differing_attributes():
    r = classify_pair(tx("a", None, "5000"), tx("b", None, "5000", 30, status="PENDING"), DupConfig(probable_min_score=50))
    assert r and "status" in r.signals["differing"]
