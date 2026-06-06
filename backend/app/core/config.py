from pydantic_settings import BaseSettings
from typing import List
import secrets

class Settings(BaseSettings):
    # ── App ────────────────────────────────────────────────
    APP_NAME: str = "BE Unlimited ERP"
    APP_VERSION: str = "4.2.1"
    DEBUG: bool = False
    ENVIRONMENT: str = "production"

    # ── Security ───────────────────────────────────────────
    SECRET_KEY: str = secrets.token_urlsafe(64)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ── Database ───────────────────────────────────────────
    # إضافة هذه المتغيرات لكي يقرأها Pydantic من ملف .env بدون خطأ
    DB_USER: str = "postgres"
    DB_PASS: str = "password"
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/be_unlimited"
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 10

    # ── Redis ──────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"

    # ── CORS ───────────────────────────────────────────────
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "https://*.be-unlimited.com",
    ]

    # ── Email ──────────────────────────────────────────────
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASS: str = ""
    EMAIL_FROM: str = "noreply@be-unlimited.com"

    # ── Egypt E-Invoice ────────────────────────────────────
    ETA_CLIENT_ID: str = ""
    ETA_CLIENT_SECRET: str = ""
    ETA_BASE_URL: str = "https://api.invoicing.eta.gov.eg"

    # ── File Storage ───────────────────────────────────────
    STORAGE_BACKEND: str = "local"
    AWS_BUCKET: str = ""
    AWS_ACCESS_KEY: str = ""
    AWS_SECRET_KEY: str = ""
    UPLOAD_DIR: str = "uploads"

    # ── Rate Limiting ──────────────────────────────────────
    RATE_LIMIT_PER_MINUTE: int = 100
    AUTH_RATE_LIMIT_PER_MINUTE: int = 10

    class Config:
        env_file = ".env"
        case_sensitive = True
        # السماح ببعض المرونة إذا لزم الأمر
        extra = "ignore" 

settings = Settings()