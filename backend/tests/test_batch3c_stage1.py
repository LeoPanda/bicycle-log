import io
import json
import math
import os
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import event
from sqlmodel import Session, select

from app.core.cache import ApiCache, _memory_cache
from app.core.config import settings
from app.main import app as fastapi_app
from app.models.activity import Activity
from app.models.bike import Bike
from app.models.category import PlaceCategory
from app.models.elevation_profile import ActivityElevationProfile
from app.models.place import Place
from app.models.route import Route
from app.models.stay_log import StayLog, StayLogImage
from app.models.weather import ActivityWeather
from app.services import image_service
from app.services.google_places_client import fetch_nearby_place_from_google
from app.services.image_security import sanitize_filename_stem
from app.services.polyline_utils import calculate_fast_similarity
from app.services.route_clustering import ClusterInput, cluster_activities_with_medoid, precompute_polyline_meta
from app.services.strava_parser import process_activity_endpoints


def _encode_polyline(points: list[tuple[float, float]]) -> str:
    result = []
    prev_lat = 0
    prev_lng = 0
    for lat, lng in points:
        ilat = round(lat * 1e5)
        ilng = round(lng * 1e5)
        for val in (ilat - prev_lat, ilng - prev_lng):
            v = ~(val << 1) if val < 0 else (val << 1)
            while v >= 0x20:
                result.append(chr((0x20 | (v & 0x1F)) + 63))
                v >>= 5
            result.append(chr(v + 63))
        prev_lat = ilat
        prev_lng = ilng
    return "".join(result)


def _make_png_bytes(width: int = 120, height: int = 80, color: tuple[int, int, int] = (20, 120, 220)) -> bytes:
    img = Image.new("RGB", (width, height), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _seed_activity_and_stay(session: Session, act_id: int = 7001, place_id: str = "place_img_01") -> StayLog:
    place = session.get(Place, place_id)
    if not place:
        place = Place(
            id=place_id,
            name="テストカフェ",
            latitude=35.6812,
            longitude=139.7671,
        )
        session.add(place)
    act = session.get(Activity, act_id)
    if not act:
        act = Activity(
            id=act_id,
            name="テストライド",
            start_date=datetime(2026, 8, 20, 0, 0, 0),
            distance=10000.0,
            moving_time=1800,
            elapsed_time=2000,
            total_elevation_gain=100.0,
        )
        session.add(act)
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
        notes="テスト滞在",
    )
    session.add(stay)
    session.commit()
    session.refresh(stay)
    return stay


def test_openapi_schema_includes_batch3c_routes():
    """[REQ-NF-V23-SEC-004] [REQ-NF-V23-OPS-002] [REQ-F-V23-EXCL-001] Batch 3C OpenAPI endpoints."""
    schema = fastapi_app.openapi()
    paths = schema["paths"]
    assert "/api/images/{object_path}" in paths
    assert "/api/internal/images/cleanup-orphans" in paths
    assert "/api/places/apply-exclusion-radius" in paths
    assert "/api/places/search-nearby" in paths
    assert "/api/routes/detect" in paths


