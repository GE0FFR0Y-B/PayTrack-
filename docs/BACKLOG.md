# Backlog priorisé

Priorités MoSCoW du cahier des charges. **Livré** = disponible dans cette version.

## Must — livré

F-001 Authentification · F-002 Multi-tenant · F-003 Rôles · F-004 Import avec aperçu · F-005 Mapping et modèles · F-006 Validation expliquée · F-007 Idempotence · F-008 Doublons · F-009 Rapprochement configurable · F-010 Anomalies expliquées · F-011 Traitement des anomalies · F-012 Tableau de bord · F-013 Recherche · F-014 Rapports/exports · F-015 Audit.

## Should — livré

F-016 API documentée · F-019 Clôture et ajustements · F-020 Observabilité.

## Could — livré partiellement

F-017 Connecteurs (cadre + connecteur de démonstration + webhooks signés) · F-018 Notifications (e-mail pour écarts de gravité élevée).

## Ajouts (personnalisations décidées pour cette réalisation)

| Ajout | Justification |
|---|---|
| Interface et exports **bilingues FR/EN** avec bascule instantanée | Demande explicite ; textes serveur localisés par clé (aucune traduction stockée) |
| File de tâches PostgreSQL au lieu de Redis/Celery | Moins d'infrastructure, tâches transactionnelles, reprise sur incident (ADR-1) |
| Jetons Bearer pour clients API (`/auth/token`) | Utilisation par scripts sans CSRF |
| Rejeu d'un rapprochement (`/rerun`) et relance d'un import échoué | Reprise après échec sans repartir de zéro |
| Rapprochement : marge de fenêtre autour de la période | Évite de fausses absences aux bornes de période (transactions proches de minuit) |
| Rejets mémorisés : une correspondance rejetée n'est plus reproposée | Cohérence des relances |
| Journal des synchronisations et chiffrement des fichiers au repos | Exigences §10 et §12.3 |
| Scripts de sauvegarde/restauration testés | R-14 |

## Prochaines étapes suggérées (non livrées)

1. **Règlements groupés** (un versement opérateur couvrant plusieurs ventes) — Must de la phase 2.
2. Connecteurs réels (premier fournisseur à choisir avec son contrat et sa documentation API).
3. Authentification multifacteur / SSO ; préférences de notification par utilisateur.
4. Stockage objet S3 compatible, rotation de clés de chiffrement.
5. Évolution hebdomadaire sur le tableau de bord ; rapports planifiés.
6. Audit d'accessibilité WCAG complet et tests Firefox/Safari/Edge.
7. Limitation de débit partagée (Redis) pour un déploiement multi-instances.
8. Optimisation du tableau de bord pour les très gros volumes (agrégats précalculés).
