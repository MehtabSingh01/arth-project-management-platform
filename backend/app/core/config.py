"""Environment-based configuration (12-factor style)."""
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_POLICY_FILE = Path(__file__).resolve().parent.parent / "authorization" / "policies.json"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    DATABASE_URL: str = "sqlite:///./dev.db"
    SECRET_KEY: str = "dev-only-insecure-secret-change-me-0123456789"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    ENVIRONMENT: str = "development"
    CORS_ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    LOG_LEVEL: str = "INFO"
    BCRYPT_ROUNDS: int = 12
    POLICY_FILE: str = ""

    # refresh tokens
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # email: "console" (log only), "smtp", or "memory" (tests)
    EMAIL_BACKEND: str = "console"
    EMAIL_FROM: str = "ARTH PM <no-reply@arth-pm.local>"
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_STARTTLS: bool = False
    APP_URL: str = "http://localhost:3000"

    # Redis cache (empty = caching disabled)
    REDIS_URL: str = ""
    DASHBOARD_CACHE_TTL_SECONDS: int = 60

    # file attachments
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_MB: int = 5
    # Deliberately excludes html/svg/js: files are served back from our own origin.
    ALLOWED_UPLOAD_EXTENSIONS: str = "pdf,png,jpg,jpeg,gif,webp,txt,md,csv,json,docx,xlsx,pptx,zip"

    # background jobs
    BACKGROUND_SYNC: bool = False          # run jobs inline (tests)
    ENABLE_SCHEDULER: bool = True          # deadline-reminder loop
    REMINDER_INTERVAL_SECONDS: int = 900
    REMINDER_WINDOW_HOURS: int = 24

    @field_validator("DATABASE_URL")
    @classmethod
    def _normalise_db_url(cls, v: str) -> str:
        # Heroku/Render style URLs use the deprecated "postgres://" scheme.
        if v.startswith("postgres://"):
            return v.replace("postgres://", "postgresql+psycopg2://", 1)
        return v

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def policy_path(self) -> Path:
        return Path(self.POLICY_FILE) if self.POLICY_FILE else DEFAULT_POLICY_FILE

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

if settings.is_production and settings.SECRET_KEY.startswith("dev-only"):
    raise RuntimeError("SECRET_KEY must be set to a strong random value in production")
