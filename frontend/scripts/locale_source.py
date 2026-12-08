# Source unique des traductions (clé, français, anglais) -> génère src/locales/fr.ts et en.ts (parité garantie).
T = []
def a(key, fr, en): T.append((key, fr, en))
def many(prefix, items):
    for k, fr, en in items: a(f"{prefix}.{k}", fr, en)

# ---- commun
many("common", [
 ("loading","Chargement…","Loading…"),("retry","Réessayer","Retry"),("correlation","Identifiant de corrélation","Correlation id"),("close","Fermer","Close"),
 ("total","{n} résultat(s)","{n} result(s)"),("prev","Précédent","Previous"),("next","Suivant","Next"),("page_of","Page {p} / {n}","Page {p} / {n}"),
 ("skip","Aller au contenu","Skip to content"),("no_data","Aucune donnée.","No data."),("filters","Filtres","Filters"),("all","Tous","All"),
 ("date_from","Du","From"),("date_to","Au","To"),("source","Source","Source"),("currency","Devise","Currency"),("status","Statut","Status"),("type","Type","Type"),
 ("amount","Montant","Amount"),("fee","Frais","Fee"),("date","Date","Date"),("reference","Référence","Reference"),("counterparty","Contrepartie","Counterparty"),
 ("search","Recherche","Search"),("see_all","Tout voir","See all"),("back","Retour","Back"),("cancel","Annuler","Cancel"),("save","Enregistrer","Save"),("saved","Enregistré.","Saved."),
 ("validate","Valider","Confirm"),("delete","Supprimer","Delete"),("count","Nombre","Count"),("row","Ligne","Row"),("content","Contenu","Content"),("reason","Raison","Reason"),
 ("comment","Commentaire","Comment"),("justification","Justification","Justification"),("score","Score","Score"),("level","Niveau","Level"),("decision","Décision","Decision"),
 ("severity","Gravité","Severity"),("explanation","Explication","Explanation"),("by","Par","By"),("size","Taille","Size"),("action","Action","Action"),("actor","Acteur","Actor"),
 ("resource","Ressource","Resource"),("result","Résultat","Result"),("details","Détails","Details"),("forbidden","Vous n'avez pas le droit d'accéder à cette fonction.","You are not allowed to use this feature."),
 ("not_found","Page introuvable.","Page not found."),("confirm_delete","Supprimer définitivement cet élément ?","Permanently delete this item?"),
])
many("lang", [("label","Langue","Language"),("fr","Français","French"),("en","Anglais","English")])
a("nav.timezone","Fuseau","Time zone"); a("nav.timezone_hint","Les dates sont affichées dans le fuseau de l'entreprise ; elles sont stockées en UTC.","Dates are shown in the company time zone; they are stored in UTC.")
a("tx.export","Exporter (CSV)","Export (CSV)"); a("wiz.drop","Glissez-déposez votre fichier ici, ou choisissez-le :","Drag and drop your file here, or choose it:")
a("wiz.cancel_confirm","Annuler cet import ? Le fichier téléversé sera supprimé.","Cancel this import? The uploaded file will be deleted.")
a("imports.template","Modèle","Template"); a("imports.no_template","aucun","none")
a("rec.volume","Volume sur la période : {a} transaction(s) en source A, {b} en source B.","Volume over the period: {a} transaction(s) in source A, {b} in source B.")
a("rec.volume_warn","Vérifiez la période et les sources.","Check the period and the sources.")
a("anom.owner","Responsable","Assignee"); a("audit.export","Exporter (CSV)","Export (CSV)")
many("nav", [("main","Navigation principale","Main navigation"),("menu","Menu","Menu"),("organization","Organisation","Organization"),("logout","Déconnexion","Sign out"),
 ("dashboard","Tableau de bord","Dashboard"),("transactions","Transactions","Transactions"),("imports","Imports","Imports"),("reconciliations","Rapprochements","Reconciliations"),
 ("anomalies","Écarts","Gaps"),("duplicates","Doublons","Duplicates"),("reports","Rapports","Reports"),("sources","Sources","Sources"),("users","Utilisateurs","Users"),
 ("settings","Paramètres","Settings"),("audit","Audit","Audit")])
