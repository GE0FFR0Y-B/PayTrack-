import io
import zipfile

import pytest

from app.core.errors import AppError
from app.integrations import webhooks
from app.security.passwords import hash_password, password_is_strong, verify_password
from app.security.tokens import sign_payload, verify_payload
from app.security.uploads import safe_filename, validate_upload
from app.services.audit import redact
from app.services.csvsafe import safe_cell


def test_argon2id_hash_and_policy():
    h = hash_password("Correct-horse-1")
    assert h.startswith("$argon2id$") and verify_password(h, "Correct-horse-1") and not verify_password(h, "wrong")
    assert password_is_strong("abcdefghi1") and not password_is_strong("short1") and not password_is_strong("onlyletterslong")


def test_signed_tokens_expire_and_resist_tampering():
    tok = sign_payload({"e": "1"}, 60)
    assert verify_payload(tok)["e"] == "1"
    assert verify_payload(tok[:-3] + "AAA") is None
    assert verify_payload(sign_payload({"e": "1"}, -1)) is None


def test_upload_rules():
    assert validate_upload("a.csv", b"a,b\n1,2\n") == "csv"
    for name, data in (("a.exe", b"x"), ("a.csv", b"MZ\x90\x00"), ("a.csv", b"a\x00b"), ("a.xlsx", b"not a zip"), ("a.csv", b"")):
        with pytest.raises(AppError):
            validate_upload(name, data)


def test_xlsx_with_macros_rejected():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<x/>")
        z.writestr("xl/workbook.xml", "<x/>")
        z.writestr("xl/vbaProject.bin", b"macro")
    with pytest.raises(AppError):
        validate_upload("a.xlsx", buf.getvalue())


def test_filename_sanitised():
    assert safe_filename("../../etc/pass<wd>.csv") == "passwd.csv"


def test_csv_formula_injection_neutralised():
    assert safe_cell("=SUM(A1)") == "'=SUM(A1)" and safe_cell("+1") == "'+1" and safe_cell("@x") == "'@x" and safe_cell("normal") == "normal"


def test_audit_redaction():
    out = redact({"password": "x", "nested": {"api_key": "k", "ok": "v"}, "long": "a" * 900})
    assert out["password"] == "[REDACTED]" and out["nested"]["api_key"] == "[REDACTED]" and out["nested"]["ok"] == "v" and len(out["long"]) < 600


def test_webhook_signature_window_and_tamper():
    body, secret = b'{"transactions": []}', "s3cret"
    header = webhooks.sign(secret, body, 1_000_000)
    assert webhooks.verify(secret, body, header, now=1_000_100)
    assert webhooks.verify(secret, body, header, now=1_001_000) is None  # trop ancien
    assert webhooks.verify(secret, b"tampered", header, now=1_000_100) is None
    assert webhooks.verify("other", body, header, now=1_000_100) is None
