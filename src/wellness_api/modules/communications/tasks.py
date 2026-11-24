from __future__ import annotations

import smtplib
from email.message import EmailMessage

import structlog
from procrastinate import App
from procrastinate.psycopg_connector import PsycopgConnector

from wellness_api.config import get_settings
from wellness_api.shared.logging import configure_logging

configure_logging()
settings = get_settings()
procrastinate_app = App(
    connector=PsycopgConnector(conninfo=settings.psycopg_dsn),
    import_paths=["wellness_api.modules.communications.tasks"],
)
logger = structlog.get_logger(__name__)


def _send(to_address: str, subject: str, body: str) -> None:
    current = get_settings()
    message = EmailMessage()
    message["From"] = current.smtp_from
    message["To"] = to_address
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP(current.smtp_host, current.smtp_port, timeout=10) as smtp:
        smtp.send_message(message)
    logger.info("email_sent", to=to_address, subject=subject)


@procrastinate_app.task(name="send_registration_confirmation")
def send_registration_confirmation(
    email: str,
    name: str,
    event_title: str,
    registration_id: str,
) -> None:
    _send(
        email,
        f"Registration received: {event_title}",
        (f"Hello {name},\n\nWe have your registration ({registration_id}) for {event_title}.\n"),
    )


@procrastinate_app.task(name="send_enquiry_notification")
def send_enquiry_notification(
    enquiry_id: str,
    email: str,
    topic: str,
    name: str,
) -> None:
    current = get_settings()
    _send(
        current.smtp_from,
        f"New enquiry ({topic}) from {name}",
        f"Enquiry {enquiry_id} from {name} <{email}> about {topic}.\n",
    )
