"""Test de fumée du mode « production » : API + worker séparés (file de tâches PostgreSQL), sans Docker.

Vérifie qu'un import, un rapprochement et un export asynchrones sont bien traités par le processus worker.
Usage : python scripts/smoke_queue_mode.py
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
import pgserver  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="paytrack-smoke-"))
server = pgserver.get_server(tmp / "pg")
env = {**os.environ, "PAYTRACK_DATABASE_URL": server.get_uri().replace("postgresql://", "postgresql+psycopg2://"), "PAYTRACK_STORAGE_DIR": str(tmp / "files"),
       "PAYTRACK_SECRET_KEY": "smoke-secret-key-smoke-secret-key-0123456789", "PAYTRACK_JOB_RUNNER": "queue", "PAYTRACK_JSON_LOGS": "false", "PAYTRACK_LOG_LEVEL": "WARNING"}
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=root, env=env, check=True, capture_output=True)
api = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8011", "--log-level", "warning"], cwd=root, env=env)
worker = subprocess.Popen([sys.executable, "-m", "app.worker"], cwd=root, env=env)
ok = False
try:
    from app.sample_data import build_samples
    s = build_samples()
    c = httpx.Client(base_url="http://127.0.0.1:8011/api/v1", timeout=30)
    for _ in range(60):
        try:
            if httpx.get("http://127.0.0.1:8011/health").status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.5)
    r = c.post("/auth/register", json={"email": "smoke@example.com", "password": "Smoke-Passw0rd1", "organization_name": "Smoke"})
    h = {"X-CSRF-Token": r.json()["csrf_token"], "X-Organization-Id": r.json()["memberships"][0]["organization_id"]}

    def wait(path, done, label):
        t0 = time.time()
        while time.time() - t0 < 60:
            j = c.get(path, headers=h).json()
            if done(j):
                print(f"  {label}: {time.time() - t0:.1f}s ->", j.get("status"))
                return j
            time.sleep(0.4)
        raise SystemExit(f"Délai dépassé : {label}")

    a = c.post("/sources", json={"type": "internal", "label": "A"}, headers=h).json()["id"]
    b = c.post("/sources", json={"type": "provider_statement", "label": "B"}, headers=h).json()["id"]
    for src, name, key, opt in ((a, "internal.csv", "internal.csv", "internal_options"), (b, "provider.csv", "provider.csv", "provider_options")):
        imp = c.post("/imports", data={"source_id": src}, files={"file": (name, s[key], "text/csv")}, headers=h).json()["import"]
        st = c.post(f"/imports/{imp['id']}/confirm", json={"options": s[opt]}, headers=h).json()["status"]
        assert st == "queued", st  # le traitement est délégué au worker
        done = wait(f"/imports/{imp['id']}", lambda j: j["status"] in ("completed", "partial", "failed"), f"import {name}")
        assert done["status"] == "completed", done
    rec = c.post("/reconciliations", json={"period_start": "2026-10-01", "period_end": "2026-10-02", "source_a_id": a, "source_b_id": b}, headers=h).json()
    assert rec["status"] == "queued"
    done = wait(f"/reconciliations/{rec['id']}", lambda j: j["status"] in ("completed", "failed"), "rapprochement")
    assert done["status"] == "completed" and done["summary"]["rate"] == 80.0, done["summary"]
    ex = c.post("/exports", json={"report_type": "reconciliation_summary", "format": "pdf", "filters": {"reconciliation_id": rec["id"]}}, headers=h).json()
    wait(f"/exports/{ex['id']}", lambda j: j["status"] in ("ready", "failed"), "export PDF")
    url = c.get(f"/exports/{ex['id']}/link", headers=h).json()["url"]
    pdf = httpx.Client(base_url="http://127.0.0.1:8011", cookies=c.cookies, headers={"X-Organization-Id": h["X-Organization-Id"]}).get(url)
    assert pdf.content.startswith(b"%PDF"), pdf.status_code
    ok = True
    print("SMOKE OK : API + worker séparés fonctionnent (import, rapprochement, export).")
finally:
    for p in (api, worker):
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()
    server.cleanup()
sys.exit(0 if ok else 1)
