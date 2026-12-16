from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "bicycle-log"
    APP_VERSION: str = "2.2.0"
    ENV: str = "development"
    DEBUG: bool = True
    ALLOW_LOCAL_AUTH_BYPASS: bool = True
    TZ: str = "Asia/Tokyo"
    LOG_LEVEL: str = "DEBUG"
    DATABASE_URL: str = "sqlite:///./data/app.db"
    SQL_ECHO: bool = False
    INTERNAL_AI_TOKEN: str = ""

    # Google Cloud IAP Settings
    IAP_AUDIENCE: str = ""

    # External API Keys & Credentials
    STRAVA_CLIENT_ID: str = ""
    STRAVA_CLIENT_SECRET: str = ""
    STRAVA_REFRESH_TOKEN: str = ""
    GOOGLE_PLACES_API_KEY: str = ""

    # Storage
    GCS_BUCKET_NAME_IMAGES: str = "bicycle-log-images"
    GCS_LITESTREAM_BACKUP_BUCKET: str = "bicycle-log-litestream"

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

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
