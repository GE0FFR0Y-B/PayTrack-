# Architecture de PayTrack

## Vue d'ensemble

```
Navigateur (React + TypeScript, FR/EN)
        │  HTTPS, cookie de session HttpOnly + en-tête CSRF
        ▼
   nginx (fichiers statiques + proxy /api, en-têtes de sécurité, CSP)
        │
        ▼
   API FastAPI  ───────────────►  PostgreSQL 16  ◄────────────  Worker (python -m app.worker)
   (routes → services → règles)     • données métier                • imports
        │                           • file de tâches (table jobs)   • rapprochements
        ▼                           • journal d'audit (append-only) • exports PDF/XLSX/CSV
   Stockage de fichiers chiffrés (Fernet) : fichiers importés bruts, exports
```

Un seul dépôt, trois composants : `backend/` (API + worker + règles métier), `frontend/` (SPA), `ops/` + `infra/` (déploiement, sauvegarde).

## Couches du backend (`backend/app`)

| Dossier | Rôle |
|---|---|
| `api/v1/` | Routes HTTP minces : validation Pydantic, permissions (`require("…")`), sérialisation. Aucune règle métier. |
| `services/` | Cas d'usage : import, rapprochement (orchestration), doublons, rapports, exports, audit, rétention. Accès base via SQLAlchemy. |
| `rules/` | **Règles métier pures, sans accès base** : normalisation (`normalization.py`), rapprochement (`matching.py`), doublons (`duplicates.py`). Testables unitairement et déterministes. |
| `security/` | Mots de passe (Argon2id), jetons signés, chiffrement des fichiers, validation des téléversements, limitation de débit, permissions. |
| `workers/` | File de tâches PostgreSQL (`queue.py`) et gestionnaires (`handlers.py`). |
| `integrations/` | Connecteurs autorisés (liste blanche), connecteur de démonstration, vérification de webhooks signés, résolution de secrets par référence. |
| `core/` | Configuration, base, i18n serveur (FR/EN), format d'erreur, journaux JSON, métriques Prometheus. |
| `models/` | Modèle SQLAlchemy (25 tables) ; migrations Alembic dans `migrations/`. |

## Décisions d'architecture (ADR courts)

**ADR-1 — File de tâches adossée à PostgreSQL plutôt que Redis + Celery.** Le cahier des charges proposait Redis/Celery. Nous utilisons `SELECT … FOR UPDATE SKIP LOCKED` sur la table `jobs` : une brique d'infrastructure en moins, tâches transactionnelles avec les données, reprise des tâches interrompues (battement de cœur + `requeue_stale`), tentatives limitées, échec final visible. Compromis : débit inférieur à un broker dédié ; suffisant pour le volume MVP (100 000 lignes par fichier mesurées). Redis restera utile pour une limitation de débit partagée entre plusieurs instances (voir limites).

**ADR-2 — Un import est atomique.** Tout le fichier est traité dans une seule transaction : en cas d'échec ou de coupure, rien n'est partiellement écrit et la reprise est sûre. L'idempotence (clé de ligne) garantit qu'un rejeu ne crée pas de doublons.

**ADR-3 — Règles de rapprochement pures et versionnées.** Le moteur (`rules/matching.py`) prend des listes de transactions et des paramètres, et renvoie correspondances + écarts. Les paramètres effectifs et la version de règles (`rules-1.0`) sont enregistrés avec chaque rapprochement : le résultat est reproductible et auditable.

**ADR-4 — Aucun rapprochement silencieux.** Un montant différent, une devise différente ou une référence en conflit produisent un écart visible ; un montant identique seul ne fusionne jamais deux transactions ; un doublon confirmé est exclu des calculs mais jamais supprimé.

**ADR-5 — Sessions serveur opaques + cookie HttpOnly + CSRF double-submit.** Les sessions sont révocables (table `auth_sessions`, jeton stocké haché). Les clients API peuvent obtenir un jeton Bearer (`POST /auth/token`), non soumis au CSRF.

**ADR-6 — Montants en `NUMERIC(20,4)` / `Decimal`, jamais en flottant.** L'API transporte les montants sous forme de chaînes décimales exactes. Les devises ne sont jamais additionnées entre elles.

**ADR-7 — Internationalisation à deux niveaux.** Le frontend traduit toute l'interface (dictionnaires `fr`/`en` générés depuis une source unique, test de parité des clés). Le backend ne stocke pas de texte traduit : les anomalies conservent une clé et des paramètres, le texte est produit à la lecture selon `Accept-Language`. Les exports PDF/XLSX/CSV sont générés dans la langue demandée.

## Flux principaux

**Import** : `POST /imports` (fichier validé, chiffré, aperçu calculé) → l'utilisateur ajuste le mapping (`/preview`) → `POST /imports/{id}/confirm` → job `import.process` → lignes normalisées, rejets tracés, doublons exacts ignorés, insertion en masse, détection de doublons suspects.

**Rapprochement** : `POST /reconciliations` → job `reconciliation.run` → chargement des deux sources (période + marge de fenêtre) → moteur → persistance des correspondances et écarts → statistiques recalculées à la demande (`live_summary`).

**Clôture** : verrou logique de la période (décisions, corrections, relances refusées) ; corrections ultérieures via ajustements tracés.

## Isolation multi-entreprise

Toutes les tables métier portent `organization_id` ; chaque route récupère l'organisation depuis l'en-tête `X-Organization-Id` **validée contre les appartenances de l'utilisateur** ; les lectures par identifiant passent par `get_owned()` (404 si l'objet appartient à une autre organisation : l'existence n'est pas révélée). Les fichiers sont rangés sous `<organisation>/…`. Des tests dédiés vérifient l'isolation (`test_tenant_isolation`).
