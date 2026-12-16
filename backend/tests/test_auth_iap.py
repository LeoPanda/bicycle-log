"""
test_auth_iap.py - Google Cloud IAP JWT Authentication & Health Endpoint Tests
Verifies [REQ-NF05] and [REQ-NF10] authentication boundaries and unauthenticated health probe.
"""
import base64
import json
import time
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core import auth as auth_module
from app.core.database import get_session
from app.main import app as fastapi_app


def _make_unauthenticated_client(session: Session) -> TestClient:
    """Create a TestClient with DB session override only (real get_current_user active)."""
    fastapi_app.dependency_overrides.clear()
    fastapi_app.dependency_overrides[get_session] = lambda: session
    return TestClient(fastapi_app)


def test_iap_missing_header_returns_401_in_production(session: Session, monkeypatch):
    """
    [REQ-NF05] IAP 認証必須境界 (異常系)
    @test_type: negative
    DEBUG=False かつ X-Goog-IAP-JWT-Assertion 欠落時に保護対象エンドポイントが 401 Unauthorized を返すこと
    """
    monkeypatch.setattr(auth_module.settings, "DEBUG", False)
    monkeypatch.setattr(auth_module.settings, "ALLOW_LOCAL_AUTH_BYPASS", False)

    with _make_unauthenticated_client(session) as raw_client:
        res = raw_client.get("/api/bikes")
    fastapi_app.dependency_overrides.clear()

    assert res.status_code == 401
    assert "Missing required IAP JWT assertion" in res.json()["detail"]


def test_iap_invalid_signature_returns_401(session: Session, monkeypatch):
    """
    [REQ-NF05] IAP JWT 署名検証失敗 (異常系)
    @test_type: negative
    不正な署名のトークンで 401 Unauthorized を返すこと
    """
    monkeypatch.setattr(auth_module.settings, "DEBUG", False)
    monkeypatch.setattr(auth_module.settings, "ALLOW_LOCAL_AUTH_BYPASS", False)
    monkeypatch.setattr(auth_module.settings, "IAP_AUDIENCE", "/projects/123/global/backendServices/456")

    def mock_verify_fail(*args, **kwargs):
        raise ValueError("Invalid token signature")

    monkeypatch.setattr(auth_module.id_token, "verify_token", mock_verify_fail)

    with _make_unauthenticated_client(session) as raw_client:
        res = raw_client.get("/api/bikes", headers={"X-Goog-IAP-JWT-Assertion": "bad.jwt.token"})
    fastapi_app.dependency_overrides.clear()

    assert res.status_code == 401
    assert "Invalid IAP JWT assertion" in res.json()["detail"]


def test_iap_invalid_issuer_returns_401(session: Session, monkeypatch):
    """
    [REQ-NF05] IAP JWT issuer 不正検証 (異常系)
    @test_type: negative
    iss != 'https://cloud.google.com/iap' のトークンで 401 Unauthorized を返すこと
    """
    monkeypatch.setattr(auth_module.settings, "DEBUG", False)
    monkeypatch.setattr(auth_module.settings, "ALLOW_LOCAL_AUTH_BYPASS", False)
    monkeypatch.setattr(auth_module.settings, "IAP_AUDIENCE", "/projects/123/global/backendServices/456")

    def mock_verify_wrong_iss(*args, **kwargs):
        return {
            "iss": "https://accounts.google.com",
            "sub": "user-999",
            "email": "attacker@example.com",
        }

    monkeypatch.setattr(auth_module.id_token, "verify_token", mock_verify_wrong_iss)

    with _make_unauthenticated_client(session) as raw_client:
        res = raw_client.get("/api/bikes", headers={"X-Goog-IAP-JWT-Assertion": "wrong.iss.token"})
    fastapi_app.dependency_overrides.clear()

    assert res.status_code == 401
    assert res.json()["detail"] == "Invalid IAP JWT issuer."


