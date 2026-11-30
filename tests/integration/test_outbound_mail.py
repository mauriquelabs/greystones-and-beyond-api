from __future__ import annotations

import pytest

from wellness_api.config import get_settings
from wellness_api.modules.communications.tasks import send_registration_confirmation


def test_registration_mail_raises_when_smtp_is_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opened: list[tuple[str, int, int]] = []

    class RefusedSMTP:
        def __init__(self, host: str, port: int, timeout: int = 10) -> None:
            opened.append((host, port, timeout))
            raise OSError("connection refused")

        def __enter__(self) -> RefusedSMTP:
            return self

        def __exit__(self, *_args: object) -> bool:
            return False

    monkeypatch.setattr(
        "wellness_api.modules.communications.tasks.smtplib.SMTP",
        RefusedSMTP,
    )

    with pytest.raises(OSError, match="connection refused"):
        send_registration_confirmation(
            "guest@example.com",
            "Aoife",
            "Dawn Swim",
            "reg-1",
        )

    settings = get_settings()
    assert opened == [(settings.smtp_host, settings.smtp_port, 10)]
