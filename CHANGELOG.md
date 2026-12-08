# Journal des modifications

## 1.0.0 — 2026-10-31

Première version complète (périmètre MVP du cahier des charges).

- Authentification, multi-entreprise, rôles (propriétaire, comptable, opérateur, auditeur).
- Import CSV/XLSX : aperçu, mapping, modèles, validation ligne par ligne, idempotence, import partiel, masquage de la contrepartie.
- Détection de doublons (exacts, forts, probables) avec raisons et score ; décisions réversibles.
- Moteur de rapprochement déterministe et explicable (référence, composite, score, frais, annulations) ; 9 catégories d'écarts expliquées ; traitement (assigner, commenter, confirmer, rejeter, résoudre) ; clôture de période et ajustements tracés.
- Tableau de bord, 7 rapports exportables (CSV/XLSX/PDF), journal d'audit append-only.
- API REST versionnée (OpenAPI), connecteur de démonstration, webhooks signés.
- **Interface et exports bilingues français/anglais avec bascule instantanée.**
- Sauvegarde/restauration testées, métriques Prometheus, journaux JSON.
