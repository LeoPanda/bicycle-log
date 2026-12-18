import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.main import app as fastapi_app
from app.models.activity import Activity
from app.models.oauth_token import OAuthToken
from app.models.place import Place
from app.models.stay_log import StayLog
from app.models.sync_job import SyncJob
from app.models.tag import ActivityTag, Tag
from app.services.elevation_service import (
    build_elevation_profile_from_streams,
    get_grade_color,
)
from app.services.oauth_token_service import decrypt_token, encrypt_token
from app.services.strava_client import (
    RateLimitExceeded,
    StravaRateLimitError,
    fetch_strava_streams,
    get_strava_access_token,
)
from app.services.weather_service import aggregate_open_meteo_hourly

GOLDEN_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "golden"


def _make_mock_response(
    status_code: int,
    json_data=None,
    headers: dict | None = None,
    text: str = "",
) -> httpx.Response:
    req = httpx.Request("GET", "https://example.test")
    if json_data is not None:
        return httpx.Response(
            status_code=status_code,
            json=json_data,
            headers=headers or {},
            request=req,
        )
    return httpx.Response(
        status_code=status_code,
        text=text,
        headers=headers or {},
        request=req,
    )


def test_openapi_schema_includes_batch3b_routes():
    """[REQ-NF04] app.openapi() が v2.3.0 Batch 3B 全ルート・スキーマを生成できること"""
    schema = fastapi_app.openapi()
    paths = schema["paths"]
    assert "/api/activities/{activity_id}/elevation-profile/fetch" in paths
    assert "/api/activities/{activity_id}/weather/fetch" in paths
    assert "/api/strava/sync" in paths
    assert "/api/strava/sync/{job_id}" in paths
    assert "/api/strava/backfill-enrichment" in paths
    assert "/api/strava/backfill-endpoints" in paths
    assert "/api/strava/oauth/authorize" in paths
    assert "/api/strava/oauth/callback" in paths
    assert "/api/strava/oauth/status" in paths


def test_elevation_golden_fixture_and_colors():
    """[REQ-F-V23-ELEV-002] [REQ-F-V23-ELEV-003] Golden Fixture と勾配4色半開区間の検証"""
    streams = json.loads((GOLDEN_DIR / "strava_streams_sample.json").read_text(encoding="utf-8"))
    expected = json.loads((GOLDEN_DIR / "elevation_profile_expected.json").read_text(encoding="utf-8"))

    actual = build_elevation_profile_from_streams(streams)
    assert actual["status"] == expected["status"]
    assert actual["point_count"] == expected["point_count"]
    assert actual["min_elevation_m"] == expected["min_elevation_m"]
    assert actual["max_elevation_m"] == expected["max_elevation_m"]
    assert actual["max_grade_pct"] == expected["max_grade_pct"]
    assert actual["points"] == expected["points"]

    assert get_grade_color(4.9) == "#3B82F6"
    assert get_grade_color(5.0) == "#EAB308"
    assert get_grade_color(9.99) == "#EAB308"
    assert get_grade_color(10.0) == "#EF4444"
    assert get_grade_color(14.99) == "#EF4444"
    assert get_grade_color(15.0) == "#9333EA"


def test_elevation_fallback_grade_zero_division_and_resampling():
    """[REQ-F-V23-ELEV-002] grade_smooth 欠損時のゼロ除算防止および最大250点リサンプリング検証"""
    streams_all_short = {
        "distance": {"data": [0.0, 0.0, 5.0]},
        "altitude": {"data": [10.0, 12.0, 14.0]},
    }
    res_short = build_elevation_profile_from_streams(streams_all_short)
    assert res_short["status"] == "ok"
    assert all(pt["g"] == 0.0 for pt in res_short["points"])

    streams_zero_end = {
        "distance": {"data": [0.0, 100.0, 105.0]},
        "altitude": {"data": [10.0, 20.0, 25.0]},
    }
    res_zero_end = build_elevation_profile_from_streams(streams_zero_end)
    assert res_zero_end["status"] == "ok"
    assert res_zero_end["points"][-1]["g"] == 5.0  # smoothed (10.0 + 0.0) / 2

    # Long ride > 30km with 1000 points should resample to <= 250 points
    long_dists = [float(i * 40) for i in range(1000)]
    long_alts = [100.0 + (i % 50) for i in range(1000)]
    long_res = build_elevation_profile_from_streams(
        {"distance": {"data": long_dists}, "altitude": {"data": long_alts}}
    )
    assert long_res["status"] == "ok"
    assert long_res["point_count"] <= 250
    assert long_res["points"][0]["d"] == 0.0
    assert long_res["points"][-1]["d"] == long_dists[-1]


