import io
import zipfile

from openpyxl import Workbook

from tests.conftest import load_samples, make_sources, run_import, upload

BASIC = b"ref,date,amount,cur,type,status\nT1,2026-10-01 10:00:00,1000,XOF,vente,reussi\nT2,2026-10-01 11:00:00,2000,XOF,vente,reussi\n"
OPTS = {"mapping": {"external_id": "ref", "occurred_at": "date", "amount": "amount", "currency": "cur", "type": "type", "status": "status"}, "date_format": "iso"}


def test_upload_returns_preview_with_suggested_mapping(owner):
    a, _ = make_sources(owner)
    r = upload(owner, a, "x.csv", BASIC)
    body = r.json()
    assert r.status_code == 201 and body["preview"]["headers"][0] == "ref" and body["preview"]["total_rows"] == 2
    assert body["preview"]["suggested_mapping"]["amount"] == "amount" and body["import"]["status"] == "uploaded"
    assert body["preview"]["delimiter"] == ","


def test_confirm_requires_complete_mapping(owner):
    a, _ = make_sources(owner)
    imp = upload(owner, a, "x.csv", BASIC).json()["import"]
    r = owner.post(f"/imports/{imp['id']}/confirm", json={"options": {"mapping": {"amount": "amount"}}})
    assert r.status_code == 400 and r.json()["error"]["code"] == "IMPORT_MAPPING_INCOMPLETE" and "occurred_at" in r.json()["error"]["details"]["missing"]


def test_full_import_and_transactions_listing(owner):
    a, _ = make_sources(owner)
    imp = run_import(owner, a, "x.csv", BASIC, OPTS)
    assert imp["status"] == "completed" and imp["counts"]["imported"] == 2 and imp["duration_ms"] is not None
    tx = owner.get("/transactions", params={"q": "T1"}).json()
    assert tx["total"] == 1 and tx["items"][0]["amount"] == "1000" and tx["items"][0]["status"] == "SUCCESS"


def test_same_file_cannot_be_imported_twice_unless_forced(owner):
    a, _ = make_sources(owner)
    run_import(owner, a, "x.csv", BASIC, OPTS)
    r = upload(owner, a, "x.csv", BASIC)
    assert r.status_code == 409 and r.json()["error"]["code"] == "IMPORT_DUPLICATE_FILE"
    forced = run_import(owner, a, "x.csv", BASIC, OPTS, force="true")
    assert forced["counts"]["imported"] == 0 and forced["counts"]["duplicates_exact"] == 2  # idempotence au niveau des lignes
    assert owner.get("/transactions").json()["total"] == 2


def test_reimport_of_overlapping_file_only_adds_new_rows(owner):
    a, _ = make_sources(owner)
    run_import(owner, a, "x.csv", BASIC, OPTS)
    more = BASIC + b"T3,2026-10-01 12:00:00,3000,XOF,vente,reussi\n"
    imp = run_import(owner, a, "y.csv", more, OPTS)
    assert imp["counts"]["imported"] == 1 and imp["counts"]["duplicates_exact"] == 2
    rows = owner.get(f"/imports/{imp['id']}/rows", params={"status": "duplicate_exact"}).json()
    assert rows["total"] == 2 and "T1" in rows["items"][0]["message"]
    assert owner.get("/duplicates/exact").json()["total"] == 2


def test_partial_import_rejects_bad_rows_with_localised_reasons(owner):
    a, _ = make_sources(owner)
    data = BASIC + b"T3,pas-une-date,500,XOF,vente,reussi\nT4,2026-10-01 12:00:00,abc,XOF,vente,reussi\nT5,2026-10-01 12:00:00,100,ZZZ,vente,reussi\nT6,2026-10-01 12:00:00,100,XOF,inconnu,reussi\n"
    imp = run_import(owner, a, "bad.csv", data, OPTS)
    assert imp["status"] == "partial" and imp["counts"]["imported"] == 2 and imp["counts"]["rejected"] == 4
    rows = owner.get(f"/imports/{imp['id']}/rows", params={"status": "error"}).json()["items"]
    assert [r["row_number"] for r in rows] == [4, 5, 6, 7] and "Date illisible" in rows[0]["message"]
    owner.lang = "en"
    assert "Unreadable date" in owner.get(f"/imports/{imp['id']}/rows", params={"status": "error"}).json()["items"][0]["message"]
    csv = owner.get(f"/imports/{imp['id']}/errors.csv")
    assert csv.status_code == 200 and "Unreadable amount" in csv.text


def test_partial_import_can_be_disallowed_by_organisation(owner):
    a, _ = make_sources(owner)
    assert owner.put("/organization", json={"settings": {"import": {"allow_partial": False}}}).status_code == 200
    imp = run_import(owner, a, "bad.csv", BASIC + b"T3,xx,1,XOF,vente,reussi\n", OPTS)
    assert imp["status"] == "failed" and owner.get("/transactions").json()["total"] == 0


def test_ambiguous_date_and_amount_are_flagged_until_format_is_set(owner):
    a, _ = make_sources(owner)
    data = b"ref,date,amount,cur,type,status\nT1,03/04/2026 10:00,\"1,234\",XOF,vente,reussi\n"
    opts = {**OPTS, "date_format": "auto"}
    imp = upload(owner, a, "amb.csv", data).json()
    pv = owner.post(f"/imports/{imp['import']['id']}/preview", json={"options": opts}).json()["preview"]
    codes = pv["rows"][0]["error"]["code"]
    assert codes == "ROW_AMBIGUOUS_DATE" and pv["ambiguities"]
    pv = owner.post(f"/imports/{imp['import']['id']}/preview", json={"options": {**opts, "date_format": "dmy"}}).json()["preview"]
    assert pv["rows"][0]["error"]["code"] == "ROW_AMBIGUOUS_AMOUNT"
    pv = owner.post(f"/imports/{imp['import']['id']}/preview", json={"options": {**opts, "date_format": "dmy", "decimal_separator": ","}}).json()["preview"]
    assert pv["rows"][0]["status"] == "valid" and pv["rows"][0]["normalized"]["amount"] == "1.234"