def test_iap_valid_token_succeeds(session: Session, monkeypatch):
    """
    [REQ-NF05] IAP JWT 正常検証 (正常系)
    有効な IAP JWT アサーションで保護対象エンドポイントが 200 OK を返すこと
    """
    monkeypatch.setattr(auth_module.settings, "DEBUG", False)
    monkeypatch.setattr(auth_module.settings, "ALLOW_LOCAL_AUTH_BYPASS", False)
    monkeypatch.setattr(auth_module.settings, "IAP_AUDIENCE", "/projects/123/global/backendServices/456")

    def mock_verify_ok(*args, **kwargs):
        assert kwargs.get("certs_url") == "https://www.gstatic.com/iap/verify/public_key-jwk"
        assert kwargs.get("audience") == "/projects/123/global/backendServices/456"
        return {
            "iss": "https://cloud.google.com/iap",
            "sub": "accounts.google.com:12345",
            "email": "rider@example.com",
        }

    monkeypatch.setattr(auth_module.id_token, "verify_token", mock_verify_ok)

    with _make_unauthenticated_client(session) as raw_client:
        res = raw_client.get("/api/bikes", headers={"X-Goog-IAP-JWT-Assertion": "valid.iap.token"})
    fastapi_app.dependency_overrides.clear()

    assert res.status_code == 200
    assert isinstance(res.json(), list)


def test_iap_local_bypass_only_when_debug_and_bypass_enabled(session: Session, monkeypatch):
    """
    [REQ-NF05] ローカル開発バイパス制御 (正常系・境界値)
    DEBUG=True かつ ALLOW_LOCAL_AUTH_BYPASS=True の場合のみバイパスが機能し、
    ALLOW_LOCAL_AUTH_BYPASS=False の場合は 401 を返すこと
    """
    monkeypatch.setattr(auth_module.settings, "DEBUG", True)
    monkeypatch.setattr(auth_module.settings, "ALLOW_LOCAL_AUTH_BYPASS", True)

    with _make_unauthenticated_client(session) as raw_client:
        res_allowed = raw_client.get("/api/bikes")
        assert res_allowed.status_code == 200

        monkeypatch.setattr(auth_module.settings, "ALLOW_LOCAL_AUTH_BYPASS", False)
        res_denied = raw_client.get("/api/bikes")
        assert res_denied.status_code == 401
    fastapi_app.dependency_overrides.clear()


def test_health_deep_requires_no_auth_and_returns_200(session: Session, monkeypatch):
    """
    [REQ-NF10] Deep ヘルスチェックの非認証疎通 (正常系)
    DEBUG=False 環境下でも GET /api/health?deep=true が認証なしで 200 OK を返すこと
    """
    monkeypatch.setattr(auth_module.settings, "DEBUG", False)
    monkeypatch.setattr(auth_module.settings, "ALLOW_LOCAL_AUTH_BYPASS", False)

    with _make_unauthenticated_client(session) as raw_client:
        res = raw_client.get("/api/health?deep=true")
    fastapi_app.dependency_overrides.clear()

    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["db"] == "ok"
    assert data["project"] == "bicycle-log"


class _StubHttpResponse:
    """Minimal google.auth.transport.Response compatible stub."""

    def __init__(self, status: int, data: bytes) -> None:
        self.status = status
        self.headers: dict[str, str] = {"content-type": "application/json"}
        self.data = data


class _StubAuthRequest:
    """Stubs google.auth.transport.requests.Request HTTP transport only."""

    def __init__(self, expected_url: str, jwks_bytes: bytes) -> None:
        self._expected_url = expected_url
        self._jwks_bytes = jwks_bytes

    def __call__(
        self,
        url: str,
        method: str = "GET",
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
        **kwargs: Any,
    ) -> _StubHttpResponse:
        assert method == "GET"
        assert url == self._expected_url
        return _StubHttpResponse(status=200, data=self._jwks_bytes)


def _b64url_uint(value: int, length: int = 32) -> str:
    return base64.urlsafe_b64encode(value.to_bytes(length, "big")).rstrip(b"=").decode("ascii")


