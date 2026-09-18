from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-secret-key-change-in-production"
DEV_ADMIN_PASSWORD = "changeme"
MIN_PRODUCTION_SECRET_LENGTH = 32
MIN_PRODUCTION_PASSWORD_LENGTH = 12


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://veritas:changeme@127.0.0.1:5432/veritas"
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_pool_recycle_seconds: int = 1800

    redis_url: str = "redis://127.0.0.1:6379/0"

    jwt_secret_key: str = DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    login_rate_limit_attempts: int = 10
    login_rate_limit_window_seconds: int = 60
    refresh_rate_limit_attempts: int = 30
    refresh_rate_limit_window_seconds: int = 60

    seed_admin_email: str = "admin@example.com"
    seed_admin_password: str = DEV_ADMIN_PASSWORD

    otel_exporter_otlp_endpoint: str = ""
    otel_service_name: str = "veritas-backend"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = ""
    ollama_prompt_version: str = "v1"

    embedding_model: str = "all-MiniLM-L6-v2"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    data_cutoff_enforcement: str = "strict"

    cors_allow_origins: list[str] = ["http://localhost:5173"]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def require_production_secrets(self) -> None:
        if not self.is_production:
            return

        problems: list[str] = []
        if self.jwt_secret_key == DEV_JWT_SECRET:
            problems.append("JWT_SECRET_KEY must be overridden")
        elif len(self.jwt_secret_key) < MIN_PRODUCTION_SECRET_LENGTH:
            problems.append(f"JWT_SECRET_KEY must be at least {MIN_PRODUCTION_SECRET_LENGTH} chars")
        if self.seed_admin_password == DEV_ADMIN_PASSWORD:
            problems.append("SEED_ADMIN_PASSWORD must be overridden")
        elif len(self.seed_admin_password) < MIN_PRODUCTION_PASSWORD_LENGTH:
            problems.append(
                f"SEED_ADMIN_PASSWORD must be at least {MIN_PRODUCTION_PASSWORD_LENGTH} chars"
            )
        if "changeme" in self.database_url:
            problems.append("DATABASE_URL must not use the default password")
        if not urlparse(self.redis_url).password:
            problems.append("REDIS_URL must include a password")

        if problems:
            raise RuntimeError("Insecure production configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
