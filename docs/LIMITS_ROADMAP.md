# Limites connues et évolutions

## Limites fonctionnelles

- **Règlements groupés non gérés** : un versement unique couvrant plusieurs ventes apparaîtra comme montant différent / absent.
- **Une seule paire de sources par rapprochement** (A ↔ B). Les règles de la source A (référence/interne) et B (relevé) sont asymétriques dans les libellés d'écarts.
- **Références différentes entre systèmes** : si les deux sources ont chacune une référence mais *différente* (ex. n° de vente interne et n° de transaction opérateur), le moteur les considère en conflit et ne rapproche pas. Il faut que la référence de l'opérateur soit saisie dans la source interne, ou que l'une des deux références soit absente pour utiliser le rapprochement composite.
- **Rapprochement composite** : montants exactement égaux uniquement (les écarts de frais ne sont expliqués que pour les paires partageant une référence).
- Le **signe des montants** doit être cohérent entre sources (option « débits convertis en négatif » à l'import).
- La **colonne « source »** du fichier n'est pas mappée : la source est choisie une fois par import.
- Le tableau de bord présente l'évolution **quotidienne** (pas hebdomadaire) et un seul rapprochement (le dernier, ou celui choisi).
- Les exports PDF sont tronqués à 3 000 lignes par tableau (CSV/XLSX complets, jusqu'à 200 000 lignes).
- Un seul connecteur de **démonstration** : aucun fournisseur Mobile Money réel n'est branché.

## Limites techniques

- Mesures de performance réalisées sur une machine à 1 vCPU, PostgreSQL local : import 100 000 lignes ≈ 20–25 s par fichier, rapprochement 100 000 ↔ 98 000 ≈ 39 s, recherche de transactions ≈ 0,6 s, **tableau de bord ≈ 3 s sur 200 000 transactions** (au-dessus de la cible de 2 s ; à optimiser par agrégats précalculés).
- Limitation de débit générale en mémoire (par processus).
- Docker/Compose : fichiers fournis mais **non exécutés dans l'environnement de réalisation** (pas de démon Docker). Les mêmes services ont été validés hors Docker (API + worker séparés + PostgreSQL 16 : `scripts/smoke_queue_mode.py`).
- Navigateur testé : Chromium. Accessibilité : bonnes pratiques appliquées, audit complet à faire.
- Les montants sont affichés via `Intl.NumberFormat` (précision d'affichage de 15 chiffres significatifs) ; les calculs et exports restent exacts (chaînes décimales).

## Évolutions possibles

Voir [BACKLOG.md](BACKLOG.md). À plus long terme : prévisions de trésorerie, règles apprises assistées avec validation humaine, intégration comptable, portail fournisseur, mobile natif.
