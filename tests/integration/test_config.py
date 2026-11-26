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


def test_non_local_env_rejects_secret_shorter_than_32_characters() -> None:
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        validate_settings(Settings(env="staging", jwt_secret="s" * 31))


def test_non_local_env_accepts_a_32_character_secret() -> None:
    validate_settings(Settings(env="staging", jwt_secret="s" * 32))


def test_local_asyncpg_url_is_unchanged() -> None:
    url = "postgresql+asyncpg://wellness:wellness@localhost:5432/wellness"
    settings = Settings(env="local", database_url=url)
    assert settings.database_url == url
    assert settings.psycopg_dsn == "postgresql://wellness:wellness@localhost:5432/wellness"


def test_fly_postgres_url_is_rewritten_for_asyncpg_and_psycopg() -> None:
    settings = Settings(
        env="local",
        database_url=(
            "postgres://user:p%40ss@db.internal:5432/wellness"
            "?sslmode=require&channel_binding=require"
        ),
    )
    assert (
        settings.database_url
        == "postgresql+asyncpg://user:p%40ss@db.internal:5432/wellness?ssl=require"
    )
    assert settings.psycopg_dsn == (
        "postgresql://user:p%40ss@db.internal:5432/wellness?sslmode=require"
    )


def test_sslmode_disable_is_preserved_for_both_drivers() -> None:
    settings = Settings(
        env="local",
        database_url="postgresql://wellness:wellness@localhost:5432/wellness?sslmode=disable",
    )
    assert (
        settings.database_url
        == "postgresql+asyncpg://wellness:wellness@localhost:5432/wellness?ssl=disable"
    )
    assert settings.psycopg_dsn == (
        "postgresql://wellness:wellness@localhost:5432/wellness?sslmode=disable"
    )
