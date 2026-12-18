import os
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.datetime_utils import JST, utc_now_naive
from app.models.activity import Activity
from app.models.bike import Bike
from app.models.category import PlaceCategory
from app.models.place import Place
from app.models.route import Route
from app.models.stay_log import StayLog, StayLogImage
from app.models.tag import Tag
from app.services.strava_parser import backfill_activity_endpoints


def _assert_jst_iso_close_to_now(iso_str: str, reference_utc: datetime, max_diff_seconds: float = 60.0) -> None:
    assert iso_str.endswith("+09:00")
    parsed = datetime.fromisoformat(iso_str)
    assert parsed.utcoffset() == timedelta(hours=9)
    diff = abs((parsed.astimezone(timezone.utc) - reference_utc).total_seconds())
    assert diff < max_diff_seconds


def test_tz_tokyo_utc_naive_defaults_and_updates(client: TestClient, session: Session, monkeypatch) -> None:
    """[REQ-NF06] TZ=Asia/Tokyo 環境下でも各モデル・サービスの created_at/updated_at が UTC naive 保存＋JST返却になる"""
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    if hasattr(time, "tzset"):
        time.tzset()
    try:
        now_utc = datetime.now(timezone.utc)
        now_naive_ref = now_utc.replace(tzinfo=None)

        cat = PlaceCategory(name="TZテストカテゴリ")
        tag = Tag(name="TZテストタグ")
        route = Route(name="TZテストルート", summary_polyline="_p~iF~ps|U_ulLnnqC_mqNvxq`@")
        place = Place(id="tz_place_1", name="TZスポット", latitude=35.68, longitude=139.76)
        bike = Bike(bike_code="TZ-BIKE-1", name="TZバイク")
        act = Activity(id=9901, name="TZライド", start_date=datetime(2026, 8, 23, 0, 30, 0))
        session.add_all([cat, tag, route, place, bike, act])
        session.commit()
        for obj in (cat, tag, route, place, bike, act):
            session.refresh(obj)
            assert abs((obj.created_at - now_naive_ref).total_seconds()) < 10.0

        stay = StayLog(
            activity_id=9901,
            place_id="tz_place_1",
            arrived_at=datetime(2026, 8, 23, 1, 0, 0),
            left_at=datetime(2026, 8, 23, 1, 10, 0),
            stay_duration_seconds=600,
            stay_latitude=35.68,
            stay_longitude=139.76,
        )
        session.add(stay)
        session.commit()
        session.refresh(stay)
        assert abs((stay.created_at - now_naive_ref).total_seconds()) < 10.0

        img = StayLogImage(stay_log_id=stay.id or 0, image_url="/static/uploads/tz.webp")
        session.add(img)
        session.commit()
        session.refresh(img)
        assert abs((img.created_at - now_naive_ref).total_seconds()) < 10.0

        # Update via API and verify no double +9h offset
        assert bike.id is not None and cat.id is not None and route.id is not None
        assert stay.id is not None and img.id is not None
        act_res = client.put("/api/activities/9901", json={"name": "TZライド改"})
        assert act_res.status_code == 200
        _assert_jst_iso_close_to_now(act_res.json()["updated_at"], now_utc)

        bike_res = client.put(
            f"/api/bikes/{bike.id}",
            json={"name": "TZバイク改", "registered_at": "2026-08-23T09:30:00+09:00"},
        )
        assert bike_res.status_code == 200
        _assert_jst_iso_close_to_now(bike_res.json()["updated_at"], now_utc)
        assert bike_res.json()["registered_at"] == "2026-08-23T09:30:00+09:00"

        cat_res = client.put(f"/api/place-categories/{cat.id}", json={"description": "更新"})
        assert cat_res.status_code == 200
        _assert_jst_iso_close_to_now(cat_res.json()["updated_at"], now_utc)

        route_res = client.put(f"/api/routes/{route.id}", json={"name": "TZルート改"})
        assert route_res.status_code == 200
        _assert_jst_iso_close_to_now(route_res.json()["updated_at"], now_utc)

        place_res = client.put("/api/places/tz_place_1", json={"name": "TZスポット改"})
        assert place_res.status_code == 200
        _assert_jst_iso_close_to_now(place_res.json()["updated_at"], now_utc)

        stay_res = client.put(f"/api/stay-logs/{stay.id}", json={"notes": "TZメモ"})
        assert stay_res.status_code == 200
        _assert_jst_iso_close_to_now(stay_res.json()["updated_at"], now_utc)

        img_res = client.put(f"/api/stay-logs/images/{img.id}", json={"comment": "TZ写真"})
        assert img_res.status_code == 200
        _assert_jst_iso_close_to_now(img_res.json()["updated_at"], now_utc)
    finally:
        monkeypatch.undo()
        if hasattr(time, "tzset") and "TZ" not in os.environ:
            time.tzset()
        elif hasattr(time, "tzset"):
            time.tzset()


