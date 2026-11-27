from __future__ import annotations

from email.message import EmailMessage

import pytest

from wellness_api.config import get_settings
from wellness_api.modules.communications import tasks


class _FakeSMTP:
    def __init__(self, host: str, port: int, timeout: float | None = None) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.message: EmailMessage | None = None

    def __enter__(self) -> _FakeSMTP:
        return self

    def __exit__(self, *_args: object) -> bool:
        return False

    def send_message(self, message: EmailMessage) -> None:
        self.message = message


def _capture_smtp(monkeypatch: pytest.MonkeyPatch) -> list[_FakeSMTP]:
    opened: list[_FakeSMTP] = []

    def open_smtp(host: str, port: int, timeout: float | None = None) -> _FakeSMTP:
        client = _FakeSMTP(host, port, timeout)
        opened.append(client)
        return client

    settings = get_settings().model_copy(
        update={
            "smtp_host": "mail.internal",
            "smtp_port": 2525,
            "smtp_from": "desk@thewellnesshubireland.com",
        }
    )
    monkeypatch.setattr(tasks, "get_settings", lambda: settings)
    monkeypatch.setattr(tasks.smtplib, "SMTP", open_smtp)
    return opened


def test_registration_confirmation_is_addressed_to_the_guest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opened = _capture_smtp(monkeypatch)
    tasks.send_registration_confirmation(
        "guest@example.com",
        "Aoife",
        "Dawn Swim",
        "reg-1",
    )

    assert len(opened) == 1
    smtp = opened[0]
    assert smtp.host == "mail.internal"
    assert smtp.port == 2525
    assert smtp.timeout == 10
    message = smtp.message
    assert message is not None
    assert message["From"] == "desk@thewellnesshubireland.com"
    assert message["To"] == "guest@example.com"
    assert message["Subject"] == "Registration received: Dawn Swim"
    body = message.get_content()
    assert "Hello Aoife," in body
    assert "reg-1" in body
    assert "Dawn Swim" in body


def test_enquiry_notification_is_addressed_to_the_hub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opened = _capture_smtp(monkeypatch)
    tasks.send_enquiry_notification(
        "enq-1",
        "aoife@example.com",
        "experience",
        "Aoife",
    )

    assert len(opened) == 1
    message = opened[0].message
    assert message is not None
    assert message["From"] == "desk@thewellnesshubireland.com"
    assert message["To"] == "desk@thewellnesshubireland.com"
    assert message["Subject"] == "New enquiry (experience) from Aoife"
    body = message.get_content()
    assert "enq-1" in body
    assert "Aoife" in body
    assert "aoife@example.com" in body
    assert "experience" in body
