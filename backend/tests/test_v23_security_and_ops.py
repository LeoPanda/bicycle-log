"""
test_v23_security_and_ops.py - v2.3.0 Security, Ops, Performance & Frontend Contract Tests.
Verifies [REQ-NF-V23-SEC-001..004], [REQ-NF-V23-OPS-001..006], and [REQ-F-V23-UX-003..006].
"""
import io
import json
import os
import socket
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError
from sqlalchemy import create_engine, event, inspect
from sqlmodel import Session

from alembic import command as alembic_command
from app.core import auth as auth_module
from app.core.cache import ApiCache, _memory_cache
from app.core.config import Settings, settings
from app.core.database import get_session
from app.main import app as fastapi_app
from app.main import lifespan
from app.models.activity import Activity
from app.models.place import Place
from app.models.stay_log import StayLog, StayLogImage
from app.services import image_service
from app.services.google_places_client import fetch_nearby_place_from_google
from app.services.image_security import sanitize_filename_stem

ROOT_DIR = Path(__file__).resolve().parents[2]


def _make_png_bytes(width: int = 120, height: int = 80) -> bytes:
    img = Image.new("RGB", (width, height), (30, 130, 220))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _seed_stay(session: Session, act_id: int = 8001, place_id: str = "p_sec_v23") -> StayLog:
    if not session.get(Place, place_id):
        session.add(Place(id=place_id, name="Sec Spot", latitude=35.6812, longitude=139.7671))
    if not session.get(Activity, act_id):
        session.add(Activity(id=act_id, name="Sec Ride", start_date=datetime(2026, 8, 20, 0, 0, 0), distance=10000.0))
    session.commit()
    stay = StayLog(
        activity_id=act_id,
        place_id=place_id,
        arrived_at=datetime(2026, 8, 20, 1, 0, 0),
        left_at=datetime(2026, 8, 20, 1, 30, 0),
        stay_duration_seconds=1800,
        stay_latitude=35.6812,
        stay_longitude=139.7671,
        stay_type="stop",
    )
    session.add(stay)
    session.commit()
    session.refresh(stay)
    return stay


def test_v23_sec_image_upload_10mb_413_bomb_and_ssrf_errors(
    client: TestClient, session: Session, monkeypatch, tmp_path: Path
):
    """
    [REQ-NF-V23-SEC-002] 10MB超過HTTP 413・展開爆弾25Mpx拒否・ASCIIサニタイズ・SSRF HTTP 400検証
    @test_type: negative
    """
    monkeypatch.setattr(image_service, "UPLOAD_DIR", str(tmp_path / "uploads"))
    stay = _seed_stay(session, act_id=8001, place_id="p_sec_413")

    assert Image.MAX_IMAGE_PIXELS == 25_000_000
    assert sanitize_filename_stem("../../../日本語 (1).png") == "1"
    assert sanitize_filename_stem("画像のみ.jpg") == "image"

    oversized = b"X" * (10 * 1024 * 1024 + 1024)
    res_413 = client.post(
        f"/api/stay-logs/{stay.id}/images",
        files={"file": ("too_big.jpg", io.BytesIO(oversized), "image/jpeg")},
    )
    assert res_413.status_code == 413

    fake_img = MagicMock()
    fake_img.width = 6000
    fake_img.height = 5000
    with patch("app.services.image_service.Image.open", return_value=fake_img):
        res_bomb = client.post(
            f"/api/stay-logs/{stay.id}/images",
            files={"file": ("bomb.png", io.BytesIO(_make_png_bytes()), "image/png")},
        )
    assert res_bomb.status_code == 400

    for bad_url in [
        "http://example.com/a.jpg",
        "https://localhost/a.png",
        "https://127.0.0.1/a.png",
        "https://169.254.169.254/latest/meta-data",
        "https://10.0.0.1/a.jpg",
        "https://[::1]/a.webp",
    ]:
        res_ssrf = client.post(f"/api/stay-logs/{stay.id}/images", data={"image_url": bad_url})
        assert res_ssrf.status_code == 400

    with patch(
        "app.services.image_security.socket.getaddrinfo",
        return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443))],
    ):
        res_dns = client.post(
            f"/api/stay-logs/{stay.id}/images",
            data={"image_url": "https://rebind.example.test/photo.webp"},
        )
        assert res_dns.status_code == 400


