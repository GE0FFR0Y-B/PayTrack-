from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.rules.matching import MatchParams, MTx, run_engine

T0 = datetime(2026, 10, 1, 10, tzinfo=timezone.utc)


def tx(i, side, ref, amt, dt=0, **k):
    return MTx(i, side, ref.upper() if ref else None, ref, Decimal(amt), k.get("cur", "XOF"), T0 + timedelta(minutes=dt), k.get("type", "CREDIT"),
               k.get("status", "SUCCESS"), Decimal(k.get("fee", "0")), k.get("cp"), k.get("in_period", True))


def kinds(res):
    return sorted(a.type for a in res.anomalies)


def test_exact_unique_reference_is_strong_without_anomaly():
    res = run_engine([tx("a", "A", "T1", "1000")], [tx("b", "B", "T1", "1000", 3)], MatchParams())
    assert len(res.matches) == 1 and res.matches[0].level == "strong" and res.matches[0].score == 100 and not res.anomalies


def test_same_amount_different_references_never_merged():
    A = [tx("a1", "A", "T1", "6000"), tx("a2", "A", "T2", "6000")]
    B = [tx("b1", "B", "T1", "6000"), tx("b2", "B", "T2", "6000")]
    res = run_engine(A, B, MatchParams())
    assert {(m.a.id, m.b.id) for m in res.matches} == {("a1", "b1"), ("a2", "b2")}


def test_conflicting_references_block_composite_match():
    res = run_engine([tx("a", "A", "X1", "500")], [tx("b", "B", "Y9", "500")], MatchParams())
    assert not res.matches and kinds(res) == ["MISSING_INTERNAL", "MISSING_PROVIDER"]


def test_amount_difference_creates_gap_not_silent_match():
    res = run_engine([tx("a", "A", "T1", "7500")], [tx("b", "B", "T1", "7000")], MatchParams())
    assert kinds(res) == ["AMOUNT_MISMATCH"] and res.matches[0].level == "review"


def test_documented_fee_explains_gap():
    res = run_engine([tx("a", "A", "T1", "10000")], [tx("b", "B", "T1", "9800", fee="200")], MatchParams())
    assert kinds(res) == ["FEE_VARIANCE"]


def test_fee_rule_percentage():
    p = MatchParams(fee_rate_percent=Decimal("2"))
    res = run_engine([tx("a", "A", "T1", "10000")], [tx("b", "B", "T1", "9800")], p)
    assert kinds(res) == ["FEE_VARIANCE"]


def test_undocumented_gap_not_explained_as_fee():
    res = run_engine([tx("a", "A", "T1", "10000")], [tx("b", "B", "T1", "9850", fee="200")], MatchParams())
    assert kinds(res) == ["AMOUNT_MISMATCH"]


def test_currency_mismatch_blocks_comparison():
    res = run_engine([tx("a", "A", "T1", "5000")], [tx("b", "B", "T1", "5000", cur="EUR")], MatchParams())
    assert kinds(res) == ["CURRENCY_MISMATCH"] and not res.matches and res.anomalies[0].severity == "high"


def test_date_outside_window_and_status_mismatch():
    res = run_engine([tx("a", "A", "T1", "100")], [tx("b", "B", "T1", "100", 60 * 30, status="PENDING")], MatchParams())
    assert kinds(res) == ["DATE_MISMATCH", "STATUS_MISMATCH"]


def test_composite_with_counterparty_strong_and_without_review():
    res = run_engine([tx("a", "A", None, "2500", cp="***1")], [tx("b", "B", None, "2500", 3, cp="***1")], MatchParams())
    assert res.matches[0].level == "strong" and res.matches[0].stage == "composite"
    res = run_engine([tx("a", "A", None, "2500")], [tx("b", "B", None, "2500", 3)], MatchParams())
    assert res.matches[0].level == "review" and 70 <= res.matches[0].score < 90


def test_ambiguous_composite_capped_to_review():
    A = [tx("a1", "A", None, "1800", cp="***1"), tx("a2", "A", None, "1800", 1, cp="***1")]
    res = run_engine(A, [tx("b", "B", None, "1800", 1, cp="***1")], MatchParams())
    assert len(res.matches) == 1 and res.matches[0].ambiguous and res.matches[0].level == "review" and res.matches[0].score < 90
    assert kinds(res) == ["MISSING_PROVIDER"]


def test_rejected_pair_is_not_proposed_again():
    res = run_engine([tx("a", "A", "T1", "100")], [tx("b", "B", "T1", "100")], MatchParams(), {("a", "b")})
    assert not res.matches and kinds(res) == ["MISSING_INTERNAL", "MISSING_PROVIDER"]


def test_reversal_linked_to_original():
    A = [tx("o", "A", "T8", "4000"), tx("r", "A", "T9", "-4000", 20, type="REVERSAL")]
    res = run_engine(A, [tx("b", "B", "T8", "4000")], MatchParams())
    rev = [a for a in res.anomalies if a.type == "REFUND_OR_REVERSAL"]
    assert len(rev) == 1 and rev[0].related == ["o"] and rev[0].explanation_key == "explain.REFUND_OR_REVERSAL"


def test_unlinked_reversal_flagged():
    res = run_engine([tx("r", "A", "T9", "-4000", 20, type="REVERSAL")], [], MatchParams())
    assert res.anomalies[0].explanation_key == "explain.REFUND_UNLINKED" and res.anomalies[0].severity == "medium"


def test_repeated_reference_paired_by_amount_and_time():
    A = [tx("a1", "A", "T1", "100"), tx("a2", "A", "T1", "250", 10)]
    B = [tx("b2", "B", "T1", "250", 11), tx("b1", "B", "T1", "100", 1)]
    res = run_engine(A, B, MatchParams())
    assert {(m.a.id, m.b.id) for m in res.matches} == {("a1", "b1"), ("a2", "b2")}


def test_out_of_period_unmatched_are_ignored_but_can_match():
    res = run_engine([tx("a", "A", "T1", "100", in_period=False)], [], MatchParams())
    assert not res.anomalies
    res = run_engine([tx("a", "A", "T1", "100", in_period=False)], [tx("b", "B", "T1", "100")], MatchParams())
    assert len(res.matches) == 1


def test_deterministic_and_reproducible():
    A = [tx(f"a{i}", "A", None, "500", i) for i in range(6)]
    B = [tx(f"b{i}", "B", None, "500", i) for i in range(6)]
    r1, r2 = run_engine(A, B, MatchParams()), run_engine(list(reversed(A)), list(reversed(B)), MatchParams())
    assert sorted((m.a.id, m.b.id, m.score) for m in r1.matches) == sorted((m.a.id, m.b.id, m.score) for m in r2.matches)


def test_high_severity_for_large_missing_amount():
    res = run_engine([tx("a", "A", "T1", "250000")], [], MatchParams())
    assert res.anomalies[0].severity == "high"
