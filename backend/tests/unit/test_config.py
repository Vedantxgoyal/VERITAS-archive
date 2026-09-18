import pytest

from app.core.config import Settings

STRONG_SECRET = "s" * 40
STRONG_PASSWORD = "a-long-admin-password"
STRONG_DATABASE_URL = "postgresql+psycopg://veritas:s3cure-pw@db:5432/veritas"


def _production(**overrides: str) -> Settings:
    values = {
        "app_env": "production",
        "jwt_secret_key": STRONG_SECRET,
        "seed_admin_password": STRONG_PASSWORD,
        "database_url": STRONG_DATABASE_URL,
        "redis_url": "redis://:s3cret-redis@redis:6379/0",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_development_accepts_default_secrets() -> None:
    Settings(_env_file=None, app_env="development").require_production_secrets()


def test_production_accepts_strong_configuration() -> None:
    _production().require_production_secrets()


@pytest.mark.parametrize(
    ("override", "expected"),
    [
        ({"jwt_secret_key": "dev-secret-key-change-in-production"}, "JWT_SECRET_KEY"),
        ({"jwt_secret_key": "too-short"}, "JWT_SECRET_KEY"),
        ({"seed_admin_password": "changeme"}, "SEED_ADMIN_PASSWORD"),
        ({"seed_admin_password": "short"}, "SEED_ADMIN_PASSWORD"),
        ({"database_url": "postgresql+psycopg://veritas:changeme@db/veritas"}, "DATABASE_URL"),
    ],
)
def test_production_rejects_insecure_values(override: dict[str, str], expected: str) -> None:
    with pytest.raises(RuntimeError, match=expected):
        _production(**override).require_production_secrets()


def test_production_reports_every_problem_at_once() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        jwt_secret_key="dev-secret-key-change-in-production",
        seed_admin_password="changeme",
        database_url="postgresql+psycopg://veritas:changeme@db:5432/veritas",
        redis_url="redis://redis:6379/0",
    )

    with pytest.raises(RuntimeError) as error:
        settings.require_production_secrets()

    message = str(error.value)
    assert "JWT_SECRET_KEY" in message
    assert "SEED_ADMIN_PASSWORD" in message
    assert "DATABASE_URL" in message
    assert "REDIS_URL" in message


def test_production_requires_a_redis_password() -> None:
    with pytest.raises(RuntimeError, match="REDIS_URL"):
        _production(redis_url="redis://redis:6379/0").require_production_secrets()


def test_production_accepts_redis_url_with_password() -> None:
    _production(redis_url="redis://:s3cret@redis:6379/0").require_production_secrets()
