import hashlib
import hmac
import json
import logging
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status
from sqlmodel import Session

from app.core.cache import ApiCache
from app.core.config import settings
from app.models.oauth_token import OAuthToken
from app.schemas.strava import OAuthStatusResponse

logger = logging.getLogger("app.services.oauth_token")

STRAVA_PROVIDER = "strava"
STRAVA_AUTHORIZE_URL = "https://www.strava.com/oauth/authorize"
STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"
_ACCESS_TOKEN_CACHE_KEY = "oauth_access_token:strava"


def _get_fernet() -> Fernet:
    return Fernet(settings.get_fernet_key())


def _get_state_signing_key() -> bytes:
    return hashlib.sha256(settings.get_fernet_key() + b":strava_oauth_state").digest()


def encrypt_token(plaintext: str) -> str:
    """Encrypt a plaintext token using Fernet (TOKEN_ENCRYPTION_KEY)."""
    if not plaintext:
        raise ValueError("Cannot encrypt an empty token")
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_token(ciphertext: str) -> str:
    """Decrypt a Fernet-encrypted token."""
    return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")


def save_strava_tokens(
    session: Session,
    refresh_token: str,
    access_token: Optional[str] = None,
    expires_at: Optional[int] = None,
) -> OAuthToken:
    """Encrypt and persist Strava refresh_token to oauth_tokens (and metadata to api_cache)."""
    now_utc = datetime.now(timezone.utc)
    encrypted_refresh = encrypt_token(refresh_token)

    token_row = session.get(OAuthToken, STRAVA_PROVIDER)
    if token_row:
        token_row.encrypted_refresh_token = encrypted_refresh
        token_row.updated_at = now_utc
    else:
        token_row = OAuthToken(
            provider=STRAVA_PROVIDER,
            encrypted_refresh_token=encrypted_refresh,
            updated_at=now_utc,
        )
    session.add(token_row)

    if access_token is not None or expires_at is not None:
        meta_payload = json.dumps(
            {
                "access_token": access_token,
                "expires_at": int(expires_at) if expires_at is not None else None,
            }
        )
        encrypted_meta = encrypt_token(meta_payload)
        exp_dt = (
            datetime.fromtimestamp(int(expires_at), tz=timezone.utc)
            if expires_at is not None
            else now_utc + timedelta(hours=6)
        )
        cache_row = session.get(ApiCache, _ACCESS_TOKEN_CACHE_KEY)
        if cache_row:
            cache_row.response_data = encrypted_meta
            cache_row.expires_at = exp_dt
        else:
            cache_row = ApiCache(
                cache_key=_ACCESS_TOKEN_CACHE_KEY,
                response_data=encrypted_meta,
                expires_at=exp_dt,
            )
        session.add(cache_row)

    session.commit()
    session.refresh(token_row)
    return token_row


def get_strava_refresh_token(session: Optional[Session] = None) -> Optional[str]:
    """Retrieve Strava refresh_token, preferring encrypted DB oauth_tokens over .env."""
    if session is not None:
        token_row = session.get(OAuthToken, STRAVA_PROVIDER)
        if token_row and token_row.encrypted_refresh_token:
            try:
                decrypted = decrypt_token(token_row.encrypted_refresh_token)
                if decrypted:
                    return decrypted
            except (InvalidToken, ValueError) as exc:
                logger.warning(
                    "Failed to decrypt oauth_tokens row for strava; falling back to .env",
                    extra={"context": {"error": str(exc)}},
                )

    env_token = (settings.STRAVA_REFRESH_TOKEN or "").strip()
    return env_token or None


def get_cached_strava_token_metadata(session: Session) -> Optional[Dict[str, Any]]:
    """Read encrypted access token / expiry metadata from ApiCache if present."""
    cache_row = session.get(ApiCache, _ACCESS_TOKEN_CACHE_KEY)
    if not cache_row or not cache_row.response_data:
        return None
    try:
        decrypted = decrypt_token(cache_row.response_data)
        data = json.loads(decrypted)
        return data if isinstance(data, dict) else None
    except (InvalidToken, ValueError, json.JSONDecodeError) as exc:
        logger.debug(f"Could not decode cached OAuth metadata: {exc}")
        return None