many("role", [("owner","Propriétaire","Owner"),("accountant","Comptable","Accountant"),("clerk","Opérateur de saisie","Data entry clerk"),("auditor","Auditeur","Auditor")])
many("enum.type", [("CREDIT","Crédit","Credit"),("DEBIT","Débit","Debit"),("REVERSAL","Annulation","Reversal"),("REFUND","Remboursement","Refund"),("FEE","Frais","Fee"),("ADJUSTMENT","Ajustement","Adjustment")])
many("enum.status", [("SUCCESS","Réussi","Success"),("PENDING","En attente","Pending"),("FAILED","Échoué","Failed"),("REVERSED","Annulé","Reversed")])
many("enum.anomaly", [("MISSING_INTERNAL","Absent de la source interne","Missing from internal source"),("MISSING_PROVIDER","Absent du relevé opérateur","Missing from provider statement"),
 ("AMOUNT_MISMATCH","Montant différent","Amount mismatch"),("DATE_MISMATCH","Date hors fenêtre","Date outside window"),("STATUS_MISMATCH","Statut différent","Status mismatch"),
 ("DUPLICATE_CANDIDATE","Doublon potentiel","Possible duplicate"),("FEE_VARIANCE","Frais / commission","Fee / commission"),("REFUND_OR_REVERSAL","Remboursement / annulation","Refund / reversal"),
 ("CURRENCY_MISMATCH","Devise incohérente","Currency mismatch")])
many("enum.severity", [("low","Faible","Low"),("medium","Moyenne","Medium"),("high","Élevée","High")])
many("enum.astatus", [("open","Ouverte","Open"),("in_review","En revue","In review"),("resolved","Résolue","Resolved")])
many("enum.import", [("uploaded","Téléversé","Uploaded"),("queued","En file","Queued"),("processing","En cours","Processing"),("completed","Terminé","Completed"),("partial","Partiel","Partial"),("failed","Échoué","Failed"),("cancelled","Annulé","Cancelled")])
many("level", [("strong","Fort","Strong"),("review","À revoir","To review"),("probable","Probable","Probable")])
many("decision", [("proposed","Proposée","Proposed"),("confirmed","Confirmée","Confirmed"),("rejected","Rejetée","Rejected"),("to_review","À examiner","To review"),("confirmed_duplicate","Doublon confirmé","Confirmed duplicate"),("distinct","Transactions distinctes","Distinct transactions")])
many("sig", [("reference","Référence","Reference"),("amount","Montant","Amount"),("currency","Devise","Currency"),("date","Date","Date"),("type","Type","Type"),("status","Statut","Status"),("fee","Frais","Fee"),
 ("amount_currency","Montant et devise","Amount and currency"),("time_window","Date dans la fenêtre","Date within window"),("type_status","Type et statut","Type and status"),("time","Proximité horaire","Time proximity"),("counterparty","Contrepartie","Counterparty")])
# ---- authentification
many("auth", [("tagline","Suivi et rapprochement des transactions Mobile Money","Mobile Money transaction tracking and reconciliation"),("login_title","Connexion","Sign in"),
 ("email","Email","Email"),("password","Mot de passe","Password"),("login","Se connecter","Sign in"),("forgot","Mot de passe oublié ?","Forgot your password?"),("create_account","Créer un espace entreprise","Create a company workspace"),
 ("register_title","Créer votre espace","Create your workspace"),("name","Nom complet","Full name"),("organization","Entreprise","Company"),("currency","Devise par défaut","Default currency"),("timezone","Fuseau horaire","Time zone"),
 ("password_hint","10 caractères minimum, avec lettres et chiffres.","At least 10 characters, with letters and digits."),("register","Créer mon espace","Create my workspace"),("have_account","J'ai déjà un compte","I already have an account"),
 ("forgot_title","Mot de passe oublié","Forgot password"),("forgot_sent","Si un compte existe pour cet email, un lien de réinitialisation vient d'être envoyé.","If an account exists for this email, a reset link has just been sent."),
 ("dev_link","Mode développement — lien :","Development mode — link:"),("send_link","Envoyer le lien","Send the link"),("back_login","Retour à la connexion","Back to sign in"),("reset_title","Nouveau mot de passe","New password"),
 ("new_password","Nouveau mot de passe","New password"),("reset","Réinitialiser","Reset"),("reset_done","Mot de passe modifié. Vous pouvez vous connecter.","Password changed. You can now sign in."),
 ("invite_title","Invitation","Invitation"),("invite_text","Vous êtes invité(e) à rejoindre « {org} » comme {role} avec l'adresse {email}.","You are invited to join \"{org}\" as {role} with {email}."),("accept","Accepter l'invitation","Accept invitation")])
