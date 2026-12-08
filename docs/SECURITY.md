# Rapport de sécurité de base

Périmètre : application PayTrack v1.0 (API, worker, SPA, scripts d'exploitation). Ce rapport décrit les contrôles **réellement implémentés et testés**, puis les risques résiduels. Il ne remplace pas un test d'intrusion indépendant, recommandé avant toute mise en production.

## Contrôles obligatoires (cahier des charges §10.1)

| Contrôle | Implémentation | Vérification |
|---|---|---|
| Mots de passe | Argon2id (`argon2-cffi`, 64 Mo, 3 itérations) ; politique : 10 caractères min., lettres + chiffres | `test_argon2id_hash_and_policy` |
| Sessions | Jeton opaque aléatoire (256 bits) stocké **haché** ; expiration absolue (12 h) et d'inactivité (2 h) ; révocation à la déconnexion, au changement/à la réinitialisation du mot de passe | `test_register_login_logout_cookie_flags`, `test_password_reset_flow…` |
| Cookies | `HttpOnly`, `SameSite=Lax`, `Secure` (obligatoire en production, imposé par la validation de configuration) | test des attributs |
| CSRF | Double-submit : cookie `pt_csrf` + en-tête `X-CSRF-Token` obligatoire sur toute écriture authentifiée par cookie | `test_csrf_required_for_cookie_sessions` |
| Brute force | 5 échecs / 15 min par e-mail **et** par IP → HTTP 429, événements d'audit ; message d'erreur identique pour compte inconnu ; temps de réponse égalisé (hash factice) | `test_login_error_is_generic_and_lockout` |
| Réinitialisation | Jeton à usage unique, haché, expirant (60 min) ; réponse identique que le compte existe ou non ; sessions révoquées | idem |
| Autorisation | Permissions par rôle vérifiées **côté serveur** sur chaque route (`require(...)`) ; l'interface masque aussi les fonctions non autorisées | `test_invitation_flow_and_role_enforcement`, `test_roles_on_reconciliation` |
| Isolation | `organization_id` partout ; en-tête d'organisation validé contre les appartenances ; 404 uniforme (l'existence d'un objet d'une autre organisation n'est pas révélée) ; fichiers rangés par organisation | `test_tenant_isolation` |
| Validation des entrées | Pydantic sur toutes les entrées ; requêtes paramétrées SQLAlchemy (pas de SQL construit à la main) ; `LIKE` échappé | tests d'import/filtre |
| Téléversements | Liste blanche (.csv, .xlsx), taille maximale, signatures dangereuses (exécutables, PDF, archives), octets nuls, XLSX : structure OOXML obligatoire, macros refusées, ratio de compression (bombe zip) et taille décompressée bornés, noms de fichiers assainis | `test_dangerous_uploads_rejected`, tests unitaires |
| Injection de formules | Toute cellule texte commençant par `= + - @` est préfixée d'une apostrophe dans les exports CSV/XLSX | `test_export_neutralises_formula_injection` |
| Chiffrement au repos | Fichiers importés et exports chiffrés (Fernet/AES) ; clé distincte obligatoire en production | `test_backup_and_restore_roundtrip` (les archives et fichiers ne contiennent pas de clair) |
| Secrets | Jamais en base ni dans le dépôt : variables d'environnement ; les identifiants de connecteurs sont des **références** (`env:`, `file:`) validées à l'enregistrement ; `.env` ignoré par Git ; CI avec gitleaks | `test_credentials_store_references_not_secrets` |
| Journal d'audit | Append-only (garde ORM + triggers PostgreSQL), horodaté, acteur, IP, corrélation ; métadonnées **expurgées** (mots de passe, jetons, clés, IBAN, cartes…) et tronquées ; refus de permission journalisés dans une transaction séparée | `test_audit_log_is_append_only_at_database_level`, `test_audit_redaction` |
| Erreurs | Format stable `{code, message, details, correlation_id}` ; aucune trace, requête SQL ni chemin interne ; les valeurs saisies invalides ne sont pas renvoyées | `test_validation_errors_do_not_echo_input_and_have_correlation` |
| En-têtes HTTP | `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, CSP stricte (nginx), HSTS si cookies sécurisés, `Cache-Control: no-store` sur l'API | `test_security_headers` |
| Téléchargements | URL signées HMAC à durée courte (120 s), liées à l'utilisateur, l'organisation et l'export ; exports expirés | `test_download_link_is_bound_to_user_and_expires` |
| Webhooks | HMAC-SHA256, horodatage borné (±5 min), anti-rejeu (empreinte unique) | `test_webhook_signature_replay_and_ingest` |
| SSRF | Aucun appel sortant vers une URL fournie par l'utilisateur ; connecteurs en liste blanche (`integrations/registry.py`) | revue de code |
| Minimisation des données | Contrepartie (ex. numéro de téléphone) masquée à l'import par défaut, y compris dans le contenu brut conservé ; les rapports n'exposent que le nécessaire | `test_counterparty_is_masked_everywhere` |
| Journaux | JSON structuré avec identifiant de corrélation ; pas de corps de requête ni de secrets journalisés | revue de code |
| Rétention | Fichiers bruts purgés après N jours (paramétrable), exports expirés ; les données normalisées sont conservées ; journal d'audit conservé | `test_retention_purges_files_and_expired_exports` |

## Données personnelles

Les fichiers de transactions Mobile Money peuvent contenir des numéros de téléphone et des noms. PayTrack minimise (masquage par défaut), chiffre au repos, journalise les accès et permet la purge des fichiers bruts. **La conformité réglementaire (ex. loi n° 2017-20 du Bénin portant code du numérique, RGPD le cas échéant) dépend de l'exploitant** : finalité, base légale, durées de conservation, droits des personnes et hébergement doivent être définis et validés juridiquement ; ce rapport ne constitue pas un avis juridique.

## Risques résiduels et limites connues

1. **Limitation de débit générale en mémoire par processus** (600 req/min/IP par défaut) : avec plusieurs instances d'API elle n'est pas partagée. La limitation des **connexions** est, elle, stockée en base et donc partagée. Pour un déploiement multi-instances, placer un limiteur en amont (reverse proxy) ou ajouter Redis.
2. **Pas d'authentification multifacteur ni de SSO** dans cette version (liste d'évolutions).
3. **Stockage des fichiers sur disque local chiffré** : un stockage objet S3 compatible n'est pas implémenté (interface `Storage` prévue).
4. **Gestion des clés** : la clé Fernet est fournie par variable d'environnement ; la rotation de clé n'est pas automatisée (procédure manuelle à documenter selon l'infrastructure).
5. **Sauvegardes** : scripts fournis et testés, mais planification, chiffrement de la passphrase et conservation hors site restent à la charge de l'exploitant.
6. **En-tête `X-Forwarded-For`** : ignoré par défaut ; à activer (`PAYTRACK_TRUST_PROXY_HEADERS=true`) uniquement derrière un reverse proxy de confiance.
7. **Analyse de dépendances** : exécutée en CI (`pip-audit`, `npm audit`), non exécutable dans l'environnement de livraison (accès réseau restreint) ; à relancer avant déploiement.
8. Aucun test d'intrusion externe, ni analyse statique tierce autre que `ruff`, n'a été réalisé.
