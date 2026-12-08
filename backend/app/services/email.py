"""Envoi d'emails : SMTP si configuré, sinon journalisation (développement) + boîte d'envoi en mémoire pour les tests."""
import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings

log = logging.getLogger("paytrack.mail")
OUTBOX: list[dict] = []


def send_email(to: str, subject: str, body: str) -> None:
    s = get_settings()
    OUTBOX.append({"to": to, "subject": subject, "body": body})
    del OUTBOX[:-200]
    if not s.smtp_host:
        # Mode développement : le contenu (lien) est journalisé, jamais en production sans SMTP.
        log.info("email_not_sent_smtp_unconfigured", extra={"to": to, "subject": subject, "body": body if not s.is_production else "[hidden]"})
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    except Exception:  # noqa: BLE001 - l'échec d'envoi ne doit pas casser la requête
        log.exception("email_send_failed", extra={"to": to})