# ---- tableau de bord
many("dash", [("title","Tableau de bord","Dashboard"),("subtitle","Vue d'ensemble des transactions, du rapprochement et des écarts.","Overview of transactions, reconciliation and gaps."),
 ("incomplete","Données incomplètes.","Incomplete data."),("incomplete_detail","Imports partiels : {partial} ; imports échoués : {failed} ; jours sans donnée : {days}.","Partial imports: {partial}; failed imports: {failed}; days without data: {days}."),
 ("empty","Aucune transaction pour ces filtres.","No transactions for these filters."),("eligible","Transactions éligibles","Eligible transactions"),("no_recon","Aucun rapprochement terminé","No completed reconciliation"),
 ("matched","Rapprochées","Matched"),("unmatched","Non rapprochées","Unmatched"),("to_review","dont {n} à revoir","incl. {n} to review"),("rate","Taux de rapprochement","Reconciliation rate"),
 ("by_currency","Par devise","By currency"),("gross","Montant brut","Gross amount"),("no_mix","Les devises ne sont jamais additionnées.","Currencies are never added together."),("daily","Montants par jour","Amounts per day"),
 ("daily_hint","Les barres grisées indiquent un jour sans donnée importée.","Grey bars show a day with no imported data."),("anomalies","Écarts ouverts par catégorie","Open gaps by category"),("no_anomalies","Aucun écart ouvert.","No open gap."),
 ("duplicates","Doublons","Duplicates"),("dup_hint","Les doublons sont des signaux à examiner, pas des preuves de fraude.","Duplicates are signals to review, not proof of fraud."),
 ("recent_imports","Derniers imports","Recent imports"),("last_recon","Dernier rapprochement","Latest reconciliation")])
# ---- transactions
many("tx", [("title","Transactions","Transactions"),("subtitle","Transactions normalisées, importées ou saisies, avec leur source.","Normalized transactions, imported or entered, with their source."),("manual","Saisie manuelle","Manual entry"),
 ("search_ph","Référence, contrepartie ou montant exact","Reference, counterparty or exact amount"),("empty","Aucune transaction ne correspond.","No matching transaction."),("excluded","Exclue (doublon)","Excluded (duplicate)"),
 ("manual_badge","Saisie","Manual"),("detail","Détail de la transaction","Transaction detail"),("from_import","Import d'origine","Source import"),("raw","Données brutes importées","Raw imported data"),
 ("raw_hint","La valeur brute n'est jamais modifiée par une correction.","The raw value is never changed by a correction."),("matches","Rapprochements","Matches"),("match_score","Rapprochement (score {s})","Match (score {s})"),
 ("corrections","Corrections","Corrections"),("correct","Corriger","Correct"),("justif_hint","Obligatoire : la correction est tracée dans le journal d'audit.","Required: the correction is recorded in the audit log.")])
# ---- imports
many("imports", [("title","Imports","Imports"),("subtitle","Fichiers CSV/XLSX importés, validés et tracés.","CSV/XLSX files imported, validated and traced."),("new","Nouvel import","New import"),("empty","Aucun import pour le moment.","No import yet."),
 ("file","Fichier","File"),("rows","Lignes","Rows"),("imported","Importées","Imported"),("rejected","Rejetées","Rejected"),("dups","Doublons exacts","Exact duplicates"),("dup_candidates","Doublons suspects","Suspected duplicates"),
 ("retry","Relancer le traitement","Retry processing"),("processing","Traitement en cours…","Processing…"),("duration","Durée","Duration"),("dups_notice","Des lignes identiques à des transactions déjà importées ont été ignorées (idempotence).","Rows identical to already imported transactions were skipped (idempotence)."),
 ("warn_notice","{n} ligne(s) tombent dans une période clôturée : importées avec avertissement.","{n} row(s) fall in a closed period: imported with a warning."),("issues","Problèmes détectés","Detected issues"),
 ("download_errors","Télécharger le rapport (CSV)","Download report (CSV)"),("row_details","Détail des lignes","Row details"),("no_issues","Aucune ligne en erreur, ignorée ou en avertissement.","No row with error, skipped or warning.")])
many("imports.err", [("PROCESSING_ERROR","Le traitement a échoué. Vous pouvez le relancer.","Processing failed. You can retry."),("IMPORT_BLOCKING_ERRORS","Des lignes sont en erreur et l'import partiel est désactivé.","Some rows have errors and partial import is disabled.")])
many("imports.st", [("error","Erreur","Error"),("duplicate_exact","Doublon exact","Exact duplicate"),("warning","Avertissement","Warning")])
many("imports.code", [("ROW_MISSING_FIELD","Champ obligatoire manquant","Missing required field"),("ROW_BAD_DATE","Date illisible","Unreadable date"),("ROW_AMBIGUOUS_DATE","Date ambiguë","Ambiguous date"),("ROW_BAD_AMOUNT","Montant illisible","Unreadable amount"),
 ("ROW_AMBIGUOUS_AMOUNT","Montant ambigu","Ambiguous amount"),("ROW_AMOUNT_PRECISION","Trop de décimales","Too many decimals"),("ROW_BAD_CURRENCY","Devise inconnue","Unknown currency"),("ROW_BAD_TYPE","Type inconnu","Unknown type"),
 ("ROW_BAD_STATUS","Statut inconnu","Unknown status"),("ROW_BAD_FEE","Frais illisibles","Unreadable fee"),("ROW_DUPLICATE_EXACT","Doublon exact","Exact duplicate"),("ROW_CLOSED_PERIOD","Période clôturée","Closed period")])