def test_image_upload_security_limits_and_ssrf(client: TestClient, session: Session, monkeypatch, tmp_path: Path):
    """
    [REQ-NF-V23-SEC-002] 10MB 413 拒否, 25M ピクセル上限, ASCII サニタイズ, SSRF 拒否
    @test_type: negative
    """
    monkeypatch.setattr(image_service, "UPLOAD_DIR", str(tmp_path / "uploads"))
    stay = _seed_activity_and_stay(session, act_id=7001, place_id="place_sec_01")

    assert Image.MAX_IMAGE_PIXELS == 25_000_000
    assert sanitize_filename_stem("../../日本語 写真 (1)!.png") == "1"
    assert sanitize_filename_stem("日本語のみ.jpg") == "image"

    # 1. > 10MB upload returns HTTP 413 immediately
    oversized = b"A" * (10 * 1024 * 1024 + 1024)
    res_413 = client.post(
        f"/api/stay-logs/{stay.id}/images",
        files={"file": ("huge.jpg", io.BytesIO(oversized), "image/jpeg")},
    )
    assert res_413.status_code == 413

    # 2. > 25_000_000 pixels image rejected with HTTP 400
    fake_img = MagicMock()
    fake_img.width = 6000
    fake_img.height = 5000
    with patch("app.services.image_service.Image.open", return_value=fake_img):
        res_px = client.post(
            f"/api/stay-logs/{stay.id}/images",
            files={"file": ("bomb.png", io.BytesIO(_make_png_bytes()), "image/png")},
        )
    assert res_px.status_code == 400

    # 3. SSRF & non-https image_url rejected with HTTP 400
    ssrf_urls = [
        "http://example.com/photo.jpg",
        "https://localhost/admin.png",
        "https://127.0.0.1/secret.png",
        "https://169.254.169.254/latest/meta-data",
        "https://10.0.0.5/internal.jpg",
        "https://192.168.1.10/img.webp",
        "https://[::1]/loopback.png",
        "https://metadata.google.internal/computeMetadata/v1/",
        "file:///etc/passwd",
    ]
    for bad_url in ssrf_urls:
        res_bad = client.post(f"/api/stay-logs/{stay.id}/images", data={"image_url": bad_url})
        assert res_bad.status_code == 400, f"Expected 400 for {bad_url}, got {res_bad.status_code}"

    # 4. DNS resolving to private/metadata IP is rejected with HTTP 400
    with patch(
        "app.services.image_security.socket.getaddrinfo",
        return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443))],
    ):
        res_dns_ssrf = client.post(
            f"/api/stay-logs/{stay.id}/images",
            data={"image_url": "https://rebind.example.test/photo.webp"},
        )
    assert res_dns_ssrf.status_code == 400


