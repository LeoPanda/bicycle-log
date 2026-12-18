import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException, status
from sqlmodel import Session, col, select

from app.models.activity import Activity
from app.models.stay_log import StayLog
from app.models.weather import ActivityWeather
from app.schemas.activity import ActivityWeatherResponse, to_aware_utc
from app.services.polyline_utils import decode_polyline

logger = logging.getLogger("app.services.weather")

JST = ZoneInfo("Asia/Tokyo")
OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_HOURLY_VARS = (
    "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m,wind_direction_10m"
)

WMO_WEATHER_LABELS: Dict[int, str] = {
    0: "快晴",
    1: "晴れ",
    2: "薄曇り",
    3: "曇り",
    45: "霧",
    48: "着氷性の霧",
    51: "弱い霧雨",
    53: "霧雨",
    55: "強い霧雨",
    56: "弱い着氷性霧雨",
    57: "強い着氷性霧雨",
    61: "小雨",
    63: "雨",
    65: "大雨",
    66: "弱い着氷性の雨",
    67: "強い着氷性の雨",
    71: "小雪",
    73: "雪",
    75: "大雪",
    77: "霧雪",
    80: "弱いにわか雨",
    81: "にわか雨",
    82: "激しいにわか雨",
    85: "弱いにわか雪",
    86: "強いにわか雪",
    95: "雷雨",
    96: "雹を伴う雷雨",
    99: "激しい雹を伴う雷雨",
}

_WMO_SEVERITY_ORDER: Dict[int, int] = {
    0: 1,
    1: 2,
    2: 3,
    3: 4,
    45: 10,
    48: 11,
    51: 20,
    53: 21,
    55: 22,
    56: 23,
    57: 24,
    61: 30,
    80: 31,
    63: 32,
    81: 33,
    65: 34,
    82: 35,
    66: 36,
    67: 37,
    71: 40,
    85: 41,
    73: 42,
    77: 43,
    75: 44,
    86: 45,
    95: 50,
    96: 51,
    99: 52,
}


def wmo_code_to_label(code: Optional[int]) -> Optional[str]:
    if code is None:
        return None
    return WMO_WEATHER_LABELS.get(code, f"天気コード({code})")


def _select_worst_wmo_code(codes: List[int]) -> Optional[int]:
    if not codes:
        return None
    return max(codes, key=lambda c: (_WMO_SEVERITY_ORDER.get(c, c), c))


def compute_jst_ride_window(
    start_date: datetime,
    elapsed_time_sec: Optional[int],
) -> Tuple[datetime, datetime, datetime, datetime]:
    """Convert activity start/end from UTC into JST and compute floor..ceil hourly window."""
    start_jst = to_aware_utc(start_date).astimezone(JST)
    duration_sec = elapsed_time_sec if (elapsed_time_sec and elapsed_time_sec > 0) else 3600
    end_jst = start_jst + timedelta(seconds=duration_sec)

    floor_start = start_jst.replace(minute=0, second=0, microsecond=0)
    ceil_end = end_jst.replace(minute=0, second=0, microsecond=0)
    if end_jst.minute > 0 or end_jst.second > 0 or end_jst.microsecond > 0:
        ceil_end = ceil_end + timedelta(hours=1)
    return start_jst, end_jst, floor_start, ceil_end


def _parse_hourly_slot_jst(time_str: str) -> Optional[datetime]:
    try:
        dt = datetime.fromisoformat(time_str)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=JST)
    return dt.astimezone(JST)