def test_bike_registered_at_and_place_stay_log_jst_schemas(client: TestClient, session: Session) -> None:
    """[REQ-NF06] [REQ-F-V23-EXCL-001] Bike・Place・StayLog 系APIの日時出力がすべて JST (+09:00) で返ること"""
    bike_create = client.post(
        "/api/bikes",
        json={
            "bike_code": "BIKE-JST-01",
            "name": "JST Road",
            "registered_at": "2026-08-24T00:15:00Z",
        },
    )
    assert bike_create.status_code == 201
    bike_json = bike_create.json()
    assert bike_json["registered_at"] == "2026-08-24T09:15:00+09:00"
    assert bike_json["created_at"].endswith("+09:00")

    act = Activity(id=9902, name="詳細JSTライド", start_date=datetime(2026, 8, 23, 0, 30, 0))
    place = Place(id="jst_place_2", name="JSTカフェ", latitude=35.68, longitude=139.76)
    session.add_all([act, place])
    session.commit()
    stay = StayLog(
        activity_id=9902,
        place_id="jst_place_2",
        arrived_at=datetime(2026, 8, 23, 1, 0, 0),
        left_at=datetime(2026, 8, 23, 1, 30, 0),
        stay_duration_seconds=1800,
        stay_latitude=35.68,
        stay_longitude=139.76,
    )
    session.add(stay)
    session.commit()
    session.refresh(stay)

    places_list = client.get("/api/places").json()["items"]
    p_item = next(p for p in places_list if p["id"] == "jst_place_2")
    assert p_item["created_at"].endswith("+09:00")
    assert p_item["updated_at"].endswith("+09:00")

    place_detail = client.get("/api/places/jst_place_2").json()
    assert place_detail["created_at"].endswith("+09:00")
    assert place_detail["stay_logs"][0]["arrived_at"] == "2026-08-23T10:00:00+09:00"
    assert place_detail["stay_logs"][0]["activity_start_date"] == "2026-08-23T09:30:00+09:00"

    stay_list = client.get("/api/stay-logs").json()
    assert stay_list[0]["arrived_at"] == "2026-08-23T10:00:00+09:00"
    assert stay_list[0]["created_at"].endswith("+09:00")

    stay_detail = client.get(f"/api/stay-logs/{stay.id}").json()
    assert stay_detail["arrived_at"] == "2026-08-23T10:00:00+09:00"
    assert stay_detail["place"]["created_at"].endswith("+09:00")


def test_strava_parser_backfill_utc_cutoff(session: Session) -> None:
    """[REQ-NF06] backfill_activity_endpoints が UTC naive 同士で cutoff 比較を行うこと"""
    poly = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    now_naive = utc_now_naive()
    recent_act = Activity(
        id=9911,
        name="Recent UTC Act",
        start_date=now_naive - timedelta(days=30) + timedelta(hours=2),
        summary_polyline=poly,
    )
    old_act = Activity(
        id=9912,
        name="Old UTC Act",
        start_date=now_naive - timedelta(days=30) - timedelta(hours=2),
        summary_polyline=poly,
    )
    session.add_all([recent_act, old_act])
    session.commit()

    place = Place(id="cutoff_place", name="境界スポット", latitude=38.5, longitude=-120.2)
    session.add(place)
    session.commit()

    with patch("app.services.strava_parser.get_or_create_place_for_stop", return_value=place):
        result = backfill_activity_endpoints(session, all_activities=False, limit_months=1)

    assert result["processed_activities"] == 1
    assert result["created_endpoint_logs"] == 2


