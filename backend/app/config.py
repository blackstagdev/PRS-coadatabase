"""Application configuration loaded from environment variables."""
from functools import lru_cache
from typing import Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Core
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/prs_coa"
    JWT_SECRET: str = "change-me-in-production"
    JWT_EXPIRES_IN: str = "12h"
    JWT_ALGORITHM: str = "HS256"

    # Brand identity (single-brand app). Surfaced in the public API's `brand`
    # object, which the PRS WooCommerce plugin reads, and on the public pages.
    BRAND_NAME: str = "Pure Research Supply"
    BRAND_SLUG: str = "pure-research-supply"
    BRAND_WEBSITE: str = "https://pureresearchsupply.com"

    # Object storage (Cloudflare R2 via the S3 API)
    STORAGE_BUCKET: str = ""
    STORAGE_ACCESS_KEY: str = ""
    STORAGE_SECRET_KEY: str = ""
    STORAGE_ENDPOINT: Optional[str] = None  # https://<account>.r2.cloudflarestorage.com
    STORAGE_REGION: str = "auto"
    STORAGE_PUBLIC_BASE_URL: Optional[str] = None  # public r2.dev / custom-domain base
    # Optional prefix for every object key, e.g. "prs/". Lets this app share a bucket.
    # Changing it after data exists makes old objects undeletable — set it once.
    STORAGE_KEY_PREFIX: str = ""

    # OpenAI — OCR (vision) + field extraction
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Watermark defaults (admins override these in Settings → Watermark)
    WATERMARK_OPACITY: float = 0.25
    WATERMARK_POSITION: str = "center"  # center | top-left | top-right | bottom-left | bottom-right | tile
    WATERMARK_SCALE: float = 0.6  # watermark width as a fraction of the page width

    # Uploads / rendering. These are memory limits — see CLAUDE.md before raising.
    MAX_UPLOAD_SIZE_MB: int = 20
    RASTER_DPI: int = 200
    MAX_DIMENSION: int = 2600
    MAX_CONCURRENT_RENDERS: int = 1
    RENDER_WAIT_SECONDS: float = 25.0

    # CORS / frontend
    FRONTEND_ORIGIN: Optional[str] = None
    ENVIRONMENT: str = "development"
    CORS_ALLOWED_ORIGINS: str = ""
    CORS_ALLOWED_ORIGIN_REGEX: Optional[str] = None

    # Public storefront API rate limit, per API key (token bucket).
    PUBLIC_RATE_PER_MINUTE: int = 120
    PUBLIC_RATE_BURST: int = 60

    # This app's own public origin, e.g. "https://prs-coa-database.onrender.com".
    # Baked into every QR code (printed on labels), so QR paths raise when unset.
    PUBLIC_BASE_URL: Optional[str] = None

    # Anonymous certificate lookup / verify rate limits.
    CERT_RATE_PER_MINUTE: int = 60
    CERT_RATE_BURST: int = 30
    CERT_RATE_GLOBAL_PER_MINUTE: int = 600
    CERT_RATE_GLOBAL_BURST: int = 300

    # Seed admin
    SEED_ADMIN_EMAIL: Optional[str] = None
    SEED_ADMIN_PASSWORD: Optional[str] = None
    SEED_ADMIN_NAME: Optional[str] = None

    @field_validator(
        "STORAGE_BUCKET", "STORAGE_ACCESS_KEY", "STORAGE_SECRET_KEY", "STORAGE_ENDPOINT",
        "STORAGE_REGION", "STORAGE_PUBLIC_BASE_URL", "STORAGE_KEY_PREFIX", "OPENAI_API_KEY",
        "PUBLIC_BASE_URL", mode="before",
    )
    @classmethod
    def _strip(cls, v):
        # Values pasted into the Render dashboard often carry a trailing space/newline,
        # which R2 rejects as "Access Denied" / bad signature.
        return v.strip() if isinstance(v, str) else v

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def jwt_expires_seconds(self) -> int:
        """Parse JWT_EXPIRES_IN like '12h', '30m', '7d', or raw seconds."""
        val = str(self.JWT_EXPIRES_IN).strip().lower()
        try:
            if val.endswith("h"):
                return int(float(val[:-1]) * 3600)
            if val.endswith("m"):
                return int(float(val[:-1]) * 60)
            if val.endswith("d"):
                return int(float(val[:-1]) * 86400)
            if val.endswith("s"):
                return int(float(val[:-1]))
            return int(val)
        except ValueError:
            return 12 * 3600


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