def test_v23_sec_iap_error_masking_and_token_encryption_policy(session: Session, monkeypatch):
    """
    [REQ-NF-V23-SEC-003] DEBUG=False時IAP認証エラー固定文言・TOKEN_ENCRYPTION_KEY本番必須/開発フォールバック検証
    @test_type: negative
    """
    monkeypatch.setattr(auth_module.settings, "DEBUG", False)
    monkeypatch.setattr(auth_module.settings, "ALLOW_LOCAL_AUTH_BYPASS", False)
    monkeypatch.setattr(auth_module.settings, "IAP_AUDIENCE", "/projects/1/global/backendServices/2")
    monkeypatch.setattr(
        auth_module.id_token,
        "verify_token",
        lambda *a, **kw: (_ for _ in ()).throw(ValueError("internal-secret-trace-xyz")),
    )

    saved_overrides = dict(fastapi_app.dependency_overrides)
    fastapi_app.dependency_overrides.clear()
    fastapi_app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(fastapi_app) as raw_client:
            res = raw_client.get("/api/auth/me", headers={"X-Goog-IAP-JWT-Assertion": "bad.jwt"})
    finally:
        fastapi_app.dependency_overrides = saved_overrides

    assert res.status_code == 401
    assert res.json()["detail"] == "Invalid IAP JWT assertion."
    assert "internal-secret-trace-xyz" not in res.text

    with pytest.raises(ValidationError):
        Settings(
            ENV="production",
            DEBUG=False,
            INTERNAL_AI_TOKEN="tok",
            IAP_AUDIENCE="/projects/1/global/backendServices/2",
            STRAVA_CLIENT_ID="123",
            STRAVA_CLIENT_SECRET="sec",
            STRAVA_REFRESH_TOKEN="ref",
            GOOGLE_PLACES_API_KEY="key",
            TOKEN_ENCRYPTION_KEY="",
        )

    dev_cfg = Settings(ENV="development", DEBUG=True, INTERNAL_AI_TOKEN="seed-ai", TOKEN_ENCRYPTION_KEY="")
    assert len(dev_cfg.get_fernet_key()) == 44


