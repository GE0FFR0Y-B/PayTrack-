# Modèle de données

Base PostgreSQL 16, migrations Alembic (`backend/migrations/versions/0001_initial_schema.py`). Clés UUID. Dates en `TIMESTAMPTZ` (UTC). Montants en `NUMERIC(20,4)`.

## Tables principales

| Table | Contenu | Points clés |
|---|---|---|
| `organizations` | Espace entreprise | devise par défaut, fuseau, `settings` JSON (règles configurables) |
| `users`, `memberships` | Comptes et rôles par organisation | rôle ∈ owner, accountant, clerk, auditor ; `UNIQUE(organization_id, user_id)` |
| `invitations`, `password_reset_tokens` | Jetons à usage unique, **stockés hachés**, avec expiration | |
| `auth_sessions`, `login_attempts` | Sessions révocables, limitation des tentatives | jeton de session haché |
| `sources` | Systèmes internes, relevés, saisie manuelle, API | `config_json` (curseur de synchronisation) |
| `mapping_templates` | Modèles de mapping mémorisés | |
| `imports`, `import_rows` | Fichier (hash SHA-256, chemin chiffré), état, compteurs ; lignes rejetées / ignorées / en avertissement | contenu brut conservé dans `raw_payload` (contrepartie masquée) |
| `transactions` | Transaction normalisée | `raw_data` (valeur importée, jamais modifiée), `row_key` (idempotence), `is_excluded` (doublon confirmé), index (org, date), (org, source, réf.), (org, source, devise, montant) |
| `transaction_corrections` | Avant/après + justification | |
| `duplicate_candidates` | Paires suspectes, niveau, score, signaux, décision | `UNIQUE(tx_a_id, tx_b_id)` |
| `reconciliations` | Période, deux sources, paramètres et version de règles, résumé, clôture | |
| `matches` | Correspondances : score, étape, signaux (éléments comparés), décision | |
| `anomalies`, `anomaly_comments` | Écarts classés, explication (clé + paramètres), assignation, résolution | |
| `adjustments` | Corrections tracées sur période clôturée | |
| `audit_logs` | Journal d'audit **en ajout seul** | triggers PostgreSQL interdisant UPDATE/DELETE/TRUNCATE |
| `api_credentials` | **Références** de secrets (`env:`, `file:`), jamais les secrets | |
| `sync_runs` | Journal des synchronisations (curseurs avant/après, erreurs) | |
| `report_exports` | Exports générés, expiration | fichier chiffré |
| `jobs` | File de tâches (état, tentatives, battement de cœur) | |
| `idempotency_keys` | Clés d'idempotence API (imports, rapprochements, exports) et anti-rejeu des webhooks | |

## Contraintes d'intégrité

- Clés étrangères sur toutes les relations ; `ON DELETE CASCADE` limité aux dépendances d'un rapprochement/import.
- `CHECK (char_length(currency) = 3)` et `CHECK (fee >= 0)` sur `transactions`.
- Unicité : e-mail utilisateur, appartenance, hash de jetons, paire de doublon, clé d'idempotence.
- Journal d'audit : triggers `audit_logs_no_update_delete` et `audit_logs_no_truncate` (testés, et restaurés par la procédure de restauration).

## Clé d'idempotence d'une ligne

`row_key = SHA-256(référence normalisée | horodatage UTC | montant canonique | devise | type)`, calculée uniquement quand une référence externe existe. Une ligne dont (source, référence, clé) existe déjà est **ignorée et tracée** comme « doublon exact » ; sans référence, aucune ligne n'est jamais écartée automatiquement (elle peut devenir un doublon *suspect*).
