# API REST — guide et exemples

Documentation interactive complète (générée depuis le code) : **`/api/docs`** (Swagger UI) et **`/api/openapi.json`**. Toutes les routes sont versionnées sous `/api/v1`.

## Authentification

**Navigateur** : `POST /auth/login` pose un cookie `pt_session` (HttpOnly) et un cookie `pt_csrf`. Les écritures doivent renvoyer le jeton CSRF dans l'en-tête `X-CSRF-Token`.

**Clients API / scripts** : jeton Bearer, non soumis au CSRF :

```bash
TOKEN=$(curl -s -X POST http://localhost:8080/api/v1/auth/token \
  -d "username=owner@demo.paytrack.local" -d "password=Demo-Passw0rd1" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
ORG=$(curl -s -H "Authorization: Bearer $TOKEN" http://localhost:8080/api/v1/me | python -c "import sys,json;print(json.load(sys.stdin)['memberships'][0]['organization_id'])")
H=(-H "Authorization: Bearer $TOKEN" -H "X-Organization-Id: $ORG" -H "Accept-Language: fr")
```

## En-têtes

| En-tête | Rôle |
|---|---|
| `X-Organization-Id` | Organisation courante (obligatoire si l'utilisateur en a plusieurs ; **validée** contre ses appartenances) |
| `Accept-Language: fr\|en` | Langue des messages d'erreur, explications d'anomalies et libellés |
| `Idempotency-Key` | Sur `POST /imports`, `/reconciliations`, `/exports` : un rejeu renvoie la même ressource |
| `X-Correlation-Id` | Renvoyé par le serveur ; à communiquer au support |

## Format d'erreur stable

```json
{ "error": { "code": "PERIOD_CLOSED", "message": "La période est clôturée : utilisez un ajustement tracé.", "details": null, "correlation_id": "6f1c…" } }
```
Les `details` de validation (422) listent `field`/`type`/`message`, sans écho de la valeur saisie.

## Routes principales

| Méthode et route | Usage | Permission |
|---|---|---|
| `POST /auth/login`, `/auth/logout`, `/auth/token` | Connexion, déconnexion, jeton API | public (limité) |
| `POST /auth/register`, `/auth/forgot-password`, `/auth/reset-password`, `/auth/accept-invitation` | Création d'espace, récupération, invitation | public |
| `GET/PATCH /me`, `POST /me/password` | Profil, langue, mot de passe | authentifié |
| `GET/PUT /organization`, `…/members`, `…/invitations`, `…/assignees` | Paramètres, membres, rôles | `org.manage`, `users.manage` |
| `GET/POST /sources`, `PATCH /sources/{id}`, `POST /sources/{id}/sync`, `…/credentials` | Sources et connecteurs | `sources.*` |
| `GET/POST /mapping-templates` | Modèles de mapping | `sources.*` |
| `POST /imports`, `POST /imports/{id}/preview`, `…/confirm`, `…/cancel`, `…/retry`, `GET /imports`, `GET /imports/{id}`, `…/rows`, `…/errors.csv` | Cycle d'import | `import.*` |
| `GET /transactions`, `GET /transactions/{id}`, `POST /transactions` (saisie), `PATCH /transactions/{id}` (correction justifiée) | Transactions | `tx.*` |
| `GET /duplicates`, `GET /duplicates/exact`, `POST /duplicates/{id}/decision` | Doublons | `tx.view`, `duplicates.decide` |
| `POST /reconciliations`, `GET /reconciliations[/{id}]`, `…/matches`, `…/rerun`, `…/close`, `…/adjustments` | Rapprochement et clôture | `recon.*` |
| `POST /matches/{id}/decision` | Confirmer / rejeter | `recon.decide` |
| `GET /anomalies`, `GET /anomalies/{id}`, `PATCH /anomalies/{id}`, `POST /anomalies/{id}/comments` | Écarts | `recon.*` |
| `GET /reports/summary` | Synthèse agrégée | `report.view` |
| `POST /exports`, `GET /exports`, `GET /exports/{id}`, `…/link`, `…/download?token=` | Exports asynchrones | `export.create` |
| `GET /audit-logs` | Journal d'audit | `audit.view` |
| `POST /webhooks/{source_id}` | Webhook entrant signé HMAC | signature |
| `GET /health`, `/health/ready`, `/metrics` | Sondes et métriques (hors `/api/v1`) | — |

## Exemples

Importer un fichier puis suivre son traitement :

```bash
# 1) téléversement + aperçu
curl -s "${H[@]}" -F source_id=$SRC -F file=@sample_data/ventes_internes.csv http://localhost:8080/api/v1/imports > up.json
IMP=$(python -c "import json;print(json.load(open('up.json'))['import']['id'])")
# 2) confirmation avec le mapping fourni (voir sample_data/mapping_*.json)
curl -s "${H[@]}" -H 'Content-Type: application/json' \
  -d "{\"options\": $(cat sample_data/mapping_ventes_internes.json)}" http://localhost:8080/api/v1/imports/$IMP/confirm
# 3) suivi
curl -s "${H[@]}" http://localhost:8080/api/v1/imports/$IMP | python -m json.tool
```

Lancer un rapprochement (idempotent) :

```bash
curl -s "${H[@]}" -H 'Content-Type: application/json' -H 'Idempotency-Key: oct-2026-a' \
  -d "{\"period_start\":\"2026-10-01\",\"period_end\":\"2026-10-02\",\"source_a_id\":\"$SRC_A\",\"source_b_id\":\"$SRC_B\"}" \
  http://localhost:8080/api/v1/reconciliations
```
Réponse (extrait) : `{"id":"…","status":"queued","rule_version":"","summary":{}}` ; interroger `GET /reconciliations/{id}` jusqu'à `completed`, avec `summary.rate`, `summary.anomalies.by_type`, `params` (paramètres appliqués).

Confirmer une correspondance présentant un écart (commentaire obligatoire) :

```bash
curl -s "${H[@]}" -H 'Content-Type: application/json' \
  -d '{"decision":"confirmed","comment":"Frais confirmés par l’opérateur"}' http://localhost:8080/api/v1/matches/$MATCH/decision
```

Webhook signé (HMAC-SHA256 de `"{timestamp}." + corps`, secret résolu depuis une référence `env:`/`file:` enregistrée sur la source) :

```
X-PayTrack-Signature: t=1760000000,v1=<hex hmac>
```
Les montants sont toujours des **chaînes décimales** (`"7500.5"`), jamais des flottants.
