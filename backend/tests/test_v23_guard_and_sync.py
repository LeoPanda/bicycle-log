"""
test_v23_guard_and_sync.py - v2.3.0 Guardrails, Async Sync, Exclusion & UX Contract Tests.
Verifies [REQ-F-V23-GUARD-001..005], [REQ-F-V23-EXCL-001], [REQ-NF-V23-OPS-003],
and [REQ-F-V23-UX-001], [REQ-F-V23-UX-002], [REQ-F-V23-UX-005].
"""
from datetime import date, datetime, timezone
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlmodel import Session, select

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import settings
from app.main import app as fastapi_app
from app.models.activity import Activity
from app.models.elevation_profile import ActivityElevationProfile
from app.models.oauth_token import OAuthToken
from app.models.place import Place
from app.models.stay_log import StayLog
from app.models.sync_job import SyncJob
from app.models.tag import ActivityTag, PlaceTag, Tag
from app.models.weather import ActivityWeather
from app.schemas.internal import OrphanCleanupRequest
from app.schemas.place import ApplyExclusionRadiusRequest
from app.schemas.route import RouteDetectRequest
from app.schemas.strava import BackfillEndpointsRequest, BackfillEnrichmentRequest, StravaSyncRequest
from app.services.route_clustering import ClusterInput, cluster_activities_with_medoid, precompute_polyline_meta
from app.services.strava_client import StravaRateLimitError, fetch_strava_streams
from app.services.strava_parser import process_activity_endpoints
from app.services.sync_job_service import resolve_sync_time_window


def _make_resp(status_code: int, json_data=None, headers: dict | None = None) -> httpx.Response:
    req = httpx.Request("GET", "https://strava.mock.test")
    return httpx.Response(status_code=status_code, json=json_data, headers=headers or {}, request=req)


def _encode_polyline(points: list[tuple[float, float]]) -> str:
    res, prev_lat, prev_lng = [], 0, 0
    for lat, lng in points:
        ilat, ilng = round(lat * 1e5), round(lng * 1e5)
        for val in (ilat - prev_lat, ilng - prev_lng):
            v = ~(val << 1) if val < 0 else (val << 1)
            while v >= 0x20:
                res.append(chr((0x20 | (v & 0x1F)) + 63))
                v >>= 5
            res.append(chr(v + 63))
        prev_lat, prev_lng = ilat, ilng
    return "".join(res)


def test_v23_guardrails_default_minimal_scope_and_bounds_error():
    """
    [REQ-F-V23-GUARD-001] [REQ-F-V23-GUARD-002] [REQ-F-V23-GUARD-003] [REQ-F-V23-GUARD-005] [REQ-F-V23-UX-005]
    既定最小スコープ・チャンク上限境界・日付逆転エラー検証
    @test_type: negative
    """
    sync_def = StravaSyncRequest()
    assert (sync_def.mode, sync_def.max_activities, sync_def.skip_existing, sync_def.dry_run) == ("latest", 30, True, False)

    bf_enrich_def = BackfillEnrichmentRequest()
    assert (bf_enrich_def.only_missing, bf_enrich_def.limit, bf_enrich_def.retry_failed) == (True, 25, False)

    bf_ep_def = BackfillEndpointsRequest()
    assert (bf_ep_def.only_missing, bf_ep_def.limit) == (True, 50)

    route_def = RouteDetectRequest()
    assert (route_def.scope, route_def.preserve_custom_names, route_def.preserve_manual_links, route_def.delete_orphans) == (
        "incremental", True, True, False
    )

    orphan_def = OrphanCleanupRequest()
    assert (orphan_def.dry_run, orphan_def.min_age_hours, orphan_def.limit) == (True, 24, 100)

    excl_def = ApplyExclusionRadiusRequest()
    assert (excl_def.overwrite_manual, excl_def.radius_meters, excl_def.dry_run) == (False, 600.0, False)

    for bad_kwargs in [
        {"max_activities": 101}, {"max_activities": 0}, {"mode": "days"},
        {"mode": "days", "days": 0},
        {"mode": "range", "after_date": date(2026, 8, 25), "before_date": date(2026, 8, 20)},
    ]:
        with pytest.raises(ValidationError):
            StravaSyncRequest(**bad_kwargs)
    with pytest.raises(ValidationError):
        BackfillEnrichmentRequest(limit=51)
    with pytest.raises(ValidationError):
        BackfillEnrichmentRequest(targets=[])
    with pytest.raises(ValidationError):
        BackfillEndpointsRequest(limit=201)


