"""R-14 : sauvegarde puis restauration complète (base + fichiers) avec vérification des données et des contraintes."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.core.config import get_settings
from tests.conftest import load_samples, run_recon

OPS = Path(__file__).resolve().parents[3] / "ops"


def _pg_bin():
    found = shutil.which("pg_dump")
    if found:
        return str(Path(found).parent)
    import pgserver
    cand = Path(pgserver.__file__).parent / "pginstall" / "bin"
    return str(cand) if (cand / "pg_dump").exists() else None


def _libpq_url(sqlalchemy_url: str, dbname: str | None = None) -> str:
    url = sqlalchemy_url.replace("postgresql+psycopg2://", "postgresql://")
    if dbname and "?host=" in url:  # socket unix pgserver : postgresql://user:@/db?host=/tmp/x
        head, tail = url.split("?host=", 1)
        return head.rsplit("/", 1)[0] + f"/{dbname}?host={tail}"
    return url


@pytest.mark.skipif(_pg_bin() is None, reason="pg_dump/pg_restore indisponibles")
def test_backup_and_restore_roundtrip(owner, tmp_path):
    a, b, *_ = load_samples(owner)
    run_recon(owner, a, b)
    owner.post("/exports", json={"report_type": "transactions", "format": "csv"})
    src_url = get_settings().database_url
    env = {**os.environ, "PATH": _pg_bin() + os.pathsep + os.environ["PATH"], "PAYTRACK_BACKUP_DB_URL": _libpq_url(src_url),
           "PAYTRACK_STORAGE_DIR": get_settings().storage_dir, "BACKUP_DIR": str(tmp_path), "BACKUP_PASSPHRASE": "phrase-de-test-longue"}
    out = subprocess.run(["bash", str(OPS / "backup.sh")], env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    archive = next(tmp_path.glob("paytrack-*.tar.enc"))
    assert archive.stat().st_size > 1000 and b"PGDMP" not in archive.read_bytes()[:200]  # archive chiffrée

    eng = create_engine(src_url, isolation_level="AUTOCOMMIT")
    with eng.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS paytrack_restore"))
        c.execute(text("CREATE DATABASE paytrack_restore"))
        before = {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in ("transactions", "matches", "anomalies", "audit_logs")}
    target = _libpq_url(src_url, "paytrack_restore")
    files_dir = tmp_path / "restored_files"
    renv = {**env, "PAYTRACK_RESTORE_DB_URL": target, "PAYTRACK_STORAGE_DIR": str(files_dir)}
    res = subprocess.run(["bash", str(OPS / "restore.sh"), str(archive)], env=renv, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr + res.stdout
    restored = create_engine(src_url.rsplit("/", 1)[0] + "/paytrack_restore" if "?host=" not in src_url else _sa_url(src_url, "paytrack_restore"))
    with restored.connect() as c:
        after = {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in before}
        assert after == before and after["transactions"] > 50
        # les contraintes et le verrou d'audit sont restaurés
        assert c.execute(text("SELECT count(*) FROM pg_trigger WHERE tgname = 'audit_logs_no_update_delete'")).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM pg_constraint WHERE conname = 'ck_tx_currency_len'")).scalar() == 1
    assert any(files_dir.rglob("*.bin"))  # fichiers chiffrés restaurés
    # un manifeste altéré est refusé AVANT toute restauration
    bad = tmp_path / "bad.tar.enc"
    bad.write_bytes(archive.read_bytes()[:-17] + b"corruption-xxxxx!")
    assert subprocess.run(["bash", str(OPS / "restore.sh"), str(bad)], env=renv, capture_output=True).returncode != 0
    restored.dispose()
    with eng.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS paytrack_restore"))


def _sa_url(src_url: str, dbname: str) -> str:
    head, tail = src_url.split("?host=", 1)
    return head.rsplit("/", 1)[0] + f"/{dbname}?host={tail}"
