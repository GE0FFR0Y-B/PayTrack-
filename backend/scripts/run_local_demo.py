"""Lance PayTrack SANS Docker : PostgreSQL embarqué (pgserver) + migrations + données de démo + API.

Usage : python scripts/run_local_demo.py [--port 8000] [--data ./.localdb] [--no-seed]
Le frontend se lance séparément (cd ../frontend && npm run dev) et proxifie /api vers ce port.
"""
import argparse
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

p = argparse.ArgumentParser()
p.add_argument("--port", type=int, default=8000)
p.add_argument("--data", default=str(root / ".localdb"))
p.add_argument("--no-seed", action="store_true")
args = p.parse_args()

import pgserver  # noqa: E402

data = Path(args.data)
data.mkdir(parents=True, exist_ok=True)
server = pgserver.get_server(data / "pg")
os.environ.setdefault("PAYTRACK_DATABASE_URL", server.get_uri().replace("postgresql://", "postgresql+psycopg2://"))
os.environ.setdefault("PAYTRACK_STORAGE_DIR", str(data / "files"))
os.environ.setdefault("PAYTRACK_SECRET_KEY", "local-demo-secret-key-not-for-production-0123456789")
os.environ.setdefault("PAYTRACK_JOB_RUNNER", "inline")  # un seul processus : les tâches s'exécutent immédiatement
os.environ.setdefault("PAYTRACK_EXPOSE_DEV_LINKS", "true")
os.environ.setdefault("PAYTRACK_JSON_LOGS", "false")
os.environ.setdefault("PAYTRACK_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

cfg = Config(str(root / "alembic.ini"))
cfg.set_main_option("script_location", str(root / "migrations"))
command.upgrade(cfg, "head")
if not args.no_seed:
    from app.seed import seed_demo
    seed_demo()

import uvicorn  # noqa: E402

try:
    uvicorn.run("app.main:app", host="127.0.0.1", port=args.port, log_level="warning")
finally:
    server.cleanup()
