from datetime import datetime
from typing import Any, Dict, List, Optional, cast

from fastapi import HTTPException, status
from sqlalchemy import select as sa_select
from sqlalchemy.orm import QueryableAttribute, selectinload
from sqlmodel import Session, col, func, select

from app.core.datetime_utils import JST, to_jst_datetime, to_utc_naive
from app.models.activity import Activity
from app.models.category import PlaceCategory
from app.models.place import Place
from app.models.route import Route
from app.models.stay_log import StayLog
from app.schemas.analytics import (
    DashboardResponse,
    DashboardSummary,
    HeatmapMarker,
    HeatmapPolyline,
    HeatmapResponse,
    HeatmapRoute,
    HeatmapRouteActivity,
    MetricItem,
    MetricsResponse,
    RecentActivityItem,
    RouteRankingItem,
    SpotRankingItem,
)


def _coerce_datetime(val: Any) -> datetime:
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        return datetime.fromisoformat(val)
    raise ValueError(f"Unsupported datetime value: {val!r}")


def get_dashboard_summary_data(session: Session) -> DashboardResponse:
    total_distance_m, total_elevation_m, total_ride_count = session.exec(
        select(
            func.coalesce(func.sum(Activity.distance), 0.0),
            func.coalesce(func.sum(Activity.total_elevation_gain), 0.0),
            func.count(col(Activity.id)),
        )
    ).one()

    total_stay_spots = int(
        session.exec(
            select(func.count(col(Place.id))).where(Place.exclude_from_analytics == False)  # noqa: E712
        ).one()
        or 0
    )

    recent_activities = session.exec(
        select(Activity)
        .options(selectinload(cast(QueryableAttribute[Any], Activity.bike)))
        .order_by(col(Activity.start_date).desc())
        .limit(5)
    ).all()

    recent_list = [
        RecentActivityItem(
            id=a.id,
            name=a.name,
            start_date=a.start_date,
            bike_name=a.bike.name if a.bike else "未設定",
            distance_km=round(a.distance / 1000.0, 2),
            elevation_gain=round(a.total_elevation_gain, 1),
        )
        for a in recent_activities
    ]

    ranking_rows = session.execute(
        sa_select(
            col(Place.id),
            col(Place.name),
            func.coalesce(col(PlaceCategory.name), "未分類").label("category_name"),
            func.count(col(StayLog.id)).label("visit_count"),
            func.max(col(StayLog.arrived_at)).label("last_visited_at"),
        )
        .join(Place, col(StayLog.place_id) == col(Place.id))
        .outerjoin(PlaceCategory, col(Place.category_id) == col(PlaceCategory.id))
        .where(col(Place.exclude_from_analytics) == False)  # noqa: E712
        .group_by(col(Place.id), col(Place.name), col(PlaceCategory.name))
        .order_by(func.count(col(StayLog.id)).desc(), func.max(col(StayLog.arrived_at)).desc())
        .limit(10)
    ).all()

    ranking = [
        SpotRankingItem(
            place_id=place_id,
            place_name=place_name,
            category_name=category_name,
            visit_count=int(visit_count),
            last_visited_at=_coerce_datetime(last_visited_at),
        )
        for place_id, place_name, category_name, visit_count, last_visited_at in ranking_rows
    ]

    route_rows = session.exec(
        select(
            Route.id,
            Route.name,
            func.count(col(Activity.id)).label("activity_count"),
        )
        .outerjoin(Activity, col(Activity.route_id) == col(Route.id))
        .group_by(col(Route.id), col(Route.name))
        .order_by(func.count(col(Activity.id)).desc(), col(Route.id).asc())
        .limit(10)
    ).all()

    route_ranking = [
        RouteRankingItem(
            route_id=route_id,
            name=name,
            activity_count=int(activity_count),
        )
        for route_id, name, activity_count in route_rows
        if route_id is not None
    ]

    return DashboardResponse(
        summary=DashboardSummary(
            total_distance_km=round(float(total_distance_m or 0.0) / 1000.0, 1),
            total_elevation_gain_m=round(float(total_elevation_m or 0.0), 1),
            total_ride_count=int(total_ride_count or 0),
            total_stay_spots=total_stay_spots,
        ),
        recent_activities=recent_list,
        ranking=ranking,
        route_ranking=route_ranking,
    )


