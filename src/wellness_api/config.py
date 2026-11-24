from functools import lru_cache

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

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def psycopg_dsn(self) -> str:
        url = self.database_url
        for prefix in ("postgresql+asyncpg://", "postgres+asyncpg://"):
            if url.startswith(prefix):
                return "postgresql://" + url[len(prefix) :]
        return url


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
