import logging
import smtplib
import ssl
from email.message import EmailMessage

from .config import settings

log = logging.getLogger("market-edge.mail")


def configured() -> bool:
    return bool(settings.smtp_host and settings.smtp_from)


def send(to: str, subject: str, body: str):
    """Send over SMTP with STARTTLS. Failures are logged without the message, which holds a token."""
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.smtp_from, to, subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        log.error("email could not be sent: %s", type(error).__name__)
