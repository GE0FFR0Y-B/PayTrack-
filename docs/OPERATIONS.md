# Déploiement, exploitation, sauvegarde et dépannage

## 1. Prérequis

- Docker ≥ 24 et Docker Compose v2 (pile complète), **ou** Python 3.12 + Node 20 (mode sans Docker, démonstration).
- Pour la production : un nom de domaine, HTTPS (reverse proxy ou load balancer), PostgreSQL 16 managé ou dédié.

## 2. Démarrage local avec Docker Compose

```bash
cp .env.example .env            # puis éditez les secrets
make up                         # PostgreSQL + API (migrations automatiques) + worker + web
make seed                       # (facultatif) données de démonstration synthétiques
# Interface : http://localhost:8080      API : http://localhost:8080/api/docs
```

Services : `db` (PostgreSQL 16), `api` (FastAPI, applique `alembic upgrade head` au démarrage), `worker` (file de tâches), `web` (nginx : SPA + proxy `/api`).

## 3. Démarrage sans Docker (démonstration, développement)

```bash
cd backend && pip install -r requirements-dev.txt
python scripts/run_local_demo.py          # PostgreSQL embarqué + migrations + démo + API :8000
cd ../frontend && npm ci && npm run dev    # http://localhost:5173 (proxy /api → :8000)
```

Dans ce mode, les tâches s'exécutent immédiatement dans le processus de l'API (`PAYTRACK_JOB_RUNNER=inline`). Le mode « production » (API + worker séparés) est vérifié par `python scripts/smoke_queue_mode.py`.

## 3 bis. Passage en production (liste de contrôle)

