import io
import json
from datetime import timedelta

from openpyxl import load_workbook
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.integrations import webhooks
from app.models import AuditLog, Job
from app.models.base import utcnow
from app.workers.queue import claim_next, enqueue, requeue_stale, run_job
from tests.conftest import add_member, load_samples, run_recon


def download(api, export_id):
    link = api.get(f"/exports/{export_id}/link")
    assert link.status_code == 200, link.text
    return api.c.get(link.json()["url"], headers={"Accept-Language": api.lang})


def make_export(api, report_type, fmt, **extra):
    r = api.post("/exports", json={"report_type": report_type, "format": fmt, **extra})
    assert r.status_code == 202, r.text
    e = api.get(f"/exports/{r.json()['id']}").json()
    assert e["status"] == "ready", e
    return e


def test_csv_xlsx_pdf_exports_for_every_report(owner):
    a, b, *_ = load_samples(owner)
    r = run_recon(owner, a, b)
    for rt in ("reconciliation_summary", "unmatched", "duplicates", "amount_variances", "import_report", "audit_log", "transactions"):
        for fmt, magic in (("csv", b"\xef\xbb\xbf"), ("xlsx", b"PK"), ("pdf", b"%PDF")):
            e = make_export(owner, rt, fmt, filters={"reconciliation_id": r["id"]})
            resp = download(owner, e["id"])
            assert resp.status_code == 200 and resp.content.startswith(magic), (rt, fmt)
            assert resp.headers["content-disposition"].endswith(f'.{fmt}"')


def test_export_content_is_correct_and_localised(owner):
    a, b, *_ = load_samples(owner)
    r = run_recon(owner, a, b)
    e = make_export(owner, "amount_variances", "csv", filters={"reconciliation_id": r["id"]}, lang="fr")
    text = download(owner, e["id"]).content.decode("utf-8-sig")
    assert "Écarts de montants et de frais" in text and "TXN-1003" in text and "7500" in text and "Montant A" in text
    e = make_export(owner, "amount_variances", "csv", filters={"reconciliation_id": r["id"]}, lang="en")
    assert "Amount and fee variances" in download(owner, e["id"]).content.decode("utf-8-sig")
    e = make_export(owner, "reconciliation_summary", "xlsx", filters={"reconciliation_id": r["id"]})
    wb = load_workbook(io.BytesIO(download(owner, e["id"]).content))
    rows = {row[0]: row[1] for row in wb.worksheets[1].iter_rows(values_only=True) if row[0]}
    assert float(rows["Taux de rapprochement (%)"]) == 80.0 and rows["Transactions éligibles"] == 75


def test_export_neutralises_formula_injection(owner):
    src = owner.post("/sources", json={"type": "manual", "label": "Saisie"}).json()["id"]
    owner.post("/transactions", json={"source_id": src, "occurred_at": "2026-10-01T10:00:00", "amount": "100", "currency": "XOF", "type": "CREDIT",
                                      "status": "SUCCESS", "external_id": "=HYPERLINK(\"http://evil\")", "counterparty": "+cmd|' /C calc'!A0", "justification": "test"})
    e = make_export(owner, "transactions", "csv")
    text = download(owner, e["id"]).content.decode("utf-8-sig")
    assert "'=HYPERLINK" in text and "'+cmd" in text
    wb = load_workbook(io.BytesIO(download(owner, make_export(owner, "transactions", "xlsx")["id"]).content))
    values = [c for row in wb.worksheets[1].iter_rows(values_only=True) for c in row if isinstance(c, str)]
    assert not any(v.startswith(("=", "+", "@")) for v in values)


def test_export_denied_for_clerk_and_logged(owner, make_client):
    clerk = add_member(owner, make_client, "clerk@example.com", "clerk")
    r = clerk.post("/exports", json={"report_type": "transactions", "format": "csv"})
    assert r.status_code == 403
    with SessionLocal() as db:
        n = db.scalars(select(AuditLog).where(AuditLog.organization_id == __import__("uuid").UUID(owner.org), AuditLog.result == "denied", AuditLog.entity_id == "export.create")).all()
    assert len(n) == 1


def test_audit_report_requires_audit_permission(owner, make_client):
    acc = add_member(owner, make_client, "acc@example.com", "accountant")
    assert acc.post("/exports", json={"report_type": "audit_log", "format": "csv"}).status_code == 403
    aud = add_member(owner, make_client, "aud@example.com", "auditor")
    assert aud.post("/exports", json={"report_type": "audit_log", "format": "csv"}).status_code == 202


def test_download_link_is_bound_to_user_and_expires(owner, make_client):
    aud = add_member(owner, make_client, "aud@example.com", "auditor")
    e = make_export(owner, "transactions", "csv")
    link = owner.get(f"/exports/{e['id']}/link").json()["url"]
    assert aud.c.get(link).status_code in (403, 404)  # un autre utilisateur ne peut pas réutiliser le lien
    assert owner.c.get(link.split("token=")[0] + "token=garbage").status_code == 403
    assert owner.get(f"/exports/{e['id']}/download").status_code == 422
    acc = add_member(owner, make_client, "acc@example.com", "accountant")
    assert acc.get(f"/exports/{e['id']}").status_code == 404  # l'export d'un autre utilisateur n'est pas visible
    assert aud.get(f"/exports/{e['id']}").status_code == 200  # sauf pour le propriétaire et l'auditeur