many("wiz", [("title","Importer un fichier","Import a file"),("subtitle","Téléversez, vérifiez le mapping, prévisualisez, puis confirmez.","Upload, check the mapping, preview, then confirm."),("step1","Fichier","File"),("step2","Mapping et formats","Mapping and formats"),("step3","Aperçu et confirmation","Preview and confirmation"),
 ("force","Importer quand même ce fichier déjà importé (les lignes identiques resteront ignorées)","Import this already imported file anyway (identical rows will still be skipped)"),("template","Modèle de mapping","Mapping template"),
 ("template_hint","Réutilise un mapping enregistré pour cette source.","Reuse a mapping saved for this source."),("no_template","Aucun (détection automatique)","None (automatic detection)"),("file","Fichier CSV ou XLSX","CSV or XLSX file"),
 ("file_hint","Formats : .csv, .xlsx. Taille maximale selon la configuration.","Formats: .csv, .xlsx. Maximum size set by configuration."),("analyse","Analyser le fichier","Analyse the file"),("detected","Format détecté","Detected format"),
 ("format","Type de fichier","File type"),("encoding","Encodage","Encoding"),("delimiter","Séparateur de colonnes","Column delimiter"),("sheet","Feuille","Sheet"),("header_row","Ligne d'en-têtes","Header row"),
 ("total_rows","{n} ligne(s) de données détectée(s).","{n} data row(s) detected."),("mapping","Correspondance des colonnes","Column mapping"),("refresh","Actualiser l'aperçu","Refresh preview"),("not_mapped","— non mappé —","— not mapped —"),
 ("date_format","Format de date","Date format"),("date_format_hint","Choisissez-le si les dates sont ambiguës (03/04/2026).","Choose it when dates are ambiguous (03/04/2026)."),("timezone","Fuseau horaire des dates","Dates time zone"),
 ("timezone_hint","Appliqué aux dates sans décalage. Stockage en UTC.","Applied to dates without offset. Stored in UTC."),("decimal","Séparateur décimal","Decimal separator"),("decimal_hint","À préciser si « 1,234 » peut être 1234 ou 1,234.","Set it if \"1,234\" may mean 1234 or 1.234."),
 ("dec_dot","Point (1234.50)","Dot (1234.50)"),("dec_comma","Virgule (1234,50)","Comma (1234,50)"),("amount_sign","Signe des montants","Amount sign"),("sign_as_is","Tel que dans le fichier","As in the file"),("sign_debit_neg","Débits convertis en négatif","Debits converted to negative"),
 ("default_currency","Devise par défaut","Default currency"),("default_type","Type par défaut","Default type"),("default_status","Statut par défaut","Default status"),("mask","Masquer la contrepartie (recommandé)","Mask the counterparty (recommended)"),
 ("missing","Champs obligatoires à mapper ou à définir : {f}.","Required fields to map or set: {f}."),("unknown_type","Types inconnus : associez-les à un type connu","Unknown types: map them to a known type"),("unknown_status","Statuts inconnus : associez-les à un statut connu","Unknown statuses: map them to a known status"),
 ("to_preview","Voir l'aperçu","See the preview"),("rows_total","Lignes de données","Data rows"),("valid_sample","Valides (échantillon de {n})","Valid (sample of {n})"),("errors_sample","En erreur (échantillon)","With errors (sample)"),
 ("errors_notice","Les lignes en erreur seront rejetées et listées dans le rapport d'import ; les lignes valides seront importées (si l'import partiel est autorisé).","Rows with errors will be rejected and listed in the import report; valid rows will be imported (if partial import is allowed)."),
 ("preview","Aperçu normalisé ({n} premières lignes)","Normalized preview (first {n} rows)"),("ok","Valide","Valid"),("err","Erreur","Error"),("save_template","Enregistrer ce mapping comme modèle","Save this mapping as a template"),
 ("save_template_hint","Nom du modèle (facultatif).","Template name (optional)."),("confirm","Confirmer l'import","Confirm import")])
