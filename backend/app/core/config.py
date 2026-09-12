from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://veritas:changeme@localhost:5432/veritas"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret_key: str = "dev-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    seed_admin_email: str = "admin@example.com"
    seed_admin_password: str = "changeme"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = ""
    ollama_prompt_version: str = "v1"

    embedding_model: str = "all-MiniLM-L6-v2"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    data_cutoff_enforcement: str = "strict"

    cors_allow_origins: list[str] = ["http://localhost:5173"]

    def require_production_secrets(self) -> None:
        if self.app_env != "production":
            return
        if self.jwt_secret_key == "dev-secret-key-change-in-production":
            raise RuntimeError("JWT_SECRET_KEY must be overridden in production")
        if self.seed_admin_password == "changeme":
            raise RuntimeError("SEED_ADMIN_PASSWORD must be overridden in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
