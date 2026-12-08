# Jeux de données synthétiques

Aucune donnée réelle. Fuseau : Africa/Porto-Novo. Période conseillée pour le rapprochement : 2026-10-01 → 2026-10-02.

| Fichier | Rôle |
|---|---|
| `ventes_internes.csv` | Source A (système interne) : CSV à virgule, dates ISO, montants entiers |
| `releve_operateur.csv` | Source B (relevé opérateur) : CSV à point-virgule, dates JJ/MM/AAAA, montants « 15 000,00 » |
| `releve_operateur.xlsx` | Même relevé au format Excel avec types natifs (dates, nombres) |
| `mapping_*.json` | Options d'import correspondantes (utilisables comme modèle) |
| `modele_*.csv` | En-têtes + une ligne d'exemple pour préparer vos propres fichiers |

## Scénarios couverts (résultat attendu du rapprochement par défaut)

| Référence | Situation | Écart attendu |
|---|---|---|
| TXN-2000…2019 | Correspondance parfaite | aucun (rapprochement fort) |
| TXN-1001 | Montant, date, statut identiques | aucun |
| TXN-1002 | 10 000 interne / 9 800 + 200 de frais au relevé | Frais / commission (faible) |
| TXN-1003 | 7 500 / 7 000 sans frais | Montant différent (élevé) |
| TXN-1004 | Décalage de ~24 h | Date hors fenêtre (faible) |
| TXN-1005 | Réussi / En attente | Statut différent (moyen) |
| TXN-1006 | Absente du relevé | Absent du relevé opérateur |
| TXN-9001 | Absente de la source interne | Absent de la source interne |
| TXN-1007 | XOF contre EUR | Devise incohérente (élevé, bloquant) |
| (sans référence) | 2 500 avec contrepartie concordante | rapprochement fort composite |
| (sans référence) | 3 300 sans contrepartie | rapprochement à revoir (score 70–89) |
| (sans référence) | deux ventes de 1 800 pour un seul mouvement | correspondance ambiguë plafonnée en revue |
| TXN-1008 / 1009 | Vente puis annulation interne seule | Remboursement / annulation liée |
| TXN-1010 | Ligne répétée à l'identique | doublon exact ignoré à l'import |
| TXN-1011 | Même référence 2 fois à 150 s | doublon fort (à examiner) |
| TXN-1012 / 1013 | Même montant, références différentes | jamais fusionnées |
| TXN-1014 | 1 234,50 EUR | séparateurs décimaux correctement lus |
| TXN-1015 | Échec côté interne seulement | Absent du relevé (gravité faible) |

Totaux attendus : 75 transactions éligibles, taux de rapprochement 80 %, 13 anomalies au total (dont 2 doublons suspects).
