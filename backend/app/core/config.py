from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "SAO Finance API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    secret_key: str = "local-development-only-secret-change-before-deploy"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    database_url: str = "postgresql+psycopg://sao_app:sao_app_local_password@localhost:5432/sao_finance"
    migration_database_url: str | None = None
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:5173"
    mock_webhook_secret: str | None = None
    mmpay_webhook_secret: str | None = None
    promptpay_webhook_secret: str | None = None
    webhook_tolerance_seconds: int = 300
    login_rate_limit_per_minute: int = 10
    login_lockout_attempts: int = 5
    login_lockout_minutes: int = 15
    mfa_encryption_key: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str | None = None
    smtp_use_ssl: bool = False
    frontend_base_url: str = "http://localhost:5173"
    password_reset_rate_limit: int = 5
    email_verification_rate_limit: int = 5
    metrics_enabled: bool = False
    metrics_token: str | None = None
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