def aggregate_open_meteo_hourly(
    payload: Dict[str, Any],
    start_date: datetime,
    elapsed_time_sec: Optional[int],
) -> Optional[Dict[str, Any]]:
    """Aggregate Open-Meteo hourly arrays over the activity's JST ride hour window."""
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        return None

    times = hourly.get("time") or []
    temps = hourly.get("temperature_2m") or []
    humidities = hourly.get("relative_humidity_2m") or []
    codes = hourly.get("weather_code") or []
    wind_speeds = hourly.get("wind_speed_10m") or []
    wind_dirs = hourly.get("wind_direction_10m") or []

    if not times:
        return None

    _, _, floor_start, ceil_end = compute_jst_ride_window(start_date, elapsed_time_sec)

    matched_indices: List[int] = []
    for idx, t_val in enumerate(times):
        slot_dt = _parse_hourly_slot_jst(str(t_val))
        if slot_dt is not None and floor_start <= slot_dt <= ceil_end:
            matched_indices.append(idx)

    if not matched_indices:
        return None

    valid_temps = [float(temps[i]) for i in matched_indices if i < len(temps) and temps[i] is not None]
    valid_hums = [int(round(float(humidities[i]))) for i in matched_indices if i < len(humidities) and humidities[i] is not None]
    valid_codes = [int(codes[i]) for i in matched_indices if i < len(codes) and codes[i] is not None]

    wind_pairs: List[Tuple[float, Optional[int]]] = []
    for i in matched_indices:
        if i < len(wind_speeds) and wind_speeds[i] is not None:
            w_spd = float(wind_speeds[i])
            w_dir = int(round(float(wind_dirs[i]))) if (i < len(wind_dirs) and wind_dirs[i] is not None) else None
            wind_pairs.append((w_spd, w_dir))

    if not valid_temps and not valid_hums and not valid_codes and not wind_pairs:
        return None

    rep_code = _select_worst_wmo_code(valid_codes)
    max_wind_pair = max(wind_pairs, key=lambda p: p[0]) if wind_pairs else (None, None)
    min_wind_pair = min(wind_pairs, key=lambda p: p[0]) if wind_pairs else (None, None)

    return {
        "weather_code": rep_code,
        "weather_label": wmo_code_to_label(rep_code),
        "temp_max_c": round(max(valid_temps), 1) if valid_temps else None,
        "temp_min_c": round(min(valid_temps), 1) if valid_temps else None,
        "humidity_max_pct": max(valid_hums) if valid_hums else None,
        "humidity_min_pct": min(valid_hums) if valid_hums else None,
        "wind_speed_max_ms": round(max_wind_pair[0], 1) if max_wind_pair[0] is not None else None,
        "wind_direction_max_deg": max_wind_pair[1],
        "wind_speed_min_ms": round(min_wind_pair[0], 1) if min_wind_pair[0] is not None else None,
        "wind_direction_min_deg": min_wind_pair[1],
    }


