from tests.conftest import add_member, load_samples, run_recon

EXPECTED = {"AMOUNT_MISMATCH": 1, "CURRENCY_MISMATCH": 1, "DATE_MISMATCH": 1, "DUPLICATE_CANDIDATE": 2, "FEE_VARIANCE": 1,
            "MISSING_INTERNAL": 2, "MISSING_PROVIDER": 3, "REFUND_OR_REVERSAL": 1, "STATUS_MISMATCH": 1}


def anomalies(api, rid, **params):
    return api.get("/anomalies", params={"reconciliation_id": rid, "page_size": 200, **params}).json()["items"]


def by_type(items, typ):
    return [a for a in items if a["type"] == typ]


def test_reference_scenarios_produce_expected_anomalies(owner):
    a, b, *_ = load_samples(owner)
    r = run_recon(owner, a, b)
    assert r["status"] == "completed" and r["rule_version"] == "rules-1.0"
    s = r["summary"]
    assert s["anomalies"]["by_type"] == EXPECTED
    assert s["eligible_a"] == 39 and s["eligible_b"] == 36 and s["rate"] == 80.0
    assert s["unmatched_value"]["EUR"] == "5000"  # les devises ne sont jamais additionnées


def test_each_anomaly_is_explained_and_traceable(owner):
    a, b, *_ = load_samples(owner)
    r = run_recon(owner, a, b)
    items = anomalies(owner, r["id"])
    for an in items:
        assert an["explanation"] and an["suggested_action"] and an["rule_code"] and an["type_label"]
    detail = owner.get(f"/anomalies/{by_type(items, 'AMOUNT_MISMATCH')[0]['id']}").json()
    assert detail["tx_a"]["amount"] == "7500" and detail["tx_b"]["amount"] == "7000"
    assert detail["match"]["signals"]["items"] and detail["match"]["rule_version"] == "rules-1.0"
    assert any(f["field"] == "amount" and not f["equal"] for f in detail["compared_fields"])
    fee = owner.get(f"/anomalies/{by_type(items, 'FEE_VARIANCE')[0]['id']}").json()
    assert fee["severity"] == "low" and "200" in fee["explanation"]


def test_explanations_switch_language(owner):
    a, b, *_ = load_samples(owner)
    r = run_recon(owner, a, b)
    owner.lang = "en"
    items = anomalies(owner, r["id"])
    mm = by_type(items, "AMOUNT_MISMATCH")[0]
    assert mm["explanation"].startswith("References match") and mm["type_label"] == "Amount mismatch"
    owner.lang = "fr"
    assert by_type(anomalies(owner, r["id"]), "AMOUNT_MISMATCH")[0]["type_label"] == "Montant différent"


def test_rerun_is_deterministic(owner):
    a, b, *_ = load_samples(owner)
    r1 = run_recon(owner, a, b)
    r2 = run_recon(owner, a, b)
    assert r1["summary"]["anomalies"]["by_type"] == r2["summary"]["anomalies"]["by_type"] and r1["summary"]["rate"] == r2["summary"]["rate"]
    again = owner.post(f"/reconciliations/{r1['id']}/rerun")
    assert again.status_code == 202
    assert owner.get(f"/reconciliations/{r1['id']}").json()["summary"]["anomalies"]["by_type"] == r1["summary"]["anomalies"]["by_type"]


def test_confirm_match_with_gap_requires_comment_and_resolves(owner):
    a, b, *_ = load_samples(owner)
    r = run_recon(owner, a, b)
    mm = by_type(anomalies(owner, r["id"]), "AMOUNT_MISMATCH")[0]
    rate_before = owner.get(f"/reconciliations/{r['id']}").json()["summary"]["rate"]
    assert owner.post(f"/matches/{mm['match_id']}/decision", json={"decision": "confirmed"}).json()["error"]["code"] == "COMMENT_REQUIRED"
    ok = owner.post(f"/matches/{mm['match_id']}/decision", json={"decision": "confirmed", "comment": "Frais confirmés par l'opérateur"})
    assert ok.status_code == 200 and ok.json()["decision"] == "confirmed"
    after = owner.get(f"/anomalies/{mm['id']}").json()
    assert after["status"] == "resolved" and after["resolution"] == "match_confirmed"
    assert owner.get(f"/reconciliations/{r['id']}").json()["summary"]["rate"] > rate_before


