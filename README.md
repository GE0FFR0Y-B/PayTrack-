# PayTrack — suivi et rapprochement des transactions Mobile Money

*(English summary at the bottom of this file.)*

PayTrack aide un commerce, une PME ou un service financier à **comparer ses ventes internes aux relevés d'un opérateur Mobile Money**, à repérer les écarts (absents, montants, frais, dates, statuts, doublons, devises) et à les **traiter de façon traçable** : chaque écart est expliqué, rien n'est supprimé ni rapproché en silence, chaque décision est journalisée.

L'application est disponible en **français et en anglais** : le sélecteur **FR | EN** de l'en-tête bascule instantanément toute l'interface, les messages du serveur et les rapports exportés.

| Connexion | Tableau de bord |
|---|---|
| ![Connexion](docs/screenshots/01-connexion.png) | ![Tableau de bord](docs/screenshots/17-tableau-de-bord.png) |

| Import : mapping et formats | Détail d'un écart (en anglais) |
|---|---|
| ![Mapping](docs/screenshots/05-import-mapping.png) | ![Écart EN](docs/screenshots/20-gap-detail-en.png) |

> Toutes les captures de `docs/screenshots/` sont **réelles** : elles sont produites par le test de bout en bout `e2e/test_user_journey.py` qui pilote l'application dans Chromium.

## Fonctionnalités