def test_expired_export_is_not_downloadable(owner):
    e = make_export(owner, "transactions", "csv")
    from app.models import ReportExport
    import uuid
    with SessionLocal() as db:
        ex = db.get(ReportExport, uuid.UUID(e["id"]))
        ex.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    assert owner.get(f"/exports/{e['id']}/link").json()["error"]["code"] == "EXPORT_NOT_READY"


def test_retention_purges_files_and_expired_exports(owner):
    a, b, ia, *_ = load_samples(owner)
    e = make_export(owner, "transactions", "csv")
    import uuid
    from app.models import Import, ReportExport
    from app.services.retention import purge_expired
    with SessionLocal() as db:
        imp = db.get(Import, uuid.UUID(ia["id"]))
        imp.created_at = utcnow() - timedelta(days=400)
        db.get(ReportExport, uuid.UUID(e["id"])).expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
        res = purge_expired(db)
    assert res["raw_files"] == 1 and res["exports"] == 1
    assert owner.get(f"/imports/{ia['id']}").json()["file_available"] is False
    assert owner.get("/transactions").json()["total"] > 0  # les données normalisées sont conservées


# ------------------------------------------------------------------ file de tâches
def test_job_queue_claim_run_and_retry(pg_url, monkeypatch):
    from app.workers import handlers
    calls = {"n": 0}

    def flaky(db, job):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        return {"ok": True}

    monkeypatch.setitem(handlers.HANDLERS, "test.flaky", flaky)
    with SessionLocal() as db:
        job = enqueue(db, "test.flaky", {})
        db.commit()
        jid = job.id
    with SessionLocal() as db:
        claimed = claim_next(db)
        assert claimed.id == jid and claimed.status == "running" and claimed.attempts == 1
    run_job(jid)
    with SessionLocal() as db:
        j = db.get(Job, jid)
        assert j.status == "queued" and j.error == "RuntimeError"  # remis en file après échec
        claimed = claim_next(db)
    run_job(jid)
    with SessionLocal() as db:
        j = db.get(Job, jid)
        assert j.status == "succeeded" and j.result == {"ok": True} and j.attempts == 2


def test_job_fails_after_max_attempts_and_marks_import_failed(owner, monkeypatch):
    from app.workers import handlers
    monkeypatch.setitem(handlers.HANDLERS, "import.process", lambda db, job: (_ for _ in ()).throw(RuntimeError("x")))
    from tests.conftest import make_sources, upload
    a, _ = make_sources(owner)
    imp = upload(owner, a, "x.csv", b"ref,date,amount\nT1,2026-10-01,1\n").json()["import"]
    opts = {"mapping": {"external_id": "ref", "occurred_at": "date", "amount": "amount"}, "defaults": {"currency": "XOF", "type": "CREDIT", "status": "SUCCESS"}}
    assert owner.post(f"/imports/{imp['id']}/confirm", json={"options": opts}).status_code == 202
    assert owner.get(f"/imports/{imp['id']}").json()["status"] == "queued"
    for _ in range(get_settings().job_max_attempts):
        with SessionLocal() as db:
            job = claim_next(db)
        if job:
            run_job(job.id)
    got = owner.get(f"/imports/{imp['id']}").json()
    assert got["status"] == "failed" and got["error"] == "PROCESSING_ERROR"
    monkeypatch.undo()
    assert owner.post(f"/imports/{imp['id']}/retry").status_code == 202
    assert owner.get(f"/imports/{imp['id']}").json()["status"] == "completed"


def test_interrupted_job_is_requeued(pg_url):
    with SessionLocal() as db:
        job = enqueue(db, "test.none", {})
        job.status, job.attempts, job.heartbeat_at = "running", 1, utcnow() - timedelta(hours=1)
        db.commit()
        assert requeue_stale(db) == 1
        assert db.get(Job, job.id).status == "queued"


# ------------------------------------------------------------------ connecteur de démonstration et webhook
def test_demo_connector_sync_is_idempotent(owner):
    src = owner.post("/sources", json={"type": "api", "provider": "DEMO", "label": "Démo API"}).json()
    assert owner.post(f"/sources/{src['id']}/sync").status_code == 202
    assert owner.post(f"/sources/{src['id']}/sync").status_code == 202
    runs = owner.get(f"/sources/{src['id']}/sync-runs").json()
    assert len(runs) == 2 and runs[1]["created"] == 25 and runs[0]["skipped"] == 3  # chevauchement ignoré (idempotence)
    assert owner.get("/transactions", params={"source_id": src["id"]}).json()["total"] == 50
    # source non API : synchronisation refusée
    manual = owner.post("/sources", json={"type": "manual", "label": "M"}).json()
    assert owner.post(f"/sources/{manual['id']}/sync").status_code == 409


