"""Internationalisation côté serveur (français / anglais).

Les anomalies stockent une clé + des paramètres ; le texte est produit à la lecture
dans la langue demandée (en-tête Accept-Language ou préférence utilisateur).
"""
from __future__ import annotations

SUPPORTED = ("fr", "en")
DEFAULT = "fr"

M: dict[str, dict[str, str]] = {
    # ---------- Erreurs API ----------
    "err.VALIDATION_ERROR": {"fr": "Les données envoyées sont invalides.", "en": "The submitted data is invalid."},
    "err.AUTH_INVALID_CREDENTIALS": {"fr": "Email ou mot de passe incorrect.", "en": "Incorrect email or password."},
    "err.AUTH_RATE_LIMITED": {"fr": "Trop de tentatives. Réessayez dans quelques minutes.", "en": "Too many attempts. Please try again in a few minutes."},
    "err.AUTH_REQUIRED": {"fr": "Authentification requise.", "en": "Authentication required."},
    "err.AUTH_SESSION_EXPIRED": {"fr": "Votre session a expiré. Reconnectez-vous.", "en": "Your session has expired. Please sign in again."},
    "err.AUTH_ACCOUNT_DISABLED": {"fr": "Ce compte est désactivé.", "en": "This account is disabled."},
    "err.CSRF_INVALID": {"fr": "Jeton CSRF manquant ou invalide.", "en": "Missing or invalid CSRF token."},
    "err.FORBIDDEN": {"fr": "Vous n'avez pas le droit d'effectuer cette action.", "en": "You are not allowed to perform this action."},
    "err.NOT_FOUND": {"fr": "Ressource introuvable.", "en": "Resource not found."},
    "err.ORG_REQUIRED": {"fr": "Organisation introuvable ou non accessible.", "en": "Organization not found or not accessible."},
    "err.CONFLICT": {"fr": "Conflit avec l'état actuel de la ressource.", "en": "Conflict with the current state of the resource."},
    "err.RATE_LIMITED": {"fr": "Trop de requêtes. Ralentissez.", "en": "Too many requests. Please slow down."},
    "err.INTERNAL": {"fr": "Une erreur inattendue s'est produite. Communiquez l'identifiant de corrélation au support.", "en": "An unexpected error occurred. Please give the correlation id to support."},
    "err.EMAIL_TAKEN": {"fr": "Un compte existe déjà avec cet email.", "en": "An account already exists with this email."},
    "err.WEAK_PASSWORD": {"fr": "Mot de passe trop faible : 10 caractères minimum, avec lettres et chiffres.", "en": "Password too weak: at least 10 characters, with letters and digits."},
    "err.REGISTRATION_DISABLED": {"fr": "La création de compte est désactivée.", "en": "Account registration is disabled."},
    "err.TOKEN_INVALID": {"fr": "Lien invalide ou expiré.", "en": "Invalid or expired link."},
    "err.LAST_OWNER": {"fr": "Une organisation doit conserver au moins un propriétaire.", "en": "An organization must keep at least one owner."},
    "err.ALREADY_MEMBER": {"fr": "Cet utilisateur est déjà membre de l'organisation.", "en": "This user is already a member of the organization."},
    "err.FILE_TYPE_NOT_ALLOWED": {"fr": "Type de fichier non autorisé (CSV ou XLSX uniquement).", "en": "File type not allowed (CSV or XLSX only)."},
    "err.FILE_TOO_LARGE": {"fr": "Fichier trop volumineux (limite : {limit} Mo).", "en": "File too large (limit: {limit} MB)."},
    "err.FILE_UNSAFE": {"fr": "Le contenu du fichier n'est pas conforme au format annoncé ou est dangereux.", "en": "The file content does not match the declared format or is unsafe."},
    "err.FILE_UNREADABLE": {"fr": "Impossible de lire le fichier : {detail}", "en": "Unable to read the file: {detail}"},
    "err.IMPORT_DUPLICATE_FILE": {"fr": "Ce fichier a déjà été importé pour cette source (import du {date}).", "en": "This file was already imported for this source (import of {date})."},
    "err.IMPORT_STATE": {"fr": "Cette opération n'est pas possible dans l'état actuel de l'import ({status}).", "en": "This operation is not possible in the current import state ({status})."},
    "err.IMPORT_MAPPING_INCOMPLETE": {"fr": "Le mapping est incomplet : champs obligatoires manquants ({fields}).", "en": "The mapping is incomplete: missing required fields ({fields})."},
    "err.IMPORT_BLOCKING_ERRORS": {"fr": "L'import partiel n'est pas autorisé et des lignes sont en erreur.", "en": "Partial import is not allowed and some rows have errors."},
    "err.PERIOD_CLOSED": {"fr": "La période est clôturée : utilisez un ajustement tracé.", "en": "The period is closed: use a traced adjustment."},
    "err.RECON_NOT_COMPLETED": {"fr": "Le rapprochement n'est pas terminé.", "en": "The reconciliation is not completed."},
    "err.RECON_OPEN_ANOMALIES": {"fr": "Des anomalies sont encore ouvertes ({count}). Confirmez la clôture avec réserves.", "en": "Some anomalies are still open ({count}). Confirm closing with reservations."},
    "err.RECON_SAME_SOURCE": {"fr": "Choisissez deux sources différentes.", "en": "Choose two different sources."},
    "err.RECON_PERIOD_INVALID": {"fr": "Période invalide : la date de fin précède la date de début.", "en": "Invalid period: end date is before start date."},
    "err.JUSTIFICATION_REQUIRED": {"fr": "Une justification est obligatoire.", "en": "A justification is required."},
    "err.COMMENT_REQUIRED": {"fr": "Un commentaire est obligatoire pour cette décision.", "en": "A comment is required for this decision."},
    "err.SOURCE_DISABLED": {"fr": "Cette source est désactivée.", "en": "This source is disabled."},
    "err.EXPORT_NOT_READY": {"fr": "L'export n'est pas prêt ou a expiré.", "en": "The export is not ready or has expired."},
    "err.DOWNLOAD_LINK_INVALID": {"fr": "Lien de téléchargement invalide ou expiré.", "en": "Invalid or expired download link."},
    "err.CONNECTOR_UNAVAILABLE": {"fr": "Aucun connecteur autorisé n'est disponible pour cette source.", "en": "No authorized connector is available for this source."},
    "err.WEBHOOK_SIGNATURE": {"fr": "Signature de webhook invalide, expirée ou rejouée.", "en": "Invalid, expired or replayed webhook signature."},
    # ---------- Erreurs de ligne d'import ----------
    "row.ROW_MISSING_FIELD": {"fr": "Champ obligatoire manquant : {field}.", "en": "Missing required field: {field}."},
    "row.ROW_BAD_DATE": {"fr": "Date illisible : « {value} ».", "en": "Unreadable date: \"{value}\"."},
    "row.ROW_AMBIGUOUS_DATE": {"fr": "Date ambiguë : « {value} » (jour/mois indistincts). Précisez le format de date.", "en": "Ambiguous date: \"{value}\" (day/month cannot be told apart). Set the date format."},
    "row.ROW_BAD_AMOUNT": {"fr": "Montant illisible : « {value} ».", "en": "Unreadable amount: \"{value}\"."},
    "row.ROW_AMBIGUOUS_AMOUNT": {"fr": "Montant ambigu : « {value} » (séparateur décimal ou des milliers ?). Précisez le séparateur décimal.", "en": "Ambiguous amount: \"{value}\" (decimal or thousands separator?). Set the decimal separator."},
    "row.ROW_AMOUNT_PRECISION": {"fr": "Montant avec trop de décimales (maximum 4) : « {value} ».", "en": "Amount has too many decimals (max 4): \"{value}\"."},
    "row.ROW_BAD_CURRENCY": {"fr": "Devise inconnue : « {value} ».", "en": "Unknown currency: \"{value}\"."},
    "row.ROW_BAD_TYPE": {"fr": "Type de transaction inconnu : « {value} ». Ajoutez-le aux correspondances de valeurs.", "en": "Unknown transaction type: \"{value}\". Add it to the value mapping."},
    "row.ROW_BAD_STATUS": {"fr": "Statut inconnu : « {value} ». Ajoutez-le aux correspondances de valeurs.", "en": "Unknown status: \"{value}\". Add it to the value mapping."},
    "row.ROW_BAD_FEE": {"fr": "Frais illisibles : « {value} ».", "en": "Unreadable fee: \"{value}\"."},
    "row.ROW_DUPLICATE_EXACT": {"fr": "Doublon exact : la transaction {ref} existe déjà pour cette source (ligne ignorée).", "en": "Exact duplicate: transaction {ref} already exists for this source (row skipped)."},
    "row.ROW_CLOSED_PERIOD": {"fr": "Avertissement : la date tombe dans une période clôturée.", "en": "Warning: the date falls in a closed period."},
    "row.ROW_EMPTY": {"fr": "Ligne vide ignorée.", "en": "Empty row skipped."},
    # ---------- Explications d'anomalies ----------
    "explain.MISSING_PROVIDER": {"fr": "La transaction {ref} ({amount} {currency}, {date}) de « {a_label} » n'a pas de mouvement correspondant dans « {b_label} ».", "en": "Transaction {ref} ({amount} {currency}, {date}) from \"{a_label}\" has no matching movement in \"{b_label}\"."},
    "explain.MISSING_INTERNAL": {"fr": "La transaction {ref} ({amount} {currency}, {date}) de « {b_label} » n'a pas de transaction liée dans « {a_label} ».", "en": "Transaction {ref} ({amount} {currency}, {date}) from \"{b_label}\" has no linked transaction in \"{a_label}\"."},
    "explain.AMOUNT_MISMATCH": {"fr": "Les références concordent ({ref}) mais les montants diffèrent : {amount_a} {currency} contre {amount_b} {currency} (écart {diff}). Aucun frais documenté n'explique cet écart.", "en": "References match ({ref}) but amounts differ: {amount_a} {currency} vs {amount_b} {currency} (gap {diff}). No documented fee explains this gap."},
    "explain.DATE_MISMATCH": {"fr": "Les transactions {ref} concordent mais leurs dates sont distantes de {delta} (fenêtre admise : {window}).", "en": "Transactions {ref} match but their dates are {delta} apart (allowed window: {window})."},
    "explain.STATUS_MISMATCH": {"fr": "Les transactions {ref} concordent mais le statut diffère : {status_a} contre {status_b}.", "en": "Transactions {ref} match but the status differs: {status_a} vs {status_b}."},
    "explain.FEE_VARIANCE": {"fr": "Les montants diffèrent de {diff} {currency}, ce qui correspond au frais documenté ({fee_source}). Montant brut {amount_a}, comparé à {amount_b} + frais.", "en": "Amounts differ by {diff} {currency}, which equals the documented fee ({fee_source}). Gross amount {amount_a}, compared with {amount_b} + fee."},
    "explain.REFUND_OR_REVERSAL": {"fr": "La transaction {ref} est un remboursement/une annulation de {amount} {currency}, liée à la transaction d'origine {origin_ref}.", "en": "Transaction {ref} is a refund/reversal of {amount} {currency}, linked to the original transaction {origin_ref}."},
    "explain.REFUND_UNLINKED": {"fr": "La transaction {ref} est un remboursement/une annulation de {amount} {currency} sans transaction d'origine retrouvée dans la même source.", "en": "Transaction {ref} is a refund/reversal of {amount} {currency} with no original transaction found in the same source."},
    "explain.CURRENCY_MISMATCH": {"fr": "Les références concordent ({ref}) mais les devises diffèrent : {currency_a} contre {currency_b}. Aucune comparaison n'est faite avant correction explicite.", "en": "References match ({ref}) but currencies differ: {currency_a} vs {currency_b}. No comparison is made before an explicit correction."},
    "explain.DUPLICATE_CANDIDATE": {"fr": "Doublon potentiel ({level}, score {score}) dans la source « {label} » : {ref}.", "en": "Possible duplicate ({level}, score {score}) in source \"{label}\": {ref}."},
    # ---------- Actions suggérées ----------
    "action.MISSING_PROVIDER": {"fr": "Vérifier le statut, le délai de règlement et le compte source.", "en": "Check the status, the settlement delay and the source account."},
    "action.MISSING_INTERNAL": {"fr": "Vérifier la vente, l'import et la période.", "en": "Check the sale, the import and the period."},
    "action.AMOUNT_MISMATCH": {"fr": "Comparer frais, commission, remboursement et saisie.", "en": "Compare fees, commission, refund and data entry."},
    "action.DATE_MISMATCH": {"fr": "Contrôler le fuseau horaire, l'heure de règlement et le cut-off.", "en": "Check the time zone, the settlement time and the cut-off."},
    "action.STATUS_MISMATCH": {"fr": "Rafraîchir la source puis confirmer le statut.", "en": "Refresh the source then confirm the status."},
    "action.FEE_VARIANCE": {"fr": "Appliquer la règle de frais documentée.", "en": "Apply the documented fee rule."},
    "action.REFUND_OR_REVERSAL": {"fr": "Relier les mouvements et vérifier la référence d'origine.", "en": "Link the movements and check the original reference."},
    "action.CURRENCY_MISMATCH": {"fr": "Ne pas comparer avant correction explicite de la devise.", "en": "Do not compare before explicitly correcting the currency."},
    "action.DUPLICATE_CANDIDATE": {"fr": "Comparer les détails avant de conserver ou d'exclure.", "en": "Compare the details before keeping or excluding."},
    # ---------- Libellés d'énumérations ----------
    **{f"enum.anomaly.{k}": {"fr": fr, "en": en} for k, (fr, en) in {
        "MISSING_INTERNAL": ("Absent de la source interne", "Missing from internal source"),
        "MISSING_PROVIDER": ("Absent du relevé opérateur", "Missing from provider statement"),
        "AMOUNT_MISMATCH": ("Montant différent", "Amount mismatch"),
        "DATE_MISMATCH": ("Date hors fenêtre", "Date outside window"),
        "STATUS_MISMATCH": ("Statut différent", "Status mismatch"),
        "DUPLICATE_CANDIDATE": ("Doublon potentiel", "Possible duplicate"),
        "FEE_VARIANCE": ("Frais / commission", "Fee / commission"),
        "REFUND_OR_REVERSAL": ("Remboursement / annulation", "Refund / reversal"),
        "CURRENCY_MISMATCH": ("Devise incohérente", "Currency mismatch"),
    }.items()},
    **{f"enum.type.{k}": {"fr": fr, "en": en} for k, (fr, en) in {
        "CREDIT": ("Crédit", "Credit"), "DEBIT": ("Débit", "Debit"), "REVERSAL": ("Annulation", "Reversal"),
        "REFUND": ("Remboursement", "Refund"), "FEE": ("Frais", "Fee"), "ADJUSTMENT": ("Ajustement", "Adjustment"),
    }.items()},
    **{f"enum.status.{k}": {"fr": fr, "en": en} for k, (fr, en) in {
        "SUCCESS": ("Réussi", "Success"), "PENDING": ("En attente", "Pending"),
        "FAILED": ("Échoué", "Failed"), "REVERSED": ("Annulé", "Reversed"),
    }.items()},
    **{f"enum.severity.{k}": {"fr": fr, "en": en} for k, (fr, en) in {
        "low": ("Faible", "Low"), "medium": ("Moyenne", "Medium"), "high": ("Élevée", "High")}.items()},
    **{f"enum.astatus.{k}": {"fr": fr, "en": en} for k, (fr, en) in {
        "open": ("Ouverte", "Open"), "in_review": ("En revue", "In review"), "resolved": ("Résolue", "Resolved")}.items()},
    **{f"enum.decision.{k}": {"fr": fr, "en": en} for k, (fr, en) in {
        "proposed": ("Proposée", "Proposed"), "confirmed": ("Confirmée", "Confirmed"), "rejected": ("Rejetée", "Rejected"),
        "to_review": ("À examiner", "To review"), "confirmed_duplicate": ("Doublon confirmé", "Confirmed duplicate"),
        "distinct": ("Transactions distinctes", "Distinct transactions")}.items()},
    **{f"enum.level.{k}": {"fr": fr, "en": en} for k, (fr, en) in {
        "strong": ("fort", "strong"), "probable": ("probable", "probable"), "review": ("à revoir", "to review")}.items()},
    **{f"enum.role.{k}": {"fr": fr, "en": en} for k, (fr, en) in {
        "owner": ("Propriétaire", "Owner"), "accountant": ("Comptable", "Accountant"),
        "clerk": ("Opérateur de saisie", "Data entry clerk"), "auditor": ("Auditeur", "Auditor")}.items()},
    **{f"enum.import.{k}": {"fr": fr, "en": en} for k, (fr, en) in {
        "uploaded": ("Téléversé", "Uploaded"), "queued": ("En file", "Queued"), "processing": ("En cours", "Processing"),
        "completed": ("Terminé", "Completed"), "partial": ("Partiel", "Partial"), "failed": ("Échoué", "Failed"),
        "cancelled": ("Annulé", "Cancelled")}.items()},
    # ---------- Rapports / exports ----------
    "rep.title.reconciliation_summary": {"fr": "Résumé de rapprochement", "en": "Reconciliation summary"},
    "rep.title.unmatched": {"fr": "Transactions non rapprochées", "en": "Unmatched transactions"},
    "rep.title.duplicates": {"fr": "Doublons", "en": "Duplicates"},
    "rep.title.amount_variances": {"fr": "Écarts de montants et de frais", "en": "Amount and fee variances"},
    "rep.title.import_report": {"fr": "Rapport d'import", "en": "Import report"},
    "rep.title.audit_log": {"fr": "Journal d'audit", "en": "Audit log"},
    "rep.title.transactions": {"fr": "Transactions", "en": "Transactions"},
    "rep.period": {"fr": "Période", "en": "Period"},
    "rep.generated_at": {"fr": "Généré le", "en": "Generated on"},
    "rep.filters": {"fr": "Filtres appliqués", "en": "Applied filters"},
    "rep.currency": {"fr": "Devise", "en": "Currency"},
    "rep.limits": {"fr": "Limites connues", "en": "Known limits"},
    "rep.limits_text": {"fr": "Les doublons et écarts sont des signaux à examiner, pas des preuves de fraude. Les montants de devises différentes ne sont jamais additionnés.", "en": "Duplicates and gaps are signals to review, not proof of fraud. Amounts in different currencies are never added together."},
    "rep.all": {"fr": "Tous", "en": "All"},
    "rep.none": {"fr": "Aucun", "en": "None"},
    "rep.page": {"fr": "Page", "en": "Page"},
    "rep.truncated": {"fr": "Export tronqué à {n} lignes (limite du PDF). Utilisez CSV ou XLSX pour l'intégralité.", "en": "Export truncated to {n} rows (PDF limit). Use CSV or XLSX for the full data."},
    "rep.reconciliation": {"fr": "Rapprochement", "en": "Reconciliation"},
    "rep.sources": {"fr": "Sources", "en": "Sources"},
    "rep.eligible": {"fr": "Transactions éligibles", "en": "Eligible transactions"},
    "rep.matched": {"fr": "Rapprochées", "en": "Matched"},
    "rep.unmatched": {"fr": "Non rapprochées", "en": "Unmatched"},
    "rep.rate": {"fr": "Taux de rapprochement (%)", "en": "Reconciliation rate (%)"},
    "rep.anomalies": {"fr": "Anomalies", "en": "Anomalies"},
    "rep.unmatched_value": {"fr": "Valeur non rapprochée", "en": "Unmatched value"},
    "rep.result": {"fr": "Résultat global", "en": "Overall result"},
    "rep.result.ok": {"fr": "Aucun écart ouvert", "en": "No open gap"},
    "rep.result.todo": {"fr": "Écarts à traiter", "en": "Gaps to handle"},
    "col.reference": {"fr": "Référence", "en": "Reference"},
    "col.date": {"fr": "Date (UTC)", "en": "Date (UTC)"},
    "col.amount": {"fr": "Montant", "en": "Amount"},
    "col.currency": {"fr": "Devise", "en": "Currency"},
    "col.source": {"fr": "Source", "en": "Source"},
    "col.type": {"fr": "Type", "en": "Type"},
    "col.status": {"fr": "Statut", "en": "Status"},
    "col.fee": {"fr": "Frais", "en": "Fee"},
    "col.reason": {"fr": "Raison", "en": "Reason"},
    "col.treatment": {"fr": "Traitement", "en": "Handling"},
    "col.count": {"fr": "Nombre", "en": "Count"},
    "col.value": {"fr": "Valeur", "en": "Value"},
    "col.category": {"fr": "Catégorie", "en": "Category"},
    "col.score": {"fr": "Score", "en": "Score"},
    "col.level": {"fr": "Niveau", "en": "Level"},
    "col.common": {"fr": "Attributs communs", "en": "Common attributes"},
    "col.differing": {"fr": "Attributs différents", "en": "Differing attributes"},
    "col.decision": {"fr": "Décision", "en": "Decision"},
    "col.decided_by": {"fr": "Décidé par", "en": "Decided by"},
    "col.ref_a": {"fr": "Référence A", "en": "Reference A"},
    "col.ref_b": {"fr": "Référence B", "en": "Reference B"},
    "col.amount_a": {"fr": "Montant A", "en": "Amount A"},
    "col.amount_b": {"fr": "Montant B", "en": "Amount B"},
    "col.known_fee": {"fr": "Frais connus", "en": "Known fees"},
    "col.gross_gap": {"fr": "Écart brut", "en": "Gross gap"},
    "col.net_gap": {"fr": "Écart net estimé", "en": "Estimated net gap"},
    "col.rule": {"fr": "Règle appliquée", "en": "Applied rule"},
    "col.explanation": {"fr": "Explication", "en": "Explanation"},
    "col.file": {"fr": "Fichier", "en": "File"},
    "col.template": {"fr": "Modèle de mapping", "en": "Mapping template"},
    "col.rows": {"fr": "Lignes", "en": "Rows"},
    "col.imported": {"fr": "Importées", "en": "Imported"},
    "col.rejected": {"fr": "Rejetées", "en": "Rejected"},
    "col.duplicates": {"fr": "Doublons exacts", "en": "Exact duplicates"},
    "col.warnings": {"fr": "Avertissements", "en": "Warnings"},
    "col.duration": {"fr": "Durée (ms)", "en": "Duration (ms)"},
    "col.row": {"fr": "Ligne", "en": "Row"},
    "col.error": {"fr": "Erreur", "en": "Error"},
    "col.actor": {"fr": "Acteur", "en": "Actor"},
    "col.action": {"fr": "Action", "en": "Action"},
    "col.resource": {"fr": "Ressource", "en": "Resource"},
    "col.result": {"fr": "Résultat", "en": "Result"},
    "col.details": {"fr": "Détails", "en": "Details"},
    "col.counterparty": {"fr": "Contrepartie", "en": "Counterparty"},
    "col.severity": {"fr": "Gravité", "en": "Severity"},
    "col.detected": {"fr": "Détectée le", "en": "Detected on"},
    "col.section_exact": {"fr": "Doublons exacts ignorés à l'import", "en": "Exact duplicates skipped at import"},
    "col.section_candidates": {"fr": "Doublons suspects", "en": "Suspected duplicates"},
    # ---------- Emails ----------
    "mail.reset.subject": {"fr": "PayTrack — réinitialisation du mot de passe", "en": "PayTrack — password reset"},
    "mail.reset.body": {"fr": "Bonjour,\n\nPour choisir un nouveau mot de passe, ouvrez ce lien (valable {minutes} minutes) :\n{link}\n\nSi vous n'êtes pas à l'origine de cette demande, ignorez ce message.", "en": "Hello,\n\nTo choose a new password, open this link (valid for {minutes} minutes):\n{link}\n\nIf you did not request this, ignore this message."},
    "mail.invite.subject": {"fr": "PayTrack — invitation à rejoindre {org}", "en": "PayTrack — invitation to join {org}"},
    "mail.invite.body": {"fr": "Bonjour,\n\nVous êtes invité(e) à rejoindre « {org} » sur PayTrack avec le rôle {role}.\nActivez votre compte via ce lien (valable {hours} h) :\n{link}", "en": "Hello,\n\nYou are invited to join \"{org}\" on PayTrack as {role}.\nActivate your account with this link (valid for {hours} h):\n{link}"},
    "mail.alert.subject": {"fr": "PayTrack — {count} anomalie(s) de gravité élevée", "en": "PayTrack — {count} high-severity anomaly(ies)"},
    "mail.alert.body": {"fr": "Le rapprochement « {name} » est terminé avec {count} anomalie(s) de gravité élevée.\nOuvrez-le : {link}", "en": "Reconciliation \"{name}\" completed with {count} high-severity anomaly(ies).\nOpen it: {link}"},
}


def normalize_lang(value: str | None) -> str:
    """Extrait fr|en depuis un en-tête Accept-Language ou une valeur directe."""
    if not value:
        return DEFAULT
    for part in value.split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in SUPPORTED:
            return code
    return DEFAULT


def t(key: str, lang: str = DEFAULT, **params) -> str:
    entry = M.get(key)
    if entry is None:
        return key
    text = entry.get(lang) or entry.get(DEFAULT) or key
    if params:
        try:
            return text.format(**params)
        except (KeyError, IndexError):
            return text
    return text
