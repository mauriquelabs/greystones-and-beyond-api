from __future__ import annotations

from uuid import uuid4

import pytest

from wellness_api.shared.errors import ConflictError
from wellness_api.shared.idempotency import IdempotencyKey, replay_or_conflict


def test_replay_rejects_a_stored_body_that_is_not_an_object() -> None:
    stored = IdempotencyKey(
        key=uuid4(),
        route="/v1/events/00000000-0000-0000-0000-000000000001/registrations",
        request_hash="digest",
        response_status=201,
        response_body={"data": {"id": "1"}},
    )
    stored.response_body = ["data"]

    with pytest.raises(ConflictError, match="Stored idempotency response is invalid"):
        replay_or_conflict(
            stored,
            route=stored.route,
            request_hash=stored.request_hash,
        )
