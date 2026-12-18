"""
test_v23_exclusion_zones.py - Named Exclusion Zones & Spot Aggregation Tests.
Verifies [REQ-F-V23-EXCL-001], [REQ-F-V23-EXCL-002], [REQ-F-V23-GUARD-003], [REQ-F-V23-GUARD-005].
"""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlmodel import Session, select

from alembic import command as alembic_command
from app.core.auth import get_current_user
from app.core.config import settings
from app.main import app as fastapi_app
from app.models.activity import Activity
from app.models.category import PlaceCategory
from app.models.exclusion_zone import ExclusionZone
from app.models.place import Place
from app.models.stay_log import StayLog, StayLogImage
from app.models.tag import PlaceTag, Tag
from app.schemas.strava import StravaSyncRequest
from app.services.places_service import get_or_create_place_for_stop
from app.services.strava_service import _sync_single_activity

ROOT_DIR = Path(__file__).resolve().parents[2]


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


def test_exclusion_zones_alembic_0004_and_openapi(monkeypatch, tmp_path: Path):
    """[REQ-F-V23-EXCL-001] [REQ-F-V23-EXCL-002] Alembic 0004 upgrade/downgrade & OpenAPI contract."""
    paths = fastapi_app.openapi()["paths"]
    assert {"get", "post"}.issubset(paths["/api/exclusion-zones"].keys())
    assert {"put", "delete"}.issubset(paths["/api/exclusion-zones/{zone_id}"].keys())
    assert "post" in paths["/api/exclusion-zones/apply"]

    mig_db = tmp_path / "alembic_0004_check.db"
    mig_url = f"sqlite:///{mig_db}"
    alembic_cfg = AlembicConfig(str(ROOT_DIR / "backend" / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(ROOT_DIR / "backend" / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", mig_url)
    monkeypatch.setattr(settings, "DATABASE_URL", mig_url)

    assert ScriptDirectory.from_config(alembic_cfg).get_heads() == ["0004"]

    alembic_command.upgrade(alembic_cfg, "head")
    mig_engine = create_engine(mig_url)
    try:
        insp = inspect(mig_engine)
        assert "exclusion_zones" in insp.get_table_names()
        cols = {c["name"] for c in insp.get_columns("exclusion_zones")}
        assert {"id", "name", "latitude", "longitude", "radius_meters", "anchor_place_id", "created_at", "updated_at"}.issubset(cols)
        uniques = {tuple(u["column_names"]) for u in insp.get_unique_constraints("exclusion_zones")}
        assert ("name",) in uniques and ("anchor_place_id",) in uniques
    finally:
        mig_engine.dispose()

    alembic_command.downgrade(alembic_cfg, "0003")
    mig_engine_down = create_engine(mig_url)
    try:
        assert "exclusion_zones" not in inspect(mig_engine_down).get_table_names()
    finally:
        mig_engine_down.dispose()

    alembic_command.upgrade(alembic_cfg, "head")


def test_exclusion_zone_crud_anchor_sync_and_delete_history(client: TestClient, session: Session):
    """[REQ-F-V23-EXCL-002] CRUD, anchor Place sync on PUT, and StayLog history preservation on DELETE."""
    session.add(PlaceCategory(name="その他", icon="map-pin", sort_order=110))
    session.commit()
    assert client.get("/api/exclusion-zones").json() == []

    res_create = client.post(
        "/api/exclusion-zones",
        json={"name": "自宅", "latitude": 34.8492, "longitude": 135.6169, "radius_meters": 600.0},
    )
    assert res_create.status_code == 201
    z1 = res_create.json()
    assert z1["anchor_place_id"].startswith("zone_anchor_") and len(z1["anchor_place_id"]) == 24
    assert z1["stay_log_count"] == 0 and z1["created_at"].endswith("+09:00")

    anchor1 = session.get(Place, z1["anchor_place_id"])
    assert anchor1 is not None and anchor1.name == "自宅" and anchor1.address == "除外拠点: 自宅"
    assert anchor1.exclude_from_analytics is True and anchor1.exclusion_locked is True

    res_put = client.put(
        f"/api/exclusion-zones/{z1['id']}",
        json={"name": "高槻自宅", "latitude": 34.8505, "longitude": 135.6180, "radius_meters": 750.0},
    )
    assert res_put.status_code == 200
    assert res_put.json()["name"] == "高槻自宅" and res_put.json()["radius_meters"] == 750.0
    session.refresh(anchor1)
    assert anchor1.name == "高槻自宅" and anchor1.address == "除外拠点: 高槻自宅"
    assert anchor1.latitude == 34.8505 and anchor1.longitude == 135.6180

    # DELETE with 0 StayLogs deletes both zone and anchor Place
    res_del0 = client.delete(f"/api/exclusion-zones/{z1['id']}")
    assert res_del0.status_code == 200
    assert res_del0.json() == {"status": "deleted", "id": z1["id"], "anchor_place_deleted": True}
    assert session.get(ExclusionZone, z1["id"]) is None and session.get(Place, z1["anchor_place_id"]) is None

    # DELETE with >=1 StayLogs keeps anchor Place with exclude_from_analytics=True
    z2 = client.post("/api/exclusion-zones", json={"name": "瑞江ルミエール", "latitude": 35.6940, "longitude": 139.8990}).json()
    session.add(Activity(id=8101, name="履歴テスト", start_date=datetime(2026, 9, 1, 0, 0, 0)))
    session.add(
        StayLog(
            activity_id=8101, place_id=z2["anchor_place_id"],
            arrived_at=datetime(2026, 9, 1, 1, 0, 0), left_at=datetime(2026, 9, 1, 1, 10, 0),
            stay_duration_seconds=600, stay_latitude=35.6940, stay_longitude=139.8990, stay_type="stop",
        )
    )
    session.commit()
    assert client.get("/api/exclusion-zones").json()[0]["stay_log_count"] == 1

    res_del1 = client.delete(f"/api/exclusion-zones/{z2['id']}")
    assert res_del1.status_code == 200 and res_del1.json()["anchor_place_deleted"] is False
    assert session.get(ExclusionZone, z2["id"]) is None
    preserved = session.get(Place, z2["anchor_place_id"])
    assert preserved is not None and preserved.exclude_from_analytics is True


def test_exclusion_zone_crud_validation_and_error_cases(client: TestClient):
    """
    [REQ-F-V23-EXCL-002] 重複名409・不正半径/緯度経度/空文字422・未存在404検証
    @test_type: negative
    """
    z1 = client.post("/api/exclusion-zones", json={"name": "自宅", "latitude": 34.8492, "longitude": 135.6169}).json()
    z2 = client.post("/api/exclusion-zones", json={"name": "職場", "latitude": 34.7000, "longitude": 135.5000}).json()

    assert client.post("/api/exclusion-zones", json={"name": " 自宅 ", "latitude": 34.85, "longitude": 135.62}).status_code == 409
    assert client.put(f"/api/exclusion-zones/{z2['id']}", json={"name": "自宅"}).status_code == 409

    for bad_payload in [
        {"name": "   ", "latitude": 35.0, "longitude": 135.0, "radius_meters": 600.0},
        {"name": "X", "latitude": 91.0, "longitude": 135.0, "radius_meters": 600.0},
        {"name": "X", "latitude": 35.0, "longitude": -181.0, "radius_meters": 600.0},
        {"name": "X", "latitude": 35.0, "longitude": 135.0, "radius_meters": 49.0},
        {"name": "X", "latitude": 35.0, "longitude": 135.0, "radius_meters": 5001.0},
    ]:
        assert client.post("/api/exclusion-zones", json=bad_payload).status_code == 422

    assert client.put(f"/api/exclusion-zones/{z1['id']}", json={"radius_meters": 40.0}).status_code == 422
    assert client.put(f"/api/exclusion-zones/{z1['id']}", json={"name": None}).status_code == 422
    assert client.put("/api/exclusion-zones/999999", json={"name": "Missing"}).status_code == 404
    assert client.delete("/api/exclusion-zones/999999").status_code == 404


def test_strava_sync_start_stop_end_prioritizes_zone_without_google_api(
    client: TestClient, session: Session
):
    """[REQ-F-V23-EXCL-001] [REQ-F-V23-EXCL-002] start/stop/end の最短拠点優先集約と Places API 非呼出"""
    z_home = client.post("/api/exclusion-zones", json={"name": "自宅", "latitude": 34.8492, "longitude": 135.6169, "radius_meters": 600.0}).json()
    z_sub = client.post("/api/exclusion-zones", json={"name": "高槻駅", "latitude": 34.8515, "longitude": 135.6195, "radius_meters": 600.0}).json()
    session.add(Place(id="p_50m_cache", name="近隣地蔵尊", latitude=34.8493, longitude=135.6170))
    session.commit()

    with patch("app.services.places_service.fetch_nearby_place_from_google") as mock_google:
        mock_google.return_value = ("ChIJ_outside", "遠方カフェ", "大阪府", "カフェ")

        assert get_or_create_place_for_stop(session, 34.8493, 135.6170).id == z_home["anchor_place_id"]
        assert get_or_create_place_for_stop(session, 34.8514, 135.6194).id == z_sub["anchor_place_id"]
        assert mock_google.call_count == 0

        poly = _encode_polyline([(34.8494, 135.6171), (34.8600, 135.6300), (34.8514, 135.6194)])
        act_data = {
            "id": 8201, "name": "拠点集約ライド", "start_date": "2026-09-02T00:00:00Z",
            "distance": 5000.0, "moving_time": 1200, "elapsed_time": 2400, "total_elevation_gain": 20.0,
            "map": {"summary_polyline": poly},
        }
        streams = {
            "latlng": {"data": [[34.8494, 135.6171], [34.8495, 135.6171], [34.8514, 135.6194]]},
            "time": {"data": [0, 1200, 2400]},
        }
        with patch("app.services.strava_service.fetch_strava_activity_detail", return_value=None), \
             patch("app.services.strava_service.fetch_strava_streams", return_value=streams):
            _sync_single_activity(
                session=session, client=None, access_token="tok", act_data=act_data, default_bike_id=None,  # type: ignore[arg-type]
                req=StravaSyncRequest(detect_stops=True, detect_endpoints=True, fetch_elevation=False, fetch_weather=False, match_routes=False),
            )
        assert mock_google.call_count == 0
        assert get_or_create_place_for_stop(session, 35.0000, 135.7500).id == "ChIJ_outside"
        assert mock_google.call_count == 1

    logs = session.exec(select(StayLog).where(StayLog.activity_id == 8201)).all()
    by_type = {log.stay_type: log for log in logs}
    assert set(by_type.keys()) == {"start", "stop", "end"}
    assert by_type["start"].place_id == z_home["anchor_place_id"]
    assert by_type["stop"].place_id == z_home["anchor_place_id"]
    assert by_type["end"].place_id == z_sub["anchor_place_id"]


def test_apply_exclusion_zones_dry_run_merge_tags_and_locks(client: TestClient, session: Session):
    """[REQ-F-V23-EXCL-001] [REQ-F-V23-EXCL-002] [REQ-F-V23-GUARD-003] [REQ-F-V23-GUARD-005] 一括集約検証"""
    empty_res = client.post("/api/exclusion-zones/apply", json={"dry_run": True})
    assert empty_res.status_code == 200 and empty_res.json()["zone_count"] == 0

    z_home = client.post("/api/exclusion-zones", json={"name": "自宅", "latitude": 34.8492, "longitude": 135.6169, "radius_meters": 600.0}).json()
    z_sub = client.post("/api/exclusion-zones", json={"name": "サブ拠点", "latitude": 34.8520, "longitude": 135.6200, "radius_meters": 600.0}).json()

    p_manual = client.post("/api/places", json={"id": "p_manual_in_zone", "name": "手動スポット", "latitude": 34.8495, "longitude": 135.6172})
    assert p_manual.status_code == 201 and p_manual.json()["exclude_from_analytics"] is True

    # Backward-compatible apply-exclusion-radius references exclusion_zones
    compat_dry = client.post("/api/places/apply-exclusion-radius", json={"dry_run": True})
    assert compat_dry.status_code == 200 and set(compat_dry.json()["matched_anchors"]) == {"自宅", "サブ拠点"}

    t_shared, t_unique = Tag(name="共有タグ"), Tag(name="固有タグ")
    act = Activity(id=8301, name="集約対象ライド", start_date=datetime(2026, 9, 3, 0, 0, 0))
    session.add_all([
        Place(id="p_jizo", name="西之川原一丁目 地蔵尊", latitude=34.8493, longitude=135.6170, exclude_from_analytics=True, exclusion_locked=True),
        Place(id="p_keep_analytics", name="お気に入り喫茶", latitude=34.8496, longitude=135.6171, exclude_from_analytics=False, exclusion_locked=True),
        Place(id="p_near_sub", name="駅前バス停", latitude=34.8519, longitude=135.6199, exclude_from_analytics=False, exclusion_locked=False),
        Place(id="p_far_cafe", name="京都カフェ", latitude=35.0116, longitude=135.7681, exclude_from_analytics=False, exclusion_locked=False),
        t_shared, t_unique, act,
    ])
    session.commit()
    session.refresh(t_shared)
    session.refresh(t_unique)
    assert t_shared.id is not None and t_unique.id is not None

    session.add_all([
        PlaceTag(place_id=z_home["anchor_place_id"], tag_id=t_shared.id),
        PlaceTag(place_id="p_jizo", tag_id=t_shared.id),
        PlaceTag(place_id="p_jizo", tag_id=t_unique.id),
    ])
    stay_jizo = StayLog(
        activity_id=8301, place_id="p_jizo",
        arrived_at=datetime(2026, 9, 3, 1, 0, 0), left_at=datetime(2026, 9, 3, 1, 15, 0),
        stay_duration_seconds=900, stay_latitude=34.8493, stay_longitude=135.6170,
        stay_type="start", notes="元メモ保持",
    )
    stay_keep = StayLog(
        activity_id=8301, place_id="p_keep_analytics",
        arrived_at=datetime(2026, 9, 3, 2, 0, 0), left_at=datetime(2026, 9, 3, 2, 30, 0),
        stay_duration_seconds=1800, stay_latitude=34.8496, stay_longitude=135.6171,
        stay_type="stop", notes="分析対象ロック",
    )
    stay_far = StayLog(
        activity_id=8301, place_id="p_far_cafe",
        arrived_at=datetime(2026, 9, 3, 3, 0, 0), left_at=datetime(2026, 9, 3, 3, 30, 0),
        stay_duration_seconds=1800, stay_latitude=35.0116, stay_longitude=135.7681, stay_type="stop",
    )
    session.add_all([stay_jizo, stay_keep, stay_far])
    session.commit()
    session.refresh(stay_jizo)
    assert stay_jizo.id is not None
    session.add(StayLogImage(stay_log_id=stay_jizo.id, image_url="/api/images/stay_images/k.webp"))
    session.commit()

    dry = client.post("/api/exclusion-zones/apply", json={"dry_run": True}).json()
    assert (dry["dry_run"], dry["zone_count"], dry["target_place_count"], dry["skipped_locked_count"]) == (True, 2, 3, 1)
    assert (dry["reassigned_stay_logs_count"], dry["migrated_place_tags_count"], dry["deleted_places_count"]) == (1, 1, 3)
    preview_map = {item["place_id"]: item for item in dry["preview_items"]}
    assert preview_map["p_near_sub"]["target_zone_id"] == z_sub["id"]
    assert preview_map["p_jizo"]["target_zone_id"] == z_home["id"]
    assert session.get(Place, "p_jizo") is not None

    real = client.post("/api/exclusion-zones/apply", json={"dry_run": False}).json()
    assert (real["dry_run"], real["reassigned_stay_logs_count"], real["migrated_place_tags_count"], real["deleted_places_count"], real["skipped_locked_count"]) == (False, 1, 1, 3, 1)
    assert session.get(Place, "p_jizo") is None and session.get(Place, "p_near_sub") is None
    assert session.get(Place, "p_keep_analytics") is not None and session.get(Place, "p_far_cafe") is not None

    updated_stay = session.get(StayLog, stay_jizo.id)
    assert updated_stay is not None and updated_stay.place_id == z_home["anchor_place_id"]
    assert updated_stay.notes == "元メモ保持" and updated_stay.stay_type == "start"
    assert len(session.exec(select(StayLogImage).where(StayLogImage.stay_log_id == stay_jizo.id)).all()) == 1
    assert {pt.tag_id for pt in session.exec(select(PlaceTag).where(PlaceTag.place_id == z_home["anchor_place_id"])).all()} == {t_shared.id, t_unique.id}

    dash = client.get("/api/analytics/dashboard").json()
    assert all(r["place_id"] != z_home["anchor_place_id"] for r in dash["ranking"])
    heatmap = client.get("/api/analytics/heatmap?year=all").json()
    assert all(m["place_id"] != z_home["anchor_place_id"] for m in heatmap["markers"])

    ov = client.post("/api/exclusion-zones/apply", json={"dry_run": False, "overwrite_manual": True, "delete_merged_places": False}).json()
    assert ov["reassigned_stay_logs_count"] == 1 and ov["deleted_places_count"] == 0
    assert session.get(Place, "p_keep_analytics") is not None
    updated_keep_stay = session.get(StayLog, stay_keep.id)
    assert updated_keep_stay is not None and updated_keep_stay.place_id == z_home["anchor_place_id"]


def test_exclusion_zones_auth_and_invalid_apply_payload(client: TestClient, session: Session, monkeypatch):
    """
    [REQ-F-V23-EXCL-002] IAP未認証401およびapply不正リクエスト422検証
    @test_type: negative
    """
    assert client.post("/api/exclusion-zones/apply", json={"dry_run": "invalid_bool"}).status_code == 422

    saved_overrides = dict(fastapi_app.dependency_overrides)
    fastapi_app.dependency_overrides.pop(get_current_user, None)
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "ALLOW_LOCAL_AUTH_BYPASS", False)
    try:
        unauth_client = TestClient(fastapi_app)
        assert unauth_client.get("/api/exclusion-zones").status_code == 401
        assert unauth_client.post("/api/exclusion-zones/apply", json={"dry_run": True}).status_code == 401
    finally:
        fastapi_app.dependency_overrides = saved_overrides
