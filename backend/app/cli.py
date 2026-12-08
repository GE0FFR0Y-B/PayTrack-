"""Commandes d'administration : python -m app.cli <commande>."""
import argparse
import sys

from app.core.db import session_scope
from app.core.logging_conf import setup_logging


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    p = argparse.ArgumentParser(prog="paytrack")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("create-platform-admin")
    a.add_argument("email")
    a.add_argument("password")
    sub.add_parser("purge", help="Purge des fichiers bruts et exports expirés")
    sub.add_parser("seed-demo", help="Charge un jeu de données de démonstration")
    args = p.parse_args(argv)
    if args.cmd == "create-platform-admin":
        from app.models import User
        from app.security.passwords import hash_password, password_is_strong
        from sqlalchemy import select
        if not password_is_strong(args.password):
            print("Mot de passe trop faible (10 caractères min., lettres + chiffres).")
            return 2
        with session_scope() as db:
            u = db.scalar(select(User).where(User.email == args.email.lower()))
            if u is None:
                db.add(User(email=args.email.lower(), name="Platform admin", password_hash=hash_password(args.password), is_platform_admin=True))
            else:
                u.is_platform_admin = True
        print("Administrateur de plateforme prêt :", args.email)
    elif args.cmd == "purge":
        from app.services.retention import purge_expired
        with session_scope() as db:
            print(purge_expired(db))
    elif args.cmd == "seed-demo":
        from app.seed import seed_demo
        seed_demo()
    return 0


if __name__ == "__main__":
    sys.exit(main())