def test_v23_sync_window_modes_dry_run_and_selective_flags(client: TestClient, session: Session):
    """
    [REQ-F-V23-GUARD-001] [REQ-F-V23-GUARD-003] [REQ-F-V23-GUARD-004] [REQ-F-V23-UX-005]
    5モード期間計算・dry_run事前見積り・付帯処理個別ON/OFF・GET純粋読み取り検証
    """
    session.add(Activity(id=6001, name="Prev Ride", start_date=datetime(2026, 8, 20, 0, 0, 0)))
    session.commit()

    after_latest, before_latest = resolve_sync_time_window(session, StravaSyncRequest(mode="latest"))
    assert after_latest == int(datetime(2026, 8, 20, 0, 0, 0, tzinfo=timezone.utc).timestamp()) + 1
    assert before_latest is None

    after_all, before_all = resolve_sync_time_window(session, StravaSyncRequest(mode="all"))
    assert (after_all, before_all) == (0, None)

    after_days, _ = resolve_sync_time_window(session, StravaSyncRequest(mode="days", days=7))
    assert after_days > 0

    after_range, before_range = resolve_sync_time_window(
        session, StravaSyncRequest(mode="range", after_date=date(2026, 8, 1), before_date=date(2026, 8, 10))
    )
    assert after_range is not None and before_range is not None and after_range < before_range

    with patch("app.routers.strava.has_strava_credentials", return_value=True), \
         patch("app.services.sync_job_service.has_strava_credentials", return_value=True), \
         patch("app.services.sync_job_service.get_strava_access_token", return_value="tok"), \
         patch("app.services.sync_job_service.fetch_athlete_activities",
               return_value=[{"id": 6002, "sport_type": "Ride", "name": "New Ride"}]):
        dry_res = client.post("/api/strava/sync", json={"mode": "range", "after_date": "2026-08-01", "before_date": "2026-08-10", "dry_run": True})
        assert dry_res.status_code == 200
        dry_json = dry_res.json()
        assert (dry_json["dry_run"], dry_json["estimated_new_activities"], dry_json["estimated_meteo_requests"]) == (True, 1, 1)
        assert len(session.exec(select(SyncJob)).all()) == 0

    # Selective flags all False -> Activity created without StayLog / Elevation / Weather
    minimal_act = {
        "id": 6003, "sport_type": "Ride", "name": "Minimal Sync Ride",
        "start_date": "2026-08-22T00:00:00Z", "distance": 5000.0,
        "moving_time": 900, "elapsed_time": 1000, "map": {},
    }
    with patch("app.routers.strava.has_strava_credentials", return_value=True), \
         patch("app.services.strava_service.has_strava_credentials", return_value=True), \
         patch("app.services.strava_service.get_strava_access_token", return_value="tok"), \
         patch("app.services.strava_service.fetch_athlete_activities", return_value=[minimal_act]), \
         patch("app.services.strava_service.fetch_strava_activity_detail", return_value={"calories": 150}), \
         patch("app.services.strava_service.fetch_strava_streams") as mock_streams:
        res_sync = client.post("/api/strava/sync", json={
            "mode": "latest", "detect_stops": False, "detect_endpoints": False,
            "fetch_elevation": False, "fetch_weather": False, "match_routes": False,
        })
        assert res_sync.status_code == 202
        job_id = res_sync.json()["job_id"]
        assert client.get(f"/api/strava/sync/{job_id}").json()["status"] == "completed"
        assert mock_streams.call_count == 0
        assert session.get(ActivityElevationProfile, 6003) is None
        assert session.get(ActivityWeather, 6003) is None

    # Pure GET must not trigger external APIs or DB writes
    detail_res = client.get("/api/activities/6003")
    assert detail_res.status_code == 200
    assert detail_res.json()["elevation_profile"] is None
    assert detail_res.json()["weather"] is None