def _build_signed_iap_jwt(iss: str, audience: str) -> tuple[str, bytes]:
    """Generate ephemeral EC P-256 keypair, JWKS JSON, and ES256 signed JWT."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    pub_numbers = private_key.public_key().public_numbers()
    kid = "test-iap-ec-p256-1"
    jwks_doc = {
        "keys": [
            {
                "kty": "EC",
                "crv": "P-256",
                "alg": "ES256",
                "use": "sig",
                "kid": kid,
                "x": _b64url_uint(pub_numbers.x),
                "y": _b64url_uint(pub_numbers.y),
            }
        ]
    }
    now = int(time.time())
    claims = {
        "iss": iss,
        "aud": audience,
        "sub": "accounts.google.com:real-es256-user",
        "email": "rider-es256@example.com",
        "iat": now,
        "exp": now + 300,
    }
    token = jwt.encode(claims, private_key, algorithm="ES256", headers={"kid": kid})
    return token, json.dumps(jwks_doc).encode("utf-8")


def test_iap_real_es256_signature_valid_issuer_returns_200(session: Session, monkeypatch) -> None:
    """
    [REQ-NF05] IAP JWT ES256 実署名検証 (正常系)
    EC P-256 鍵ペア＋JWK JSON を用いて id_token.verify_token 本体を実行し、
    正規 iss='https://cloud.google.com/iap' で 200 OK を返すこと
    """
    audience = "/projects/123/global/backendServices/456"
    certs_url = "https://www.gstatic.com/iap/verify/public_key-jwk"
    token, jwks_bytes = _build_signed_iap_jwt(
        iss="https://cloud.google.com/iap",
        audience=audience,
    )

    monkeypatch.setattr(auth_module.settings, "DEBUG", False)
    monkeypatch.setattr(auth_module.settings, "ALLOW_LOCAL_AUTH_BYPASS", False)
    monkeypatch.setattr(auth_module.settings, "IAP_AUDIENCE", audience)
    monkeypatch.setattr(
        auth_module.requests,
        "Request",
        lambda: _StubAuthRequest(expected_url=certs_url, jwks_bytes=jwks_bytes),
    )

    with _make_unauthenticated_client(session) as raw_client:
        res = raw_client.get("/api/bikes", headers={"X-Goog-IAP-JWT-Assertion": token})
    fastapi_app.dependency_overrides.clear()

    assert res.status_code == 200
    assert isinstance(res.json(), list)


def test_iap_real_es256_signature_invalid_issuer_returns_401(session: Session, monkeypatch) -> None:
    """
    [REQ-NF05] IAP JWT ES256 実署名検証・不正 issuer 拒否 (異常系)
    @test_type: negative
    署名自体は有効だが iss != 'https://cloud.google.com/iap' の実 JWT で
    401 Unauthorized を返すこと
    """
    audience = "/projects/123/global/backendServices/456"
    certs_url = "https://www.gstatic.com/iap/verify/public_key-jwk"
    token, jwks_bytes = _build_signed_iap_jwt(
        iss="https://accounts.google.com",
        audience=audience,
    )

    monkeypatch.setattr(auth_module.settings, "DEBUG", False)
    monkeypatch.setattr(auth_module.settings, "ALLOW_LOCAL_AUTH_BYPASS", False)
    monkeypatch.setattr(auth_module.settings, "IAP_AUDIENCE", audience)
    monkeypatch.setattr(
        auth_module.requests,
        "Request",
        lambda: _StubAuthRequest(expected_url=certs_url, jwks_bytes=jwks_bytes),
    )

    with _make_unauthenticated_client(session) as raw_client:
        res = raw_client.get("/api/bikes", headers={"X-Goog-IAP-JWT-Assertion": token})
    fastapi_app.dependency_overrides.clear()

    assert res.status_code == 401
    assert res.json()["detail"] == "Invalid IAP JWT issuer."
