import os
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="paytrack-tests-")
os.environ.update({
    "PAYTRACK_ENV": "test", "PAYTRACK_SECRET_KEY": "test-secret-key-test-secret-key-0123456789", "PAYTRACK_STORAGE_DIR": str(Path(_TMP) / "files"),
    "PAYTRACK_JOB_RUNNER": "inline", "PAYTRACK_EXPOSE_DEV_LINKS": "true", "PAYTRACK_JSON_LOGS": "false", "PAYTRACK_LOG_LEVEL": "WARNING",
    "PAYTRACK_RATE_LIMIT_PER_MINUTE": "100000",
})


@pytest.fixture(scope="session")
def pg_url():
    """PostgreSQL réel : URL fournie (CI) ou instance éphémère via pgserver."""
    url = os.environ.get("PAYTRACK_TEST_DATABASE_URL")
    server = None
    if not url:
        import pgserver
        server = pgserver.get_server(Path(_TMP) / "pg")
        url = server.get_uri().replace("postgresql://", "postgresql+psycopg2://")
    os.environ["PAYTRACK_DATABASE_URL"] = url
    from app.core.config import get_settings
    from app.core.db import reset_engine
    get_settings.cache_clear()
    reset_engine()
    from alembic import command
    from alembic.config import Config
    cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parent.parent / "migrations"))
    command.upgrade(cfg, "head")  # les migrations sont elles-mêmes testées
    yield url
    reset_engine()
    if server:
        server.cleanup()


@pytest.fixture(autouse=True)
def clean_db(pg_url):
    from sqlalchemy import text

    from app.core.db import get_engine
    from app.models import Base
    from app.security import ratelimit
    from app.services.email import OUTBOX
    tables = [t.name for t in Base.metadata.sorted_tables if t.name != "audit_logs"]
    with get_engine().begin() as c:
        c.execute(text("TRUNCATE " + ", ".join(tables) + " RESTART IDENTITY CASCADE"))
    ratelimit.reset()
    OUTBOX.clear()
    yield


class Api:
    """Client de test : gère cookies de session, CSRF, organisation courante et langue."""

    def __init__(self, client):
        self.c = client
        self.csrf = None
        self.org = None
        self.lang = "fr"

    def _h(self, extra=None):
        h = {"Accept-Language": self.lang}
        if self.csrf:
            h["X-CSRF-Token"] = self.csrf
        if self.org:
            h["X-Organization-Id"] = self.org
        h.update(extra or {})
        return h

    def request(self, method, url, **kw):
        headers = self._h(kw.pop("headers", None))
        return self.c.request(method, "/api/v1" + url, headers=headers, **kw)

    def get(self, url, **kw): return self.request("GET", url, **kw)
    def post(self, url, **kw): return self.request("POST", url, **kw)
    def patch(self, url, **kw): return self.request("PATCH", url, **kw)
    def put(self, url, **kw): return self.request("PUT", url, **kw)
    def delete(self, url, **kw): return self.request("DELETE", url, **kw)

    def register(self, email="owner@example.com", password="Passw0rd-long1", org="Boutique Test", **extra):
        r = self.post("/auth/register", json={"email": email, "password": password, "organization_name": org, **extra})
        assert r.status_code == 201, r.text
        self.csrf = r.json()["csrf_token"]
        self.org = r.json()["memberships"][0]["organization_id"]
        return r.json()

    def login(self, email, password="Passw0rd-long1", org=None):
        r = self.post("/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        self.csrf = r.json()["csrf_token"]
        ms = r.json()["memberships"]
        self.org = org or (ms[0]["organization_id"] if ms else None)
        return r.json()


@pytest.fixture()
def app_client(pg_url):
    from fastapi.testclient import TestClient

    from app.main import create_app
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture()
def api(app_client):
    return Api(app_client)


@pytest.fixture()
def make_client(pg_url):
    """Fabrique de clients indépendants (cookies séparés) pour tester plusieurs utilisateurs."""
    from fastapi.testclient import TestClient

    from app.main import create_app
    app = create_app()
    clients = []

    def factory():
        c = TestClient(app)
        clients.append(c)
        return Api(c)

    yield factory
    for c in clients:
        c.close()


@pytest.fixture()
def owner(api):
    api.register()
    return api


def add_member(owner_api, make_client, email, role):
    """Invite + accepte une invitation : retourne un client connecté avec le rôle donné."""
    r = owner_api.post("/organization/invitations", json={"email": email, "role": role})
    assert r.status_code == 201, r.text
    token = r.json()["dev_link"].split("token=")[1]
    other = make_client()
    other.lang = owner_api.lang
    r = other.post("/auth/accept-invitation", json={"token": token, "password": "Passw0rd-long1", "name": email.split("@")[0]})
    assert r.status_code == 200, r.text
    other.csrf = r.json()["csrf_token"]
    other.org = owner_api.org
    return other


# ---------------------------------------------------------------- aides métier
def make_sources(api):
    a = api.post("/sources", json={"type": "internal", "label": "Ventes internes"}).json()
    b = api.post("/sources", json={"type": "provider_statement", "provider": "MobileMoney", "label": "Relevé opérateur"}).json()
    return a["id"], b["id"]


def upload(api, source_id, filename, data, **form):
    return api.post("/imports", data={"source_id": source_id, **form}, files={"file": (filename, data, "text/csv")})


def run_import(api, source_id, filename, data, options=None, **form):
    r = upload(api, source_id, filename, data, **form)
    assert r.status_code == 201, r.text
    imp = r.json()["import"]
    c = api.post(f"/imports/{imp['id']}/confirm", json={"options": options or {}})
    assert c.status_code == 202, c.text
    return api.get(f"/imports/{imp['id']}").json()


def load_samples(api):
    from app.sample_data import build_samples
    s = build_samples()
    a, b = make_sources(api)
    ia = run_import(api, a, "internal.csv", s["internal.csv"], s["internal_options"])
    ib = run_import(api, b, "provider.csv", s["provider.csv"], s["provider_options"])
    return a, b, ia, ib, s


def run_recon(api, a, b, start="2026-10-01", end="2026-10-02"):
    r = api.post("/reconciliations", json={"period_start": start, "period_end": end, "source_a_id": a, "source_b_id": b})
    assert r.status_code == 202, r.text
    return api.get(f"/reconciliations/{r.json()['id']}").json()