def test_elevation_fetch_and_negative_cache_and_pure_get(client: TestClient, session: Session):
    """[REQ-F-V23-ELEV-001] [REQ-F-V23-GUARD-004] [REQ-F-V23-GUARD-005] オンデマンド取得・ネガティブキャッシュ・GET純粋性"""
    act = Activity(
        id=101,
        name="Indoor Ride",
        start_date=datetime(2026, 8, 23, 0, 30, 0),
        distance=15000.0,
    )
    session.add(act)
    session.commit()

    # Pure GET must not call external APIs or create records
    get_res = client.get("/api/activities/101")
    assert get_res.status_code == 200
    detail = get_res.json()
    assert detail["elevation_profile"] is None
    assert detail["weather"] is None
    assert detail["tags"] == []

    # Missing altitude -> status="no_data" negative cache
    with patch("app.services.elevation_service.has_strava_credentials", return_value=True), \
         patch("app.services.elevation_service.get_strava_access_token", return_value="tok"), \
         patch("app.services.elevation_service.fetch_strava_streams", return_value={"time": {"data": [0, 10]}}) as mock_streams:
        res1 = client.post("/api/activities/101/elevation-profile/fetch")
        assert res1.status_code == 200
        assert res1.json()["status"] == "no_data"
        assert mock_streams.call_count == 1

        # Second fetch with force=False hits negative cache without calling Strava
        res2 = client.post("/api/activities/101/elevation-profile/fetch")
        assert res2.status_code == 200
        assert res2.json()["status"] == "no_data"
        assert mock_streams.call_count == 1

    # force=True with golden sample updates to ok
    golden_streams = json.loads((GOLDEN_DIR / "strava_streams_sample.json").read_text(encoding="utf-8"))
    with patch("app.services.elevation_service.has_strava_credentials", return_value=True), \
         patch("app.services.elevation_service.get_strava_access_token", return_value="tok"), \
         patch("app.services.elevation_service.fetch_strava_streams", return_value=golden_streams):
        res3 = client.post("/api/activities/101/elevation-profile/fetch?force=true")
        assert res3.status_code == 200
        body = res3.json()
        assert body["status"] == "ok"
        assert body["point_count"] == 5
        assert body["fetched_at"].endswith("+09:00")


def test_weather_golden_fixture_utc_to_jst():
    """[REQ-F-V23-WTH-002] [REQ-F-V23-WTH-003] Open-Meteo Golden Fixture UTC->JST変換・集計一致"""
    sample = json.loads((GOLDEN_DIR / "open_meteo_archive_sample.json").read_text(encoding="utf-8"))
    expected_doc = json.loads((GOLDEN_DIR / "activity_weather_expected.json").read_text(encoding="utf-8"))
    expected = expected_doc["expected"]

    start_utc_aware = datetime.fromisoformat(expected_doc["activity_start_utc"])
    agg_aware = aggregate_open_meteo_hourly(
        sample, start_utc_aware, expected_doc["elapsed_time_sec"]
    )
    assert agg_aware is not None
    for k, v in expected.items():
        if k != "status":
            assert agg_aware[k] == v

    # Naive UTC datetime from SQLite must be normalized identically
    start_utc_naive = start_utc_aware.replace(tzinfo=None)
    agg_naive = aggregate_open_meteo_hourly(
        sample, start_utc_naive, expected_doc["elapsed_time_sec"]
    )
    assert agg_naive == agg_aware