def get_activity_metrics_data(
    session: Session,
    range_type: str = "monthly",
    bike_id: Optional[int] = None,
) -> MetricsResponse:
    if range_type in ("annual", "monthly"):
        fmt = "%Y年" if range_type == "annual" else "%Y-%m"
        period_expr = func.strftime(fmt, col(Activity.start_date), "+9 hours")
        stmt = sa_select(
            period_expr.label("period"),
            func.coalesce(func.sum(col(Activity.distance)), 0.0),
            func.coalesce(func.sum(col(Activity.total_elevation_gain)), 0.0),
            func.coalesce(func.sum(func.coalesce(col(Activity.moving_time), 0)), 0),
            func.count(col(Activity.id)),
            func.coalesce(func.sum(func.coalesce(col(Activity.calories), 0.0)), 0.0),
        )
        if bike_id is not None:
            stmt = stmt.where(col(Activity.bike_id) == bike_id)
        rows = session.execute(stmt.group_by(period_expr).order_by(period_expr.asc())).all()
        results = [
            MetricItem(
                period=str(period),
                distance_km=round(float(dist_m or 0.0) / 1000.0, 2),
                elevation_m=round(float(elev_m or 0.0), 1),
                moving_hours=round(float(moving_s or 0) / 3600.0, 2),
                ride_count=int(ride_cnt or 0),
                calories_kcal=round(float(cal or 0.0), 1),
            )
            for period, dist_m, elev_m, moving_s, ride_cnt, cal in rows
            if period is not None
        ]
        return MetricsResponse(range_type=range_type, metrics=results)

    stmt_weekly = sa_select(
        col(Activity.start_date),
        col(Activity.distance),
        col(Activity.total_elevation_gain),
        col(Activity.moving_time),
        col(Activity.calories),
    )
    if bike_id is not None:
        stmt_weekly = stmt_weekly.where(col(Activity.bike_id) == bike_id)
    rows_weekly = session.execute(stmt_weekly.order_by(col(Activity.start_date).asc())).all()

    grouped: Dict[str, Dict[str, Any]] = {}
    for start_dt, dist, elev, moving_t, cal in rows_weekly:
        start_jst = to_jst_datetime(start_dt)
        iso_year, iso_week, _ = start_jst.isocalendar()
        key = f"{iso_year}-W{iso_week:02d}"
        if key not in grouped:
            grouped[key] = {
                "period": key,
                "distance_km": 0.0,
                "elevation_m": 0.0,
                "moving_hours": 0.0,
                "ride_count": 0,
                "calories_kcal": 0.0,
            }
        grouped[key]["distance_km"] += (dist or 0.0) / 1000.0
        grouped[key]["elevation_m"] += elev or 0.0
        grouped[key]["moving_hours"] += (moving_t or 0) / 3600.0
        grouped[key]["ride_count"] += 1
        grouped[key]["calories_kcal"] += cal or 0.0

    results_weekly = [
        MetricItem(
            period=grouped[k]["period"],
            distance_km=round(grouped[k]["distance_km"], 2),
            elevation_m=round(grouped[k]["elevation_m"], 1),
            moving_hours=round(grouped[k]["moving_hours"], 2),
            ride_count=int(grouped[k]["ride_count"]),
            calories_kcal=round(grouped[k]["calories_kcal"], 1),
        )
        for k in sorted(grouped.keys())
    ]
    return MetricsResponse(range_type=range_type, metrics=results_weekly)


