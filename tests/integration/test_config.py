from __future__ import annotations

import pytest

from wellness_api.config import Settings, validate_settings


def test_local_env_allows_default_jwt_secret() -> None:
    validate_settings(Settings(env="local", jwt_secret="dev-secret-change-me-dev-secret-change"))


def test_non_local_env_rejects_weak_jwt_secret() -> None:
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        validate_settings(
            Settings(env="production", jwt_secret="dev-secret-change-me-dev-secret-change")
        )


def test_non_local_env_accepts_strong_jwt_secret() -> None:
    validate_settings(
        Settings(env="production", jwt_secret="a" * 32 + "-strong-enough-for-prod-use")
    )
