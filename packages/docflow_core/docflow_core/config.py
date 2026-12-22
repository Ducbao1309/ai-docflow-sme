"""Centralized configuration for API and Worker packages."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings read from environment or root `.env`."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI DocFlow SME"
    app_env: str = "dev"
    debug: bool = True

    database_url: str = "sqlite+aiosqlite:///./docflow.db"
    redis_url: str = ""

    storage_backend: str = "auto"  # auto | minio | local
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin123"
    minio_bucket: str = "docflow-docs"
    minio_secure: bool = False
    local_storage_dir: str = "./tmp_storage"

    aegisgate_base_url: str = "http://localhost:8000/v1"
    aegisgate_api_key: str = ""
    aegisgate_model: str = "auto"

    max_upload_mb: int = 20
    confidence_threshold: float = 0.85
    max_worker_retries: int = 3
    ocr_backend: str = "auto"  # auto | rapidocr | synthetic_fallback
    webhook_target_url: str = ""
    webhook_hmac_secret: str = "docflow_webhook_secret_dev"
    default_free_page_quota: int = 50
    pro_page_quota: int = 2000
    enterprise_page_quota: int = 20000
    stripe_webhook_secret: str = "whsec_docflow_sandbox_dev"
    payos_checksum_key: str = "payos_checksum_docflow_sandbox_dev"
    billing_sandbox_enabled: bool = True
    aegisgate_admin_key: str = ""

    cors_origins: list[str] = [
        "http://localhost:3004",
        "http://127.0.0.1:3004",
        "http://localhost:3000",
    ]
    cors_origin_regex: str = ""

    @property
    def max_upload_bytes(self) -> int:
        """Maximum accepted file size in bytes."""
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