def get_heatmap_data_service(
    session: Session,
    year: Optional[str] = None,
) -> HeatmapResponse:
    year_rows = session.exec(
        select(func.distinct(func.strftime("%Y", col(Activity.start_date), "+9 hours"))).where(
            Activity.start_date != None  # noqa: E711
        )
    ).all()
    available_years = sorted({str(y) for y in year_rows if y}, reverse=True)
    if not available_years:
        available_years = [str(datetime.now(JST).year)]

    selected_year = year
    if not selected_year or selected_year == "latest":
        selected_year = available_years[0]

    year_start: Optional[datetime] = None
    year_end: Optional[datetime] = None
    if selected_year != "all":
        try:
            target_y = int(selected_year)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid year parameter: {selected_year}",
            )
        year_start = to_utc_naive(datetime(target_y, 1, 1, tzinfo=JST))
        year_end = to_utc_naive(datetime(target_y + 1, 1, 1, tzinfo=JST))

    unlinked_stmt = select(Activity).where(
        Activity.route_id == None,  # noqa: E711
        Activity.summary_polyline != None,  # noqa: E711
    )
    if year_start is not None and year_end is not None:
        unlinked_stmt = unlinked_stmt.where(
            Activity.start_date >= year_start,
            Activity.start_date < year_end,
        )
    unlinked_activities = session.exec(unlinked_stmt.order_by(col(Activity.start_date).desc())).all()

    polylines = [
        HeatmapPolyline(
            activity_id=a.id,
            name=a.name,
            start_date=a.start_date,
            distance_km=round(a.distance / 1000.0, 2) if a.distance else 0.0,
            polyline=a.summary_polyline,
            strava_url=f"https://www.strava.com/activities/{a.id}",
        )
        for a in unlinked_activities
        if a.summary_polyline
    ]

    routes = session.exec(select(Route).order_by(col(Route.id).asc())).all()
    linked_stmt = select(Activity).where(Activity.route_id != None)  # noqa: E711
    if year_start is not None and year_end is not None:
        linked_stmt = linked_stmt.where(
            Activity.start_date >= year_start,
            Activity.start_date < year_end,
        )
    linked_acts = session.exec(linked_stmt.order_by(col(Activity.start_date).desc())).all()
    acts_by_route: Dict[int, List[HeatmapRouteActivity]] = {}
    for la in linked_acts:
        if la.route_id is None:
            continue
        acts_by_route.setdefault(la.route_id, []).append(
            HeatmapRouteActivity(
                id=la.id,
                name=la.name,
                start_date=la.start_date,
                distance_km=round(la.distance / 1000.0, 2) if la.distance else 0.0,
            )
        )

    routes_list: List[HeatmapRoute] = []
    for r in routes:
        if r.id is None or not r.summary_polyline:
            continue
        r_acts = acts_by_route.get(r.id, [])
        if len(r_acts) > 0 or selected_year == "all":
            routes_list.append(
                HeatmapRoute(
                    route_id=r.id,
                    name=r.name,
                    summary_polyline=r.summary_polyline,
                    activity_count=len(r_acts),
                    activities=r_acts,
                )
            )

    marker_stmt = (
        sa_select(
            col(Place.id),
            col(Place.name),
            col(Place.address),
            col(Place.latitude),
            col(Place.longitude),
            func.coalesce(col(PlaceCategory.name), "未分類").label("category_name"),
            func.coalesce(col(PlaceCategory.icon), "map-pin").label("category_icon"),
            func.count(col(StayLog.id)).label("visit_count"),
        )
        .join(StayLog, col(Place.id) == col(StayLog.place_id))
        .outerjoin(PlaceCategory, col(Place.category_id) == col(PlaceCategory.id))
        .where(col(Place.exclude_from_analytics) == False)  # noqa: E712
    )
    if year_start is not None and year_end is not None:
        marker_stmt = marker_stmt.where(
            col(StayLog.arrived_at) >= year_start,
            col(StayLog.arrived_at) < year_end,
        )
    marker_rows = session.execute(
        marker_stmt.group_by(
            col(Place.id),
            col(Place.name),
            col(Place.address),
            col(Place.latitude),
            col(Place.longitude),
            col(PlaceCategory.name),
            col(PlaceCategory.icon),
        )
    ).all()

    markers = [
        HeatmapMarker(
            place_id=pid,
            name=pname,
            address=paddr,
            latitude=plat,
            longitude=plng,
            category_name=cat_name,
            category_icon=cat_icon or "map-pin",
            visit_count=int(vcnt),
        )
        for pid, pname, paddr, plat, plng, cat_name, cat_icon, vcnt in marker_rows
        if int(vcnt) > 0
    ]

    return HeatmapResponse(
        available_years=available_years,
        selected_year=selected_year,
        polylines=polylines,
        routes=routes_list,
        markers=markers,
    )