many("wiz.f", [("external_id","Référence externe","External reference"),("occurred_at","Date et heure","Date and time"),("amount","Montant","Amount"),("currency","Devise","Currency"),("type","Type","Type"),("status","Statut","Status"),("fee","Frais","Fee"),("counterparty","Contrepartie","Counterparty")])
many("wiz.df", [("auto","Détection automatique","Automatic detection"),("iso","ISO 8601 (2026-10-01 14:30)","ISO 8601 (2026-10-01 14:30)"),("dmy","Jour/Mois/Année","Day/Month/Year"),("mdy","Mois/Jour/Année","Month/Day/Year"),("ymd","Année/Mois/Jour","Year/Month/Day")])
many("wiz.note", [("encoding_guess_cp1252","Encodage non UTF-8 : Windows-1252 supposé. Vérifiez les accents ou changez l'encodage.","Non-UTF-8 encoding: Windows-1252 assumed. Check accents or change the encoding."),("delimiter_ambiguous","Séparateur ambigu : vérifiez-le.","Ambiguous delimiter: please check it.")])
# ---- rapprochements
many("rec", [("title","Rapprochements","Reconciliations"),("subtitle","Comparer deux sources sur une période et traiter les écarts.","Compare two sources over a period and handle the gaps."),("new","Nouveau rapprochement","New reconciliation"),
 ("empty","Aucun rapprochement. Importez deux sources puis lancez-en un.","No reconciliation yet. Import two sources, then start one."),("name","Nom","Name"),("name_ph","Facultatif","Optional"),("period","Période","Period"),
 ("anomalies","Écarts","Gaps"),("source_a","Source A (référence / interne)","Source A (reference / internal)"),("source_a_hint","Les transactions de A sans équivalent en B sont « absentes du relevé ».","Transactions in A with no match in B are \"missing from the statement\"."),
 ("source_b","Source B (relevé opérateur)","Source B (provider statement)"),("source_b_hint","Les transactions de B sans équivalent en A sont « absentes de la source interne ».","Transactions in B with no match in A are \"missing from the internal source\"."),
 ("start","Lancer","Start"),("rerun","Relancer le calcul","Run again"),("running","Calcul en cours…","Calculating…"),("rules","Règles : {v}","Rules: {v}"),("closed_by","Clôturé par {who} le {when}","Closed by {who} on {when}"),
 ("failed","Le calcul a échoué. Relancez-le ; si le problème persiste, contactez le support avec l'identifiant de corrélation.","The calculation failed. Run it again; if the problem persists, contact support with the correlation id."),
 ("open_total","ouverts / total","open / total"),("unmatched_value","Valeur non rapprochée","Unmatched value"),("tx_a","Transaction A","Transaction A"),("tx_b","Transaction B","Transaction B"),("ambiguous","Ambigu","Ambiguous"),
 ("confirm","Confirmer","Confirm"),("reject","Rejeter","Reject"),("no_matches","Aucune correspondance.","No match."),("confirm_title","Confirmer la correspondance","Confirm the match"),("reject_title","Rejeter la correspondance","Reject the match"),
 ("comment_hint","Obligatoire si la correspondance présente un écart.","Required if the match has a gap."),("close_title","Clôture de la période","Period closing"),("close_help","La clôture verrouille les transactions et décisions de la période. Les corrections passent ensuite par des ajustements tracés.","Closing locks the period's transactions and decisions. Corrections then go through traced adjustments."),
 ("close_open","{n} écart(s) restent ouverts : la clôture se fera avec réserves.","{n} gap(s) remain open: closing will be with reservations."),("close_btn","Clôturer la période","Close the period"),("close_warning","Action tracée. La période sera verrouillée.","Traced action. The period will be locked."),
 ("close_ack","Je confirme clôturer avec {n} écart(s) ouvert(s) (réserves).","I confirm closing with {n} open gap(s) (reservations)."),("close_notes","Notes de clôture","Closing notes"),("close_notes_hint","Obligatoires en cas d'écarts ouverts.","Required when gaps remain open."),
 ("closed_notice","Période clôturée : lecture seule.","Period closed: read-only."),("reservations","Clôturée avec réserves ({n} écart(s) ouvert(s)).","Closed with reservations ({n} open gap(s))."),("adjustments","Ajustements","Adjustments"),("no_adjustments","Aucun ajustement.","No adjustment."),("add_adjustment","Ajouter un ajustement","Add an adjustment")])
