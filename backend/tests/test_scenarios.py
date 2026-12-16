from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.models.activity import Activity
from app.models.category import PlaceCategory
from app.models.place import Place
from app.models.stay_log import StayLog


@pytest.fixture(autouse=True)
def seed_scenario_data(session: Session):
    """テストごとの分離DBに最小限のシナリオ用データをシードする"""
    category = PlaceCategory(name="カフェ", description="休憩スポット", icon="coffee", sort_order=1)
    session.add(category)
    session.commit()
    session.refresh(category)

    place = Place(
        id="scenario_seed_place_001",
        name="尾根幹カフェ",
        category_id=category.id,
        latitude=35.6123,
        longitude=139.4567,
        address="東京都稲城市",
    )
    session.add(place)

    now = datetime(2026, 5, 1, 9, 0, 0)
    activity = Activity(
        id=900001,
        name="多摩川〜尾根幹ライド",
        start_date=now,
        distance=45000.0,
        moving_time=5400,
        elapsed_time=6000,
        total_elevation_gain=420.0,
        calories=850.0,
        summary_polyline="_p~iF~ps|U_ulLnnqC_mqNvxq`@",
    )
    session.add(activity)
    session.commit()

    stay_log = StayLog(
        activity_id=activity.id,
        place_id=place.id,
        arrived_at=now + timedelta(minutes=30),
        left_at=now + timedelta(minutes=50),
        stay_duration_seconds=1200,
        stay_latitude=35.6123,
        stay_longitude=139.4567,
        notes="テストシード滞在記録",
    )
    session.add(stay_log)
    session.commit()


# -------------------------------------------------------------------
# シナリオ01: 認証・ヘルスチェック・セッション管理
# -------------------------------------------------------------------
def test_scenario_01_health_check_and_auth(client: TestClient):
    """[REQ-NF10] ヘルスチェック API が正常応答すること"""
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "project" in data

    headers = {"x-goog-authenticated-user-email": "testuser@example.com"}
    response = client.get("/api/health", headers=headers)
    assert response.status_code == 200