def resolve_representative_coords(
    session: Session,
    activity: Activity,
) -> Optional[Tuple[float, float]]:
    """Use midpoint of summary_polyline, falling back to first StayLog coordinate."""
    if activity.summary_polyline:
        pts = decode_polyline(activity.summary_polyline)
        if pts:
            return pts[len(pts) // 2]

    first_stay = session.exec(
        select(StayLog)
        .where(StayLog.activity_id == activity.id)
        .order_by(col(StayLog.arrived_at).asc(), col(StayLog.id).asc())
    ).first()
    if first_stay and first_stay.stay_latitude is not None and first_stay.stay_longitude is not None:
        return (float(first_stay.stay_latitude), float(first_stay.stay_longitude))
    return None


def _request_open_meteo(
    client: httpx.Client,
    url: str,
    params: Dict[str, Any],
) -> Dict[str, Any]:
    res = client.get(url, params=params, timeout=10.0)
    if res.status_code != 200:
        raise httpx.HTTPStatusError(
            f"Open-Meteo returned HTTP {res.status_code}",
            request=res.request,
            response=res,
        )
    data = res.json()
    if not isinstance(data, dict):
        raise ValueError("Unexpected Open-Meteo JSON response shape")
    return data


def _fetch_weather_with_fallback(
    client: httpx.Client,
    lat: float,
    lng: float,
    start_jst: datetime,
    end_jst: datetime,
    start_date: datetime,
    elapsed_sec: Optional[int],
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Fetch Open-Meteo Archive or Forecast (past_days=7) for recent/missing dates.

    Returns (result_status, aggregated_dict_or_none).
    """
    days_ago = (datetime.now(JST).date() - end_jst.date()).days
    base_params: Dict[str, Any] = {
        "latitude": lat,
        "longitude": lng,
        "hourly": OPEN_METEO_HOURLY_VARS,
        "wind_speed_unit": "ms",
        "timezone": "Asia/Tokyo",
    }

    last_exc: Optional[Exception] = None

    if days_ago <= 5:
        try:
            forecast_params = {**base_params, "past_days": 7}
            payload = _request_open_meteo(client, OPEN_METEO_FORECAST_URL, forecast_params)
            agg = aggregate_open_meteo_hourly(payload, start_date, elapsed_sec)
            if agg is not None:
                return "ok", agg
        except Exception as exc:
            last_exc = exc
            logger.warning(f"Open-Meteo forecast fetch failed: {exc}")

    try:
        archive_params = {
            **base_params,
            "start_date": start_jst.date().isoformat(),
            "end_date": end_jst.date().isoformat(),
        }
        payload = _request_open_meteo(client, OPEN_METEO_ARCHIVE_URL, archive_params)
        agg = aggregate_open_meteo_hourly(payload, start_date, elapsed_sec)
        if agg is not None:
            return "ok", agg
    except Exception as exc:
        last_exc = exc
        logger.warning(f"Open-Meteo archive fetch failed: {exc}")

    if 5 < days_ago <= 7:
        try:
            forecast_params = {**base_params, "past_days": 7}
            payload = _request_open_meteo(client, OPEN_METEO_FORECAST_URL, forecast_params)
            agg = aggregate_open_meteo_hourly(payload, start_date, elapsed_sec)
            if agg is not None:
                return "ok", agg
        except Exception as exc:
            last_exc = exc
            logger.warning(f"Open-Meteo fallback forecast fetch failed: {exc}")

    if last_exc is not None:
        return "error", None
    return "no_data", None


def weather_model_to_response(model: ActivityWeather) -> ActivityWeatherResponse:
    return ActivityWeatherResponse.model_validate(model)


def get_weather_for_activity(
    session: Session,
    activity_id: int,
) -> Optional[ActivityWeatherResponse]:
    """Pure DB read for cached activity weather (no external API calls or DB writes)."""
    record = session.get(ActivityWeather, activity_id)
    if not record:
        return None
    return weather_model_to_response(record)


def _upsert_weather_record(
    session: Session,
    activity_id: int,
    status_str: str,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    metrics: Optional[Dict[str, Any]] = None,
    commit: bool = True,
) -> ActivityWeather:
    now_utc = datetime.now(timezone.utc)
    metrics = metrics or {}

    record = session.get(ActivityWeather, activity_id)
    if not record:
        record = ActivityWeather(activity_id=activity_id)

    record.status = status_str
    record.latitude = lat
    record.longitude = lng
    record.weather_code = metrics.get("weather_code")
    record.weather_label = metrics.get("weather_label")
    record.temp_max_c = metrics.get("temp_max_c")
    record.temp_min_c = metrics.get("temp_min_c")
    record.humidity_max_pct = metrics.get("humidity_max_pct")
    record.humidity_min_pct = metrics.get("humidity_min_pct")
    record.wind_speed_max_ms = metrics.get("wind_speed_max_ms")
    record.wind_direction_max_deg = metrics.get("wind_direction_max_deg")
    record.wind_speed_min_ms = metrics.get("wind_speed_min_ms")
    record.wind_direction_min_deg = metrics.get("wind_direction_min_deg")
    record.provider = "open-meteo"
    record.fetched_at = now_utc

    session.add(record)
    if commit:
        session.commit()
        session.refresh(record)
    return record


def fetch_and_save_weather(
    session: Session,
    activity_id: int,
    force: bool = False,
    client: Optional[httpx.Client] = None,
) -> ActivityWeatherResponse:
    """Fetch Open-Meteo weather fail-softly and persist to activity_weather."""
    activity = session.get(Activity, activity_id)
    if not activity:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found")

    if not force:
        existing = session.get(ActivityWeather, activity_id)
        if existing and existing.status in ("ok", "no_data"):
            return weather_model_to_response(existing)

    coords = resolve_representative_coords(session, activity)
    if coords is None:
        record = _upsert_weather_record(session, activity_id, status_str="no_data")
        return weather_model_to_response(record)

    lat, lng = coords
    elapsed_sec = activity.elapsed_time or activity.moving_time or 3600
    start_jst, end_jst, _, _ = compute_jst_ride_window(activity.start_date, elapsed_sec)

    if client is not None:
        result_status, metrics = _fetch_weather_with_fallback(
            client, lat, lng, start_jst, end_jst, activity.start_date, elapsed_sec
        )
    else:
        with httpx.Client(timeout=10.0) as local_client:
            result_status, metrics = _fetch_weather_with_fallback(
                local_client, lat, lng, start_jst, end_jst, activity.start_date, elapsed_sec
            )

    record = _upsert_weather_record(
        session=session,
        activity_id=activity_id,
        status_str=result_status,
        lat=round(lat, 6),
        lng=round(lng, 6),
        metrics=metrics,
    )
    return weather_model_to_response(record)