def test_gcs_scheme_normalization_proxy_delete_and_orphan_cleanup(
    client: TestClient,
    session: Session,
    monkeypatch,
    tmp_path: Path,
):
    """
    [REQ-NF-V23-SEC-004] [REQ-NF-V23-OPS-002] [REQ-F-V23-GUARD-003]
    gcs:// 保存 -> /api/images/ 正規化 -> IAP 保護プロキシ配信 -> commit 後連動削除 -> 孤立回収
    """
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(image_service, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("INTERNAL_AI_TOKEN", "test-ai-secret")
    stay = _seed_activity_and_stay(session, act_id=7002, place_id="place_sec_02")

    # Fake in-memory GCS bucket
    gcs_store: dict[str, bytes] = {}

    class FakeBlob:
        def __init__(self, name: str):
            self.name = name
            self.content_type = "image/webp"
            self.updated = datetime.now(timezone.utc) - timedelta(hours=48)
            self.time_created = self.updated

        def upload_from_file(self, buf, content_type="image/webp"):
            gcs_store[self.name] = buf.read()
            self.content_type = content_type

        def exists(self):
            return self.name in gcs_store

        def download_as_bytes(self):
            return gcs_store[self.name]

        def delete(self):
            if self.name not in gcs_store:
                from google.api_core.exceptions import NotFound

                raise NotFound("not found")
            del gcs_store[self.name]

    class FakeBucket:
        def blob(self, name: str):
            return FakeBlob(name)

        def list_blobs(self, prefix: str = ""):
            return [FakeBlob(k) for k in list(gcs_store.keys()) if k.startswith(prefix)]

    monkeypatch.setattr(image_service, "should_use_gcs", lambda: True)
    monkeypatch.setattr(image_service, "_get_gcs_bucket", lambda: FakeBucket())

    # Upload real PNG -> converted to 700x700 WebP & persisted as gcs://stay_images/...
    up_res = client.post(
        f"/api/stay-logs/{stay.id}/images",
        files={"file": ("../../写真 テスト!.png", io.BytesIO(_make_png_bytes(800, 600)), "image/png")},
        data={"comment": "GCS WebP"},
    )
    assert up_res.status_code == 200
    up_data = up_res.json()
    assert up_data["image_url"].startswith("/api/images/stay_images/")
    assert up_data["image_url"].endswith(".webp")

    # Verify DB stores gcs:// URI while API responses normalize to /api/images/...
    db_img = session.get(StayLogImage, up_data["id"])
    assert db_img is not None
    assert db_img.image_url.startswith("gcs://stay_images/")
    obj_path = db_img.image_url[len("gcs://") :]
    assert obj_path in gcs_store
    with Image.open(io.BytesIO(gcs_store[obj_path])) as stored_webp:
        assert stored_webp.format == "WEBP"
        assert stored_webp.size == (700, 700)

    # Also test legacy self-bucket URL normalization in GET /api/activities/{id} & GET /api/stay-logs/{id}
    assert stay.id is not None
    legacy_img = StayLogImage(
        stay_log_id=stay.id,
        image_url=f"https://storage.googleapis.com/{settings.GCS_BUCKET_NAME_IMAGES}/stay_images/legacy_test.webp",
        comment="legacy",
        display_order=2,
    )
    session.add(legacy_img)
    session.commit()
    session.refresh(legacy_img)

    act_detail = client.get(f"/api/activities/{stay.activity_id}").json()
    urls_in_act = [im["image_url"] for im in act_detail["stay_logs"][0]["images"]]
    assert f"/api/images/{obj_path}" in urls_in_act
    assert "/api/images/stay_images/legacy_test.webp" in urls_in_act

    stay_detail = client.get(f"/api/stay-logs/{stay.id}").json()
    urls_in_stay = [im["image_url"] for im in stay_detail["images"]]
    assert f"/api/images/{obj_path}" in urls_in_stay
    assert "/api/images/stay_images/legacy_test.webp" in urls_in_stay

    stay_list = client.get("/api/stay-logs").json()
    urls_in_list = [im["image_url"] for im in stay_list[0]["images"]]
    assert f"/api/images/{obj_path}" in urls_in_list

    place_detail = client.get(f"/api/places/{stay.place_id}").json()
    urls_in_place = [im["image_url"] for im in place_detail["stay_logs"][0]["images"]]
    assert f"/api/images/{obj_path}" in urls_in_place

    # Proxy serves protected GCS image with Cache-Control: private, max-age=86400
    proxy_res = client.get(f"/api/images/{obj_path}")
    assert proxy_res.status_code == 200
    assert proxy_res.headers.get("cache-control") == "private, max-age=86400"
    assert proxy_res.content == gcs_store[obj_path]

    # Traversal check -> 403
    trav_res = client.get("/api/images/stay_images/%2e%2e/secret.txt")
    assert trav_res.status_code == 403

    # IAP unauthenticated check -> 401 when auth override removed
    saved_overrides = dict(fastapi_app.dependency_overrides)
    fastapi_app.dependency_overrides.pop(
        __import__("app.core.auth", fromlist=["get_current_user"]).get_current_user,
        None,
    )
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "ALLOW_LOCAL_AUTH_BYPASS", False)
    try:
        unauth_client = TestClient(fastapi_app)
        assert unauth_client.get(f"/api/images/{obj_path}").status_code == 401
    finally:
        fastapi_app.dependency_overrides = saved_overrides

    # Delete image -> DB commit removes row and deletes GCS blob
    del_res = client.delete(f"/api/stay-logs/images/{up_data['id']}")
    assert del_res.status_code == 204
    assert obj_path not in gcs_store

    # Delete activity -> DB commit removes remaining images and does not crash on NotFound legacy blob
    del_act = client.delete(f"/api/activities/{stay.activity_id}")
    assert del_act.status_code == 204

    # Orphan cleanup test (local old file + recent file + GCS orphan)
    old_orphan = upload_dir / "old_orphan.webp"
    old_orphan.write_bytes(b"old")
    old_ts = (datetime.now(timezone.utc) - timedelta(hours=48)).timestamp()
    os.utime(old_orphan, (old_ts, old_ts))

    recent_orphan = upload_dir / "recent_orphan.webp"
    recent_orphan.write_bytes(b"recent")

    gcs_store["stay_images/orphan_gcs.webp"] = b"gcs-orphan"

    dry_cleanup = client.post(
        "/api/internal/images/cleanup-orphans",
        headers={"X-AI-Token": "test-ai-secret"},
    )
    assert dry_cleanup.status_code == 200
    dry_body = dry_cleanup.json()
    assert dry_body["dry_run"] is True
    assert dry_body["deleted_count"] == 0
    assert dry_body["skipped_recent_count"] == 1
    assert set(dry_body["orphan_paths"]) == {"old_orphan.webp", "stay_images/orphan_gcs.webp"}
    assert old_orphan.is_file()

    real_cleanup = client.post(
        "/api/internal/images/cleanup-orphans",
        headers={"X-AI-Token": "test-ai-secret"},
        json={"dry_run": False, "min_age_hours": 24, "limit": 100},
    )
    assert real_cleanup.status_code == 200
    real_body = real_cleanup.json()
    assert real_body["dry_run"] is False
    assert real_body["deleted_count"] == 2
    assert not old_orphan.exists()
    assert recent_orphan.exists()
    assert "stay_images/orphan_gcs.webp" not in gcs_store


