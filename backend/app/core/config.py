from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
_ENV_FILE = _PROJECT_ENV_FILE if _PROJECT_ENV_FILE.is_file() else ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_ENV_FILE, extra="ignore")
    app_name: str = "Astra AI"
    app_env: str = "development"
    debug: bool = False
    secret_key: str = "replace-with-a-long-random-secret"
    access_token_expire_minutes: int = 30
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/astra_ai"
    google_api_key: str | None = None
    llm_provider: str = "gemini"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:4b"
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: str | None = None
    google_oauth_redirect_uri: str | None = None
    integration_encryption_key: str | None = None
    gmail_send_enabled: bool = False
    browserbase_enabled: bool = False
    browserbase_api_key: str | None = None
    browserbase_project_id: str | None = None
    frontend_url: str = "http://localhost:3000"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str | None = None
    smtp_use_tls: bool = True
    password_reset_token_minutes: int = 30
    gemini_model: str = "gemini-3.5-flash-lite"
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    cors_origins: str = "http://localhost:3000"

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.database_url
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

        if url.startswith("postgresql+asyncpg://"):
            parsed = urlsplit(url)
            query = []
            for key, value in parse_qsl(parsed.query, keep_blank_values=True):
                if key == "channel_binding":
                    continue
                if key == "sslmode":
                    key = "ssl"
                query.append((key, value))
            url = urlunsplit(
                (parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment)
            )
        return url

    @property
    def allowed_origins(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

    @model_validator(mode="after")
    def validate_production(self):
        if self.app_env.lower() == "production":
            if len(self.secret_key) < 32 or self.secret_key == "replace-with-a-long-random-secret":
                raise ValueError("Set a strong SECRET_KEY (at least 32 characters) in production")
            if "*" in self.allowed_origins:
                raise ValueError("Wildcard CORS origins are forbidden in production")
            if not self.sqlalchemy_database_url.startswith("postgresql+asyncpg://"):
                raise ValueError("Production requires PostgreSQL")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

