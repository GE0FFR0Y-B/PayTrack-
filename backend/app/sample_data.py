"""Jeux de données synthétiques (aucune donnée réelle) couvrant les scénarios du cahier des charges.

Source A « Ventes internes » (CSV, virgule, dates ISO) et source B « Relevé opérateur »
(CSV, point-virgule, dates JJ/MM/AAAA, montants à la française). Fuseau : Africa/Porto-Novo.
"""
from __future__ import annotations

from datetime import datetime, timedelta

BASE = datetime(2026, 10, 1, 8, 0, 0)

INTERNAL_HEADER = "reference,date,montant,devise,type,statut,frais,client"
PROVIDER_HEADER = "Transaction ID;Date et heure;Montant;Devise;Type;Statut;Frais;MSISDN"

# Options d'import correspondant à chaque fichier (mapping vers les colonnes réelles).
INTERNAL_OPTIONS = {
    "mapping": {"external_id": "reference", "occurred_at": "date", "amount": "montant", "currency": "devise", "type": "type",
                "status": "statut", "fee": "frais", "counterparty": "client"},
    "date_format": "iso", "timezone": "Africa/Porto-Novo", "decimal_separator": ".", "defaults": {"currency": "XOF"},
}
PROVIDER_OPTIONS = {
    "mapping": {"external_id": "Transaction ID", "occurred_at": "Date et heure", "amount": "Montant", "currency": "Devise", "type": "Type",
                "status": "Statut", "fee": "Frais", "counterparty": "MSISDN"},
    "date_format": "dmy", "timezone": "Africa/Porto-Novo", "decimal_separator": ",", "defaults": {"currency": "XOF"},
}


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _fr(dt: datetime) -> str:
    return dt.strftime("%d/%m/%Y %H:%M:%S")


def _money_fr(v: str) -> str:
    """15000 -> « 15 000,00 » ; 1234.5 -> « 1 234,50 »."""
    whole, _, dec = v.partition(".")
    neg = whole.startswith("-")
    whole = whole.lstrip("-")
    grouped = f"{int(whole):,}".replace(",", " ")
    return ("-" if neg else "") + f"{grouped},{(dec or '0').ljust(2, '0')}"


def build_samples() -> dict:
    I: list[str] = [INTERNAL_HEADER]
    P: list[str] = [PROVIDER_HEADER]

    def internal(ref, dt, amt, cur="XOF", typ="vente", st="réussi", fee="0", cp=""):
        I.append(f"{ref},{_iso(dt)},{amt},{cur},{typ},{st},{fee},{cp}")

    def provider(ref, dt, amt, cur="XOF", typ="Cash in", st="Succès", fee="0", cp=""):
        P.append(f"{ref};{_fr(dt)};{_money_fr(str(amt))};{cur};{typ};{st};{_money_fr(str(fee))};{cp}")

    def both(ref, dt, amt, cp="", **kw):
        internal(ref, dt, amt, cp=cp, **kw.get("i", {}))
        provider(ref, dt + timedelta(minutes=kw.get("shift", 2)), amt, cp=cp, **kw.get("p", {}))

    # 20 transactions simples parfaitement rapprochables (taux de base)
    for n in range(20):
        both(f"TXN-{2000 + n}", BASE + timedelta(hours=1, minutes=11 * n), 1000 + 250 * n, cp=f"2299700{n:04d}")
    # R-01 : rapprochement exact fort
    both("TXN-1001", BASE + timedelta(hours=2), 15000, cp="22997001234")
    # Frais : brut interne 10000, relevé 9800 + 200 de frais documentés
    internal("TXN-1002", BASE + timedelta(hours=3), 10000, cp="22997005678")
    provider("TXN-1002", BASE + timedelta(hours=3, minutes=1), 9800, fee=200, cp="22997005678")
    # Montant différent sans frais documenté (R-07) : écart visible
    internal("TXN-1003", BASE + timedelta(hours=4), 7500)
    provider("TXN-1003", BASE + timedelta(hours=4, minutes=1), 7000)
    # Date décalée au lendemain (> fenêtre de 12 h)
    internal("TXN-1004", BASE + timedelta(hours=15, minutes=50), 4200)
    provider("TXN-1004", BASE + timedelta(days=1, hours=16, minutes=10), 4200)
    # Statut différent
    internal("TXN-1005", BASE + timedelta(hours=5), 3100)
    provider("TXN-1005", BASE + timedelta(hours=5, minutes=1), 3100, st="En attente")
    # Absent du relevé / absent de la source interne
    internal("TXN-1006", BASE + timedelta(hours=6), 18000)
    provider("TXN-9001", BASE + timedelta(hours=6, minutes=30), 2750)
    # Devise incohérente (bloquant)
    internal("TXN-1007", BASE + timedelta(hours=7), 5000)
    provider("TXN-1007", BASE + timedelta(hours=7, minutes=1), 5000, cur="EUR")
    # Composite sans référence : contrepartie concordante -> fort
    internal("", BASE + timedelta(hours=8), 2500, cp="22997009999")
    provider("", BASE + timedelta(hours=8, minutes=3), 2500, cp="22997009999")
    # Composite sans référence ni contrepartie -> à revoir
    internal("", BASE + timedelta(hours=9), 3300)
    provider("", BASE + timedelta(hours=9, minutes=4), 3300)
    # Annulation : original rapproché, annulation interne seulement
    both("TXN-1008", BASE + timedelta(hours=10), 4000)
    internal("TXN-1009", BASE + timedelta(hours=10, minutes=20), -4000, typ="annulation")
    # Doublon exact dans le fichier interne (ligne identique) -> ignoré à l'import
    both("TXN-1010", BASE + timedelta(hours=11), 6400)
    I.append(next(line for line in I if line.startswith("TXN-1010,")))
    # Doublon fort côté relevé : même référence, même montant, 30 s d'écart
    both("TXN-1011", BASE + timedelta(hours=12), 8800)
    provider("TXN-1011", BASE + timedelta(hours=12, minutes=2, seconds=30), 8800)
    # Deux transactions distinctes de même montant (références différentes) : jamais fusionnées (R-06)
    both("TXN-1012", BASE + timedelta(hours=13), 6000)
    both("TXN-1013", BASE + timedelta(hours=13), 6000)
    # Montant décimal (EUR) et séparateurs
    both("TXN-1014", BASE + timedelta(hours=14), "1234.50", i={"cur": "EUR"}, p={"cur": "EUR"})
    # Ambiguïté composite : deux ventes internes sans référence et un seul mouvement opérateur
    internal("", BASE + timedelta(hours=16), 1800)
    internal("", BASE + timedelta(hours=16, minutes=1), 1800)
    provider("", BASE + timedelta(hours=16, minutes=1), 1800)
    # Transaction échouée côté interne seulement : gravité faible
    internal("TXN-1015", BASE + timedelta(hours=17), 900, st="échec")

    return {
        "internal.csv": ("\n".join(I) + "\n").encode("utf-8"),
        "provider.csv": ("\ufeff" + "\n".join(P) + "\n").encode("utf-8"),
        "internal_options": INTERNAL_OPTIONS,
        "provider_options": PROVIDER_OPTIONS,
        "period": ("2026-10-01", "2026-10-02"),
    }