many("rec.st", [("queued","En file","Queued"),("running","En cours","Running"),("completed","Terminé","Completed"),("failed","Échoué","Failed"),("closed","Clôturé","Closed")])
many("rec.tab", [("matches","Correspondances","Matches"),("anomalies","Écarts","Gaps"),("close","Clôture","Closing")])
# ---- anomalies
many("anom", [("title","Écarts à traiter","Gaps to handle"),("subtitle","Chaque écart est expliqué, traçable et traitable.","Each gap is explained, traceable and actionable."),("none","Aucun écart.","No gap."),("active","À traiter (ouverts / en revue)","To handle (open / in review)"),
 ("min_age","Détectés depuis (jours)","Detected for (days)"),("closed","La période est clôturée : consultation seule. Utilisez un ajustement tracé depuis le rapprochement.","The period is closed: read-only. Use a traced adjustment from the reconciliation."),
 ("why","Pourquoi cet écart ?","Why this gap?"),("suggested","Action suggérée","Suggested action"),("rule","Règle","Rule"),("side_a","Source A","Source A"),("side_b","Source B","Source B"),("no_tx","Aucune transaction de ce côté.","No transaction on this side."),
 ("related","Transactions liées","Linked transactions"),("compared","Éléments comparés","Compared elements"),("field","Champ","Field"),("result","Résultat","Result"),("equal","Identique","Equal"),("differs","Différent","Different"),("match","Correspondance proposée","Proposed match"),
 ("handling","Traitement","Handling"),("assign","Assigner à","Assign to"),("unassigned","Non assigné","Unassigned"),("set_review","Passer en revue","Set in review"),("resolve","Marquer comme résolu","Mark as resolved"),("reopen","Rouvrir","Reopen"),
 ("history","Historique et commentaires","History and comments"),("no_history","Aucun événement.","No event."),("comment_ph","Ajouter un commentaire…","Add a comment…"),("comment","Commenter","Comment")])
# ---- doublons
many("dup", [("title","Doublons","Duplicates"),("subtitle","Doublons forts et probables à examiner ; aucune suppression automatique.","Strong and probable duplicates to review; nothing is deleted automatically."),
 ("principle","Un doublon confirmé est exclu des calculs mais jamais supprimé ; la décision est réversible tant que la période n'est pas clôturée. Un montant identique seul ne suffit jamais.","A confirmed duplicate is excluded from calculations but never deleted; the decision is reversible until the period is closed. An identical amount alone is never enough."),
 ("none","Aucun doublon à afficher.","No duplicate to show."),("confirm","Confirmer le doublon","Confirm duplicate"),("distinct","Transactions distinctes","Distinct transactions"),("reset","Remettre à examiner","Back to review"),
 ("common","Attributs communs","Common attributes"),("differing","Attributs différents","Differing attributes"),("delta","écart {s} s","gap {s} s"),("keep","Transaction à conserver","Transaction to keep"),("keep_tx","Conserver {r}","Keep {r}"),
 ("exclude_hint","L'autre transaction sera exclue des calculs (pas supprimée).","The other transaction will be excluded from calculations (not deleted)."),("original","Transaction d'origine","Original transaction"),("to_review","À examiner","To review"),("confirmed_duplicate","Doublons confirmés","Confirmed duplicates")])
many("dup.tab", [("candidates","Doublons suspects","Suspected duplicates"),("exact","Doublons exacts ignorés à l'import","Exact duplicates skipped at import")])
# ---- rapports
many("rep", [("title","Rapports et exports","Reports and exports"),("subtitle","Générez des rapports en PDF, Excel ou CSV, dans la langue de votre choix.","Generate PDF, Excel or CSV reports in the language of your choice."),("new","Nouveau rapport","New report"),
 ("type","Rapport","Report"),("format","Format","Format"),("lang","Langue du rapport","Report language"),("latest","Dernier rapprochement","Latest reconciliation"),("generate","Générer","Generate"),
 ("hint","Les exports sont générés en arrière-plan, conservés chiffrés et expirent automatiquement. Chaque export et chaque téléchargement est tracé.","Exports are generated in the background, stored encrypted and expire automatically. Every export and download is logged."),
 ("history","Exports récents","Recent exports"),("none","Aucun export.","No export."),("download","Télécharger","Download")])
many("rep.t", [("reconciliation_summary","Résumé de rapprochement","Reconciliation summary"),("unmatched","Transactions non rapprochées","Unmatched transactions"),("duplicates","Doublons","Duplicates"),("amount_variances","Écarts de montants et de frais","Amount and fee variances"),
 ("import_report","Rapport d'import","Import report"),("audit_log","Journal d'audit","Audit log"),("transactions","Transactions","Transactions")])