def test_google_places_api_cache_and_bbox_search_nearby(client: TestClient, session: Session, monkeypatch):
    """[REQ-NF-V23-OPS-004] [REQ-NF-V23-OPS-005] [REQ-F-V23-UX-006] ApiCache 30d & BBox nearby search."""
    _memory_cache.clear()
    monkeypatch.setattr(settings, "GOOGLE_PLACES_API_KEY", "fake-places-key")

    mock_http = MagicMock(spec=httpx.Client)
    mock_http.post.return_value = httpx.Response(
        status_code=200,
        json={
            "places": [
                {
                    "id": "ChIJ_cache_test",
                    "displayName": {"text": "箱根ベーカリー"},
                    "formattedAddress": "神奈川県足柄下郡箱根町",
                    "types": ["cafe"],
                }
            ]
        },
        request=httpx.Request("POST", "https://places.googleapis.com/v1/places:searchNearby"),
    )

    with patch("app.services.google_places_client.httpx.Client") as client_cls:
        client_cls.return_value.__enter__.return_value = mock_http
        res1 = fetch_nearby_place_from_google(35.23234, 139.10654, 50.0, session=session)
        assert res1 == ("ChIJ_cache_test", "箱根ベーカリー", "神奈川県足柄下郡箱根町", "カフェ")
        assert mock_http.post.call_count == 1

        # Verify L2 ApiCache row with 30-day TTL
        cache_row = session.get(ApiCache, "places_nearby:35.2323:139.1065")
        assert cache_row is not None
        exp = cache_row.expires_at.replace(tzinfo=timezone.utc) if cache_row.expires_at.tzinfo is None else cache_row.expires_at
        assert exp > datetime.now(timezone.utc) + timedelta(days=29)

        # Clear L1 memory to verify L2 DB cache hit skips HTTP
        _memory_cache.clear()
        res2 = fetch_nearby_place_from_google(35.23231, 139.10652, 50.0, session=session)
        assert res2 == res1
        assert mock_http.post.call_count == 1

    # BBox + Haversine nearby search with lon/radius_m/limit parameters
    monkeypatch.setattr(settings, "GOOGLE_PLACES_API_KEY", "")
    session.add(Place(id="p_near", name="近隣カフェ", latitude=35.6815, longitude=139.7675))
    session.add(Place(id="p_mid", name="少し遠い店", latitude=35.6850, longitude=139.7700))
    session.add(Place(id="p_far", name="横浜スポット", latitude=35.4437, longitude=139.6380))
    session.commit()

    res_nearby = client.get("/api/places/search-nearby?lat=35.6812&lon=139.7671&radius_m=1500&limit=1")
    assert res_nearby.status_code == 200
    items = res_nearby.json()
    assert len(items) == 1
    assert items[0]["id"] == "p_near"
    assert items[0]["distance_m"] < 100.0


