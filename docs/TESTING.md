# Tests, couverture et performance

## Stratégie

| Niveau | Outil | Contenu | Résultat (version livrée) |
|---|---|---|---|
| Unitaires — règles pures | pytest | normalisation (montants, dates, types, statuts), moteur de rapprochement, règles de doublons, sécurité (hachage, jetons, téléversements, formules, expurgation, webhooks) | 65 tests |
| Intégration — API + PostgreSQL 16 réel | pytest + `TestClient` | auth, CSRF, rôles, isolation, import, idempotence, rapprochement, écarts, clôture, ajustements, exports, audit (triggers), file de tâches, connecteur, webhook, rétention, **sauvegarde/restauration** | 68 tests |
| Frontend | Vitest + Testing Library | parité FR/EN des dictionnaires, bascule de langue, formats localisés, client HTTP (CSRF, langue, organisation, erreurs) | 10 tests |
| Bout en bout | Playwright (Chromium) | parcours complet piloté dans le navigateur : inscription → sources → imports (dont date ambiguë) → rapprochement → écarts → doublons → rapport PDF téléchargé → bascule FR/EN → clôture → utilisateurs/paramètres/audit ; génère les **captures d'écran authentiques** | 1 parcours (27 captures) |
| Fumée « production » | `scripts/smoke_queue_mode.py` | API et worker en **deux processus** (file de tâches) : import, rapprochement, export PDF asynchrones | OK |
| Qualité statique | `ruff`, `tsc --noEmit` | style/erreurs Python, typage TypeScript strict | 0 erreur |

**Total : 143 tests automatisés + 1 parcours E2E + 1 test de fumée.** Les migrations Alembic sont exécutées à chaque session de test (le schéma testé est celui qui sera déployé). La base est un vrai PostgreSQL (instance éphémère `pgserver` en local, service `postgres` en CI).

## Couverture (backend, `pytest --cov=app`)

**87 %** des lignes (4 446 lignes ; 558 non couvertes). Les modules métier critiques sont à plus de 90 % : `rules/matching.py` 98 %, `rules/duplicates.py` 97 %, `services/reconciliation.py` 91 %, `services/importer.py` 91 %, `api/v1/matches.py` 96 %. Non couverts : `cli.py`, `seed.py`, `worker.py` (boucle de processus, vérifiée par le test de fumée), certains cas d'erreur SMTP et de résolution de secrets `file:`.

## Performance — mesures réelles

Commande : `python backend/scripts/benchmark.py 100000` — 100 000 lignes par source (fichiers de 6,9 et 7,6 Mo), 2 % d'écarts injectés.
Environnement : conteneur à **1 vCPU / 4 Go**, PostgreSQL 16.2 local (même machine que l'application et le client). Les résultats sur un serveur dédié seront meilleurs ; ils sont donnés **à titre indicatif**.

| Mesure | Résultat |
|---|---|
| Téléversement + aperçu d'un fichier de 100 000 lignes | 0,4–0,5 s |
| Traitement d'import (normalisation, idempotence, insertion, détection de doublons) | 21,4 s (source A) et 25,8 s (source B) |
| Rapprochement 100 000 ↔ 98 000 transactions (200 000 au total) | 38,9 s ; taux 98,99 % ; 2 000 écarts retrouvés |
| Recherche paginée de transactions (200 000 lignes) | 0,56 s |
| Tableau de bord (agrégats sur 200 000 transactions) | **3,2 s** — *supérieur à la cible de 2 s ; voir limites (optimisation prévue)* |

Observations : l'import s'exécute en tâche de fond (l'utilisateur voit l'état « en cours ») ; les listes paginées restent sous la seconde. Deux défauts de performance ont été trouvés puis corrigés pendant la mesure (insertion ligne à ligne remplacée par insertion en masse ; statistiques `ANALYZE` après import pour la détection de doublons).

## Exécuter les tests

```bash
make test-backend                # ou : cd backend && python -m pytest --cov=app
make test-frontend               # npm test + tsc
# E2E : démarrer l'API (python backend/scripts/run_local_demo.py) et le frontend (npm run dev), puis :
python -m pytest e2e -q          # régénère docs/screenshots/*.png
python backend/scripts/smoke_queue_mode.py
```