| Élément | Action |
|---|---|
| `PAYTRACK_ENV=production` | active les contrôles : l'application **refuse de démarrer** si les réglages suivants sont faibles |
| `PAYTRACK_SECRET_KEY` | secret aléatoire ≥ 32 caractères |
| `PAYTRACK_FILE_ENCRYPTION_KEY` | clé Fernet dédiée (`Fernet.generate_key()`) — **à sauvegarder séparément** : sans elle, les fichiers chiffrés sont irrécupérables |
| `PAYTRACK_COOKIE_SECURE=true` | HTTPS obligatoire |
| `PAYTRACK_EXPOSE_DEV_LINKS=false` | et configurer le SMTP (`PAYTRACK_SMTP_*`) pour les invitations et réinitialisations |
| `PAYTRACK_ALLOW_SELF_REGISTRATION=false` | si la création libre d'espaces n'est pas souhaitée |
| `PAYTRACK_TRUST_PROXY_HEADERS=true` | uniquement derrière un reverse proxy de confiance |
| Base | utilisateur PostgreSQL dédié, mot de passe fort, accès réseau restreint, sauvegardes |
| HTTPS | terminer TLS en amont du conteneur `web` (HSTS activé par l'API quand `COOKIE_SECURE=true`) |

## 4. Variables de configuration

Voir `.env.example` (toutes préfixées `PAYTRACK_`). Principales : `DATABASE_URL`, `SECRET_KEY`, `FILE_ENCRYPTION_KEY`, `STORAGE_DIR`, `JOB_RUNNER` (`queue`|`inline`), `MAX_UPLOAD_MB`, `SESSION_TTL_MINUTES`, `SESSION_IDLE_MINUTES`, `LOGIN_MAX_FAILURES`, `SMTP_*`, `LOG_LEVEL`.

Les règles métier (fenêtre de date, poids, seuils, tolérance, frais, rétention…) se règlent **par organisation** dans *Paramètres* (propriétaire).

## 5. Supervision et observabilité

- **Santé** : `GET /health` (liveness), `GET /health/ready` (base + stockage, 503 si dégradé).
- **Métriques Prometheus** : `GET /metrics` — requêtes, latence (histogramme), erreurs 5xx, jobs terminés/échoués/ré-essayés, durée des jobs, échecs d'intégration. **À ne pas exposer publiquement** (restreindre par réseau/proxy).
- **Journaux** : JSON sur la sortie standard, avec `correlation_id` (identique à l'en-tête `X-Correlation-Id` renvoyé au client et affiché dans les messages d'erreur).
- **File de tâches** : table `jobs` (états `queued/running/succeeded/failed`, tentatives, battement de cœur). Les tâches interrompues sont automatiquement remises en file (`job_stale_seconds`) ; après `job_max_attempts` échecs elles passent en `failed` et l'objet associé (import, rapprochement, export) est marqué échoué avec relance possible depuis l'interface.
- **Alertes suggérées** : taux de 5xx > 1 %, p95 de latence > 2 s, `paytrack_queue_depth` croissant, `/health/ready` ≠ 200, échecs d'intégration répétés.

## 6. Sauvegarde et restauration

Scripts : `ops/backup.sh`, `ops/restore.sh` (testés automatiquement par `test_backup_and_restore_roundtrip`).

```bash
# Sauvegarde (base + fichiers chiffrés applicatifs + manifeste SHA-256, archive AES-256 si passphrase)
PAYTRACK_BACKUP_DB_URL=postgresql://paytrack:***@db:5432/paytrack \
PAYTRACK_STORAGE_DIR=/data/files BACKUP_DIR=/backups BACKUP_PASSPHRASE='…' bash ops/backup.sh

# Restauration dans une base cible VIDE
PAYTRACK_RESTORE_DB_URL=postgresql://paytrack:***@db:5432/paytrack_restore \
PAYTRACK_STORAGE_DIR=/data/files BACKUP_PASSPHRASE='…' bash ops/restore.sh /backups/paytrack-AAAAMMJJTHHMMSSZ.tar.enc
```

La restauration vérifie d'abord l'intégrité (SHA-256) puis recrée données, contraintes et déclencheurs d'audit.

**Politique recommandée (à valider par l'exploitant)** : sauvegarde complète quotidienne + archivage des journaux WAL si un RPO < 24 h est requis ; conservation 30 jours minimum, copie hors site chiffrée ; **test de restauration mensuel**.
Objectifs indicatifs : RPO ≤ 24 h (sauvegarde quotidienne seule) ou ≤ 5 min (avec WAL) ; RTO ≤ 2 h. La restauration d'un jeu de test (≈ 100 enregistrements) a été vérifiée automatiquement ; **les durées réelles de restauration sur vos volumes doivent être mesurées sur votre infrastructure.**

## 7. Mises à jour et migrations

```bash
git pull && docker compose -f infra/compose.yaml --env-file .env up --build -d   # l'API exécute alembic upgrade head
```
Toujours sauvegarder avant une migration. Annulation : `alembic downgrade -1` (dans le conteneur `api`) après restauration si nécessaire.

## 8. Rétention

Le worker purge automatiquement (toutes les heures, en l'absence de tâche) les fichiers bruts plus anciens que `retention.raw_files_days` et les exports expirés. Commande manuelle : `python -m app.cli purge`. Le journal d'audit n'est jamais purgé automatiquement.

## 9. Création d'un administrateur de plateforme

```bash
docker compose -f infra/compose.yaml exec api python -m app.cli create-platform-admin admin@exemple.com 'MotDePasse-Fort-1'
```
L'administrateur de plateforme n'a accès qu'à `GET /api/v1/admin/system` (agrégats techniques) : **aucun accès aux données métier d'une entreprise**.

## 10. Dépannage

| Symptôme | Cause probable | Action |
|---|---|---|
| L'import reste « En file » | le worker ne tourne pas | `docker compose logs worker` ; relancer `worker` |
| Import « Échoué » (« Le traitement a échoué ») | erreur pendant le traitement | bouton *Relancer* ; consulter les journaux avec l'identifiant de corrélation |
| « Date ambiguë » / « Montant ambigu » | format non précisé | dans l'assistant, choisir le format de date / séparateur décimal |
| « Ce fichier a déjà été importé » | même contenu déjà traité pour cette source | normal (idempotence) ; cocher « importer quand même » ne duplique pas les lignes identiques |
| Taux de rapprochement bas | fenêtre de date trop courte, références différentes entre systèmes, devises/montants différents | ouvrir un écart, lire l'explication ; ajuster la fenêtre dans *Paramètres* ; vérifier que la référence du fournisseur est bien dans la source interne |
| HTTP 403 `CSRF_INVALID` | cookie CSRF absent (domaines/ports différents) | utiliser le même domaine pour l'interface et l'API (proxy), vider les cookies |
| HTTP 429 à la connexion | 5 échecs en 15 min | attendre ; l'événement est dans l'audit |
| `/health/ready` = 503 | base ou stockage inaccessible | vérifier `PAYTRACK_DATABASE_URL`, droits d'écriture sur `PAYTRACK_STORAGE_DIR` |
| L'API refuse de démarrer en production | configuration faible | lire le message : il liste les réglages à corriger |
| Fichiers illisibles après changement de clé | `PAYTRACK_FILE_ENCRYPTION_KEY` modifiée | restaurer l'ancienne clé ; les fichiers chiffrés ne sont pas récupérables sans elle |