def test_weather_fetch_fallback_and_fail_soft(client: TestClient, session: Session):
    """[REQ-F-V23-WTH-001] [REQ-F-V23-WTH-004] 座標フォールバック・通信異常フェイルソフト"""
    sample = json.loads((GOLDEN_DIR / "open_meteo_archive_sample.json").read_text(encoding="utf-8"))

    # Activity without summary_polyline, with StayLog coordinate fallback
    place = Place(id="p_wth", name="Spot", latitude=35.6812, longitude=139.7671)
    act = Activity(
        id=202,
        name="Weather Ride",
        start_date=datetime(2026, 8, 23, 0, 30, 0),
        elapsed_time=7200,
        summary_polyline=None,
    )
    session.add(place)
    session.add(act)
    session.commit()
    session.add(
        StayLog(
            activity_id=202,
            place_id="p_wth",
            arrived_at=datetime(2026, 8, 23, 1, 0, 0),
            left_at=datetime(2026, 8, 23, 1, 20, 0),
            stay_duration_seconds=1200,
            stay_latitude=35.6812,
            stay_longitude=139.7671,
        )
    )
    session.commit()

    mock_http = MagicMock(spec=httpx.Client)
    mock_http.get.return_value = _make_mock_response(200, json_data=sample)
    with patch("app.services.weather_service.httpx.Client") as client_cls:
        client_cls.return_value.__enter__.return_value = mock_http
        res = client.post("/api/activities/202/weather/fetch")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok"
        assert data["weather_code"] == 61
        assert data["weather_label"] == "小雨"
        assert data["fetched_at"].endswith("+09:00")

    # Timeout -> fail-soft status="error"
    mock_http.get.side_effect = httpx.TimeoutException("timeout")
    with patch("app.services.weather_service.httpx.Client") as client_cls:
        client_cls.return_value.__enter__.return_value = mock_http
        res_err = client.post("/api/activities/202/weather/fetch?force=true")
        assert res_err.status_code == 200
        assert res_err.json()["status"] == "error"

    # Activity with no polyline and no stay_logs -> status="no_data"
    act_nogps = Activity(id=203, name="No GPS", start_date=datetime(2026, 8, 23, 0, 30, 0))
    session.add(act_nogps)
    session.commit()
    res_nodata = client.post("/api/activities/203/weather/fetch")
    assert res_nodata.status_code == 200
    assert res_nodata.json()["status"] == "no_data"


def test_activities_tag_filter_and_jst_dates(client: TestClient, session: Session):
    """[REQ-F-V23-UX-001] [REQ-NF06] tag_id フィルタと ISO8601 JST 入出力検証"""
    create_res = client.post(
        "/api/activities",
        json={
            "id": 301,
            "name": "JST Ride",
            "start_date": "2026-08-23T09:30:00+09:00",
            "distance": 12000.0,
        },
    )
    assert create_res.status_code == 201
    assert create_res.json()["start_date"].startswith("2026-08-23T09:30:00+09:00")

    act2 = Activity(id=302, name="Untagged Ride", start_date=datetime(2026, 8, 24, 0, 0, 0))
    tag = Tag(name="ヒルクライム")
    session.add(act2)
    session.add(tag)
    session.commit()
    session.refresh(tag)
    assert tag.id is not None
    session.add(ActivityTag(activity_id=301, tag_id=tag.id))
    session.commit()

    filtered = client.get(f"/api/activities?tag_id={tag.id}")
    assert filtered.status_code == 200
    items = filtered.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == 301
    assert items[0]["tags"][0]["name"] == "ヒルクライム"