def test_credentials_store_references_not_secrets(owner):
    src = owner.post("/sources", json={"type": "api", "provider": "DEMO", "label": "API"}).json()
    bad = owner.post(f"/sources/{src['id']}/credentials", json={"secret_reference": "sk_live_abc123SECRET"})
    assert bad.status_code == 422
    ok = owner.post(f"/sources/{src['id']}/credentials", json={"secret_reference": "env:PAYTRACK_TEST_WEBHOOK", "scopes": ["read"]})
    assert ok.status_code == 201


def test_webhook_signature_replay_and_ingest(owner, app_client, monkeypatch):
    monkeypatch.setenv("PAYTRACK_TEST_WEBHOOK", "whsec_test")
    src = owner.post("/sources", json={"type": "api", "provider": "DEMO", "label": "Webhook"}).json()
    owner.post(f"/sources/{src['id']}/credentials", json={"secret_reference": "env:PAYTRACK_TEST_WEBHOOK"})
    body = json.dumps({"transactions": [{"external_id": "W-1", "occurred_at": "2026-10-01T10:00:00+00:00", "amount": "500", "currency": "XOF", "type": "CREDIT", "status": "SUCCESS"}]}).encode()
    sig = webhooks.sign("whsec_test", body)
    url = f"/api/v1/webhooks/{src['id']}"
    assert app_client.post(url, content=body, headers={"X-PayTrack-Signature": "t=1,v1=bad"}).status_code == 401
    ok = app_client.post(url, content=body, headers={"X-PayTrack-Signature": sig})
    assert ok.status_code == 202 and ok.json()["created"] == 1
    assert app_client.post(url, content=body, headers={"X-PayTrack-Signature": sig}).status_code == 401  # rejeu refusé
    assert owner.get("/transactions", params={"source_id": src["id"]}).json()["total"] == 1


def test_connector_enable_disable_is_audited(owner):
    src = owner.post("/sources", json={"type": "api", "provider": "DEMO", "label": "API"}).json()
    owner.patch(f"/sources/{src['id']}", json={"status": "disabled"})
    assert owner.get("/audit-logs", params={"action": "connector.disabled"}).json()["total"] == 1
    assert owner.post(f"/sources/{src['id']}/sync").status_code == 409


def test_health_ready_and_metrics(app_client):
    assert app_client.get("/health/ready").json()["status"] == "ok"
    app_client.get("/health")
    assert b"paytrack_http_requests_total" in app_client.get("/metrics").content


def test_openapi_documents_api(app_client):
    spec = app_client.get("/api/openapi.json").json()
    assert "/api/v1/imports" in spec["paths"] and "/api/v1/reconciliations" in spec["paths"] and len(spec["paths"]) > 50


def test_provider_unavailable_is_visible_and_cursor_is_kept(owner, monkeypatch):
    """R-11 : API fournisseur indisponible -> échec visible, curseur conservé, reprise ensuite sans doublon."""
    from app.integrations import registry
    from app.integrations.demo import DemoConnector
    src = owner.post("/sources", json={"type": "api", "provider": "DEMO", "label": "Démo API"}).json()
    owner.post(f"/sources/{src['id']}/sync")  # 1re synchronisation réussie : curseur = 25
    def state():
        return [s for s in owner.get("/sources").json() if s["id"] == src["id"]][0]["config_json"]["sync"]["cursor"]
    assert state() == "25"

    class Down:
        provider = "DEMO"
        def fetch(self, source, cursor):
            raise ConnectionError("fournisseur indisponible")

    monkeypatch.setitem(registry._CONNECTORS, "DEMO", Down())
    assert owner.post(f"/sources/{src['id']}/sync").status_code == 202  # inline : tente puis échoue après N essais
    runs = owner.get(f"/sources/{src['id']}/sync-runs").json()
    assert runs[0]["status"] == "failed" and runs[0]["error"] == "ConnectionError" and runs[0]["cursor_after"] == "25"
    assert state() == "25"  # aucune perte de curseur
    assert owner.get("/audit-logs", params={"action": "connector.sync_failed"}).json()["total"] >= 1
    monkeypatch.setitem(registry._CONNECTORS, "DEMO", DemoConnector())
    owner.post(f"/sources/{src['id']}/sync")
    assert state() == "50" and owner.get("/transactions", params={"source_id": src["id"]}).json()["total"] == 50  # reprise sans doublon


def test_export_states_filters_period_and_currency(owner):
    """R-13 : l'export indique filtres, période et devise ; le contenu est exact."""
    a, b, *_ = load_samples(owner)
    e = make_export(owner, "transactions", "csv", filters={"date_from": "2026-10-01", "date_to": "2026-10-02", "currency": "xof", "source_id": a})
    text = download(owner, e["id"]).content.decode("utf-8-sig")
    assert "2026-10-01 → 2026-10-02" in text and "Devise: XOF" in text and "Ventes internes" in text
    rows = [r for r in text.splitlines() if r.count(";") >= 8 and "TXN-" in r]
    assert rows and all("XOF" in r for r in rows) and not any("EUR" in r.split(";")[3] for r in rows)
