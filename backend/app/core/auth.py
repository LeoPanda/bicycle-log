import logging
from typing import Literal, Optional

from fastapi import Header, HTTPException, status
from google.auth.transport import requests
from google.oauth2 import id_token
from pydantic import BaseModel

from app.core.config import settings

logger = logging.getLogger("app.core.auth")


class AuthenticatedUser(BaseModel):
    user_id: str
    email: str
    auth_mode: Literal["iap", "local_bypass"] = "iap"


def get_current_user(
    x_goog_iap_jwt_assertion: Optional[str] = Header(None, alias="X-Goog-IAP-JWT-Assertion")
) -> AuthenticatedUser:
    """
    Validates Google Cloud IAP JWT assertion header.
    Allows local development bypass if DEBUG=True and ALLOW_LOCAL_AUTH_BYPASS=True.
    In production, enforces strict signature and audience verification and hides
    internal verification exception details from clients.
    """
    if settings.DEBUG and settings.ALLOW_LOCAL_AUTH_BYPASS:
        return AuthenticatedUser(
            user_id="local-dev-user-001",
            email="dev@example.com",
            auth_mode="local_bypass",
        )

    if not x_goog_iap_jwt_assertion:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing required IAP JWT assertion header.",
        )

    try:
        payload = id_token.verify_token(
            x_goog_iap_jwt_assertion,
            requests.Request(),
            audience=settings.IAP_AUDIENCE,
            certs_url="https://www.gstatic.com/iap/verify/public_key-jwk",
        )
        if payload.get("iss") != "https://cloud.google.com/iap":
            logger.warning(
                "IAP JWT issuer verification failed",
                extra={"context": {"issuer": payload.get("iss")}},
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid IAP JWT issuer.",
            )
        return AuthenticatedUser(
            user_id=payload.get("sub", ""),
            email=payload.get("email", ""),
            auth_mode="iap",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "IAP JWT verification failed",
            exc_info=e,
            extra={
                "context": {
                    "error_type": type(e).__name__,
                    "error_detail": str(e),
                }
            },
        )
        detail = (
            "Invalid IAP JWT assertion."
            if not settings.DEBUG
            else f"Invalid IAP JWT assertion: {str(e)}"
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
        )