def test_reject_match_recreates_missing_anomalies_and_is_reversible(owner):
    a, b, *_ = load_samples(owner)
    r = run_recon(owner, a, b)
    st = by_type(anomalies(owner, r["id"]), "STATUS_MISMATCH")[0]
    assert owner.post(f"/matches/{st['match_id']}/decision", json={"decision": "rejected", "comment": "pas la même"}).status_code == 200
    items = anomalies(owner, r["id"])
    assert len(by_type(items, "MISSING_PROVIDER")) == 4 and len(by_type(items, "MISSING_INTERNAL")) == 3
    assert owner.post(f"/matches/{st['match_id']}/decision", json={"decision": "confirmed", "comment": "finalement oui"}).status_code == 200
    items = anomalies(owner, r["id"])
    assert len(by_type(items, "MISSING_PROVIDER")) == 3 and len(by_type(items, "MISSING_INTERNAL")) == 2
    # un rapprochement rejeté n'est plus reproposé lors d'une nouvelle exécution
    owner.post(f"/matches/{st['match_id']}/decision", json={"decision": "rejected"})
    r2 = run_recon(owner, a, b)
    assert len(by_type(anomalies(owner, r2["id"]), "STATUS_MISMATCH")) == 0


def test_anomaly_assignment_comment_and_history(owner, make_client):
    acc = add_member(owner, make_client, "acc@example.com", "accountant")
    a, b, *_ = load_samples(owner)
    r = run_recon(owner, a, b)
    an = by_type(anomalies(owner, r["id"]), "MISSING_PROVIDER")[0]
    me_acc = acc.get("/me").json()["id"]
    assert owner.patch(f"/anomalies/{an['id']}", json={"assigned_to": me_acc}).json()["status"] == "in_review"
    assert acc.post(f"/anomalies/{an['id']}/comments", json={"body": "Vérifié avec l'opérateur"}).status_code == 201
    assert acc.patch(f"/anomalies/{an['id']}", json={"status": "resolved"}).json()["status"] == "resolved"
    detail = owner.get(f"/anomalies/{an['id']}").json()
    kinds = [h["kind"] for h in detail["history"]]
    assert "comment" in kinds and kinds.count("event") >= 2 and detail["assigned_to_label"] == "acc@example.com"
    assert owner.patch(f"/anomalies/{an['id']}", json={"status": "open"}).json()["status"] == "open"  # réversible


def test_filters_on_anomalies(owner):
    a, b, *_ = load_samples(owner)
    r = run_recon(owner, a, b)
    assert {x["type"] for x in anomalies(owner, r["id"], severity="high")} == {"AMOUNT_MISMATCH", "CURRENCY_MISMATCH"}
    assert len(anomalies(owner, r["id"], type="MISSING_PROVIDER")) == 3
    assert anomalies(owner, r["id"], status="resolved") == []