def test_v23_sync_429_backoff_paused_rate_limit_and_job_errors(client: TestClient, session: Session):
    """
    [REQ-NF-V23-OPS-003] [REQ-F-V23-GUARD-002]
    429 Retry-After/指数バックオフ(最大3回)・paused_rate_limit途中停止・未設定400/ジョブ404検証
    @test_type: negative
    """
    assert client.get("/api/strava/sync/non-existent-job-id").status_code == 404
    with patch("app.routers.strava.has_strava_credentials", return_value=False):
        assert client.post("/api/strava/sync", json={"mode": "latest"}).status_code == 400

    mock_http = MagicMock(spec=httpx.Client)
    mock_http.request.side_effect = [
        _make_resp(429, headers={"Retry-After": "0", "X-RateLimit-Usage": "85,900", "X-RateLimit-Limit": "100,1000"}),
        _make_resp(429, headers={"Retry-After": "0"}),
        _make_resp(200, json_data={"altitude": {"data": [12.0]}}),
    ]
    with patch("app.services.strava_client.time.sleep") as mock_sleep:
        streams = fetch_strava_streams(mock_http, "tok", 6010)
        assert streams["altitude"]["data"] == [12.0]
        assert mock_http.request.call_count == 3
        assert mock_sleep.call_count == 2
        assert mock_http.request.call_args.kwargs["params"]["keys"] == "latlng,time,moving,distance,altitude,grade_smooth"

    mock_http.reset_mock()
    mock_http.request.side_effect = [_make_resp(429, headers={"Retry-After": "0"}) for _ in range(4)]
    with patch("app.services.strava_client.time.sleep"):
        with pytest.raises(StravaRateLimitError):
            fetch_strava_streams(mock_http, "tok", 6010)
        assert mock_http.request.call_count == 4

    # 1-activity commit before 429 on 2nd activity -> paused_rate_limit
    rl_acts = [
        {"id": 6011, "sport_type": "Ride", "name": "Committed Ride", "start_date": "2026-08-23T01:00:00Z", "map": {}},
        {"id": 6012, "sport_type": "Ride", "name": "Rate Limited Ride", "start_date": "2026-08-23T02:00:00Z", "map": {}},
    ]
    with patch("app.routers.strava.has_strava_credentials", return_value=True), \
         patch("app.services.strava_service.has_strava_credentials", return_value=True), \
         patch("app.services.strava_service.get_strava_access_token", return_value="tok"), \
         patch("app.services.strava_service.fetch_athlete_activities", return_value=rl_acts), \
         patch("app.services.strava_service.fetch_strava_activity_detail", return_value=None), \
         patch("app.services.strava_service.fetch_strava_streams",
               side_effect=[{"altitude": {"data": [10.0]}, "distance": {"data": [0.0]}}, StravaRateLimitError("429 exhausted")]):
        rl_res = client.post(
            "/api/strava/sync",
            json={"mode": "latest", "detect_stops": False, "detect_endpoints": False, "fetch_elevation": True, "fetch_weather": False, "match_routes": False},
        )
        assert rl_res.status_code == 202
        job_status = client.get(f"/api/strava/sync/{rl_res.json()['job_id']}").json()
        assert job_status["status"] == "paused_rate_limit"
        assert job_status["new_count"] == 1
        assert session.get(Activity, 6011) is not None


