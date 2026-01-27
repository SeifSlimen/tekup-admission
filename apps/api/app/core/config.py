"""
Application configuration using Pydantic Settings.
Loads from environment variables with sensible defaults for development.
"""

from enum import Enum
from functools import lru_cache
from typing import List, Set

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    """Application environment."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ===================
    # Application
    # ===================
    APP_NAME: str = "TEKUP Admission API"
    PROJECT_NAME: str = "TEKUP Admission API"  # Alias for compatibility
    VERSION: str = "0.1.0"
    DEBUG: bool = False
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: Environment = Environment.DEVELOPMENT

    # CORS
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:80",
        "http://localhost",
    ]

    # ===================
    # Upload Limits
    # ===================
    MAX_UPLOAD_SIZE: int = 50 * 1024 * 1024  # 50MB
    ALLOWED_CONTENT_TYPES: Set[str] = {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/jpg",
    }

    # ===================
    # Confidence Thresholds
    # ===================
    HIGH_CONFIDENCE_THRESHOLD: int = 85
    MEDIUM_CONFIDENCE_THRESHOLD: int = 60

    # ===================
    # Audit
    # ===================
    AUDIT_SAMPLE_RATE: int = 5  # Percentage of requests to sample

    # ===================
    # Job Queue
    # ===================
    JOB_TIMEOUT: int = 300  # 5 minutes
    JOB_MAX_RETRIES: int = 3
    JOB_VISIBILITY_TIMEOUT: int = 120  # 2 minutes
    JOB_RESULT_TTL: int = 86400  # 24 hours

    # ===================
    # PostgreSQL
    # ===================
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "tekup"
    POSTGRES_PASSWORD: str = "tekup_secret"
    POSTGRES_DB: str = "tekup_admission"

    @property
    def DATABASE_URL(self) -> str:
        """Construct async database URL."""
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def SYNC_DATABASE_URL(self) -> str:
        """Construct sync database URL for Alembic."""
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # ===================
    # Redis
    # ===================
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: str = ""
    REDIS_DB: int = 0
    REDIS_JOB_QUEUE: str = "tekup:jobs"
    REDIS_RESULT_PREFIX: str = "tekup:result:"

    @property
    def REDIS_URL(self) -> str:
        """Construct Redis URL."""
        if self.REDIS_PASSWORD:
            return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    # ===================
    # MinIO / S3
    # ===================
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_SECURE: bool = False
    MINIO_BUCKET_UPLOADS: str = "uploads"
    MINIO_BUCKET_DOCUMENTS: str = "documents"
    MINIO_BUCKET_REPORTS: str = "reports"
    MINIO_PRESIGNED_EXPIRY: int = Field(default=3600, description="Presigned URL expiry in seconds")

    # ===================
    # Keycloak
    # ===================
    KEYCLOAK_URL: str = "http://localhost:8080"
    KEYCLOAK_REALM: str = "tekup-admission"
    KEYCLOAK_CLIENT_ID: str = "api"
    KEYCLOAK_CLIENT_SECRET: str = "change-me-in-production"
    KEYCLOAK_VERIFY_AUDIENCE: bool = True

    @property
    def KEYCLOAK_ISSUER(self) -> str:
        """Construct Keycloak issuer URL."""
        return f"{self.KEYCLOAK_URL}/realms/{self.KEYCLOAK_REALM}"

    @property
    def KEYCLOAK_JWKS_URL(self) -> str:
        """Construct Keycloak JWKS URL."""
        return f"{self.KEYCLOAK_ISSUER}/protocol/openid-connect/certs"

    @property
    def KEYCLOAK_TOKEN_URL(self) -> str:
        """Construct Keycloak token URL."""
        return f"{self.KEYCLOAK_ISSUER}/protocol/openid-connect/token"

    # ===================
    # AI Worker
    # ===================
    AI_WORKER_URL: str = "http://localhost:8001"
    AI_WORKER_TIMEOUT: int = Field(default=300, description="AI worker request timeout in seconds")

    # ===================
    # Confidence Thresholds (Section 6.4)
    # ===================
    CONFIDENCE_HIGH_THRESHOLD: float = Field(default=0.85, ge=0.0, le=1.0)
    CONFIDENCE_MEDIUM_THRESHOLD: float = Field(default=0.60, ge=0.0, le=1.0)

    # ===================
    # Upload Limits
    # ===================
    MAX_UPLOAD_SIZE_MB: int = 100
    ALLOWED_MIME_TYPES: List[str] = [
        "application/pdf",
        "image/png",
        "image/jpeg",
    ]

    # ===================
    # Job Processing
    # ===================
    JOB_MAX_RETRIES: int = 3
    JOB_RETRY_DELAY_SECONDS: int = 60
    JOB_TIMEOUT_SECONDS: int = 600

    # ===================
    # Session & Security
    # ===================
    SESSION_TIMEOUT_MINUTES: int = 30
    AUDIT_SAMPLE_RATE: int = Field(default=5, description="Percent of requests to sample for audit")


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
