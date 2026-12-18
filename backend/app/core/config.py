import base64
import hashlib

from cryptography.fernet import Fernet
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "bicycle-log"
    APP_VERSION: str = "2.3.0"
    ENV: str = "development"
    DEBUG: bool = True
    ALLOW_LOCAL_AUTH_BYPASS: bool = True
    ALLOW_HTTP_IMAGE_URL: bool = False
    SKIP_LIFESPAN_MIGRATION: bool = False
    TZ: str = "Asia/Tokyo"
    LOG_LEVEL: str = "DEBUG"
    DATABASE_URL: str = "sqlite:///./data/app.db"
    SQL_ECHO: bool = False
    INTERNAL_AI_TOKEN: str = ""
    CORS_ALLOW_ORIGINS: str = ""

    # Google Cloud IAP Settings
    IAP_AUDIENCE: str = ""

    # External API Keys & Credentials
    STRAVA_CLIENT_ID: str = ""
    STRAVA_CLIENT_SECRET: str = ""
    STRAVA_REFRESH_TOKEN: str = ""
    STRAVA_OAUTH_REDIRECT_URI: str = "http://localhost:8000/api/strava/oauth/callback"
    GOOGLE_PLACES_API_KEY: str = ""
    TOKEN_ENCRYPTION_KEY: str = ""

    # Storage
    GCS_BUCKET_NAME_IMAGES: str = "bicycle-log-images"
    GCS_LITESTREAM_BACKUP_BUCKET: str = "bicycle-log-litestream"

    # Frontend Display / Map Tile Passthrough Settings (non-secret)
    VITE_APP_VERSION: str = "2.3.0"
    VITE_MAP_TILE_URL: str = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
    VITE_MAP_TILE_ATTRIBUTION: str = "&copy; OpenStreetMap contributors"
    VITE_MAP_TILE_MAX_ZOOM: int = 19

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("FATAL: DATABASE_URL must not be empty!")
        return v

    @field_validator("APP_VERSION")
    @classmethod
    def validate_app_version(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("FATAL: APP_VERSION must not be empty!")
        return v

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.ENV == "production" and not self.DEBUG:
            required_secrets = [
                "INTERNAL_AI_TOKEN",
                "IAP_AUDIENCE",
                "STRAVA_CLIENT_ID",
                "STRAVA_CLIENT_SECRET",
                "STRAVA_REFRESH_TOKEN",
                "GOOGLE_PLACES_API_KEY",
                "TOKEN_ENCRYPTION_KEY",
            ]
            for field_name in required_secrets:
                val = getattr(self, field_name, "")
                stripped = val.strip() if isinstance(val, str) else ""
                lowered = stripped.lower()
                if (
                    not stripped
                    or stripped.startswith("[YOUR_")
                    or "example" in lowered
                    or "placeholder" in lowered
                    or "changeme" in lowered
                ):
                    raise ValueError(
                        f"FATAL: {field_name} must be properly configured in production environment!"
                    )
        return self

    def get_fernet_key(self) -> bytes:
        """Return valid 32-byte url-safe base64 Fernet key.

        Uses TOKEN_ENCRYPTION_KEY when provided; in development/CI falls back
        to a deterministic SHA-256 derivation from INTERNAL_AI_TOKEN.
        """
        raw = (self.TOKEN_ENCRYPTION_KEY or "").strip()
        if raw:
            raw_bytes = raw.encode("utf-8")
            try:
                Fernet(raw_bytes)
                return raw_bytes
            except (ValueError, TypeError):
                digest = hashlib.sha256(raw_bytes).digest()
                return base64.urlsafe_b64encode(digest)

        if self.ENV == "production" and not self.DEBUG:
            raise ValueError(
                "FATAL: TOKEN_ENCRYPTION_KEY must be configured in production environment!"
            )

        seed = (self.INTERNAL_AI_TOKEN or "bicycle-log-dev-fallback-key").encode("utf-8")
        digest = hashlib.sha256(seed).digest()
        return base64.urlsafe_b64encode(digest)

    @property
    def fernet_key(self) -> bytes:
        return self.get_fernet_key()

    def get_cors_allow_origins(self) -> list[str]:
        origins = [
            origin.strip()
            for origin in (self.CORS_ALLOW_ORIGINS or "").split(",")
            if origin.strip() and origin.strip() != "*"
        ]
        if not origins and self.DEBUG:
            return ["http://localhost:3000", "http://127.0.0.1:3000"]
        return origins

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