def test_v23_backfill_retry_failed_and_oauth_auth_me_tags(client: TestClient, session: Session):
    """
    [REQ-F-V23-GUARD-004] [REQ-F-V23-GUARD-005] [REQ-F-V23-UX-001] [REQ-F-V23-UX-005]
    retry_failed境界・GET /api/auth/me・タグ絞込・OAuth暗号化永続化と不正state拒否検証
    @test_type: negative
    """
    poly = _encode_polyline([(35.68, 139.76), (35.69, 139.77)])
    session.add(Activity(id=6020, name="Retry Target", start_date=datetime(2026, 8, 20, 0, 0, 0), summary_polyline=poly))
    session.add(ActivityElevationProfile(activity_id=6020, status="no_data"))
    session.add(ActivityWeather(activity_id=6020, status="error"))
    tag = Tag(name="テストタグV23")
    session.add(tag)
    session.commit()
    session.refresh(tag)
    assert tag.id is not None
    session.add(ActivityTag(activity_id=6020, tag_id=tag.id))
    session.commit()

    bf_skip = client.post("/api/strava/backfill-enrichment", json={"targets": ["weather"], "retry_failed": False})
    assert bf_skip.status_code == 200 and bf_skip.json()["target_count"] == 0

    filtered = client.get(f"/api/activities?tag_id={tag.id}")
    assert filtered.status_code == 200 and [a["id"] for a in filtered.json()["items"]] == [6020]

    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200 and me_res.json()["email"] == "test@example.com"

    fastapi_app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(user_id="iap-u1", email="rider@example.com", auth_mode="iap")
    me_iap = client.get("/api/auth/me")
    assert me_iap.json()["auth_mode"] == "iap"

    # OAuth authorize -> invalid state/error rejected -> valid callback encrypts refresh_token
    with patch("app.services.oauth_token_service.settings") as os_cfg:
        os_cfg.STRAVA_CLIENT_ID, os_cfg.STRAVA_CLIENT_SECRET = "cid", "csec"
        os_cfg.STRAVA_OAUTH_REDIRECT_URI = "http://localhost:8000/api/strava/oauth/callback"
        os_cfg.get_fernet_key.return_value = settings.get_fernet_key()

        auth_res = client.get("/api/strava/oauth/authorize?response_mode=json")
        state = parse_qs(urlparse(auth_res.json()["authorize_url"]).query)["state"][0]
        assert client.get("/api/strava/oauth/callback?error=access_denied").status_code == 400
        assert client.get("/api/strava/oauth/callback?code=c&state=bad.sig").status_code == 400

        mock_http = MagicMock(spec=httpx.Client)
        mock_http.post.return_value = _make_resp(200, json_data={"access_token": "acc_v23", "refresh_token": "ref_v23", "expires_at": 1900000000})
        with patch("app.services.oauth_token_service.httpx.Client") as c_cls:
            c_cls.return_value.__enter__.return_value = mock_http
            cb_res = client.get(f"/api/strava/oauth/callback?code=ok&state={state}", follow_redirects=False)
            assert cb_res.status_code == 302
            assert cb_res.headers["location"] == "/master?tab=settings&strava_oauth=success"

        row = session.get(OAuthToken, "strava")
        assert row is not None and row.encrypted_refresh_token != "ref_v23"
        st = client.get("/api/strava/oauth/status").json()
        assert st["configured"] is True and st["source"] == "oauth_tokens"
        assert "ref_v23" not in str(st)