def test_strava_client_429_retry_and_exhaustion():
    """[REQ-NF-V23-OPS-003] 429 リトライ (最大3回) と枯渇時の RateLimitExceeded 送出"""
    mock_client = MagicMock(spec=httpx.Client)
    mock_client.request.side_effect = [
        _make_mock_response(429, headers={"Retry-After": "0", "X-RateLimit-Usage": "90,900", "X-RateLimit-Limit": "100,1000"}),
        _make_mock_response(429, headers={"Retry-After": "0"}),
        _make_mock_response(200, json_data={"altitude": {"data": [10.0]}}),
    ]
    with patch("app.services.strava_client.time.sleep") as mock_sleep:
        res = fetch_strava_streams(mock_client, "tok", 999)
        assert res["altitude"]["data"] == [10.0]
        assert mock_client.request.call_count == 3
        assert mock_sleep.call_count == 2
        _, kwargs = mock_client.request.call_args
        assert kwargs["params"]["keys"] == "latlng,time,moving,distance,altitude,grade_smooth"

    # Exhaust all 3 retries (4 attempts total) -> StravaRateLimitError
    mock_client.reset_mock()
    mock_client.request.side_effect = [
        _make_mock_response(429, headers={"Retry-After": "1"}) for _ in range(4)
    ]
    with patch("app.services.strava_client.time.sleep"):
        with pytest.raises((StravaRateLimitError, RateLimitExceeded)):
            fetch_strava_streams(mock_client, "tok", 999)
        assert mock_client.request.call_count == 4


def test_oauth_flow_encryption_and_token_priority(client: TestClient, session: Session):
    """[REQ-F-V23-UX-005] [REQ-NF-V23-SEC-003] OAuth認可URL・コールバック暗号化保存・DB優先リフレッシュ"""
    with patch("app.services.oauth_token_service.settings") as mock_oauth_settings:
        mock_oauth_settings.STRAVA_CLIENT_ID = "cid_123"
        mock_oauth_settings.STRAVA_CLIENT_SECRET = "csec_456"
        mock_oauth_settings.STRAVA_OAUTH_REDIRECT_URI = "http://localhost:8000/api/strava/oauth/callback"
        mock_oauth_settings.STRAVA_REFRESH_TOKEN = ""
        mock_oauth_settings.get_fernet_key.return_value = settings.get_fernet_key()

        auth_res = client.get("/api/strava/oauth/authorize?response_mode=json")
        assert auth_res.status_code == 200
        auth_url = auth_res.json()["authorize_url"]
        qs = parse_qs(urlparse(auth_url).query)
        state = qs["state"][0]

        # Tampered state rejected
        bad_cb = client.get("/api/strava/oauth/callback?code=abc&state=tampered.state.sig")
        assert bad_cb.status_code == 400

        # Valid callback exchanges code and stores Fernet-encrypted token
        mock_http = MagicMock(spec=httpx.Client)
        mock_http.post.return_value = _make_mock_response(
            200,
            json_data={
                "access_token": "acc_secret_1",
                "refresh_token": "ref_secret_1",
                "expires_at": 1800000000,
            },
        )
        with patch("app.services.oauth_token_service.httpx.Client") as client_cls:
            client_cls.return_value.__enter__.return_value = mock_http
            cb_res = client.get(
                f"/api/strava/oauth/callback?code=valid_code&state={state}",
                follow_redirects=False,
            )
            assert cb_res.status_code == 302
            assert cb_res.headers["location"] == "/master?tab=settings&strava_oauth=success"

        db_row = session.get(OAuthToken, "strava")
        assert db_row is not None
        assert db_row.encrypted_refresh_token != "ref_secret_1"
        assert Fernet(settings.get_fernet_key()).decrypt(
            db_row.encrypted_refresh_token.encode("utf-8")
        ).decode("utf-8") == "ref_secret_1"

        status_res = client.get("/api/strava/oauth/status")
        assert status_res.status_code == 200
        st = status_res.json()
        assert st["configured"] is True
        assert st["source"] == "oauth_tokens"
        assert st["updated_at"].endswith("+09:00")
        assert "ref_secret_1" not in status_res.text
        assert "acc_secret_1" not in status_res.text

    # Token refresh prioritizes oauth_tokens DB and updates rotated refresh_token
    db_row = session.get(OAuthToken, "strava")
    assert db_row is not None
    db_row.encrypted_refresh_token = encrypt_token("db_ref_old")
    db_row.updated_at = datetime.now(timezone.utc)
    session.add(db_row)
    session.commit()
    mock_client = MagicMock(spec=httpx.Client)
    mock_client.request.return_value = _make_mock_response(
        200,
        json_data={
            "access_token": "acc_new",
            "refresh_token": "db_ref_rotated",
            "expires_at": 1800003600,
        },
    )
    with patch("app.services.strava_client.settings") as cs, \
         patch("app.services.oauth_token_service.settings") as os_cfg:
        cs.STRAVA_CLIENT_ID = "cid"
        cs.STRAVA_CLIENT_SECRET = "csec"
        cs.STRAVA_REFRESH_TOKEN = "env_fallback"
        os_cfg.STRAVA_REFRESH_TOKEN = "env_fallback"
        os_cfg.get_fernet_key.return_value = settings.get_fernet_key()

        tok = get_strava_access_token(mock_client, session=session)
        assert tok == "acc_new"
        _, kwargs = mock_client.request.call_args
        assert kwargs["data"]["refresh_token"] == "db_ref_old"
        updated_row = session.get(OAuthToken, "strava")
        assert updated_row is not None
        assert decrypt_token(updated_row.encrypted_refresh_token) == "db_ref_rotated"