def test_counterparty_is_masked_everywhere(owner):
    a, _ = make_sources(owner)
    data = b"ref,date,amount,cur,type,status,client\nT1,2026-10-01 10:00:00,1000,XOF,vente,reussi,22997001234\n"
    imp = run_import(owner, a, "m.csv", data, {**OPTS, "mapping": {**OPTS["mapping"], "counterparty": "client"}})
    tx = owner.get("/transactions").json()["items"][0]
    detail = owner.get(f"/transactions/{tx['id']}").json()
    assert tx["counterparty"] == "*******1234" and detail["raw_data"]["client"] == "*******1234" and imp["status"] == "completed"


def test_xlsx_import_with_native_types(owner):
    a, _ = make_sources(owner)
    from datetime import datetime
    wb = Workbook()
    ws = wb.active
    ws.append(["ref", "date", "amount", "cur", "type", "status"])
    ws.append([1001, datetime(2026, 10, 1, 10, 0), 1500.5, "XOF", "vente", "reussi"])
    buf = io.BytesIO()
    wb.save(buf)
    imp = run_import(owner, a, "f.xlsx", buf.getvalue(), {**OPTS, "date_format": "auto"})
    tx = owner.get("/transactions").json()["items"][0]
    assert imp["counts"]["imported"] == 1 and tx["amount"] == "1500.5" and tx["external_id"] == "1001"


def test_dangerous_uploads_rejected(owner):
    a, _ = make_sources(owner)
    assert upload(owner, a, "evil.exe", b"MZ....").status_code == 400
    assert upload(owner, a, "evil.csv", b"MZ\x90\x00\x03").json()["error"]["code"] == "FILE_UNSAFE"
    assert upload(owner, a, "fake.xlsx", b"just text").json()["error"]["code"] == "FILE_UNSAFE"
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<x/>")
        z.writestr("xl/workbook.xml", "<x/>")
        z.writestr("xl/big.xml", b"0" * 5_000_000)
    assert upload(owner, a, "bomb.xlsx", bomb.getvalue()).json()["error"]["code"] == "FILE_UNSAFE"


def test_import_permissions_and_isolation(owner, make_client):
    from tests.conftest import add_member
    auditor = add_member(owner, make_client, "aud@example.com", "auditor")
    a, _ = make_sources(owner)
    assert upload(auditor, a, "x.csv", BASIC).status_code == 403
    imp = run_import(owner, a, "x.csv", BASIC, OPTS)
    assert auditor.get(f"/imports/{imp['id']}").status_code == 200


def test_mapping_template_saved_and_reused(owner):
    a, _ = make_sources(owner)
    imp = upload(owner, a, "x.csv", BASIC).json()["import"]
    assert owner.post(f"/imports/{imp['id']}/confirm", json={"options": OPTS, "save_template_as": "Modèle interne"}).status_code == 202
    tpls = owner.get("/mapping-templates", params={"source_id": a}).json()
    assert tpls[0]["name"] == "Modèle interne"
    again = upload(owner, a, "z.csv", BASIC + b"T9,2026-10-02 10:00:00,1,XOF,vente,reussi\n", template_id=tpls[0]["id"]).json()
    assert again["preview"]["missing_fields"] == [] and again["preview"]["summary"]["valid"] == 3


def test_idempotency_key_replays_same_import(owner):
    a, _ = make_sources(owner)
    h = {"Idempotency-Key": "k-1"}
    r1 = owner.post("/imports", data={"source_id": a}, files={"file": ("x.csv", BASIC, "text/csv")}, headers=h)
    r2 = owner.post("/imports", data={"source_id": a}, files={"file": ("x.csv", BASIC, "text/csv")}, headers=h)
    assert r1.json()["import"]["id"] == r2.json()["import"]["id"] and r2.json().get("idempotent_replay")


def test_sample_datasets_import_with_expected_counts(owner):
    a, b, ia, ib, _ = load_samples(owner)
    assert ia["status"] == "completed" and ib["status"] == "completed"
    assert ia["counts"]["duplicates_exact"] == 1  # TXN-1010 répété à l'identique
    assert ia["counts"]["rejected"] == 0 and ib["counts"]["rejected"] == 0


def test_sample_xlsx_statement_imports_with_native_types(owner):
    """Le relevé Excel d'exemple (dates et nombres natifs) s'importe comme son équivalent CSV."""
    from pathlib import Path
    from app.sample_data import PROVIDER_OPTIONS
    xlsx = Path(__file__).resolve().parents[3] / "sample_data" / "releve_operateur.xlsx"
    if not xlsx.exists():
        import pytest
        pytest.skip("sample_data absent")
    _, b = make_sources(owner)
    opts = {**PROVIDER_OPTIONS, "date_format": "auto", "decimal_separator": "auto"}
    imp = run_import(owner, b, "releve_operateur.xlsx", xlsx.read_bytes(), opts)
    assert imp["status"] == "completed" and imp["counts"]["imported"] == 37 and imp["counts"]["rejected"] == 0
