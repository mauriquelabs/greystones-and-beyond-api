from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_LOCAL_ENVS = frozenset({"local", "test", "ci", "dev", "development"})
_WEAK_JWT_SECRETS = frozenset(
    {
        "",
        "dev-secret-change-me-dev-secret-change",
        "change-me-to-a-long-random-string",
        "ci-secret-ci-secret-ci-secret-ci",
        "test-secret-test-secret-test-secret",
    }
)
# SQLAlchemy passes query params through as asyncpg.connect kwargs. Keep only
# keys that function accepts. sslmode is libpq's name; asyncpg calls it ssl.
_ASYNCPG_QUERY_KEYS = frozenset(
    {
        "ssl",
        "passfile",
        "service",
        "servicefile",
        "direct_tls",
        "target_session_attrs",
        "krbsrvname",
        "gsslib",
        "statement_cache_size",
        "command_timeout",
        "timeout",
        "server_settings",
    }
)


def _asyncpg_database_url(url: str) -> str:
    parts = urlsplit(url)
    scheme = parts.scheme
    if scheme in {"postgres", "postgresql", "postgres+asyncpg"}:
        scheme = "postgresql+asyncpg"
    query: list[tuple[str, str]] = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if key == "sslmode":
            key = "ssl"
        if key in _ASYNCPG_QUERY_KEYS:
            query.append((key, value))
    return urlunsplit((scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://wellness:wellness@localhost:5432/wellness"
    jwt_secret: str = "dev-secret-change-me-dev-secret-change"
    jwt_expire_minutes: int = 60 * 24
    env: str = "local"
    cors_origins: str = "http://localhost:3000"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_from: str = "noreply@thewellnesshubireland.com"
    log_level: str = "INFO"

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        return _asyncpg_database_url(value)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def psycopg_dsn(self) -> str:
        parts = urlsplit(self.database_url)
        query = [
            ("sslmode", value) if key == "ssl" else (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
        ]
        return urlunsplit(
            ("postgresql", parts.netloc, parts.path, urlencode(query), parts.fragment)
        )


def validate_settings(settings: Settings) -> None:
    if settings.env.lower() in _LOCAL_ENVS:
        return
    if len(settings.jwt_secret) < 32 or settings.jwt_secret in _WEAK_JWT_SECRETS:
        raise RuntimeError(
            "JWT_SECRET must be a strong secret (at least 32 characters) when ENV is not local/test"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    validate_settings(settings)
    return settings
