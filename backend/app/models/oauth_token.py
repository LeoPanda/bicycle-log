from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class OAuthToken(SQLModel, table=True):
    __tablename__ = "oauth_tokens"

    provider: str = Field(primary_key=True)
    encrypted_refresh_token: str = Field(nullable=False)
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