many("rep.st", [("queued","En file","Queued"),("running","En cours","Running"),("ready","Prêt","Ready"),("failed","Échoué","Failed"),("expired","Expiré","Expired")])
# ---- sources
many("src", [("title","Sources","Sources"),("subtitle","Systèmes internes, relevés opérateurs, saisie manuelle et connecteurs autorisés.","Internal systems, provider statements, manual entry and authorized connectors."),("new","Nouvelle source","New source"),
 ("empty","Aucune source. Créez-en au moins deux pour rapprocher.","No source. Create at least two to reconcile."),("label","Libellé","Label"),("provider","Fournisseur","Provider"),("provider_hint","Connecteur disponible : DEMO (données synthétiques).","Available connector: DEMO (synthetic data)."),
 ("tx_count","Transactions","Transactions"),("last_import","Dernier import","Last import"),("disable","Désactiver","Disable"),("enable","Activer","Enable"),("sync","Synchroniser","Synchronize"),("runs","Journal de synchronisation","Sync log"),
 ("fetched","Reçues","Fetched"),("created","Créées","Created"),("skipped","Ignorées","Skipped"),("cursor","Curseur","Cursor"),("templates","Modèles de mapping","Mapping templates"),("no_templates","Aucun modèle. Enregistrez-en un depuis l'assistant d'import.","No template. Save one from the import wizard."),("mapping","Mapping","Mapping")])
many("src.type", [("internal","Système interne","Internal system"),("provider_statement","Relevé opérateur","Provider statement"),("manual","Saisie manuelle","Manual entry"),("api","API / connecteur","API / connector")])
many("src.st", [("active","Active","Active"),("disabled","Désactivée","Disabled")])
# ---- paramètres, profil, utilisateurs, audit
many("set", [("title","Paramètres","Settings"),("subtitle","Règles de rapprochement, doublons, import et rétention de votre entreprise.","Reconciliation, duplicate, import and retention rules for your company."),("org","Entreprise","Company"),
 ("matching","Règles de rapprochement","Reconciliation rules"),("matching_hint","Les paramètres utilisés sont enregistrés avec chaque rapprochement pour pouvoir reproduire le résultat.","The parameters used are saved with each reconciliation so the result can be reproduced."),
 ("window","Fenêtre de date (minutes)","Date window (minutes)"),("window_hint","Au-delà, un écart « date hors fenêtre » est créé.","Beyond it, a \"date outside window\" gap is created."),("strong","Seuil fort (score)","Strong threshold (score)"),("review","Seuil de revue (score)","Review threshold (score)"),
 ("tolerance","Tolérance de montant","Amount tolerance"),("tolerance_hint","0 = montants exacts.","0 = exact amounts."),("fee_rate","Taux de frais documenté (%)","Documented fee rate (%)"),("fee_rate_hint","Optionnel : explique un écart égal à ce pourcentage du montant.","Optional: explains a gap equal to this percentage of the amount."),
 ("high_threshold","Seuil de gravité élevée (montant)","High-severity threshold (amount)"),("auto_confirm","Confirmer automatiquement les correspondances fortes sans écart","Automatically confirm strong matches without gap"),("weights","Poids du score (avancé)","Score weights (advanced)"),
 ("dups","Doublons","Duplicates"),("dup_strong","Fenêtre doublon fort (s)","Strong duplicate window (s)"),("dup_probable","Fenêtre doublon probable (s)","Probable duplicate window (s)"),("dup_min","Score minimal doublon probable","Minimum probable duplicate score"),
 ("other","Import, notifications et rétention","Import, notifications and retention"),("partial","Autoriser l'import partiel","Allow partial import"),("notify","Email aux comptables pour les écarts de gravité élevée","Email accountants for high-severity gaps"),("retention","Rétention des fichiers bruts (jours)","Raw file retention (days)")])
many("set.w", [("ref_exact","Référence identique","Identical reference"),("amount_currency","Montant et devise","Amount and currency"),("time_window","Date dans la fenêtre","Date in window"),("type_status","Type et statut","Type and status"),
 ("composite_amount_currency","Composite : montant et devise","Composite: amount and currency"),("composite_time","Composite : proximité horaire","Composite: time proximity"),("composite_type","Composite : type","Composite: type"),("composite_status","Composite : statut","Composite: status"),("composite_counterparty","Composite : contrepartie","Composite: counterparty")])
many("profile", [("title","Mon profil","My profile"),("identity","Identité et langue","Identity and language"),("password","Mot de passe","Password"),("current","Mot de passe actuel","Current password"),("change","Changer le mot de passe","Change password")])
many("users", [("title","Utilisateurs et rôles","Users and roles"),("subtitle","Invitez des collaborateurs et attribuez leurs droits.","Invite colleagues and assign their rights."),("invite","Inviter un utilisateur","Invite a user"),("role","Rôle","Role"),("send","Envoyer l'invitation","Send invitation"),
 ("roles_help","Propriétaire : tout. Comptable : imports, rapprochement, clôture, rapports. Opérateur : import et saisie. Auditeur : lecture, rapports et audit.","Owner: everything. Accountant: imports, reconciliation, closing, reports. Clerk: import and entry. Auditor: read-only, reports and audit."),
 ("members","Membres","Members"),("you","Vous","You"),("remove","Retirer","Remove"),("confirm_remove","Retirer cet utilisateur de l'organisation ?","Remove this user from the organization?"),("pending","Invitations en attente","Pending invitations"),("no_pending","Aucune invitation en attente.","No pending invitation."),
 ("expires","Expire le","Expires on"),("revoke","Révoquer","Revoke")])