def test_place_600m_exclusion_lock_and_analytics_filtering(client: TestClient, session: Session):
    """
    [REQ-F-V23-EXCL-001] [REQ-F-V23-GUARD-003] [REQ-F-V23-GUARD-005] [REQ-NF-V23-OPS-004]
    600m 自動除外, exclusion_locked 手動保護, フェイルソフト一括除外, 統計/ヒートマップ除外 & N+1 解消
    """
    # 0 anchors -> fail-soft 200 OK
    res_zero = client.post("/api/places/apply-exclusion-radius")
    assert res_zero.status_code == 200
    assert res_zero.json()["matched_anchors"] == []
    assert res_zero.json()["updated_count"] == 0

    # Create pre-existing nearby spot BEFORE anchor exists
    res_pre = client.post(
        "/api/places",
        json={
            "id": "p_near_home_pre",
            "name": "近所コンビニ",
            "latitude": 35.6940,
            "longitude": 139.8980,
        },
    )
    assert res_pre.status_code == 201
    assert res_pre.json()["exclude_from_analytics"] is False

    # Create 1 anchor ("自宅") -> automatically excluded
    home_lat, home_lon = 35.6930, 139.8975
    res_home = client.post(
        "/api/places",
        json={"id": "p_home", "name": "自宅", "latitude": home_lat, "longitude": home_lon},
    )
    assert res_home.status_code == 201
    assert res_home.json()["exclude_from_analytics"] is True

    # New place within 600m of 自宅 -> auto exclude_from_analytics=True
    res_auto = client.post(
        "/api/places",
        json={
            "id": "p_within_600m",
            "name": "駅前パン屋",
            "latitude": home_lat + 0.002,
            "longitude": home_lon + 0.002,
        },
    )
    assert res_auto.status_code == 201
    assert res_auto.json()["exclude_from_analytics"] is True

    # Manually unlock p_within_600m via PUT -> sets exclusion_locked=True
    res_put = client.put("/api/places/p_within_600m", json={"exclude_from_analytics": False})
    assert res_put.status_code == 200
    assert res_put.json()["exclude_from_analytics"] is False
    assert res_put.json()["exclusion_locked"] is True

    # Editing non-exclusion field on a non-locked place does NOT set exclusion_locked=True
    res_name_only = client.put("/api/places/p_near_home_pre", json={"name": "近所コンビニ改"})
    assert res_name_only.status_code == 200
    assert res_name_only.json()["exclusion_locked"] is False

    # Dry-run apply-exclusion-radius previews p_near_home_pre and skips locked p_within_600m
    res_dry = client.post("/api/places/apply-exclusion-radius", json={"dry_run": True})
    assert res_dry.status_code == 200
    dry_data = res_dry.json()
    assert dry_data["matched_anchors"] == ["自宅"]
    assert dry_data["updated_count"] == 0
    assert dry_data["skipped_locked_count"] == 1
    assert [p["id"] for p in dry_data["preview_places"]] == ["p_near_home_pre"]

    # Real run with overwrite_manual=False updates p_near_home_pre, protects locked p_within_600m
    res_apply = client.post("/api/places/apply-exclusion-radius", json={"overwrite_manual": False})
    assert res_apply.status_code == 200
    assert res_apply.json()["updated_count"] == 1
    assert res_apply.json()["skipped_locked_count"] == 1
    near_pre = session.get(Place, "p_near_home_pre")
    within_600m = session.get(Place, "p_within_600m")
    assert near_pre is not None and near_pre.exclude_from_analytics is True
    assert within_600m is not None and within_600m.exclude_from_analytics is False

    # Add far place & stays -> verify analytics dashboard & heatmap exclude excluded places
    res_far = client.post(
        "/api/places",
        json={"id": "p_valid_spot", "name": "荒川カフェ", "latitude": 35.7500, "longitude": 139.7200},
    )
    assert res_far.status_code == 201
    assert res_far.json()["exclude_from_analytics"] is False

    bike = Bike(bike_code="B1", name="Main Bike")
    session.add(bike)
    session.commit()
    session.refresh(bike)

    act = Activity(id=7100, name="荒川ライド", bike_id=bike.id, start_date=datetime(2026, 8, 21, 1, 0, 0), distance=30000.0)
    session.add(act)
    session.commit()
    for idx, pid in enumerate(["p_home", "p_near_home_pre", "p_valid_spot", "p_valid_spot"]):
        session.add(
            StayLog(
                activity_id=7100,
                place_id=pid,
                arrived_at=datetime(2026, 8, 21, 1 + idx, 0, 0),
                left_at=datetime(2026, 8, 21, 1 + idx, 10, 0),
                stay_duration_seconds=600,
                stay_latitude=35.75,
                stay_longitude=139.72,
            )
        )
    session.commit()

    # Count SQL statements on dashboard to ensure N+1 is eliminated
    sql_count = 0

    def _count_sql(conn, cursor, statement, parameters, context, executemany):
        nonlocal sql_count
        sql_count += 1

    bind = session.get_bind()
    event.listen(bind, "before_cursor_execute", _count_sql)
    try:
        dash = client.get("/api/analytics/dashboard").json()
    finally:
        event.remove(bind, "before_cursor_execute", _count_sql)

    assert sql_count <= 8
    assert dash["summary"]["total_stay_spots"] == 2  # p_within_600m (unlocked) + p_valid_spot
    ranking_ids = [r["place_id"] for r in dash["ranking"]]
    assert "p_valid_spot" in ranking_ids
    assert "p_home" not in ranking_ids
    assert "p_near_home_pre" not in ranking_ids

    heatmap = client.get("/api/analytics/heatmap?year=all").json()
    marker_ids = [m["place_id"] for m in heatmap["markers"]]
    assert marker_ids == ["p_valid_spot"]


