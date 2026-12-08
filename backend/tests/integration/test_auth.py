from sqlalchemy import select, text

from app.core.db import SessionLocal, get_engine
from app.models import AuditLog
from tests.conftest import add_member


def test_register_login_logout_cookie_flags(app_client, api):
    r = api.post("/auth/register", json={"email": "a@example.com", "password": "Passw0rd-long1", "organization_name": "Acme"})
    assert r.status_code == 201
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    api.csrf = r.json()["csrf_token"]
    assert api.get("/me").json()["email"] == "a@example.com"
    assert api.post("/auth/logout").status_code == 204
    assert api.get("/me").status_code == 401


def test_weak_password_and_duplicate_email(api):
    r = api.post("/auth/register", json={"email": "a@example.com", "password": "short", "organization_name": "Acme"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "WEAK_PASSWORD"
    api.register("a@example.com")
    r = api.post("/auth/register", json={"email": "A@example.com", "password": "Passw0rd-long1", "organization_name": "Other"})
    assert r.status_code == 409


def test_csrf_required_for_cookie_sessions(owner):
    owner_csrf = owner.csrf
    owner.csrf = None
    r = owner.post("/sources", json={"type": "internal", "label": "X"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "CSRF_INVALID"
    owner.csrf = owner_csrf
    assert owner.post("/sources", json={"type": "internal", "label": "X"}).status_code == 201


def test_bearer_token_does_not_need_csrf(owner, make_client):
    other = make_client()
    r = other.c.post("/api/v1/auth/token", data={"username": "owner@example.com", "password": "Passw0rd-long1"})
    assert r.status_code == 200
    h = {"Authorization": f"Bearer {r.json()['access_token']}", "X-Organization-Id": owner.org}
    assert other.c.post("/api/v1/sources", json={"type": "internal", "label": "Via API"}, headers=h).status_code == 201


def test_login_error_is_generic_and_lockout(api):
    api.register("lock@example.com")
    api.csrf = None
    unknown = api.post("/auth/login", json={"email": "nobody@example.com", "password": "x"})
    assert unknown.status_code == 401 and unknown.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
    codes = [api.post("/auth/login", json={"email": "lock@example.com", "password": "bad-password-1"}) for _ in range(4)]
    assert all(r.status_code == 401 for r in codes)
    assert codes[0].json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
    r = api.post("/auth/login", json={"email": "lock@example.com", "password": "Passw0rd-long1"})
    assert r.status_code == 429  # même le bon mot de passe est refusé pendant le verrouillage
    with SessionLocal() as db:
        actions = {a.action for a in db.scalars(select(AuditLog))}
    assert {"auth.login_failed", "auth.login_blocked"} <= actions


def test_password_reset_flow_single_use_and_revokes_sessions(api, make_client):
    api.register("reset@example.com")
    other = make_client()
    other.login("reset@example.com")
    r = api.post("/auth/forgot-password", json={"email": "reset@example.com"})
    assert r.status_code == 202
    unknown = api.post("/auth/forgot-password", json={"email": "ghost@example.com"})
    assert unknown.status_code == 202 and "dev_link" not in unknown.json()  # pas d'énumération de comptes
    token = r.json()["dev_link"].split("token=")[1]
    assert api.post("/auth/reset-password", json={"token": token, "password": "New-Passw0rd-9"}).status_code == 204
    assert api.post("/auth/reset-password", json={"token": token, "password": "New-Passw0rd-9"}).status_code == 400
    assert other.get("/me").status_code == 401  # anciennes sessions révoquées
    fresh = make_client()
    fresh.login("reset@example.com", "New-Passw0rd-9")


def test_invitation_flow_and_role_enforcement(owner, make_client):
    clerk = add_member(owner, make_client, "clerk@example.com", "clerk")
    assert clerk.get("/me").json()["memberships"][0]["role"] == "clerk"
    assert clerk.get("/organization/members").status_code == 403
    assert clerk.get("/reconciliations").status_code == 403
    assert clerk.get("/audit-logs").status_code == 403
    assert clerk.get("/transactions").status_code == 200
    assert owner.get("/organization/members").status_code == 200
    with SessionLocal() as db:
        denied = list(db.scalars(select(AuditLog).where(AuditLog.result == "denied", AuditLog.organization_id == __import__("uuid").UUID(owner.org))))
    assert denied and {d.action for d in denied} == {"permission.denied"}


def test_cannot_remove_or_demote_last_owner(owner):
    me = owner.get("/me").json()["id"]
    assert owner.patch(f"/organization/members/{me}", json={"role": "auditor"}).status_code == 409
    assert owner.delete(f"/organization/members/{me}").status_code == 409


def test_tenant_isolation(make_client):
    a, b = make_client(), make_client()
    a.register("a@example.com", org="Org A")
    b.register("b@example.com", org="Org B")
    src = a.post("/sources", json={"type": "internal", "label": "Secret A"}).json()
    assert b.get("/sources").json() == []
    assert b.patch(f"/sources/{src['id']}", json={"label": "pwned"}).status_code == 404
    b.org = a.org  # tentative d'usurpation de l'organisation d'un autre
    assert b.get("/sources").status_code == 404
    assert b.get("/transactions").status_code == 404


def test_audit_log_is_append_only_at_database_level(owner):
    with SessionLocal() as db:
        entry = db.scalars(select(AuditLog)).first()
        assert entry is not None
    with get_engine().begin() as c:
        try:
            c.execute(text("UPDATE audit_logs SET action = 'tampered'"))
            raise AssertionError("update must fail")
        except Exception as exc:  # noqa: BLE001
            assert "en ajout seul" in str(exc)
    with get_engine().connect() as c:
        try:
            c.execute(text("DELETE FROM audit_logs"))
            raise AssertionError("delete must fail")
        except Exception as exc:  # noqa: BLE001
            assert "en ajout seul" in str(exc)


def test_language_header_changes_messages_but_not_codes(api):
    api.lang = "en"
    r = api.post("/auth/login", json={"email": "x@example.com", "password": "y"})
    assert r.json()["error"]["message"] == "Incorrect email or password." and r.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
    api.lang = "fr"
    r = api.post("/auth/login", json={"email": "x@example.com", "password": "y"})
    assert r.json()["error"]["message"] == "Email ou mot de passe incorrect."


def test_validation_errors_do_not_echo_input_and_have_correlation(api):
    r = api.post("/auth/register", json={"email": "not-an-email", "password": "SecretValue123", "organization_name": "A"})
    assert r.status_code == 422
    body = r.text
    assert "SecretValue123" not in body and r.json()["error"]["correlation_id"]
    assert r.headers["x-correlation-id"]


def test_security_headers(app_client):
    r = app_client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