def test_close_period_rules_and_lock(owner):
    a, b, *_ = load_samples(owner)
    r = run_recon(owner, a, b)
    blocked = owner.post(f"/reconciliations/{r['id']}/close", json={})
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "RECON_OPEN_ANOMALIES"
    assert owner.post(f"/reconciliations/{r['id']}/close", json={"acknowledge_open_anomalies": True}).json()["error"]["code"] == "COMMENT_REQUIRED"
    closed = owner.post(f"/reconciliations/{r['id']}/close", json={"acknowledge_open_anomalies": True, "notes": "Clôture avec réserves : 13 écarts"})
    assert closed.status_code == 200 and closed.json()["status"] == "closed" and closed.json()["close_result"]["reservations"] is True
    # verrouillage : décisions, corrections et nouvelles exécutions refusées
    mm = by_type(anomalies(owner, r["id"]), "AMOUNT_MISMATCH")[0]
    assert owner.post(f"/matches/{mm['match_id']}/decision", json={"decision": "confirmed", "comment": "x"}).json()["error"]["code"] == "PERIOD_CLOSED"
    assert owner.patch(f"/anomalies/{mm['id']}", json={"status": "resolved"}).status_code == 409
    tx = owner.get("/transactions", params={"q": "TXN-1003"}).json()["items"][0]
    assert owner.patch(f"/transactions/{tx['id']}", json={"amount": "7000", "justification": "correction"}).json()["error"]["code"] == "PERIOD_CLOSED"
    assert owner.post(f"/reconciliations/{r['id']}/rerun").status_code == 409
    # l'ajustement tracé reste possible
    adj = owner.post(f"/reconciliations/{r['id']}/adjustments", json={"anomaly_id": mm["id"], "amount": "-500", "currency": "XOF", "reason": "Régularisation écart TXN-1003"})
    assert adj.status_code == 201 and owner.get(f"/reconciliations/{r['id']}/adjustments").json()[0]["amount"] == "-500"
    assert owner.get("/audit-logs", params={"action": "period.closed"}).json()["total"] >= 1


def test_close_clean_period_needs_no_justification(owner):
    a, b, *_ = load_samples(owner)
    r = run_recon(owner, a, b)
    for an in anomalies(owner, r["id"]):
        owner.patch(f"/anomalies/{an['id']}", json={"status": "resolved"})
    assert owner.post(f"/reconciliations/{r['id']}/close", json={}).json()["status"] == "closed"


def test_transaction_correction_is_audited_and_keeps_raw_data(owner):
    a, b, *_ = load_samples(owner)
    tx = owner.get("/transactions", params={"q": "TXN-1003", "source_id": a}).json()["items"][0]
    assert owner.patch(f"/transactions/{tx['id']}", json={"amount": "7000"}).status_code == 422  # justification obligatoire
    r = owner.patch(f"/transactions/{tx['id']}", json={"amount": "7000", "justification": "Saisie erronée du caissier"})
    assert r.status_code == 200 and r.json()["amount"] == "7000" and r.json()["raw_data"]["montant"] == "7500"
    detail = owner.get(f"/transactions/{tx['id']}").json()
    assert detail["corrections"][0]["changes"]["amount"] == {"old": "7500", "new": "7000"}
    log = owner.get("/audit-logs", params={"action": "transaction.corrected"}).json()["items"][0]
    assert log["metadata"]["justification"] == "Saisie erronée du caissier"


def test_manual_transaction_entry(owner):
    a, _ = owner.post("/sources", json={"type": "manual", "label": "Saisie"}).json()["id"], None
    r = owner.post("/transactions", json={"source_id": a, "occurred_at": "2026-10-01T10:00:00", "amount": "1500.50", "currency": "xof", "type": "CREDIT",
                                           "status": "SUCCESS", "justification": "Paiement reçu en espèces"})
    assert r.status_code == 201 and r.json()["is_manual"] and r.json()["amount"] == "1500.5" and r.json()["currency"] == "XOF"


def test_duplicate_decision_excludes_and_reverts(owner):
    a, b, *_ = load_samples(owner)
    cand = [d for d in owner.get("/duplicates", params={"level": "strong"}).json()["items"]][0]
    keep_a = owner.post(f"/duplicates/{cand['id']}/decision", json={"decision": "confirmed_duplicate", "comment": "même paiement", "keep": "a"})
    assert keep_a.status_code == 200
    assert owner.get(f"/transactions/{cand['tx_b']['id']}").json()["is_excluded"] is True
    assert owner.get(f"/transactions/{cand['tx_a']['id']}").json()["is_excluded"] is False
    owner.post(f"/duplicates/{cand['id']}/decision", json={"decision": "distinct"})
    assert owner.get(f"/transactions/{cand['tx_b']['id']}").json()["is_excluded"] is False
    owner.post(f"/duplicates/{cand['id']}/decision", json={"decision": "confirmed_duplicate"})
    r = run_recon(owner, a, b)
    assert r["summary"]["eligible_b"] == 35  # le doublon confirmé est exclu du périmètre sans être supprimé