def test_stay_type_api_and_endpoint_dedup(client: TestClient, session: Session):
    """[REQ-F-V23-UX-002] POST /api/stay-logs stay_type 保存と notes 編集後の発着点重複防止"""
    cat = PlaceCategory(name="カフェ")
    session.add(cat)
    place = Place(id="place_st_01", name="発着スポット", latitude=35.68, longitude=139.76)
    act = Activity(
        id=7200,
        name="発着テストライド",
        start_date=datetime(2026, 8, 22, 0, 0, 0),
        elapsed_time=3600,
        summary_polyline=_encode_polyline([(35.68, 139.76), (35.69, 139.77), (35.70, 139.78)]),
    )
    session.add(place)
    session.add(act)
    session.commit()

    res = client.post(
        "/api/stay-logs",
        json={
            "activity_id": 7200,
            "place_id": "place_st_01",
            "arrived_at": "2026-08-22T09:00:00+09:00",
            "left_at": "2026-08-22T09:00:00+09:00",
            "stay_duration_seconds": 0,
            "stay_latitude": 35.68,
            "stay_longitude": 139.76,
            "stay_type": "start",
            "notes": "ユーザー編集済みメモ",
        },
    )
    assert res.status_code == 201
    assert res.json()["stay_type"] == "start"

    # process_activity_endpoints recognizes stay_type=='start' even though notes has no '(スタート地点)'
    with patch("app.services.places_service.fetch_nearby_place_from_google", return_value=None):
        created = process_activity_endpoints(session, act)
    assert created == 1  # Only 'end' is created; 'start' is NOT duplicated
    all_logs = session.exec(select(StayLog).where(StayLog.activity_id == 7200)).all()
    assert sorted(log.stay_type for log in all_logs) == ["end", "start"]