def generate_oauth_state() -> str:
    """Create a stateless HMAC-SHA256 signed CSRF state parameter."""
    ts = str(int(time.time()))
    nonce = secrets.token_urlsafe(16)
    payload = f"{ts}.{nonce}"
    sig = hmac.new(_get_state_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_oauth_state(state: Optional[str], max_age_seconds: int = 600) -> None:
    """Verify HMAC signature and expiry of OAuth CSRF state parameter."""
    if not state or state.count(".") != 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or missing OAuth state parameter.",
        )
    ts_str, nonce, sig = state.split(".", 2)
    if not ts_str.isdigit() or not nonce:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed OAuth state parameter.",
        )

    payload = f"{ts_str}.{nonce}"
    expected_sig = hmac.new(
        _get_state_signing_key(), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth state signature verification failed.",
        )

    age = int(time.time()) - int(ts_str)
    if age < -5 or age > max_age_seconds:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth state parameter has expired.",
        )


def build_strava_authorize_url() -> str:
    """Build Strava OAuth authorize URL with HMAC-signed state."""
    if not (settings.STRAVA_CLIENT_ID or "").strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="STRAVA_CLIENT_ID is not configured.",
        )
    state = generate_oauth_state()
    params = {
        "client_id": settings.STRAVA_CLIENT_ID.strip(),
        "redirect_uri": settings.STRAVA_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "approval_prompt": "force",
        "scope": "read,activity:read_all",
        "state": state,
    }
    return f"{STRAVA_AUTHORIZE_URL}?{urlencode(params)}"


def exchange_strava_oauth_code(
    session: Session,
    code: Optional[str],
    state: Optional[str],
) -> OAuthToken:
    """Validate state, exchange OAuth code for tokens, and persist encrypted refresh_token."""
    verify_oauth_state(state)
    if not code or not code.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Strava authorization code.",
        )
    if not (settings.STRAVA_CLIENT_ID and settings.STRAVA_CLIENT_SECRET):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Strava client credentials are not configured.",
        )

    try:
        with httpx.Client(timeout=15.0) as client:
            res = client.post(
                STRAVA_TOKEN_URL,
                data={
                    "client_id": settings.STRAVA_CLIENT_ID,
                    "client_secret": settings.STRAVA_CLIENT_SECRET,
                    "code": code.strip(),
                    "grant_type": "authorization_code",
                },
            )
    except httpx.RequestError as exc:
        logger.error(f"Strava OAuth token exchange request failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to connect to Strava OAuth token endpoint.",
        )

    if res.status_code != 200:
        logger.warning(f"Strava OAuth token exchange error {res.status_code}: {res.text}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Strava OAuth token exchange failed ({res.status_code}).",
        )

    payload = res.json()
    refresh_token = payload.get("refresh_token")
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Strava OAuth response did not include a refresh_token.",
        )

    return save_strava_tokens(
        session=session,
        refresh_token=refresh_token,
        access_token=payload.get("access_token"),
        expires_at=payload.get("expires_at"),
    )


def get_strava_oauth_status(session: Session) -> OAuthStatusResponse:
    """Return Strava OAuth configuration status without exposing any token plaintext."""
    has_client_creds = bool(
        (settings.STRAVA_CLIENT_ID or "").strip()
        and (settings.STRAVA_CLIENT_SECRET or "").strip()
    )

    token_row = session.get(OAuthToken, STRAVA_PROVIDER)
    source = "none"
    updated_at: Optional[datetime] = None

    if token_row and token_row.encrypted_refresh_token:
        try:
            decrypted = decrypt_token(token_row.encrypted_refresh_token)
            if decrypted:
                source = "oauth_tokens"
                updated_at = token_row.updated_at
        except (InvalidToken, ValueError):
            logger.warning("Stored Strava oauth_token could not be decrypted with current key.")

    if source == "none" and (settings.STRAVA_REFRESH_TOKEN or "").strip():
        source = "env"

    expires_at: Optional[datetime] = None
    meta = get_cached_strava_token_metadata(session)
    if meta and meta.get("expires_at"):
        try:
            expires_at = datetime.fromtimestamp(int(meta["expires_at"]), tz=timezone.utc)
        except (TypeError, ValueError, OverflowError) as exc:
            logger.debug(f"Invalid cached expires_at value: {exc}")

    return OAuthStatusResponse(
        configured=has_client_creds and source != "none",
        has_client_credentials=has_client_creds,
        source=source,  # type: ignore[arg-type]
        expires_at=expires_at,
        updated_at=updated_at,
    )