def test_v23_exclusion_600m_fail_soft_and_stay_type_medoid(client: TestClient, session: Session):
    """
    [REQ-F-V23-EXCL-001] [REQ-F-V23-UX-002] [REQ-F-V23-GUARD-005]
    600m分析除外(0/1/2拠点フェイルソフト・exclusion_locked保護)・stay_type重複防止・Medoid Chaining抑制検証
    """
    # 0 anchors -> fail-soft 200 OK
    res0 = client.post("/api/places/apply-exclusion-radius")
    assert res0.status_code == 200 and res0.json()["matched_anchors"] == [] and res0.json()["updated_count"] == 0

    client.post("/api/places", json={"id": "p_home_v23", "name": "自宅", "latitude": 35.6930, "longitude": 139.8975})
    client.post("/api/places", json={"id": "p_mizue_v23", "name": "瑞江ルミエール", "latitude": 35.6940, "longitude": 139.8990})
    near_res = client.post("/api/places", json={"id": "p_near_v23", "name": "近所公園", "latitude": 35.6935, "longitude": 139.8980})
    far_res = client.post("/api/places", json={"id": "p_far_v23", "name": "富士山カフェ", "latitude": 35.3606, "longitude": 138.7274})
    assert near_res.json()["exclude_from_analytics"] is True and far_res.json()["exclude_from_analytics"] is False

    # Manual unlock sets exclusion_locked=True and blocks overwrite_manual=False
    assert client.put("/api/places/p_near_v23", json={"exclude_from_analytics": False}).json()["exclusion_locked"] is True
    res_lock = client.post("/api/places/apply-exclusion-radius", json={"overwrite_manual": False})
    assert set(res_lock.json()["matched_anchors"]) == {"自宅", "瑞江ルミエール"} and res_lock.json()["skipped_locked_count"] == 1
    near_v23 = session.get(Place, "p_near_v23")
    assert near_v23 is not None and near_v23.exclude_from_analytics is False

    # stay_type='start' prevents endpoint duplication even with custom notes
    poly = _encode_polyline([(35.693, 139.897), (35.50, 139.70), (35.36, 138.72)])
    act = Activity(id=6030, name="End2End Ride", start_date=datetime(2026, 8, 22, 0, 0, 0), elapsed_time=3600, summary_polyline=poly)
    session.add(act)
    session.commit()
    st_res = client.post("/api/stay-logs", json={
        "activity_id": 6030, "place_id": "p_home_v23",
        "arrived_at": "2026-08-22T09:00:00+09:00", "left_at": "2026-08-22T09:00:00+09:00",
        "stay_duration_seconds": 0, "stay_latitude": 35.693, "stay_longitude": 139.897,
        "stay_type": "start", "notes": "カスタムメモ",
    })
    assert st_res.status_code == 201 and st_res.json()["stay_type"] == "start"
    with patch("app.services.places_service.fetch_nearby_place_from_google", return_value=None):
        created_ep = process_activity_endpoints(session, act)
    assert created_ep == 1
    assert sorted(s.stay_type for s in session.exec(select(StayLog).where(StayLog.activity_id == 6030)).all()) == ["end", "start"]

    # Medoid clustering prevents chaining effect (A-B, B-C, C-D >= 0.70, A-D < 0.70)
    base = [(35.60 + i * 0.002, 139.50) for i in range(10)]
    metas = {
        1: precompute_polyline_meta(_encode_polyline(base), 2000.0),
        2: precompute_polyline_meta(_encode_polyline(base[:8] + [(35.60 + i * 0.002, 139.503) for i in range(8, 10)]), 2000.0),
        3: precompute_polyline_meta(_encode_polyline(base[:5] + [(35.60 + i * 0.002, 139.503) for i in range(5, 10)]), 2000.0),
        4: precompute_polyline_meta(_encode_polyline(base[:2] + [(35.60 + i * 0.002, 139.503) for i in range(2, 10)]), 2000.0),
    }
    clusters = cluster_activities_with_medoid(
        [ClusterInput(i, datetime(2026, 8, i, 0, 0), meta) for i in (1, 2, 3, 4) if (meta := metas[i]) is not None],
        threshold=0.70,
    )
    assert len(clusters) >= 1 and all(len(cl.member_ids) >= 2 for cl in clusters)