def test_medoid_clustering_incremental_detect_and_route_detail(client: TestClient, session: Session):
    """
    [REQ-F05] [REQ-F-V23-UX-002] [REQ-F-V23-GUARD-001] [REQ-F-V23-GUARD-005]
    [REQ-F-V23-ELEV-004] [REQ-F-V23-WTH-003]
    Medoid 分離・Chaining Effect 抑制, incremental/full_rebuild/dry_run/delete_orphans,
    GET /api/routes/{id} representative_elevation_profile 優先順位 & weather サマリー
    """
    # Build 4 routes with chaining effect: A-B (>=0.7), B-C (>=0.7), C-D (>=0.7), A-D (<0.7)
    base_pts = [(35.60 + i * 0.002, 139.50) for i in range(10)]
    pts_a = base_pts[:]
    pts_b = base_pts[:8] + [(35.60 + i * 0.002, 139.503) for i in range(8, 10)]
    pts_c = base_pts[:5] + [(35.60 + i * 0.002, 139.503) for i in range(5, 10)]
    pts_d = base_pts[:2] + [(35.60 + i * 0.002, 139.503) for i in range(2, 10)]

    # Verify pairwise properties: A-B, B-C, C-D >= 0.70, A-D < 0.70
    m_a = precompute_polyline_meta(_encode_polyline(pts_a), distance=2000.0)
    m_b = precompute_polyline_meta(_encode_polyline(pts_b), distance=2000.0)
    m_c = precompute_polyline_meta(_encode_polyline(pts_c), distance=2000.0)
    m_d = precompute_polyline_meta(_encode_polyline(pts_d), distance=2000.0)
    assert m_a and m_b and m_c and m_d
    assert calculate_fast_similarity(m_a["pts"], m_b["pts"], min_similarity=0.0) >= 0.70
    assert calculate_fast_similarity(m_c["pts"], m_d["pts"], min_similarity=0.0) >= 0.70
    assert calculate_fast_similarity(m_a["pts"], m_d["pts"], min_similarity=0.0) < 0.70

    clusters = cluster_activities_with_medoid(
        [
            ClusterInput(1, datetime(2026, 8, 1, 0, 0), m_a),
            ClusterInput(2, datetime(2026, 8, 2, 0, 0), m_b),
            ClusterInput(3, datetime(2026, 8, 3, 0, 0), m_c),
            ClusterInput(4, datetime(2026, 8, 4, 0, 0), m_d),
        ],
        threshold=0.70,
    )
    # Every cluster member must have similarity >= 0.70 to its cluster medoid (no chaining)
    assert len(clusters) >= 1
    meta_lookup = {1: m_a, 2: m_b, 3: m_c, 4: m_d}
    for cl in clusters:
        med_pts = meta_lookup[cl.medoid_id]["pts"]
        for mid in cl.member_ids:
            assert calculate_fast_similarity(med_pts, meta_lookup[mid]["pts"], min_similarity=0.0) >= 0.70

    # End-to-end API route detection, custom name preservation, dry_run, and route detail
    poly_route = _encode_polyline(base_pts)
    poly_variant = _encode_polyline(pts_b)
    for aid, dt, poly in [
        (7301, datetime(2026, 8, 10, 0, 0, 0), poly_route),
        (7302, datetime(2026, 8, 11, 0, 0, 0), poly_variant),
        (7303, datetime(2026, 8, 12, 0, 0, 0), poly_route),
    ]:
        session.add(
            Activity(
                id=aid,
                name=f"定番テスト {aid}",
                start_date=dt,
                distance=2000.0,
                moving_time=400,
                total_elevation_gain=30.0,
                summary_polyline=poly,
            )
        )
    session.commit()

    dry_detect = client.post("/api/routes/detect", json={"dry_run": True})
    assert dry_detect.status_code == 200
    assert dry_detect.json()["dry_run"] is True
    assert dry_detect.json()["detected_routes"] == 1
    assert dry_detect.json()["grouped_activities"] == 3
    assert len(client.get("/api/routes").json()) == 0

    real_detect = client.post("/api/routes/detect", json={"scope": "incremental"})
    assert real_detect.status_code == 200
    assert real_detect.json()["detected_routes"] == 1
    routes_list = client.get("/api/routes").json()
    assert len(routes_list) == 1
    rid = routes_list[0]["id"]

    # Rename route (custom name) and add an unlinked matching ride -> incremental preserves custom name
    client.put(f"/api/routes/{rid}", json={"name": "マイ定番コース"})
    session.add(
        Activity(
            id=7304,
            name="追加ライド",
            start_date=datetime(2026, 8, 15, 0, 0, 0),
            distance=2000.0,
            summary_polyline=poly_route,
        )
    )
    session.commit()

    inc_res = client.post("/api/routes/detect", json={"scope": "incremental"})
    assert inc_res.status_code == 200
    assert inc_res.json()["detected_routes"] == 0
    assert inc_res.json()["grouped_activities"] == 1

    # Add elevation profiles: medoid (7301/7303 with poly_route) has ok, newer 7304 has error;
    # first set medoid ok & verify medoid priority, then set medoid error & verify fallback to newest ok
    session.add(
        ActivityElevationProfile(
            activity_id=7301,
            status="ok",
            profile_json=json.dumps([{"d": 0.0, "a": 50.0, "g": 0.0}]),
            min_elevation_m=50.0,
            max_elevation_m=50.0,
            max_grade_pct=0.0,
            point_count=1,
        )
    )
    session.add(
        ActivityElevationProfile(
            activity_id=7302,
            status="ok",
            profile_json=json.dumps([{"d": 0.0, "a": 99.0, "g": 2.0}]),
            min_elevation_m=99.0,
            max_elevation_m=99.0,
            max_grade_pct=2.0,
            point_count=1,
        )
    )
    session.add(
        ActivityWeather(
            activity_id=7304,
            status="ok",
            weather_code=1,
            weather_label="晴れ",
            temp_max_c=28.5,
            temp_min_c=19.2,
        )
    )
    session.commit()

    # Route summary_polyline matches poly_route; 7303 is newer without profile, 7301 has ok -> prioritize 7301/poly_route medoid
    # Also check 7303 vs 7301: set 7303 profile ok to test exact medoid vs non-medoid 7302
    detail1 = client.get(f"/api/routes/{rid}").json()
    assert detail1["name"] == "マイ定番コース"
    assert detail1["created_at"].endswith("+09:00")
    assert detail1["representative_elevation_profile"]["activity_id"] == 7301
    act_7304 = next(a for a in detail1["activities"] if a["id"] == 7304)
    assert act_7304["weather"] == {
        "weather_code": 1,
        "weather_label": "晴れ",
        "temp_max_c": 28.5,
        "temp_min_c": 19.2,
    }
    assert act_7304["start_date"].endswith("+09:00")

    # Now mark 7301 profile as error -> fallback picks newest status=="ok" (7302)
    prof_7301 = session.get(ActivityElevationProfile, 7301)
    assert prof_7301 is not None
    prof_7301.status = "error"
    session.add(prof_7301)
    session.commit()

    detail2 = client.get(f"/api/routes/{rid}").json()
    assert detail2["representative_elevation_profile"]["activity_id"] == 7302

    # Verify full_rebuild preserves custom name when preserve_custom_names=True
    rebuild_res = client.post(
        "/api/routes/detect",
        json={"scope": "full_rebuild", "preserve_custom_names": True, "preserve_manual_links": False},
    )
    assert rebuild_res.status_code == 200
    assert client.get(f"/api/routes/{rid}").json()["name"] == "マイ定番コース"
    assert math.isfinite(detail2["activities"][0]["distance_km"])

    # Create orphan route (< 2 activities) -> delete_orphans=False preserves, delete_orphans=True deletes
    orphan_route_res = client.post(
        "/api/routes/detect",
        json={"scope": "incremental", "delete_orphans": False},
    )
    assert orphan_route_res.status_code == 200
    assert orphan_route_res.json()["deleted_orphans"] == 0

    orphan_route = Route(name="孤立ルート", summary_polyline=poly_route)
    session.add(orphan_route)
    session.commit()
    session.refresh(orphan_route)
    keep_res = client.post("/api/routes/detect", json={"delete_orphans": False})
    assert keep_res.json()["deleted_orphans"] == 0
    assert session.get(Route, orphan_route.id) is not None

    del_orph_res = client.post("/api/routes/detect", json={"delete_orphans": True})
    assert del_orph_res.status_code == 200
    assert del_orph_res.json()["deleted_orphans"] == 1
    assert session.get(Route, orphan_route.id) is None
