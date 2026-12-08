"""Mesure de performance (NFR-PERF) : import de N lignes par source puis rapprochement.

Usage : python scripts/benchmark.py [N]  (défaut 100000). Utilise une base PostgreSQL éphémère (pgserver).
"""
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

N = int(sys.argv[1]) if len(sys.argv) > 1 else 100_000
tmp = tempfile.mkdtemp(prefix="paytrack-bench-")
os.environ.update({"PAYTRACK_ENV": "test", "PAYTRACK_SECRET_KEY": "bench-secret-bench-secret-bench-secret-01", "PAYTRACK_STORAGE_DIR": f"{tmp}/files",
                   "PAYTRACK_JOB_RUNNER": "inline", "PAYTRACK_JSON_LOGS": "false", "PAYTRACK_LOG_LEVEL": "ERROR", "PAYTRACK_RATE_LIMIT_PER_MINUTE": "1000000",
                   "PAYTRACK_MAX_UPLOAD_MB": "200"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pgserver  # noqa: E402

server = pgserver.get_server(Path(tmp) / "pg")
os.environ["PAYTRACK_DATABASE_URL"] = server.get_uri().replace("postgresql://", "postgresql+psycopg2://")
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

root = Path(__file__).resolve().parent.parent
cfg = Config(str(root / "alembic.ini"))
cfg.set_main_option("script_location", str(root / "migrations"))
command.upgrade(cfg, "head")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402

base = datetime(2026, 10, 1, 0, 0, 0)
internal, provider = ["reference,date,montant,devise,type,statut,frais,client"], ["Transaction ID;Date et heure;Montant;Devise;Type;Statut;Frais;MSISDN"]
for i in range(N):
    ts = base + timedelta(seconds=i * 20)
    amt = 1000 + (i * 37) % 50000
    internal.append(f"REF-{i:07d},{ts:%Y-%m-%d %H:%M:%S},{amt},XOF,vente,reussi,0,2299700{i % 10000:04d}")
    if i % 50:  # 2 % d'écarts : absents du relevé
        provider.append(f"REF-{i:07d};{ts + timedelta(seconds=40):%d/%m/%Y %H:%M:%S};{amt},00;XOF;Cash in;Succès;0,00;2299700{i % 10000:04d}")
int_bytes, prov_bytes = "\n".join(internal).encode(), "\n".join(provider).encode()
print(f"Fichiers : {len(int_bytes) / 1e6:.1f} Mo et {len(prov_bytes) / 1e6:.1f} Mo, {N} lignes par source")

with TestClient(create_app()) as c:
    r = c.post("/api/v1/auth/register", json={"email": "bench@example.com", "password": "Bench-Passw0rd1", "organization_name": "Bench"})
    h = {"X-CSRF-Token": r.json()["csrf_token"], "X-Organization-Id": r.json()["memberships"][0]["organization_id"]}
    a = c.post("/api/v1/sources", json={"type": "internal", "label": "A"}, headers=h).json()["id"]
    b = c.post("/api/v1/sources", json={"type": "provider_statement", "label": "B"}, headers=h).json()["id"]
    from app.sample_data import INTERNAL_OPTIONS, PROVIDER_OPTIONS
    iopt = {**INTERNAL_OPTIONS, "date_format": "iso"}
    for src, name, data, opt in ((a, "a.csv", int_bytes, iopt), (b, "b.csv", prov_bytes, PROVIDER_OPTIONS)):
        t0 = time.perf_counter()
        up = c.post("/api/v1/imports", data={"source_id": src}, files={"file": (name, data, "text/csv")}, headers=h)
        t1 = time.perf_counter()
        imp = up.json()["import"]
        c.post(f"/api/v1/imports/{imp['id']}/confirm", json={"options": opt}, headers=h)
        t2 = time.perf_counter()
        res = c.get(f"/api/v1/imports/{imp['id']}", headers=h).json()
        print(f"Import {name}: téléversement+aperçu {t1 - t0:.1f}s ; traitement {t2 - t1:.1f}s ; statut {res['status']} ; {res['counts']['imported']} lignes importées")
    t0 = time.perf_counter()
    rr = c.post("/api/v1/reconciliations", json={"period_start": "2026-10-01", "period_end": "2026-12-31", "source_a_id": a, "source_b_id": b}, headers=h).json()
    dt = time.perf_counter() - t0
    s = c.get(f"/api/v1/reconciliations/{rr['id']}", headers=h).json()
    print(f"Rapprochement : {dt:.1f}s ; statut {s['status']} ; taux {s['summary']['rate']} % ; anomalies {s['summary']['anomalies']['total']}")
    t0 = time.perf_counter()
    c.get("/api/v1/transactions", params={"page_size": 50, "q": "REF-0050000"}, headers=h)
    print(f"Recherche transactions : {(time.perf_counter() - t0) * 1000:.0f} ms")
    t0 = time.perf_counter()
    c.get("/api/v1/reports/summary", headers=h)
    print(f"Tableau de bord : {(time.perf_counter() - t0) * 1000:.0f} ms")
server.cleanup()