def test_async_sync_job_dry_run_and_guardrails(client: TestClient, session: Session):
    """[REQ-F-V23-GUARD-001..003] [REQ-NF-V23-OPS-003] 非同期同期・dry_run・ガードレール上限検証"""
    # Guardrail bounds
    bad_sync = client.post("/api/strava/sync", json={"max_activities": 101})
    assert bad_sync.status_code == 422

    bad_enrich = client.post("/api/strava/backfill-enrichment", json={"limit": 51})
    assert bad_enrich.status_code == 422

    bad_endpoints = client.post("/api/strava/backfill-endpoints", json={"limit": 201})
    assert bad_endpoints.status_code == 422

    # Dry run sync returns 200 and creates no SyncJob
    with patch("app.routers.strava.has_strava_credentials", return_value=True), \
         patch("app.services.sync_job_service.has_strava_credentials", return_value=True), \
         patch("app.services.sync_job_service.get_strava_access_token", return_value="tok"), \
         patch(
             "app.services.sync_job_service.fetch_athlete_activities",
             return_value=[{"id": 777, "sport_type": "Ride", "name": "Test Ride"}],
         ):
        dry_res = client.post("/api/strava/sync", json={"mode": "latest", "dry_run": True})
        assert dry_res.status_code == 200
        dry_data = dry_res.json()
        assert dry_data["dry_run"] is True
        assert dry_data["estimated_new_activities"] == 1
        assert dry_data["estimated_strava_requests"] >= 3
        assert dry_data["estimated_meteo_requests"] == 1

    # Async sync returns 202 and completes background job
    golden_streams = json.loads((GOLDEN_DIR / "strava_streams_sample.json").read_text(encoding="utf-8"))
    with patch("app.routers.strava.has_strava_credentials", return_value=True), \
         patch("app.services.strava_service.has_strava_credentials", return_value=True), \
         patch("app.services.strava_service.get_strava_access_token", return_value="tok"), \
         patch(
             "app.services.strava_service.fetch_athlete_activities",
             return_value=[
                 {
                     "id": 888,
                     "sport_type": "Ride",
                     "name": "Async Ride",
                     "start_date": "2026-08-23T00:30:00Z",
                     "distance": 500.0,
                     "moving_time": 100,
                     "elapsed_time": 100,
                     "total_elevation_gain": 58.0,
                     "map": {},
                 }
             ],
         ), \
         patch("app.services.strava_service.fetch_strava_activity_detail", return_value={"calories": 250}), \
         patch("app.services.strava_service.fetch_strava_streams", return_value=golden_streams):
        sync_res = client.post(
            "/api/strava/sync",
            json={
                "mode": "days",
                "days": 7,
                "detect_stops": False,
                "detect_endpoints": False,
                "fetch_elevation": True,
                "fetch_weather": False,
                "match_routes": False,
                "dry_run": False,
            },
        )
        assert sync_res.status_code == 202
        job_id = sync_res.json()["job_id"]

        job_res = client.get(f"/api/strava/sync/{job_id}")
        assert job_res.status_code == 200
        job_data = job_res.json()
        assert job_data["status"] == "completed"
        assert job_data["new_count"] == 1
        assert job_data["processed_items"] == 1
        assert job_data["started_at"].endswith("+09:00")
        assert job_data["finished_at"].endswith("+09:00")

    # Rate limit mid-sync marks paused_rate_limit and keeps committed activity
    with patch("app.routers.strava.has_strava_credentials", return_value=True), \
         patch("app.services.strava_service.has_strava_credentials", return_value=True), \
         patch("app.services.strava_service.get_strava_access_token", return_value="tok"), \
         patch(
             "app.services.strava_service.fetch_athlete_activities",
             return_value=[
                 {
                     "id": 889,
                     "sport_type": "Ride",
                     "name": "First OK",
                     "start_date": "2026-08-23T01:00:00Z",
                     "distance": 500.0,
                     "moving_time": 100,
                     "elapsed_time": 100,
                     "map": {},
                 },
                 {
                     "id": 890,
                     "sport_type": "Ride",
                     "name": "Second 429",
                     "start_date": "2026-08-23T02:00:00Z",
                     "distance": 500.0,
                     "moving_time": 100,
                     "elapsed_time": 100,
                     "map": {},
                 },
             ],
         ), \
         patch("app.services.strava_service.fetch_strava_activity_detail", return_value=None), \
         patch(
             "app.services.strava_service.fetch_strava_streams",
             side_effect=[golden_streams, StravaRateLimitError("429 exhausted")],
         ):
        sync_rl = client.post(
            "/api/strava/sync",
            json={
                "mode": "latest",
                "detect_stops": False,
                "detect_endpoints": False,
                "fetch_elevation": True,
                "fetch_weather": False,
                "match_routes": False,
            },
        )
        assert sync_rl.status_code == 202
        rl_job_id = sync_rl.json()["job_id"]
        rl_status = client.get(f"/api/strava/sync/{rl_job_id}").json()
        assert rl_status["status"] == "paused_rate_limit"
        assert rl_status["new_count"] == 1
        assert session.get(Activity, 889) is not None
        assert session.get(SyncJob, rl_job_id) is not None

    # Backfill dry_run checks
    bf_enrich = client.post(
        "/api/strava/backfill-enrichment",
        json={"dry_run": True, "targets": ["weather"]},
    )
    assert bf_enrich.status_code == 200
    assert bf_enrich.json()["dry_run"] is True
    assert bf_enrich.json()["skipped_count"] >= 1

    bf_end = client.post("/api/strava/backfill-endpoints", json={"dry_run": True})
    assert bf_end.status_code == 200
    assert bf_end.json()["dry_run"] is True


