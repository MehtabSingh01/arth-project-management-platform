"""Email sending with pluggable backends.

EMAIL_BACKEND=console  log the message (default; safe for local runs)
EMAIL_BACKEND=smtp     deliver through SMTP_HOST:SMTP_PORT (Mailpit in docker compose)
EMAIL_BACKEND=memory   keep in `outbox` (tests)

Callers never send inline: use app.core.background.run(send_email, ...) so a slow
or failing mail server cannot delay or break an API request.
"""
import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger("app.email")
outbox: list[dict] = []


def send_email(to: str, subject: str, body: str) -> None:
    backend = settings.EMAIL_BACKEND
    if backend == "memory":
        outbox.append({"to": to, "subject": subject, "body": body})
        return
    if backend == "console":
        logger.info("EMAIL to=%s subject=%r\n%s", to, subject, body)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.EMAIL_FROM, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
            if settings.SMTP_STARTTLS:
                smtp.starttls()
            if settings.SMTP_USER:
                smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            smtp.send_message(msg)
        logger.info("Email sent to=%s subject=%r", to, subject)
    except Exception:  # never propagate: notifications are best-effort
        logger.exception("Failed to send email to=%s", to)
