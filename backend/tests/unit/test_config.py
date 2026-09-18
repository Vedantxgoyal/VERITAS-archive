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
    settings = Settings(_env_file=None, app_env="production")

    with pytest.raises(RuntimeError) as error:
        settings.require_production_secrets()

    message = str(error.value)
    assert "JWT_SECRET_KEY" in message
    assert "SEED_ADMIN_PASSWORD" in message
    assert "DATABASE_URL" in message