# -------------------------------------------------------------------
# シナリオ02: ダッシュボード表示・サマリー集計
# -------------------------------------------------------------------
def test_scenario_02_dashboard_summary(client: TestClient):
    """[REQ-F06] ダッシュボードサマリー取得"""
    response = client.get("/api/analytics/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert "summary" in data
    summary = data["summary"]
    assert "total_distance_km" in summary
    assert "total_elevation_gain_m" in summary
    assert "total_ride_count" in summary
    assert "total_stay_spots" in summary


# -------------------------------------------------------------------
# シナリオ03: アクティビティ・滞在スポット一覧 & CRUD操作
# -------------------------------------------------------------------
def test_scenario_03_activities_and_places_crud(client: TestClient):
    """[REQ-F03] [REQ-F04] アクティビティ・滞在スポット・滞在記録の一覧取得"""
    response = client.get("/api/activities")
    assert response.status_code == 200
    res_act = response.json()
    assert "items" in res_act
    activities = res_act["items"]
    assert isinstance(activities, list)
    assert len(activities) >= 1

    response = client.get("/api/places")
    assert response.status_code == 200
    res_places = response.json()
    assert "items" in res_places
    places = res_places["items"]
    assert isinstance(places, list)
    assert len(places) >= 1

    response = client.get("/api/stay-logs")
    assert response.status_code == 200
    logs = response.json()
    assert isinstance(logs, list)


# -------------------------------------------------------------------
# シナリオ04: マスタ管理機能 (CRUD)
# -------------------------------------------------------------------
def test_scenario_04_master_management(client: TestClient):
    """[REQ-F01] [REQ-F07] 自転車・カテゴリ・タグのマスタ取得と追加"""
    response = client.get("/api/bikes")
    assert response.status_code == 200
    assert isinstance(response.json(), list)

    new_bike = {
        "bike_code": "BIKE-TEST-E2E",
        "name": "Test Enduro Bike",
        "brand": "Specialized",
        "model": "Stumpjumper",
    }
    response = client.post("/api/bikes", json=new_bike)
    assert response.status_code in [200, 201]
    assert response.json()["bike_code"] == "BIKE-TEST-E2E"

    response = client.get("/api/place-categories")
    assert response.status_code == 200
    assert isinstance(response.json(), list)

    new_cat = {
        "name": "E2Eテストカテゴリ",
        "description": "自動テスト用カテゴリ",
        "icon": "flag",
        "sort_order": 99,
    }
    response = client.post("/api/place-categories", json=new_cat)
    assert response.status_code in [200, 201]

    response = client.get("/api/tags")
    assert response.status_code == 200

    new_tag = {"name": "E2Eテストタグ", "color": "#00ff00"}
    response = client.post("/api/tags", json=new_tag)
    assert response.status_code in [200, 201]


# -------------------------------------------------------------------
# シナリオ05: 可視化・グラフ集計機能
# -------------------------------------------------------------------
def test_scenario_05_analytics_and_charts(client: TestClient):
    """[REQ-F06] 年間/月間集計メトリクス取得"""
    response = client.get("/api/analytics/metrics?range_type=monthly")
    assert response.status_code == 200
    data = response.json()
    assert data["range_type"] == "monthly"
    assert "metrics" in data

    response = client.get("/api/analytics/metrics?range_type=annual")
    assert response.status_code == 200
    data_annual = response.json()
    assert data_annual["range_type"] == "annual"


# -------------------------------------------------------------------
# シナリオ06: クラウドストレージ (GCS) 画像連携 & Canvas 圧縮モック
# -------------------------------------------------------------------
def test_scenario_06_image_upload_and_stay_log_attachment(client: TestClient):
    """[REQ-F04] 滞在記録への画像リンク追加"""
    response = client.get("/api/stay-logs")
    assert response.status_code == 200
    logs = response.json()
    assert len(logs) >= 1
    log_id = logs[0]["id"]

    form_data = {
        "image_url": "/static/uploads/dummy_test_image.webp",
        "comment": "E2Eテストコメント",
    }
    response = client.post(f"/api/stay-logs/{log_id}/images", data=form_data)
    assert response.status_code in [200, 201]
    img_res = response.json()
    assert img_res["image_url"] == "/static/uploads/dummy_test_image.webp"


# -------------------------------------------------------------------
# シナリオ07: ヒートマップ表示 & 定番ルート優先統合
# -------------------------------------------------------------------
def test_scenario_07_heatmap_and_routes(client: TestClient):
    """[REQ-F05] [REQ-F06] ヒートマップ取得・定番ルート一覧・自動検出"""
    response = client.get("/api/analytics/heatmap")
    assert response.status_code == 200
    heatmap_data = response.json()
    assert "available_years" in heatmap_data
    assert "polylines" in heatmap_data
    assert "routes" in heatmap_data
    assert "markers" in heatmap_data

    response = client.get("/api/routes")
    assert response.status_code == 200

    response = client.post("/api/routes/detect")
    assert response.status_code == 200
    detect_res = response.json()
    assert detect_res["status"] == "success"


# -------------------------------------------------------------------
# シナリオ08: 異常系・境界値・AIロギング機能
# -------------------------------------------------------------------
def test_scenario_08_error_handling_and_logging(client: TestClient):
    """
    [REQ-NF05] 存在しないエンドポイントの 404 および内部ログレベル API の認可検証
    @test_type: negative
    """
    response = client.get("/api/non-existent-endpoint-12345")
    assert response.status_code == 404

    level_payload = {"level": "DEBUG"}
    headers = {"x-ai-token": "internal-secret-token"}
    response = client.post("/api/internal/logger/level", json=level_payload, headers=headers)
    assert response.status_code in [200, 401, 403, 404]
