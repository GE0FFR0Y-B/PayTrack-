"""Données de démonstration (synthétiques) : `python -m app.cli seed-demo`.

Crée l'entreprise « Boutique Démo », trois utilisateurs (propriétaire, comptable, auditeur),
deux sources, importe les fichiers d'exemple et lance un rapprochement.
"""
from __future__ import annotations

import logging
from datetime import date
from uuid import uuid4

from sqlalchemy import select

from app.core.db import session_scope
from app.models import Import, Membership, Organization, Reconciliation, Source, User
from app.sample_data import build_samples
from app.security.passwords import hash_password
from app.security.storage import get_storage
from app.services.importer import ImportOptions
from app.workers.queue import enqueue, run_job

log = logging.getLogger("paytrack.seed")
DEMO_PASSWORD = "Demo-Passw0rd1"
DEMO_USERS = [("owner@demo.paytrack.local", "Awa Propriétaire", "owner"), ("compta@demo.paytrack.local", "Kofi Comptable", "accountant"),
              ("audit@demo.paytrack.local", "Mina Auditrice", "auditor")]


def seed_demo() -> None:
    samples = build_samples()
    with session_scope() as db:
        if db.scalar(select(Organization).where(Organization.name == "Boutique Démo")):
            print("Les données de démonstration existent déjà.")
            return
        org = Organization(name="Boutique Démo", default_currency="XOF", timezone="Africa/Porto-Novo", settings={})
        db.add(org)
        db.flush()
        users = {}
        for email, name, role in DEMO_USERS:
            u = User(email=email, name=name, password_hash=hash_password(DEMO_PASSWORD), language="fr")
            db.add(u)
            db.flush()
            db.add(Membership(organization_id=org.id, user_id=u.id, role=role))
            users[role] = u
        a = Source(organization_id=org.id, type="internal", label="Ventes internes")
        b = Source(organization_id=org.id, type="provider_statement", provider="Mobile Money", label="Relevé opérateur")
        db.add_all([a, b])
        db.flush()
        job_ids = []
        for src, fname, key in ((a, "internal.csv", "internal_options"), (b, "provider.csv", "provider_options")):
            data = samples[fname]
            imp_id = uuid4()
            storage_key = f"{org.id}/imports/{imp_id}.bin"
            get_storage().put(storage_key, data)
            import hashlib
            imp = Import(id=imp_id, organization_id=org.id, source_id=src.id, file_hash=hashlib.sha256(data).hexdigest(), filename=fname, size_bytes=len(data),
                         storage_key=storage_key, status="queued", options=ImportOptions.from_dict(samples[key]).to_dict(), created_by=users["owner"].id)
            db.add(imp)
            db.flush()
            job_ids.append(enqueue(db, "import.process", {"import_id": str(imp.id)}, org.id).id)
        db.flush()
        recon = Reconciliation(organization_id=org.id, name="Octobre 2026 — jours 1 et 2", period_start=date(2026, 10, 1), period_end=date(2026, 10, 2),
                               source_a_id=a.id, source_b_id=b.id, created_by=users["owner"].id)
        db.add(recon)
        db.flush()
        job_ids.append(enqueue(db, "reconciliation.run", {"reconciliation_id": str(recon.id)}, org.id).id)
    for jid in job_ids:  # exécution ordonnée et synchrone
        run_job(jid)
    print("Démo prête. Comptes (mot de passe commun) :", DEMO_PASSWORD)
    for email, _, role in DEMO_USERS:
        print(f"  {role:<11} {email}")