many("audit", [("title","Journal d'audit","Audit log"),("subtitle","Événements horodatés, en ajout seul, sans secrets.","Timestamped, append-only events, without secrets.")])
many("audit.result", [("success","Succès","Success"),("failure","Échec","Failure"),("denied","Refusé","Denied")])
ACTIONS = {
 "adjustment.created":("Ajustement créé","Adjustment created"),"anomaly.commented":("Écart commenté","Gap commented"),"anomaly.resolved":("Écart résolu","Gap resolved"),"anomaly.updated":("Écart mis à jour","Gap updated"),
 "auth.api_token":("Jeton API émis","API token issued"),"auth.login":("Connexion","Sign-in"),"auth.login_blocked":("Connexion bloquée (trop d'essais)","Sign-in blocked (too many attempts)"),"auth.login_failed":("Échec de connexion","Failed sign-in"),
 "auth.logout":("Déconnexion","Sign-out"),"auth.password_changed":("Mot de passe changé","Password changed"),"auth.password_reset":("Mot de passe réinitialisé","Password reset"),"auth.password_reset_requested":("Réinitialisation demandée","Password reset requested"),
 "connector.credential_added":("Référence de secret ajoutée","Secret reference added"),"connector.credential_removed":("Référence de secret retirée","Secret reference removed"),"connector.disabled":("Connecteur désactivé","Connector disabled"),"connector.enabled":("Connecteur activé","Connector enabled"),
 "connector.sync":("Synchronisation","Synchronization"),"connector.sync_failed":("Échec de synchronisation","Synchronization failed"),"duplicate.decided":("Décision sur doublon","Duplicate decision"),"duplicate.scan":("Analyse de doublons","Duplicate scan"),"export.created":("Export demandé","Export requested"),
 "export.downloaded":("Export téléchargé","Export downloaded"),"export.generated":("Export généré","Export generated"),"import.completed":("Import terminé","Import completed"),"import.created":("Fichier téléversé","File uploaded"),
 "import.rejected":("Import annulé","Import cancelled"),"import.retried":("Import relancé","Import retried"),"import.validated":("Import validé","Import validated"),"mapping.created":("Modèle de mapping créé","Mapping template created"),
 "mapping.deleted":("Modèle de mapping supprimé","Mapping template deleted"),"match.confirmed":("Correspondance confirmée","Match confirmed"),"match.rejected":("Correspondance rejetée","Match rejected"),"match.reset":("Correspondance remise à l'examen","Match reset"),
 "org.created":("Entreprise créée","Company created"),"org.settings_updated":("Paramètres modifiés","Settings updated"),"period.closed":("Période clôturée","Period closed"),"permission.denied":("Accès refusé","Access denied"),
 "reconciliation.completed":("Rapprochement terminé","Reconciliation completed"),"reconciliation.rerun":("Rapprochement relancé","Reconciliation rerun"),"reconciliation.started":("Rapprochement lancé","Reconciliation started"),
 "retention.raw_file_purged":("Fichier brut purgé","Raw file purged"),"source.created":("Source créée","Source created"),"source.updated":("Source modifiée","Source updated"),"transaction.corrected":("Transaction corrigée","Transaction corrected"),
 "transaction.created_manual":("Transaction saisie","Transaction entered"),"user.invitation_accepted":("Invitation acceptée","Invitation accepted"),"user.invitation_revoked":("Invitation révoquée","Invitation revoked"),
 "user.invited":("Utilisateur invité","User invited"),"user.removed":("Utilisateur retiré","User removed"),"user.role_changed":("Rôle modifié","Role changed"),"webhook.rejected":("Webhook rejeté","Webhook rejected")}
for k,(fr,en) in ACTIONS.items(): a(f"audit.action.{k}", fr, en)

def esc(s): return s.replace("\\","\\\\").replace('"','\\"')
for lang, idx in (("fr",1),("en",2)):
    lines = [f'export const {lang}: Record<string, string> = {{']
    for row in T: lines.append(f'  "{row[0]}": "{esc(row[idx])}",')
    lines.append("};")
    open(f"src/locales/{lang}.ts","w").write("\n".join(lines)+"\n")
print(len(T), "clés")