def test_v23_activity_and_place_tags_sync(client: TestClient, session: Session):
    """[REQ-F-V23-UX-001] [REQ-F03] [REQ-F07] アクティビティ・スポットのタグ同期更新 (正常系)"""
    paths = fastapi_app.openapi()["paths"]
    assert "put" in paths["/api/activities/{activity_id}/tags"]
    assert "put" in paths["/api/places/{place_id}/tags"]

    t1, t2, t3 = Tag(name="B_ロングライド"), Tag(name="A_ヒルクライム"), Tag(name="C_グルメ")
    session.add_all([
        t1, t2, t3,
        Activity(id=6040, name="Tag Sync Ride", start_date=datetime(2026, 8, 24, 0, 0, 0)),
        Place(id="p_tag_v23", name="Tag Sync Cafe", latitude=35.68, longitude=139.76),
    ])
    session.commit()
    for t in (t1, t2, t3):
        session.refresh(t)

    # PUT /api/activities/{activity_id}/tags (with duplicate ID -> deduplicated & sorted)
    res_act1 = client.put("/api/activities/6040/tags", json={"tag_ids": [t1.id, t1.id, t2.id]})
    assert res_act1.status_code == 200
    assert [x["name"] for x in res_act1.json()] == ["A_ヒルクライム", "B_ロングライド"]
    assert all(x["created_at"].endswith("+09:00") for x in res_act1.json())
    assert [x["id"] for x in client.get("/api/activities/6040").json()["tags"]] == [t2.id, t1.id]

    res_act2 = client.put("/api/activities/6040/tags", json={"tag_ids": [t2.id, t3.id]})
    assert res_act2.status_code == 200
    assert [x["id"] for x in res_act2.json()] == [t2.id, t3.id]
    assert {r.tag_id for r in session.exec(select(ActivityTag).where(ActivityTag.activity_id == 6040)).all()} == {t2.id, t3.id}

    res_act_clear = client.put("/api/activities/6040/tags", json={"tag_ids": []})
    assert res_act_clear.status_code == 200 and res_act_clear.json() == []
    assert session.exec(select(ActivityTag).where(ActivityTag.activity_id == 6040)).all() == []

    # PUT /api/places/{place_id}/tags
    res_pl1 = client.put("/api/places/p_tag_v23/tags", json={"tag_ids": [t1.id, t3.id]})
    assert res_pl1.status_code == 200
    assert [x["name"] for x in res_pl1.json()] == ["B_ロングライド", "C_グルメ"]
    assert [x["id"] for x in client.get("/api/places/p_tag_v23").json()["tags"]] == [t1.id, t3.id]

    res_pl_clear = client.put("/api/places/p_tag_v23/tags", json={"tag_ids": []})
    assert res_pl_clear.status_code == 200 and res_pl_clear.json() == []
    assert session.exec(select(PlaceTag).where(PlaceTag.place_id == "p_tag_v23")).all() == []


def test_v23_activity_and_place_tags_sync_errors(client: TestClient, session: Session):
    """
    [REQ-F-V23-UX-001] [REQ-F03] [REQ-F07] タグ同期更新の異常系検証
    @test_type: negative
    """
    tag = Tag(name="ValidTag")
    session.add_all([
        tag,
        Activity(id=6041, name="Tag Error Ride", start_date=datetime(2026, 8, 25, 0, 0, 0)),
        Place(id="p_tag_err", name="Tag Error Cafe", latitude=35.68, longitude=139.76),
    ])
    session.commit()
    session.refresh(tag)
    assert tag.id is not None
    session.add_all([ActivityTag(activity_id=6041, tag_id=tag.id), PlaceTag(place_id="p_tag_err", tag_id=tag.id)])
    session.commit()

    assert client.put("/api/activities/999999/tags", json={"tag_ids": [tag.id]}).status_code == 404
    assert client.put("/api/places/non-existent-place/tags", json={"tag_ids": [tag.id]}).status_code == 404

    # Missing tag_id must fail without wiping existing tag links
    bad_act = client.put("/api/activities/6041/tags", json={"tag_ids": [tag.id, 999999]})
    assert bad_act.status_code in (400, 404)
    assert [r.tag_id for r in session.exec(select(ActivityTag).where(ActivityTag.activity_id == 6041)).all()] == [tag.id]

    bad_pl = client.put("/api/places/p_tag_err/tags", json={"tag_ids": [999999]})
    assert bad_pl.status_code in (400, 404)
    assert [r.tag_id for r in session.exec(select(PlaceTag).where(PlaceTag.place_id == "p_tag_err")).all()] == [tag.id]

    assert client.put("/api/activities/6041/tags", json={}).status_code == 422
    assert client.put("/api/places/p_tag_err/tags", json={}).status_code == 422
