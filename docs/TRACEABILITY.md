# Matrice de traçabilité — cahier des charges → réalisation

Statuts : **Fait** = implémenté et testé ; **Partiel** = implémenté avec une limite explicite ; **Reporté** = hors périmètre de cette version (justification donnée).

## Exigences fonctionnelles (§6)

| ID | Exigence | Statut | Où / comment | Tests |
|---|---|---|---|---|
| F-001 | Authentification, expiration, réinitialisation | Fait | `api/v1/auth.py`, `deps.py` (expiration absolue et d'inactivité) | `test_auth.py` |
| F-002 | Multi-tenant strict | Fait | `organization_id` partout, `get_owned`, `resolve_org` | `test_tenant_isolation` |
| F-003 | Rôles côté serveur et interface | Fait | `core/constants.py` (matrice), `require()`, menu filtré par permissions | `test_invitation_flow_and_role_enforcement`, `test_roles_on_reconciliation` |
| F-004 | Import CSV/XLSX avec aperçu avant écriture | Fait | `api/v1/imports.py` (upload → preview → confirm), assistant en 3 étapes | `test_import.py` |
| F-005 | Mapping et modèles mémorisés | Fait | `mapping_templates`, enregistrement depuis l'assistant | `test_mapping_template_saved_and_reused` |
| F-006 | Contrôles dates/montants/devise/références/statuts expliqués | Fait | `rules/normalization.py`, messages d'erreur localisés par ligne | `test_normalization.py`, `test_partial_import_rejects…` |
| F-007 | Idempotence, import répété identifié | Fait | hash de fichier + `row_key` + `Idempotency-Key` | `test_same_file_cannot_be_imported_twice…`, `test_idempotency_key_replays_same_import` |
| F-008 | Doublons exacts/probables avec raisons et score | Fait | `rules/duplicates.py`, écran Doublons | `test_duplicates_rules.py`, `test_duplicate_decision_excludes_and_reverts` |
| F-009 | Rapprochement configurable | Fait | `rules/matching.py`, paramètres par organisation (fenêtre, poids, seuils, tolérance, taux de frais) | `test_matching.py`, `test_reconciliation.py` |
| F-010 | Classement des écarts + explication | Fait | 9 catégories, explication localisée, action suggérée, éléments comparés | `test_each_anomaly_is_explained_and_traceable` |
| F-011 | Confirmer, rejeter, assigner, commenter, résoudre | Fait | `matches.py`, `anomalies.py` | `test_confirm_match…`, `test_reject_match…`, `test_anomaly_assignment…` |
| F-012 | Tableau de bord | Fait | `services/reports.dashboard`, `Dashboard.tsx` (évolution **quotidienne** uniquement) | `test_dashboard_report_summary` |
| F-013 | Recherche (référence, montant, période, statut, source) | Fait | `GET /transactions` (filtres + recherche, pagination serveur, filtres dans l'URL) | `test_full_import_and_transactions_listing` |
| F-014 | Rapports exportables avec filtres et période | Fait | 7 rapports × CSV/XLSX/PDF | `test_csv_xlsx_pdf_exports_for_every_report`, `test_export_states_filters_period_and_currency` |
| F-015 | Audit sans secrets | Fait | `services/audit.py`, triggers | `test_audit_*` |
| F-016 | API documentée, versionnée, authentifiée | Fait | OpenAPI `/api/docs`, préfixe `/api/v1`, [docs/API.md](API.md) | `test_openapi_documents_api` |
| F-017 | Connecteurs via API autorisée | **Partiel** | Cadre complet (curseur + recouvrement, journal, désactivation, secrets par référence, webhooks signés) ; **seul un connecteur de démonstration** est fourni : aucun fournisseur réel n'a été branché (aucun accès/contrat fourni) | `test_demo_connector_sync_is_idempotent`, `test_provider_unavailable…`, `test_webhook…` |
| F-018 | Notifications | **Partiel** | E-mail aux propriétaires/comptables à la fin d'un rapprochement avec écarts de gravité élevée (option par organisation) ; pas de préférences par utilisateur ni de notification dans l'application | revue de code |
| F-019 | Clôture + ajustement tracé | Fait | `close_period`, `adjustments`, verrouillage | `test_close_period_rules_and_lock` |
| F-020 | Observabilité | Fait | journaux JSON + corrélation, `/metrics`, état de la file, échecs d'intégration | `test_health_ready_and_metrics` |

## Cas de recette (§15.2)

| ID | Scénario | Test automatisé |
|---|---|---|
| R-01 | CSV valide : aperçu et résumé exacts | `test_upload_returns_preview…`, `test_full_import_and_transactions_listing`, E2E (captures 05-07) |
| R-02 | Fichier déjà traité | `test_same_file_cannot_be_imported_twice_unless_forced` |
| R-03 | Dates ambiguës | `test_ambiguous_date_and_amount_are_flagged…`, `test_ambiguous_date_flagged_not_guessed`, E2E (capture 08) |
| R-04 | Séparateur décimal local | `test_amounts_auto`, `test_explicit_separator_resolves_ambiguity`, `TXN-1014` |
| R-05 | Même référence réimportée | `test_reimport_of_overlapping_file_only_adds_new_rows` |
| R-06 | Même montant, transactions distinctes | `test_same_amount_different_references_never_merged`, `test_amount_alone_is_never_enough` |
| R-07 | Référence identique, montant différent | `test_amount_difference_creates_gap_not_silent_match` |
| R-08 | Présente dans une seule source | `test_reference_scenarios_produce_expected_anomalies` |
| R-09 | Autre organisation | `test_tenant_isolation` |
| R-10 | Export sans droit, événement journalisé | `test_export_denied_for_clerk_and_logged` |
| R-11 | API fournisseur indisponible | `test_provider_unavailable_is_visible_and_cursor_is_kept` |
| R-12 | Période clôturée puis correction | `test_close_period_rules_and_lock` |
| R-13 | Export de synthèse exact | `test_export_content_is_correct_and_localised`, `test_export_states_filters_period_and_currency` |
| R-14 | Restauration d'une sauvegarde | `test_backup_and_restore_roundtrip` (pg_dump/pg_restore réels) |

## Règles de rapprochement (§7)

| Étape du cahier des charges | Statut |
|---|---|
| 1. Identifiant externe unique | Fait (`ref_unique`) |
| 2. Référence + devise + montant + fenêtre (références répétées) | Fait (`ref_amount_window`) |
| 3. Composite sans référence (montant, devise, fenêtre, type, contrepartie) | Fait (`composite`) |
| 4. Score pondéré, cas ambigus en revue | Fait (seuils 90 / 70 configurables, ambiguïté plafonnée à 89) |
| 5. Frais, remboursements | Fait (frais documentés ou taux configuré ; annulations reliées à l'original) |
| 5. **Règlements groupés** | **Reporté** (post-MVP, §4.2) : un règlement global couvrant plusieurs ventes n'est pas décomposé |
| 6. Règle/version, éléments comparés, décision | Fait (`rule_version`, `signals`, paramètres enregistrés) |

## Exigences non fonctionnelles (§14)

| Domaine | Statut | Preuve / remarque |
|---|---|---|
| Performance | Voir [TESTING.md](TESTING.md) | Mesures réelles sur 100 000 lignes par source ; liste usuelle < 1 s mesurée, tableau de bord plus lent (voir limites) |
| Volume MVP 100 000 | Fait | `backend/scripts/benchmark.py` |
| Scalabilité | Fait | tâches asynchrones, pagination serveur, index |
| Disponibilité 99,5 % | Non mesurable ici | dépend de l'infrastructure ; sondes `/health*` et métriques fournies |
| Fiabilité | Fait | import atomique, reprise de tâches, idempotence |
| Accessibilité | Partiel | libellés associés, navigation clavier, états par texte, lien d'évitement, SVG avec titre ; **pas d'audit WCAG complet ni de test lecteur d'écran** |
| Compatibilité navigateurs | Partiel | testé sous Chromium uniquement ; Firefox/Safari/Edge non testés |
| Maintenabilité | Fait | modules, 140+ tests, migrations |
| Observabilité | Fait | journaux JSON, métriques, alertes suggérées |
| Sauvegardes | Fait / à adapter | scripts testés ; RPO/RTO documentés comme indicatifs |
| Portabilité (Docker Compose) | **Non vérifié ici** | fichiers fournis ; Docker n'était pas disponible dans l'environnement de réalisation (voir README) |

## Livrables (§17.1)

| Livrable | Où |
|---|---|
| Cahier des charges et backlog | [BACKLOG.md](BACKLOG.md) |
| Code frontend/backend, historique Git, licence | `frontend/`, `backend/`, `.git`, `LICENSE` (MIT) |
| Schéma et migrations | `backend/migrations/`, [DATA_MODEL.md](DATA_MODEL.md) |
| OpenAPI + exemples | `/api/docs`, [API.md](API.md) |
| Jeux de données et modèles CSV/XLSX | `sample_data/` |
| Tests et couverture | [TESTING.md](TESTING.md), `backend/tests`, `frontend/src/__tests__`, `e2e/` |
| Déploiement, sauvegarde, dépannage | [OPERATIONS.md](OPERATIONS.md), `ops/` |
| README + captures authentiques | `README.md`, `docs/screenshots/` (générées par `e2e/test_user_journey.py`) |
| Rapport de sécurité, limites, évolutions | [SECURITY.md](SECURITY.md), [LIMITS_ROADMAP.md](LIMITS_ROADMAP.md) |