def test_roles_on_reconciliation(owner, make_client):
    clerk = add_member(owner, make_client, "c@example.com", "clerk")
    aud = add_member(owner, make_client, "a@example.com", "auditor")
    a, b, *_ = load_samples(owner)
    payload = {"period_start": "2026-10-01", "period_end": "2026-10-02", "source_a_id": a, "source_b_id": b}
    assert clerk.post("/reconciliations", json=payload).status_code == 403
    assert aud.post("/reconciliations", json=payload).status_code == 403
    r = run_recon(owner, a, b)
    assert aud.get(f"/reconciliations/{r['id']}").status_code == 200
    mm = by_type(anomalies(owner, r["id"]), "AMOUNT_MISMATCH")[0]
    assert aud.post(f"/matches/{mm['match_id']}/decision", json={"decision": "confirmed", "comment": "x"}).status_code == 403
    assert aud.post(f"/reconciliations/{r['id']}/close", json={}).status_code == 403


def test_validation_of_reconciliation_request(owner):
    a, b, *_ = load_samples(owner)
    assert owner.post("/reconciliations", json={"period_start": "2026-10-01", "period_end": "2026-10-02", "source_a_id": a, "source_b_id": a}).json()["error"]["code"] == "RECON_SAME_SOURCE"
    assert owner.post("/reconciliations", json={"period_start": "2026-10-03", "period_end": "2026-10-02", "source_a_id": a, "source_b_id": b}).json()["error"]["code"] == "RECON_PERIOD_INVALID"


def test_idempotency_key_on_reconciliation(owner):
    a, b, *_ = load_samples(owner)
    p = {"period_start": "2026-10-01", "period_end": "2026-10-02", "source_a_id": a, "source_b_id": b}
    r1 = owner.post("/reconciliations", json=p, headers={"Idempotency-Key": "abc"})
    r2 = owner.post("/reconciliations", json=p, headers={"Idempotency-Key": "abc"})
    assert r1.json()["id"] == r2.json()["id"] and owner.get("/reconciliations").json()["total"] == 1


def test_settings_change_alters_window_and_is_snapshotted(owner):
    a, b, *_ = load_samples(owner)
    assert owner.put("/organization", json={"settings": {"matching": {"window_minutes": 3000}}}).status_code == 200
    r = run_recon(owner, a, b)
    assert r["params"]["window_minutes"] == 3000 and "DATE_MISMATCH" not in r["summary"]["anomalies"]["by_type"]
    assert owner.put("/organization", json={"settings": {"matching": {"thresholds": {"strong": 50, "review": 80}}}}).status_code == 422


def test_auto_confirm_strong_option(owner):
    a, b, *_ = load_samples(owner)
    owner.put("/organization", json={"settings": {"matching": {"auto_confirm_strong": True}}})
    r = run_recon(owner, a, b)
    assert r["summary"]["matches"]["confirmed"] > 0 and r["summary"]["rate"] >= 80.0


def test_dashboard_report_summary(owner):
    a, b, *_ = load_samples(owner)
    run_recon(owner, a, b)
    d = owner.get("/reports/summary").json()
    assert d["reconciliation"]["summary"]["rate"] == 80.0
    assert {x["currency"] for x in d["by_currency"]} == {"XOF", "EUR"}
    assert sum(x["count"] for x in d["by_status"]) == sum(x["count"] for x in d["by_currency"])
    assert d["anomalies_by_type"][0]["count"] >= 1 and d["duplicates"]["to_review"]["count"] == 2
    assert d["daily"] and d["chart_currency"] == "XOF"
    owner.lang = "en"
    assert any(x["label"] == "Success" for x in owner.get("/reports/summary").json()["by_status"])