def test_v23_sec_gcs_proxy_auth_traversal_403_and_cache_control(
    client: TestClient, session: Session, monkeypatch, tmp_path: Path
):
    """
    [REQ-NF-V23-SEC-004] [REQ-NF-V23-OPS-002] [REQ-F-V23-GUARD-003]
    gcs://保存・/api/images正規化・パストラバーサル403・未認証401・commit後削除・孤立掃除検証
    @test_type: negative
    """
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(image_service, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("INTERNAL_AI_TOKEN", "ai-tok-v23")
    stay = _seed_stay(session, act_id=8002, place_id="p_sec_gcs")
    gcs_store: dict[str, bytes] = {}

    class FakeBlob:
        def __init__(self, name: str):
            self.name = name
            self.content_type = "image/webp"
            self.updated = datetime.now(timezone.utc) - timedelta(hours=48)
            self.time_created = self.updated

        def upload_from_file(self, buf, content_type="image/webp"):
            gcs_store[self.name] = buf.read()

        def exists(self):
            return self.name in gcs_store

        def download_as_bytes(self):
            return gcs_store[self.name]

        def delete(self):
            if self.name not in gcs_store:
                from google.api_core.exceptions import NotFound
                raise NotFound("missing")
            del gcs_store[self.name]

    class FakeBucket:
        def blob(self, name: str):
            return FakeBlob(name)

        def list_blobs(self, prefix: str = ""):
            return [FakeBlob(k) for k in list(gcs_store.keys()) if k.startswith(prefix)]

    monkeypatch.setattr(image_service, "should_use_gcs", lambda: True)
    monkeypatch.setattr(image_service, "_get_gcs_bucket", lambda: FakeBucket())

    up = client.post(
        f"/api/stay-logs/{stay.id}/images",
        files={"file": ("photo.png", io.BytesIO(_make_png_bytes(800, 600)), "image/png")},
    )
    assert up.status_code == 200
    assert up.json()["image_url"].startswith("/api/images/stay_images/")

    db_img = session.get(StayLogImage, up.json()["id"])
    assert db_img is not None and db_img.image_url.startswith("gcs://stay_images/")
    obj_path = db_img.image_url[len("gcs://") :]

    proxy_ok = client.get(f"/api/images/{obj_path}")
    assert proxy_ok.status_code == 200
    assert proxy_ok.headers.get("cache-control") == "private, max-age=86400"
    assert client.get("/api/images/stay_images/%2e%2e/secret.txt").status_code == 403
    assert client.get("/api/images/stay_images/missing_file.webp").status_code == 404

    # Delete image removes GCS object after commit
    assert client.delete(f"/api/stay-logs/images/{db_img.id}").status_code == 204
    assert obj_path not in gcs_store

    # Orphan cleanup requires X-AI-Token and defaults to dry_run=True
    assert client.post("/api/internal/images/cleanup-orphans").status_code == 401
    old_file = upload_dir / "old_orphan.webp"
    old_file.write_bytes(b"old")
    old_ts = (datetime.now(timezone.utc) - timedelta(hours=48)).timestamp()
    os.utime(old_file, (old_ts, old_ts))
    recent_file = upload_dir / "recent_orphan.webp"
    recent_file.write_bytes(b"new")

    dry_res = client.post("/api/internal/images/cleanup-orphans", headers={"X-AI-Token": "ai-tok-v23"})
    assert dry_res.status_code == 200 and dry_res.json()["dry_run"] is True and old_file.is_file()
    real_res = client.post(
        "/api/internal/images/cleanup-orphans",
        headers={"X-AI-Token": "ai-tok-v23"},
        json={"dry_run": False, "min_age_hours": 24, "limit": 100},
    )
    assert real_res.status_code == 200 and real_res.json()["deleted_count"] == 1
    assert not old_file.exists() and recent_file.exists()


@pytest.mark.anyio
async def test_v23_ops_alembic_single_migration_and_lifespan_skip(monkeypatch):
    """[REQ-NF-V23-OPS-001] entrypoint.sh Alembic単一実行・SKIP_LIFESPAN_MIGRATION時init_dbスキップ検証"""
    entrypoint = (ROOT_DIR / "entrypoint.sh").read_text(encoding="utf-8")
    assert "alembic upgrade head" in entrypoint
    assert "export SKIP_LIFESPAN_MIGRATION=true" in entrypoint

    alembic_cfg = AlembicConfig(str(ROOT_DIR / "backend" / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(ROOT_DIR / "backend" / "alembic"))
    heads = ScriptDirectory.from_config(alembic_cfg).get_heads()
    assert len(heads) == 1 and heads[0] == "0004"

    init_calls = []
    monkeypatch.setattr("app.main.init_db", lambda: init_calls.append(1))
    monkeypatch.setattr("app.main.seed_initial_categories", lambda session: None)
    monkeypatch.setattr(settings, "SKIP_LIFESPAN_MIGRATION", True)
    async with lifespan(fastapi_app):
        pass
    assert len(init_calls) == 0


def test_v23_ops_n1_query_bbox_indexes_and_api_cache(
    client: TestClient, session: Session, monkeypatch, tmp_path: Path
):
    """
    [REQ-NF-V23-OPS-004] [REQ-NF-V23-OPS-005] [REQ-F-V23-UX-006]
    Alembic 4インデックス検証・N+1クエリ上限・BBox近傍検索(422含む)・ApiCache 30日二次キャッシュ検証
    @test_type: negative
    """
    mig_db = tmp_path / "alembic_idx_check.db"
    mig_url = f"sqlite:///{mig_db}"
    alembic_cfg = AlembicConfig(str(ROOT_DIR / "backend" / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(ROOT_DIR / "backend" / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", mig_url)
    monkeypatch.setattr(settings, "DATABASE_URL", mig_url)
    alembic_command.upgrade(alembic_cfg, "head")
    mig_engine = create_engine(mig_url)
    try:
        insp = inspect(mig_engine)
        assert any(set(idx["column_names"]) == {"latitude", "longitude"} for idx in insp.get_indexes("places"))
        assert any(idx["column_names"] == ["activity_id"] for idx in insp.get_indexes("stay_logs"))
        assert any(idx["column_names"] == ["place_id"] for idx in insp.get_indexes("stay_logs"))
        assert any(idx["column_names"] == ["start_date"] for idx in insp.get_indexes("activities"))
    finally:
        mig_engine.dispose()

    _memory_cache.clear()
    monkeypatch.setattr(settings, "GOOGLE_PLACES_API_KEY", "fake-key")
    mock_http = MagicMock(spec=httpx.Client)
    mock_http.post.return_value = httpx.Response(
        200,
        json={"places": [{"id": "ChIJ_v23", "displayName": {"text": "箱根茶屋"}, "formattedAddress": "箱根", "types": ["cafe"]}]},
        request=httpx.Request("POST", "https://places.googleapis.com/v1/places:searchNearby"),
    )
    with patch("app.services.google_places_client.httpx.Client") as c_cls:
        c_cls.return_value.__enter__.return_value = mock_http
        r1 = fetch_nearby_place_from_google(35.23234, 139.10654, 50.0, session=session)
        assert r1 is not None and session.get(ApiCache, "places_nearby:35.2323:139.1065") is not None
        _memory_cache.clear()
        r2 = fetch_nearby_place_from_google(35.23231, 139.10652, 50.0, session=session)
        assert r2 == r1 and mock_http.post.call_count == 1

    # BBox search-nearby + missing lng/lon -> 422
    assert client.get("/api/places/search-nearby?lat=35.6812").status_code == 422
    session.add(Place(id="p_bbox_near", name="東京駅スポット", latitude=35.6813, longitude=139.7672))
    session.add(Place(id="p_bbox_far", name="遠方スポット", latitude=34.6937, longitude=135.5023))
    session.commit()
    nearby = client.get("/api/places/search-nearby?lat=35.6812&lng=139.7671&radius=1000").json()
    assert [p["id"] for p in nearby] == ["p_bbox_near"]

    # Bounded SQL query count on /api/analytics/dashboard
    sql_cnt = 0
    def _counter(*args):
        nonlocal sql_cnt
        sql_cnt += 1
    bind = session.get_bind()
    event.listen(bind, "before_cursor_execute", _counter)
    try:
        dash_res = client.get("/api/analytics/dashboard")
    finally:
        event.remove(bind, "before_cursor_execute", _counter)
    assert dash_res.status_code == 200 and sql_cnt <= 8


def test_v23_ops_map_tile_env_and_init_gcs_replica_script():
    """
    [REQ-NF-V23-OPS-006] マップタイル環境変数外出しとinit_gcs_replica.sh引数欠落時エラー終了検証
    @test_type: negative
    """
    assert settings.VITE_MAP_TILE_URL.startswith("https://")
    for rel_path in (".env.example", "docker-compose.yml", "Dockerfile.prod"):
        txt = (ROOT_DIR / rel_path).read_text(encoding="utf-8")
        assert "VITE_MAP_TILE_URL" in txt
        assert "VITE_MAP_TILE_ATTRIBUTION" in txt
        assert "VITE_MAP_TILE_MAX_ZOOM" in txt

    script = ROOT_DIR / "scripts" / "init_gcs_replica.sh"
    assert script.is_file()
    syntax_res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
    assert syntax_res.returncode == 0
    no_bucket_res = subprocess.run(
        ["bash", str(script)],
        env={"PATH": os.environ.get("PATH", ""), "GCS_LITESTREAM_BACKUP_BUCKET": ""},
        capture_output=True,
        text=True,
    )
    assert no_bucket_res.returncode != 0


def test_v23_frontend_xss_nav_toast_pwa_contract_integrity():
    """
    [REQ-NF-V23-SEC-001] [REQ-F-V23-UX-003] [REQ-F-V23-UX-004] [REQ-F-V23-UX-006]
    Leaflet DOM構築XSS対策・常設ナビ/MarkerCluster・Toast/ConfirmDialog・VitePWA契約整合検証
    """
    popup_src = (ROOT_DIR / "frontend/src/utils/leafletPopup.ts").read_text(encoding="utf-8")
    assert "document.createElement" in popup_src and "textContent" in popup_src
    assert "innerHTML" not in popup_src and "insertAdjacentHTML" not in popup_src

    heatmap_src = (ROOT_DIR / "frontend/src/components/analytics/HeatmapMapSection.tsx").read_text(encoding="utf-8")
    assert "leaflet.markercluster" in heatmap_src and "mapInstanceRef.current.remove()" in heatmap_src
    assert "createPlacePopup" in heatmap_src

    header_src = (ROOT_DIR / "frontend/src/components/Header.tsx").read_text(encoding="utf-8")
    assert "<Link to=\"/\"" in header_src and "<NavLink" in header_src

    pkg = json.loads((ROOT_DIR / "frontend/package.json").read_text(encoding="utf-8"))
    deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
    assert "@googlemaps/js-api-loader" not in deps and "@types/google.maps" not in deps
    assert "leaflet.markercluster" in deps and "vite-plugin-pwa" in deps

    assert (ROOT_DIR / "frontend/src/contexts/ToastContext.tsx").is_file()
    assert (ROOT_DIR / "frontend/src/components/ConfirmDialog.tsx").is_file()
    for tsx in (ROOT_DIR / "frontend/src").rglob("*.ts*"):
        body = tsx.read_text(encoding="utf-8")
        assert "window.alert(" not in body and "window.confirm(" not in body and "window.location.reload(" not in body

    vite_cfg = (ROOT_DIR / "frontend/vite.config.ts").read_text(encoding="utf-8")
    assert "VitePWA(" in vite_cfg and "NetworkOnly" in vite_cfg and "NetworkFirst" in vite_cfg