def test_backfill_enrichment_and_endpoints_execution(client: TestClient, session: Session):
    """[REQ-F-V23-GUARD-001..005] backfill-enrichment および backfill-endpoints 実実行検証"""
    sample_weather = json.loads((GOLDEN_DIR / "open_meteo_archive_sample.json").read_text(encoding="utf-8"))
    golden_streams = json.loads((GOLDEN_DIR / "strava_streams_sample.json").read_text(encoding="utf-8"))

    # Polyline encoding of Tokyo Station area (2 points)
    poly = "_p~iF~ps|U_ulLnnqC"
    act_gps = Activity(
        id=950,
        name="Backfill GPS Ride",
        start_date=datetime(2026, 8, 23, 0, 30, 0),
        elapsed_time=7200,
        distance=500.0,
        summary_polyline=poly,
    )
    act_nogps = Activity(
        id=951,
        name="Backfill Indoor Ride",
        start_date=datetime(2026, 8, 23, 1, 0, 0),
        elapsed_time=3600,
        distance=500.0,
        summary_polyline=None,
    )
    session.add(act_gps)
    session.add(act_nogps)
    session.commit()

    mock_http = MagicMock(spec=httpx.Client)
    mock_http.get.return_value = _make_mock_response(200, json_data=sample_weather)

    with patch("app.services.strava_backfill_service.has_strava_credentials", return_value=True), \
         patch("app.services.strava_backfill_service.get_strava_access_token", return_value="tok"), \
         patch("app.services.elevation_service.fetch_strava_streams", return_value=golden_streams), \
         patch("app.services.strava_backfill_service.httpx.Client") as client_cls:
        client_cls.return_value.__enter__.return_value = mock_http

        res = client.post(
            "/api/strava/backfill-enrichment",
            json={"targets": ["elevation", "weather"], "limit": 25, "skip_no_gps": True},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["target_count"] == 1
        assert body["processed_count"] == 1
        assert body["elevation_updated"] == 1
        assert body["weather_updated"] == 1
        assert body["skipped_count"] == 1

    # Recent activity (<= 5 days ago) uses Open-Meteo Forecast endpoint with past_days=7
    recent_start_utc = datetime.now(timezone.utc) - timedelta(days=1)
    recent_jst = recent_start_utc.astimezone(timezone(timedelta(hours=9)))
    h0 = recent_jst.replace(minute=0, second=0, microsecond=0)
    h1 = h0 + timedelta(hours=1)
    h2 = h0 + timedelta(hours=2)
    recent_sample = {
        "latitude": 35.6812,
        "longitude": 139.7671,
        "timezone": "Asia/Tokyo",
        "hourly": {
            "time": [
                h0.strftime("%Y-%m-%dT%H:%M"),
                h1.strftime("%Y-%m-%dT%H:%M"),
                h2.strftime("%Y-%m-%dT%H:%M"),
            ],
            "temperature_2m": [12.0, 14.0, 15.0],
            "relative_humidity_2m": [55, 50, 48],
            "weather_code": [0, 1, 1],
            "wind_speed_10m": [2.0, 3.5, 2.5],
            "wind_direction_10m": [90, 110, 100],
        },
    }
    act_recent = Activity(
        id=952,
        name="Recent Ride",
        start_date=recent_start_utc.replace(tzinfo=None),
        elapsed_time=3600,
        summary_polyline=poly,
    )
    session.add(act_recent)
    session.commit()
    recent_http = MagicMock(spec=httpx.Client)
    recent_http.get.return_value = _make_mock_response(200, json_data=recent_sample)
    with patch("app.services.weather_service.httpx.Client") as client_cls:
        client_cls.return_value.__enter__.return_value = recent_http
        res_recent = client.post("/api/activities/952/weather/fetch")
        assert res_recent.status_code == 200
        assert res_recent.json()["status"] == "ok"
        assert recent_http.get.call_count == 1
        called_url = recent_http.get.call_args.args[0]
        called_params = recent_http.get.call_args.kwargs["params"]
        assert called_url == "https://api.open-meteo.com/v1/forecast"
        assert called_params["past_days"] == 7
        assert called_params["wind_speed_unit"] == "ms"
        assert called_params["timezone"] == "Asia/Tokyo"

    # Backfill endpoints creates start/end logs and only_missing skips already populated
    with patch("app.services.places_service.fetch_nearby_place_from_google", return_value=None):
        ep_res1 = client.post("/api/strava/backfill-endpoints", json={"limit": 50})
        assert ep_res1.status_code == 200
        assert ep_res1.json()["processed_activities"] == 2
        assert ep_res1.json()["created_endpoint_logs"] == 4

        ep_res2 = client.post("/api/strava/backfill-endpoints", json={"only_missing": True, "limit": 50})
        assert ep_res2.status_code == 200
        assert ep_res2.json()["processed_activities"] == 0
        assert ep_res2.json()["created_endpoint_logs"] == 0