- **Import CSV/XLSX** : détection de l'encodage et du séparateur, aperçu avant écriture, mapping des colonnes et modèles mémorisés, formats de date/décimaux explicites (les valeurs ambiguës sont signalées, jamais devinées), erreurs ligne par ligne, import partiel, masquage des numéros de téléphone, idempotence (fichier déjà importé, lignes déjà présentes).
- **Doublons** : exacts (ignorés à l'import), forts et probables (à examiner, avec attributs communs/différents et score) ; confirmation réversible, jamais de suppression.
- **Rapprochement** explicable : référence unique, références répétées, correspondance composite sans référence, score pondéré, frais documentés, remboursements/annulations liés, cas ambigus envoyés en revue ; paramètres et version des règles enregistrés pour reproduire un résultat.
- **Écarts** : 9 catégories, explication en langage clair, action suggérée, éléments comparés, assignation, commentaires, historique, confirmation/rejet réversibles.
- **Clôture de période** avec réserves, verrouillage, ajustements tracés.
- **Tableau de bord** et **7 rapports** (résumé, non rapprochées, doublons, écarts de montants/frais, import, audit, transactions) en **PDF, Excel ou CSV**, dans la langue choisie, avec URL de téléchargement signées et expirantes.
- **Sécurité** : Argon2id, sessions révocables, CSRF, verrouillage anti-brute-force, rôles côté serveur, isolation stricte entre entreprises, fichiers chiffrés au repos, journal d'audit non modifiable (triggers PostgreSQL), neutralisation de l'injection de formules dans les exports.
- **Exploitation** : API REST versionnée et documentée (OpenAPI), file de tâches reprenable, métriques Prometheus, journaux JSON avec identifiant de corrélation, scripts de sauvegarde/restauration testés.

## Démarrage rapide

### Option A — Docker Compose (pile complète)

```bash
cp .env.example .env        # éditez les secrets (voir docs/OPERATIONS.md)
make up                     # PostgreSQL + API + worker + web
make seed                   # données de démonstration (facultatif)
```
Ouvrez **http://localhost:8080** — API interactive : http://localhost:8080/api/docs.

> ⚠ Les fichiers Docker (`backend/Dockerfile`, `frontend/Dockerfile`, `infra/compose.yaml`) n'ont pas pu être exécutés dans l'environnement où le projet a été réalisé (pas de démon Docker). Les mêmes services ont été validés sans Docker (voir ci-dessous). Si un souci apparaît au premier `make up`, consultez `docker compose logs` et `docs/OPERATIONS.md`.

### Option B — Sans Docker (Python 3.12 + Node 20)

```bash
cd backend && pip install -r requirements-dev.txt
python scripts/run_local_demo.py        # PostgreSQL embarqué + migrations + données de démo + API :8000
# dans un second terminal :
cd frontend && npm ci && npm run dev    # http://localhost:5173
```

### Comptes de démonstration (mot de passe : `Demo-Passw0rd1`)

| Rôle | E-mail |
|---|---|
| Propriétaire | `owner@demo.paytrack.local` |
| Comptable | `compta@demo.paytrack.local` |
| Auditeur | `audit@demo.paytrack.local` |

Vous pouvez aussi créer votre propre espace via « Créer un espace entreprise » et importer les fichiers de `sample_data/` (voir `sample_data/README.md`).

## Documentation

| Document | Contenu |
|---|---|
| **Guide d'utilisation** (`Guide_utilisation_PayTrack.docx` et `.pdf`, à la racine) | Prise en main pas à pas avec captures réelles (38 pages) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Composants, décisions (ADR), flux |
| [docs/DATA_MODEL.md](docs/DATA_MODEL.md) | Tables, contraintes, idempotence |
| [docs/API.md](docs/API.md) | Authentification, erreurs, exemples `curl` |
| [docs/SECURITY.md](docs/SECURITY.md) | Contrôles réellement implémentés, risques résiduels |
| [docs/OPERATIONS.md](docs/OPERATIONS.md) | Déploiement, production, sauvegarde/restauration, dépannage |
| [docs/TESTING.md](docs/TESTING.md) | Stratégie, couverture (87 %), performance mesurée |
| [docs/TRACEABILITY.md](docs/TRACEABILITY.md) | Cahier des charges → réalisation → tests |
| [docs/BACKLOG.md](docs/BACKLOG.md), [docs/LIMITS_ROADMAP.md](docs/LIMITS_ROADMAP.md) | Backlog, limites connues, évolutions |
| [docs/I18N.md](docs/I18N.md) | Fonctionnement du bilinguisme FR/EN |

## Structure du dépôt

```
backend/    API FastAPI, worker, règles métier (rules/), services, modèles, migrations Alembic, tests, scripts
frontend/   SPA React + TypeScript + Tailwind, dictionnaires FR/EN, tests Vitest
e2e/        Parcours Playwright (génère docs/screenshots)
infra/      compose.yaml    ops/  sauvegarde et restauration
sample_data/ Jeux de données synthétiques et modèles CSV/XLSX
docs/       Documentation et captures d'écran
```

Historique Git : commits thématiques créés lors de la livraison du projet (réalisé en une seule session de travail ; il ne reflète pas un développement étalé dans le temps).

## Tests

`make test` — 143 tests (65 unitaires, 68 d'intégration sur PostgreSQL réel, 10 frontend) + parcours E2E + test de fumée API/worker ; couverture backend 87 %. Détails et mesures de performance (100 000 lignes) dans [docs/TESTING.md](docs/TESTING.md).

## Limites à connaître

Règlements groupés non gérés ; un seul connecteur de démonstration (aucun fournisseur réel branché) ; tableau de bord ≈ 3 s sur 200 000 transactions ; Docker non exécuté lors de la réalisation ; accessibilité et navigateurs autres que Chromium non audités ; pas d'authentification multifacteur. Liste complète : [docs/LIMITS_ROADMAP.md](docs/LIMITS_ROADMAP.md). La conformité réglementaire (protection des données personnelles) relève de l'exploitant ([docs/SECURITY.md](docs/SECURITY.md)).

## Licence

MIT — voir [LICENSE](LICENSE).

---

## English summary

**PayTrack** reconciles a business's internal sales with Mobile Money provider statements, flags gaps (missing, amount, fee, date, status, duplicate, currency) and lets accountants handle them with a full audit trail. Nothing is silently merged or deleted; every gap has a plain-language explanation and a suggested action.

**The whole application is bilingual (French / English)**: the **FR | EN** switch in the header changes the UI, server messages (gap explanations, errors), number/date formats and exported reports (PDF, Excel, CSV) instantly. See [docs/I18N.md](docs/I18N.md).

Quick start: `cp .env.example .env && make up` → http://localhost:8080 (demo data: `make seed`; demo user `owner@demo.paytrack.local` / `Demo-Passw0rd1`). Without Docker: `python backend/scripts/run_local_demo.py` and `npm run dev` in `frontend/`. Stack: FastAPI, PostgreSQL 16, React/TypeScript, PostgreSQL-backed job queue. Docs are in French under `docs/`; API reference at `/api/docs`.
