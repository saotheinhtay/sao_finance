import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings


def valid_production_settings(**overrides):
    values = {
        "app_env": "production",
        "secret_key": "s" * 48,
        "mfa_encryption_key": Fernet.generate_key().decode("ascii"),
        "cors_origins": "https://finance.example.com",
        "frontend_base_url": "https://finance.example.com",
        "smtp_host": "smtp.example.com",
        "smtp_from_email": "no-reply@example.com",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_valid_production_configuration_is_accepted():
    settings = valid_production_settings()
    assert settings.app_env == "production"


@pytest.mark.parametrize(
    "overrides",
    [
        {"secret_key": "short"},
        {"mfa_encryption_key": None},
        {"mfa_encryption_key": "not-a-fernet-key"},
        {"cors_origins": "http://finance.example.com"},
        {"cors_origins": "*"},
        {"frontend_base_url": "http://finance.example.com"},
        {"smtp_host": None},
        {"smtp_from_email": None},
        {"metrics_enabled": True, "metrics_token": "short"},
    ],
)
def test_insecure_production_configuration_is_rejected(overrides):
    with pytest.raises(ValueError):
        valid_production_settings(**overrides)


def test_development_defaults_remain_available():
    settings = Settings(_env_file=None)
    assert settings.app_env == "development"
