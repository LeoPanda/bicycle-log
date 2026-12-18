"""
test_v23_elevation_weather.py - v2.3.0 Elevation Profile & Weather Stage 1 Tests.
Verifies [REQ-F-V23-ELEV-001..004], [REQ-F-V23-WTH-001..004], and pure-read / negative-cache contracts.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.models.activity import Activity
from app.models.elevation_profile import ActivityElevationProfile
from app.models.place import Place
from app.models.route import Route
from app.models.stay_log import StayLog
from app.models.weather import ActivityWeather
from app.services.elevation_service import (
    GRADE_COLOR_RULES,
    build_elevation_profile_from_streams,
    get_grade_color,
)
from app.services.strava_client import StravaClientError, StravaRateLimitError
from app.services.weather_service import (
    OPEN_METEO_ARCHIVE_URL,
    OPEN_METEO_FORECAST_URL,
    aggregate_open_meteo_hourly,
    compute_jst_ride_window,
    wmo_code_to_label,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
GOLDEN_DIR = ROOT_DIR / "tests" / "fixtures" / "golden"


def _mock_http_response(status_code: int, json_data=None, text: str = "") -> httpx.Response:
    req = httpx.Request("GET", "https://mock.open-meteo.test")
    if json_data is not None:
        return httpx.Response(status_code=status_code, json=json_data, request=req)
    return httpx.Response(status_code=status_code, text=text, request=req)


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


def test_v23_elevation_golden_fixture_and_colors():
    """[REQ-F-V23-ELEV-002] [REQ-F-V23-ELEV-003] Golden Fixture と勾配4色半開区間判定を検証"""
    streams = json.loads((GOLDEN_DIR / "strava_streams_sample.json").read_text(encoding="utf-8"))
    expected = json.loads(
        (GOLDEN_DIR / "elevation_profile_expected.json").read_text(encoding="utf-8")
    )

    actual = build_elevation_profile_from_streams(streams)
    assert actual["status"] == expected["status"]
    assert actual["point_count"] == expected["point_count"]
    assert actual["min_elevation_m"] == expected["min_elevation_m"]
    assert actual["max_elevation_m"] == expected["max_elevation_m"]
    assert actual["max_grade_pct"] == expected["max_grade_pct"]
    assert actual["points"] == expected["points"]

    rules = expected["grade_color_rules"]
    assert GRADE_COLOR_RULES == rules
    color_cases = [
        (-3.5, rules["lt_5"]), (0.0, rules["lt_5"]), (4.99, rules["lt_5"]),
        (5.0, rules["5_to_10"]), (9.99, rules["5_to_10"]),
        (10.0, rules["10_to_15"]), (14.99, rules["10_to_15"]),
        (15.0, rules["gte_15"]), (24.0, rules["gte_15"]),
    ]
    for grade, expected_color in color_cases:
        assert get_grade_color(grade) == expected_color


def test_v23_elevation_zero_division_resampling_and_latlng_fallback_boundary():
    """
    [REQ-F-V23-ELEV-002] 距離差<10m/0ゼロ除算防止・250点上限リサンプリング・欠損時no_data境界検証
    @test_type: negative
    """
    # Zero and <10m delta must produce 0.0 grade without ZeroDivisionError
    res_zero = build_elevation_profile_from_streams(
        {"distance": {"data": [0.0, 0.0, 4.5, 9.9]}, "altitude": {"data": [10.0, 15.0, 20.0, 25.0]}}
    )
    assert res_zero["status"] == "ok"
    assert all(pt["g"] == 0.0 for pt in res_zero["points"])

    # Missing distance derives distance from latlng without crashing
    res_latlng = build_elevation_profile_from_streams(
        {
            "latlng": {"data": [[35.6812, 139.7671], [35.6830, 139.7671], [35.6850, 139.7671]]},
            "altitude": {"data": [10.0, 20.0, 32.0]},
        }
    )
    assert res_latlng["status"] == "ok"
    assert res_latlng["points"][0]["d"] == 0.0
    assert res_latlng["points"][-1]["d"] > 300.0

    # 800 samples over 40km -> resampled to <= 250 points
    long_res = build_elevation_profile_from_streams(
        {
            "distance": {"data": [float(i * 50) for i in range(800)]},
            "altitude": {"data": [50.0 + (i % 40) for i in range(800)]},
        }
    )
    assert long_res["status"] == "ok"
    assert long_res["point_count"] <= 250
    assert long_res["points"][-1]["d"] == 39950.0

    # Missing altitude -> status="no_data"
    res_nodata = build_elevation_profile_from_streams({"distance": {"data": [0.0, 100.0]}})
    assert res_nodata["status"] == "no_data"
    assert res_nodata["point_count"] == 0
    assert res_nodata["points"] == []


def test_v23_elevation_fetch_negative_cache_and_errors(client: TestClient, session: Session):
    """
    [REQ-F-V23-ELEV-001] [REQ-F-V23-GUARD-004] [REQ-F-V23-GUARD-005]
    オンデマンド取得・ネガティブキャッシュ・404/400/429/errorフェイルソフト・GET純粋読み取り検証
    @test_type: negative
    """
    # Missing activity -> 404
    res_404 = client.post("/api/activities/999999/elevation-profile/fetch")
    assert res_404.status_code == 404

    act = Activity(id=5101, name="Elevation Edge Ride", start_date=datetime(2026, 8, 23, 0, 30, 0))
    session.add(act)
    session.commit()

    # Pure GET must not call Strava or persist elevation_profile
    with patch("app.services.elevation_service.fetch_strava_streams") as mock_streams:
        get_res = client.get("/api/activities/5101")
        assert get_res.status_code == 200
        assert get_res.json()["elevation_profile"] is None
        assert mock_streams.call_count == 0
        assert session.get(ActivityElevationProfile, 5101) is None

    # Missing Strava credentials -> 400
    with patch("app.services.elevation_service.has_strava_credentials", return_value=False):
        res_400 = client.post("/api/activities/5101/elevation-profile/fetch")
        assert res_400.status_code == 400

    # Strava streams without altitude -> negative cache no_data
    with patch("app.services.elevation_service.has_strava_credentials", return_value=True), \
         patch("app.services.elevation_service.get_strava_access_token", return_value="tok"), \
         patch("app.services.elevation_service.fetch_strava_streams", return_value={}) as mock_streams:
        res_nd = client.post("/api/activities/5101/elevation-profile/fetch")
        assert res_nd.status_code == 200
        assert res_nd.json()["status"] == "no_data"
        assert mock_streams.call_count == 1

        # Subsequent call without force=true uses negative cache
        res_cached = client.post("/api/activities/5101/elevation-profile/fetch")
        assert res_cached.status_code == 200
        assert res_cached.json()["status"] == "no_data"
        assert mock_streams.call_count == 1

    # StravaClientError -> fail-soft status="error"; StravaRateLimitError -> 429
    with patch("app.services.elevation_service.has_strava_credentials", return_value=True), \
         patch("app.services.elevation_service.get_strava_access_token", return_value="tok"), \
         patch(
             "app.services.elevation_service.fetch_strava_streams",
             side_effect=StravaClientError("Strava 500"),
         ):
        res_err = client.post("/api/activities/5101/elevation-profile/fetch?force=true")
        assert res_err.status_code == 200
        assert res_err.json()["status"] == "error"

    with patch("app.services.elevation_service.has_strava_credentials", return_value=True), \
         patch("app.services.elevation_service.get_strava_access_token", return_value="tok"), \
         patch(
             "app.services.elevation_service.fetch_strava_streams",
             side_effect=StravaRateLimitError("429 limited"),
         ):
        res_429 = client.post("/api/activities/5101/elevation-profile/fetch?force=true")
        assert res_429.status_code == 429


def test_v23_elevation_chart_component_and_route_medoid_priority(
    client: TestClient, session: Session
):
    """[REQ-F-V23-ELEV-004] [REQ-F-V23-WTH-003] RouteDetail代表高低差Medoid優先・weatherバッジ・SVG O(1)キャッシュ検証"""
    chart_tsx = ROOT_DIR / "frontend" / "src" / "components" / "ElevationProfileChart.tsx"
    chart_util = ROOT_DIR / "frontend" / "src" / "utils" / "elevationChart.ts"
    assert chart_tsx.is_file() and len(chart_tsx.read_text(encoding="utf-8").splitlines()) <= 250
    util_text = chart_util.read_text(encoding="utf-8")
    assert "GEOMETRY_CACHE" in util_text and "GRADE_BANDS" in util_text

    medoid_poly = _encode_polyline([(35.68, 139.76), (35.69, 139.77)])
    other_poly = _encode_polyline([(35.68, 139.76), (35.695, 139.775)])
    route = Route(name="荒川定番", summary_polyline=medoid_poly)
    session.add(route)
    session.commit()
    session.refresh(route)

    a_medoid = Activity(
        id=5201, name="Medoid Ride", route_id=route.id,
        start_date=datetime(2026, 8, 10, 0, 0, 0), summary_polyline=medoid_poly, distance=20000.0,
    )
    a_newer = Activity(
        id=5202, name="Newer Ride", route_id=route.id,
        start_date=datetime(2026, 8, 15, 0, 0, 0), summary_polyline=other_poly, distance=20000.0,
    )
    session.add(a_medoid)
    session.add(a_newer)
    session.commit()

    session.add(ActivityElevationProfile(
        activity_id=5201, status="ok",
        profile_json=json.dumps([{"d": 0.0, "a": 10.0, "g": 0.0}, {"d": 100.0, "a": 20.0, "g": 10.0}]),
        min_elevation_m=10.0, max_elevation_m=20.0, max_grade_pct=10.0, point_count=2,
    ))
    session.add(ActivityElevationProfile(
        activity_id=5202, status="ok",
        profile_json=json.dumps([{"d": 0.0, "a": 5.0, "g": 0.0}, {"d": 100.0, "a": 8.0, "g": 3.0}]),
        min_elevation_m=5.0, max_elevation_m=8.0, max_grade_pct=3.0, point_count=2,
    ))
    session.add(ActivityWeather(
        activity_id=5202, status="ok", weather_code=0, weather_label="快晴", temp_max_c=30.0, temp_min_c=21.5,
    ))
    session.commit()

    # Medoid activity (5201) prioritized over newer non-medoid (5202)
    res1 = client.get(f"/api/routes/{route.id}")
    assert res1.status_code == 200
    d1 = res1.json()
    assert d1["representative_elevation_profile"]["activity_id"] == 5201
    row_5202 = next(a for a in d1["activities"] if a["id"] == 5202)
    assert row_5202["weather"] == {
        "weather_code": 0,
        "weather_label": "快晴",
        "temp_max_c": 30.0,
        "temp_min_c": 21.5,
    }

    # If medoid is no_data, falls back to newest status=="ok" (5202)
    prof_med = session.get(ActivityElevationProfile, 5201)
    assert prof_med is not None
    prof_med.status = "no_data"
    session.add(prof_med)
    session.commit()
    res2 = client.get(f"/api/routes/{route.id}")
    assert res2.json()["representative_elevation_profile"]["activity_id"] == 5202

    # If none are ok, returns null gracefully
    prof_new = session.get(ActivityElevationProfile, 5202)
    assert prof_new is not None
    prof_new.status = "error"
    session.add(prof_new)
    session.commit()
    res3 = client.get(f"/api/routes/{route.id}")
    assert res3.json()["representative_elevation_profile"] is None


def test_v23_weather_golden_fixture_jst_window_and_severity():
    """[REQ-F-V23-WTH-002] [REQ-F-V23-WTH-003] Golden Fixture UTC->JST floor/ceil 窓・WMO集計を検証"""
    sample = json.loads((GOLDEN_DIR / "open_meteo_archive_sample.json").read_text(encoding="utf-8"))
    expected_doc = json.loads(
        (GOLDEN_DIR / "activity_weather_expected.json").read_text(encoding="utf-8")
    )
    expected = expected_doc["expected"]

    start_utc = datetime.fromisoformat(expected_doc["activity_start_utc"])
    _, _, floor_start, ceil_end = compute_jst_ride_window(
        start_utc, expected_doc["elapsed_time_sec"]
    )
    assert floor_start.strftime("%H:%M") == expected_doc["jst_window_hours"][0]
    assert ceil_end.strftime("%H:%M") == expected_doc["jst_window_hours"][-1]

    agg_aware = aggregate_open_meteo_hourly(sample, start_utc, expected_doc["elapsed_time_sec"])
    assert agg_aware is not None
    for k, v in expected.items():
        if k != "status":
            assert agg_aware[k] == v

    agg_naive = aggregate_open_meteo_hourly(
        sample, start_utc.replace(tzinfo=None), expected_doc["elapsed_time_sec"]
    )
    assert agg_naive == agg_aware
    assert wmo_code_to_label(999) == "天気コード(999)"


def test_v23_weather_archive_forecast_fallback_and_fail_soft_error(
    client: TestClient, session: Session
):
    """
    [REQ-F-V23-WTH-001] [REQ-F-V23-WTH-002] [REQ-F-V23-WTH-004] [REQ-F-V23-GUARD-005]
    Archive/Forecastフォールバック・timeout=10s・StayLog座標補完・no_data/errorフェイルソフト検証
    @test_type: negative
    """
    assert client.post("/api/activities/999999/weather/fetch").status_code == 404

    sample = json.loads((GOLDEN_DIR / "open_meteo_archive_sample.json").read_text(encoding="utf-8"))
    poly = _encode_polyline([(35.6812, 139.7671), (35.6850, 139.7700), (35.6900, 139.7750)])

    # Historical ride (>5 days ago) uses Archive endpoint with midpoint of polyline
    act_hist = Activity(
        id=5301,
        name="Historical Ride",
        start_date=datetime(2026, 8, 23, 0, 30, 0),
        elapsed_time=7200,
        summary_polyline=poly,
    )
    session.add(act_hist)
    session.commit()

    mock_http = MagicMock(spec=httpx.Client)
    mock_http.get.return_value = _mock_http_response(200, json_data=sample)
    with patch("app.services.weather_service.httpx.Client") as client_cls:
        client_cls.return_value.__enter__.return_value = mock_http
        res_hist = client.post("/api/activities/5301/weather/fetch")
        assert res_hist.status_code == 200
        body = res_hist.json()
        assert body["status"] == "ok"
        assert body["latitude"] == 35.685
        assert body["longitude"] == 139.77
        assert mock_http.get.call_args.args[0] == OPEN_METEO_ARCHIVE_URL
        assert mock_http.get.call_args.kwargs["timeout"] == 10.0
        assert mock_http.get.call_args.kwargs["params"]["wind_speed_unit"] == "ms"

    # Recent ride (<=5 days): Forecast 500 -> Archive fallback -> TimeoutException fail-soft status="error"
    recent_utc = datetime.now(timezone.utc) - timedelta(days=1)
    act_recent = Activity(
        id=5302,
        name="Recent Failsoft Ride",
        start_date=recent_utc.replace(tzinfo=None),
        elapsed_time=3600,
        summary_polyline=None,
    )
    session.add(Place(id="p_wth_fb", name="Fallback Spot", latitude=35.6812, longitude=139.7671))
    session.add(act_recent)
    session.commit()
    session.add(
        StayLog(
            activity_id=5302,
            place_id="p_wth_fb",
            arrived_at=recent_utc.replace(tzinfo=None),
            left_at=recent_utc.replace(tzinfo=None),
            stay_duration_seconds=600,
            stay_latitude=35.6812,
            stay_longitude=139.7671,
            stay_type="stop",
        )
    )
    session.commit()

    fail_http = MagicMock(spec=httpx.Client)
    fail_http.get.side_effect = [
        _mock_http_response(500, text="forecast error"),
        httpx.TimeoutException("archive timeout"),
    ]
    with patch("app.services.weather_service.httpx.Client") as client_cls:
        client_cls.return_value.__enter__.return_value = fail_http
        res_err = client.post("/api/activities/5302/weather/fetch")
        assert res_err.status_code == 200
        assert res_err.json()["status"] == "error"
        assert fail_http.get.call_args_list[0].args[0] == OPEN_METEO_FORECAST_URL
        assert fail_http.get.call_args_list[0].kwargs["params"]["past_days"] == 7
        assert fail_http.get.call_args_list[1].args[0] == OPEN_METEO_ARCHIVE_URL

    # Missing both polyline and stay_logs -> no_data negative cache (skips HTTP on repeat)
    session.add(Activity(id=5303, name="No Coords", start_date=datetime(2026, 8, 23, 0, 30, 0)))
    session.commit()
    with patch("app.services.weather_service.httpx.Client") as client_cls:
        res_nd = client.post("/api/activities/5303/weather/fetch")
        assert res_nd.status_code == 200
        assert res_nd.json()["status"] == "no_data"
        res_nd2 = client.post("/api/activities/5303/weather/fetch")
        assert res_nd2.json()["status"] == "no_data"
        assert client_cls.call_count == 0