def test_analytics_jst_boundary_grouping_and_schemas(client: TestClient, session: Session) -> None:
    """[REQ-NF06] [REQ-F-V23-ELEV-001] [REQ-F-V23-WTH-001] analytics 集計の JST(+09:00) 境界補正とスキーマ検証"""
    # Empty heatmap fallback year should be JST year
    empty_heat = client.get("/api/analytics/heatmap").json()
    assert empty_heat["available_years"] == [str(datetime.now(JST).year)]

    poly = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    route = Route(name="境界テストルート", summary_polyline=poly)
    bike = Bike(bike_code="ANA-BIKE", name="集計バイク")
    place = Place(id="ana_place_1", name="集計スポット", latitude=35.68, longitude=139.76)
    session.add_all([route, bike, place])
    session.commit()
    session.refresh(route)
    session.refresh(bike)

    # 9101: 2025-12-31T16:00:00Z == 2026-01-01T01:00:00+09:00 (JST 2026 / 2026-01)
    # 9102: 2025-12-31T14:59:59Z == 2025-12-31T23:59:59+09:00 (JST 2025 / 2025-12)
    # 9103: 2026-08-31T16:00:00Z == 2026-09-01T01:00:00+09:00 (JST 2026-09)
    # 9104: 2026-08-30T16:00:00Z == 2026-08-31T01:00:00+09:00 (Mon JST -> 2026-W36, UTC Sun -> W35)
    acts = [
        Activity(
            id=9101, name="元旦ライド", bike_id=bike.id, route_id=route.id,
            start_date=datetime(2025, 12, 31, 16, 0, 0), distance=10000.0, summary_polyline=poly,
        ),
        Activity(
            id=9102, name="大晦日ライド", bike_id=bike.id,
            start_date=datetime(2025, 12, 31, 14, 59, 59), distance=5000.0, summary_polyline=poly,
        ),
        Activity(
            id=9103, name="九月朔日ライド", bike_id=bike.id,
            start_date=datetime(2026, 8, 31, 16, 0, 0), distance=20000.0, summary_polyline=poly,
        ),
        Activity(
            id=9104, name="週境界ライド", bike_id=bike.id,
            start_date=datetime(2026, 8, 30, 16, 0, 0), distance=15000.0, summary_polyline=poly,
        ),
    ]
    session.add_all(acts)
    session.commit()

    stay = StayLog(
        activity_id=9101,
        place_id="ana_place_1",
        arrived_at=datetime(2025, 12, 31, 16, 30, 0),
        left_at=datetime(2025, 12, 31, 16, 45, 0),
        stay_duration_seconds=900,
        stay_latitude=35.68,
        stay_longitude=139.76,
    )
    session.add(stay)
    session.commit()

    annual = {m["period"]: m for m in client.get("/api/analytics/metrics?range_type=annual").json()["metrics"]}
    assert annual["2025年"]["ride_count"] == 1
    assert annual["2026年"]["ride_count"] == 3

    monthly = {m["period"]: m for m in client.get("/api/analytics/metrics?range_type=monthly").json()["metrics"]}
    assert monthly["2025-12"]["ride_count"] == 1
    assert monthly["2026-01"]["ride_count"] == 1
    assert monthly["2026-08"]["ride_count"] == 1
    assert monthly["2026-09"]["ride_count"] == 1

    weekly = {m["period"]: m for m in client.get("/api/analytics/metrics?range_type=weekly").json()["metrics"]}
    assert "2026-W36" in weekly
    assert weekly["2026-W36"]["ride_count"] == 2  # 9104 (Aug 31 JST) + 9103 (Sep 1 JST)
    assert "2026-W35" not in weekly

    dash = client.get("/api/analytics/dashboard").json()
    assert dash["recent_activities"][0]["start_date"].endswith("+09:00")
    assert dash["ranking"][0]["last_visited_at"] == "2026-01-01T01:30:00+09:00"

    heat_2026 = client.get("/api/analytics/heatmap?year=2026").json()
    assert heat_2026["available_years"] == ["2026", "2025"]
    polyline_ids = {p["activity_id"] for p in heat_2026["polylines"]}
    assert polyline_ids == {9103, 9104}
    assert all(p["start_date"].endswith("+09:00") for p in heat_2026["polylines"])
    assert len(heat_2026["routes"]) == 1
    assert [a["id"] for a in heat_2026["routes"][0]["activities"]] == [9101]
    assert heat_2026["routes"][0]["activities"][0]["start_date"] == "2026-01-01T01:00:00+09:00"
    assert len(heat_2026["markers"]) == 1
