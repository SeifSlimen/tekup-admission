"""
AI Worker configuration using Pydantic Settings.
"""

import uuid
from enum import Enum
from functools import lru_cache
from typing import List, Set

from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    """Application environment."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """AI Worker settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "TEKUP Admission AI Worker"
    PROJECT_NAME: str = "TEKUP Admission AI Worker"
    VERSION: str = "0.1.0"
    DEBUG: bool = False
    ENVIRONMENT: Environment = Environment.DEVELOPMENT

    # Worker Settings
    WORKER_ID: str = str(uuid.uuid4())[:8]
    WORKER_POLL_INTERVAL: float = 1.0  # seconds
    WORKER_VISIBILITY_TIMEOUT: int = 120  # seconds
    WORKER_MAX_RETRIES: int = 3
    WORKER_HEARTBEAT_INTERVAL: int = 30  # seconds

    # CORS
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:8000",
        "http://api:8000",
    ]

    # PostgreSQL (for direct vector operations)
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

    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: str = ""
    REDIS_DB: int = 0

    @property
    def REDIS_URL(self) -> str:
        """Construct Redis URL."""
        if self.REDIS_PASSWORD:
            return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    # MinIO / S3
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_SECURE: bool = False
    MINIO_BUCKET_UPLOADS: str = "uploads"
    MINIO_BUCKET_DOCUMENTS: str = "documents"

    # OCR Settings
    OCR_USE_GPU: bool = False
    OCR_LANGUAGES: List[str] = ["en", "fr"]
    OCR_USE_ANGLE_CLS: bool = True
    OCR_USE_PP_STRUCTURE: bool = True

    # Image Processing
    TARGET_DPI: int = 300
    MIN_DPI: int = 150
    BLUR_THRESHOLD: float = 100.0  # Variance of Laplacian threshold

    # Embedding Model Settings
    EMBEDDING_MODEL: str = "paraphrase-multilingual-MiniLM-L12-v2"
    EMBEDDING_DIMENSION: int = 384

    # Matching Settings
    MATCH_TOP_K: int = 5  # Top-k candidates from pgvector

    # Confidence Thresholds
    CONFIDENCE_HIGH_THRESHOLD: float = 0.85
    CONFIDENCE_MEDIUM_THRESHOLD: float = 0.60

    # Quality thresholds
    MIN_OCR_CONFIDENCE: float = 0.5


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
