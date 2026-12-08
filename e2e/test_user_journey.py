"""Parcours utilisateur complet piloté dans un vrai navigateur (Chromium) : inscription -> sources -> imports ->
rapprochement -> écarts -> doublons -> rapport PDF -> bascule FR/EN -> clôture -> utilisateurs -> audit.

Prérequis : API sur :8000 et frontend sur :5173 (voir README). Les captures sont écrites dans docs/screenshots/.
"""
import re
import sys
import tempfile
import uuid
from pathlib import Path

from playwright.sync_api import expect

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from app.sample_data import build_samples  # noqa: E402

SHOTS = ROOT / "docs" / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)


def shot(page, name, full=True):
    page.wait_for_load_state("networkidle")
    page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=full)


def goto(page, base, path):
    page.goto(base + path)
    page.wait_for_load_state("networkidle")


def test_full_user_journey(page, base_url):
    samples = build_samples()
    tmp = Path(tempfile.mkdtemp())
    (tmp / "ventes_internes.csv").write_bytes(samples["internal.csv"])
    (tmp / "releve_operateur.csv").write_bytes(samples["provider.csv"])
    email = f"e2e-{uuid.uuid4().hex[:8]}@example.com"

    # --- 1. Connexion / inscription -------------------------------------------------------------
    goto(page, base_url, "/login")
    expect(page.get_by_role("heading", name="Connexion")).to_be_visible()
    shot(page, "01-connexion")
    page.get_by_role("link", name="Créer un espace entreprise").click()
    page.get_by_label("Entreprise").fill("Boutique Cotonou")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Mot de passe").fill("Passw0rd-long1")
    page.get_by_role("button", name="Créer mon espace").click()
    expect(page.get_by_text("Aucune transaction pour ces filtres.")).to_be_visible()
    shot(page, "02-tableau-de-bord-vide")

    # --- 2. Sources ---------------------------------------------------------------------------
    goto(page, base_url, "/sources")
    for label, typ in (("Ventes internes", "Système interne"), ("Relevé opérateur", "Relevé opérateur")):
        page.get_by_role("button", name="Nouvelle source").click()
        page.get_by_label("Libellé").fill(label)
        page.get_by_label("Type").select_option(label=typ)
        page.get_by_role("button", name="Enregistrer").click()
        expect(page.get_by_role("cell", name=label, exact=True).first).to_be_visible()
    shot(page, "03-sources")

    # --- 3. Import de la source interne --------------------------------------------------------
    goto(page, base_url, "/imports/new")
    page.get_by_label("Source", exact=True).select_option(label="Ventes internes")
    page.get_by_label("Fichier CSV ou XLSX").set_input_files(str(tmp / "ventes_internes.csv"))
    shot(page, "04-import-fichier")
    page.get_by_role("button", name="Analyser le fichier").click()
    expect(page.get_by_text("Correspondance des colonnes")).to_be_visible()
    shot(page, "05-import-mapping")
    page.get_by_role("button", name="Voir l'aperçu").click()
    expect(page.get_by_text(re.compile("Aperçu normalisé"))).to_be_visible()
    shot(page, "06-import-apercu")
    page.get_by_label("Enregistrer ce mapping comme modèle").fill("Ventes internes - CSV")
    page.get_by_role("button", name="Confirmer l'import").click()
    expect(page.get_by_text("Terminé").first).to_be_visible()
    expect(page.get_by_text("Doublons exacts").first).to_be_visible()
    expect(page.get_by_text(re.compile("Modèle : Ventes internes - CSV"))).to_be_visible()  # modèle mémorisé et affiché
    shot(page, "07-import-resultat")

    # --- 4. Import du relevé : date ambiguë détectée puis format choisi ------------------------------
    goto(page, base_url, "/imports/new")
    page.get_by_label("Source", exact=True).select_option(label="Relevé opérateur")
    page.get_by_label("Fichier CSV ou XLSX").set_input_files(str(tmp / "releve_operateur.csv"))
    page.get_by_role("button", name="Analyser le fichier").click()
    expect(page.get_by_text("Correspondance des colonnes")).to_be_visible()
    page.get_by_role("button", name="Voir l'aperçu").click()
    expect(page.get_by_text(re.compile("Date ambiguë").pattern).first).to_be_visible()  # jamais devinée
    shot(page, "08-import-date-ambigue")
    page.get_by_role("button", name="Retour").click()
    page.get_by_label("Format de date").select_option("dmy")
    page.get_by_role("button", name="Actualiser l'aperçu").click()
    page.get_by_role("button", name="Voir l'aperçu").click()
    expect(page.get_by_text(re.compile("Aperçu normalisé"))).to_be_visible()
    expect(page.get_by_text("Date ambiguë")).to_have_count(0)
    page.get_by_role("button", name="Confirmer l'import").click()
    expect(page.get_by_text("Terminé").first).to_be_visible()

    # --- 5. Transactions ----------------------------------------------------------------------
    goto(page, base_url, "/transactions")
    expect(page.get_by_text("Transactions normalisées").first).to_be_visible()
    expect(page.get_by_text(re.compile("Fuseau : Africa/Porto-Novo"))).to_be_visible()
    shot(page, "09-transactions")
    page.get_by_label("Recherche").fill("TXN-1003")
    expect(page.get_by_role("button", name="TXN-1003").first).to_be_visible()
    page.get_by_role("button", name="TXN-1003").first.click()
    expect(page.get_by_text("Détail de la transaction")).to_be_visible()
    shot(page, "10-transaction-detail", full=False)
    page.keyboard.press("Escape")

    # --- 6. Rapprochement ---------------------------------------------------------------------
    goto(page, base_url, "/reconciliations")
    page.get_by_role("button", name="Nouveau rapprochement").click()
    page.get_by_label("Du", exact=True).fill("2026-10-01")
    page.get_by_label("Au", exact=True).fill("2026-10-02")
    page.get_by_label(re.compile("^Source A")).select_option(label="Ventes internes")
    page.get_by_label(re.compile("^Source B")).select_option(label="Relevé opérateur")
    expect(page.get_by_text(re.compile("Volume sur la période : 39 transaction"))).to_be_visible()  # aperçu du volume avant lancement
    page.get_by_role("button", name="Lancer").click()
    expect(page.get_by_text("Taux de rapprochement")).to_be_visible()
    expect(page.get_by_text("80 %")).to_be_visible()
    shot(page, "11-rapprochement")
    page.get_by_role("tab", name=re.compile("Correspondances")).click()
    expect(page.get_by_role("button", name="Confirmer").first).to_be_visible()
    shot(page, "12-correspondances")

    # --- 7. Écarts ----------------------------------------------------------------------------
    page.get_by_role("tab", name=re.compile("^Écarts")).click()
    shot(page, "13-ecarts-du-rapprochement")
    goto(page, base_url, "/anomalies")
    expect(page.get_by_role("link", name="Montant différent").first).to_be_visible()
    shot(page, "14-ecarts")
    page.get_by_role("link", name="Montant différent").first.click()
    expect(page.get_by_text("Pourquoi cet écart ?")).to_be_visible()
    expect(page.get_by_text("Aucun frais documenté")).to_be_visible()
    shot(page, "15-ecart-detail")
    page.get_by_label("Commentaire").fill("Vérifié avec l'opérateur Mobile Money.")
    page.get_by_role("button", name="Commenter").click()
    expect(page.get_by_text("Vérifié avec l'opérateur Mobile Money.")).to_be_visible()
    page.get_by_role("button", name="Marquer comme résolu").click()
    expect(page.get_by_text("Résolue").first).to_be_visible()

    # --- 8. Doublons --------------------------------------------------------------------------
    goto(page, base_url, "/duplicates")
    expect(page.get_by_text("Attributs communs").first).to_be_visible()
    shot(page, "16-doublons")

    # --- 9. Tableau de bord + bascule de langue --------------------------------------------------
    goto(page, base_url, "/")
    expect(page.get_by_text("Taux de rapprochement")).to_be_visible()
    shot(page, "17-tableau-de-bord")
    page.locator("button[aria-pressed]", has_text="EN").click()
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()
    expect(page.get_by_text("Reconciliation rate")).to_be_visible()
    shot(page, "18-dashboard-en")
    goto(page, base_url, "/anomalies")
    expect(page.get_by_role("link", name="Amount mismatch").first).to_be_visible()
    shot(page, "19-gaps-en")
    page.get_by_role("link", name="Amount mismatch").first.click()
    expect(page.get_by_text("Why this gap?")).to_be_visible()
    expect(page.get_by_text("References match")).to_be_visible()  # texte d'explication produit par le serveur en anglais
    shot(page, "20-gap-detail-en")
    page.locator("button[aria-pressed]", has_text="FR").click()
    expect(page.get_by_text("Pourquoi cet écart ?")).to_be_visible()

    # --- 10. Rapport PDF ------------------------------------------------------------------------
    goto(page, base_url, "/reports")
    page.get_by_role("button", name="Générer").click()
    expect(page.get_by_text("Prêt").first).to_be_visible()
    shot(page, "21-rapports")
    with page.expect_download() as dl:
        page.get_by_role("button", name="Télécharger").first.click()
    path = Path(dl.value.path())
    assert path.read_bytes().startswith(b"%PDF")
    (ROOT / "docs" / "exemple_rapport_resume_rapprochement.pdf").write_bytes(path.read_bytes())

    # --- 11. Clôture de période --------------------------------------------------------------------
    goto(page, base_url, "/reconciliations")
    page.get_by_role("link", name=re.compile("Ventes internes")).first.click()
    page.get_by_role("tab", name="Clôture").click()
    page.get_by_role("button", name="Clôturer la période").click()
    page.get_by_label(re.compile("Je confirme clôturer")).check()
    page.get_by_label("Notes de clôture").fill("Clôture avec réserves : écarts en cours de traitement avec l'opérateur.")
    shot(page, "22-cloture", full=False)
    page.get_by_role("dialog").get_by_role("button", name="Clôturer la période").click()
    expect(page.get_by_text("Période clôturée : lecture seule.")).to_be_visible()
    shot(page, "23-cloture-resultat")

    # --- 12. Utilisateurs, paramètres, audit ----------------------------------------------------------
    goto(page, base_url, "/users")
    page.get_by_label("Email").fill("comptable@example.com")
    page.locator("#ir").select_option(label="Comptable")
    page.get_by_role("button", name="Envoyer l'invitation").click()
    expect(page.get_by_text("comptable@example.com").first).to_be_visible()
    shot(page, "24-utilisateurs")
    goto(page, base_url, "/settings")
    expect(page.get_by_role("heading", name="Règles de rapprochement")).to_be_visible()
    shot(page, "25-parametres")
    goto(page, base_url, "/audit")
    expect(page.get_by_text("Période clôturée").first).to_be_visible()
    shot(page, "26-audit")
    goto(page, base_url, "/imports")
    shot(page, "27-imports")
