import logging
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Set, Tuple, cast

from fastapi import HTTPException, status
from sqlalchemy.orm import QueryableAttribute, selectinload
from sqlmodel import Session, col, func, select

from app.core.datetime_utils import utc_now_naive
from app.models.activity import Activity
from app.models.route import Route
from app.schemas.route import RouteUpdate
from app.services.elevation_service import elevation_model_to_response
from app.services.polyline_utils import (
    calculate_fast_similarity,
    decode_polyline,
    resample_points,
)
from app.services.route_clustering import (
    SIMILARITY_THRESHOLD,
    ClusterInput,
    PrecomputedPolyline,
    cluster_activities_with_medoid,
    is_default_route_name,
    match_best_route,
    precompute_polyline_meta,
    select_medoid_id,
)

logger = logging.getLogger("app.services.route")


def calculate_polyline_similarity(
    polyline1: str,
    polyline2: str,
    distance_threshold_m: float = 150.0,
    label1: str = "Poly1",
    label2: str = "Poly2",
) -> float:
    """Calculates similarity between two polylines using resampled points."""
    if not polyline1 or not polyline2:
        return 0.0
    if polyline1 == polyline2:
        return 1.0

    raw1 = decode_polyline(polyline1)
    raw2 = decode_polyline(polyline2)
    if not raw1 or not raw2:
        return 0.0

    pts1 = resample_points(raw1, sample_interval_m=150.0)
    pts2 = resample_points(raw2, sample_interval_m=150.0)
    return calculate_fast_similarity(
        pts1, pts2, distance_threshold_m=distance_threshold_m, min_similarity=SIMILARITY_THRESHOLD
    )


def _next_route_number(existing_routes: List[Route]) -> int:
    max_num = len(existing_routes)
    for r in existing_routes:
        m = re.match(r"^定番ルート #(\d+)$", (r.name or "").strip())
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def detect_and_group_routes(
    session: Session,
    scope: str = "incremental",
    preserve_custom_names: bool = True,
    preserve_manual_links: bool = True,
    delete_orphans: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Detect and group recurring routes using Medoid-based clustering and guardrails."""
    all_activities = list(
        session.exec(
            select(Activity)
            .where(Activity.summary_polyline != None)  # noqa: E711
            .order_by(col(Activity.start_date).desc())
        ).all()
    )
    existing_routes = list(session.exec(select(Route).order_by(col(Route.id).asc())).all())
    route_map = {r.id: r for r in existing_routes if r.id is not None}

    if not all_activities:
        return {
            "status": "success",
            "dry_run": dry_run,
            "detected_routes": 0,
            "grouped_activities": 0,
            "deleted_orphans": 0,
        }

    act_map = {act.id: act for act in all_activities if act.id is not None}
    inputs_by_id: Dict[int, ClusterInput] = {}
    for act in all_activities:
        if act.id is None:
            continue
        meta = precompute_polyline_meta(act.summary_polyline, distance=act.distance or 0.0)
        if meta is not None:
            inputs_by_id[act.id] = ClusterInput(
                activity_id=act.id,
                start_date=act.start_date,
                meta=meta,
            )

    planned_links: Dict[int, Optional[int]] = {}
    planned_new_routes: List[Tuple[str, str, List[int]]] = []
    planned_route_updates: Dict[int, Tuple[Optional[str], Optional[str]]] = {}
    next_num = _next_route_number(existing_routes)

    use_full_recluster = scope == "full_rebuild" and not preserve_manual_links
    if use_full_recluster:
        clusters = cluster_activities_with_medoid(list(inputs_by_id.values()), SIMILARITY_THRESHOLD)
        claimed_route_ids: Set[int] = set()
        clustered_act_ids: Set[int] = set()

        for cluster in clusters:
            clustered_act_ids.update(cluster.member_ids)
            medoid_poly = act_map[cluster.medoid_id].summary_polyline or ""
            prev_rids = [
                act_map[aid].route_id
                for aid in cluster.member_ids
                if act_map[aid].route_id is not None and act_map[aid].route_id in route_map
            ]
            reused_rid: Optional[int] = None
            for cand_rid, _ in Counter(prev_rids).most_common():
                if cand_rid is not None and cand_rid not in claimed_route_ids:
                    reused_rid = cand_rid
                    break

            if reused_rid is not None:
                claimed_route_ids.add(reused_rid)
                existing_r = route_map[reused_rid]
                new_name: Optional[str] = None
                if not preserve_custom_names and not is_default_route_name(existing_r.name):
                    new_name = f"定番ルート #{next_num}"
                    next_num += 1
                planned_route_updates[reused_rid] = (new_name, medoid_poly)
                for aid in cluster.member_ids:
                    if act_map[aid].route_id != reused_rid:
                        planned_links[aid] = reused_rid
            else:
                r_name = f"定番ルート #{next_num}"
                next_num += 1
                planned_new_routes.append((r_name, medoid_poly, cluster.member_ids))

        for aid, act in act_map.items():
            if aid not in clustered_act_ids and act.route_id is not None:
                planned_links[aid] = None
    else:
        route_protos: Dict[int, PrecomputedPolyline] = {}
        for r in existing_routes:
            if r.id is None:
                continue
            r_meta = precompute_polyline_meta(r.summary_polyline, distance=0.0)
            if r_meta is not None:
                route_protos[r.id] = r_meta

        if scope == "full_rebuild" and not preserve_custom_names:
            for r in existing_routes:
                if r.id is not None and not is_default_route_name(r.name):
                    planned_route_updates[r.id] = (f"定番ルート #{next_num}", None)
                    next_num += 1

        unmatched_inputs: List[ClusterInput] = []
        for aid, c_input in inputs_by_id.items():
            if act_map[aid].route_id is not None:
                continue
            matched_rid = match_best_route(c_input.meta, route_protos, SIMILARITY_THRESHOLD)
            if matched_rid is not None:
                planned_links[aid] = matched_rid
            else:
                unmatched_inputs.append(c_input)

        for cluster in cluster_activities_with_medoid(unmatched_inputs, SIMILARITY_THRESHOLD):
            medoid_poly = act_map[cluster.medoid_id].summary_polyline or ""
            r_name = f"定番ルート #{next_num}"
            next_num += 1
            planned_new_routes.append((r_name, medoid_poly, cluster.member_ids))

    all_db_acts = list(session.exec(select(Activity.id, Activity.route_id)).all())
    final_route_counts: Dict[int, int] = {r.id: 0 for r in existing_routes if r.id is not None}
    for aid, orig_rid in all_db_acts:
        if aid is None:
            continue
        eff_rid = planned_links[aid] if aid in planned_links else orig_rid
        if eff_rid is not None and eff_rid in final_route_counts:
            final_route_counts[eff_rid] += 1

    orphan_route_ids = (
        [rid for rid, cnt in final_route_counts.items() if cnt < 2]
        if delete_orphans
        else []
    )
    grouped_count = sum(1 for rid in planned_links.values() if rid is not None) + sum(
        len(mids) for _, _, mids in planned_new_routes
    )
    result = {
        "status": "success",
        "dry_run": dry_run,
        "detected_routes": len(planned_new_routes),
        "grouped_activities": grouped_count,
        "deleted_orphans": len(orphan_route_ids),
    }
    if dry_run:
        return result

    now = utc_now_naive()
    for rid, (new_name, new_poly) in planned_route_updates.items():
        route_obj = route_map[rid]
        if new_name is not None:
            route_obj.name = new_name
        if new_poly is not None:
            route_obj.summary_polyline = new_poly
        route_obj.updated_at = now
        session.add(route_obj)

    for aid, target_rid in planned_links.items():
        act_obj = act_map[aid]
        act_obj.route_id = target_rid
        session.add(act_obj)

    for r_name, medoid_poly, member_ids in planned_new_routes:
        new_route = Route(name=r_name, summary_polyline=medoid_poly)
        session.add(new_route)
        session.commit()
        session.refresh(new_route)
        for aid in member_ids:
            act_obj = act_map[aid]
            act_obj.route_id = new_route.id
            session.add(act_obj)

    if orphan_route_ids:
        orphan_acts = session.exec(
            select(Activity).where(col(Activity.route_id).in_(orphan_route_ids))
        ).all()
        for act_obj in orphan_acts:
            act_obj.route_id = None
            session.add(act_obj)
        for rid in orphan_route_ids:
            session.delete(route_map[rid])

    session.commit()
    return result


def list_routes_data(session: Session) -> List[Dict[str, Any]]:
    rows = session.exec(
        select(Route, func.count(col(Activity.id)).label("activity_count"))
        .outerjoin(Activity, col(Route.id) == col(Activity.route_id))
        .group_by(col(Route.id))
        .order_by(col(Route.id).asc())
    ).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "summary_polyline": r.summary_polyline,
            "activity_count": int(cnt or 0),
            "created_at": r.created_at,
            "updated_at": r.updated_at,
        }
        for r, cnt in rows
    ]


def _find_medoid_activity(
    route: Route,
    linked_activities: List[Activity],
) -> Optional[Activity]:
    if not linked_activities:
        return None
    if route.summary_polyline:
        exact_matches = [a for a in linked_activities if a.summary_polyline == route.summary_polyline]
        if exact_matches:
            ok_exact = [a for a in exact_matches if a.elevation_profile and a.elevation_profile.status == "ok"]
            return ok_exact[0] if ok_exact else exact_matches[0]

    inputs: List[ClusterInput] = []
    act_by_id: Dict[int, Activity] = {}
    for a in linked_activities:
        if a.id is None:
            continue
        meta = precompute_polyline_meta(a.summary_polyline, distance=a.distance or 0.0)
        if meta is not None:
            inputs.append(ClusterInput(activity_id=a.id, start_date=a.start_date, meta=meta))
            act_by_id[a.id] = a
    if not inputs:
        return linked_activities[0]
    if len(inputs) == 1:
        return act_by_id[inputs[0].activity_id]
    medoid_id = select_medoid_id(
        [item.activity_id for item in inputs],
        {item.activity_id: item for item in inputs},
        {},
    )
    return act_by_id.get(medoid_id)


def get_route_detail_data(session: Session, route_id: int) -> Dict[str, Any]:
    route = session.get(Route, route_id)
    if not route:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Route not found")

    linked_activities = list(
        session.exec(
            select(Activity)
            .options(
                selectinload(cast(QueryableAttribute[Any], Activity.elevation_profile)),
                selectinload(cast(QueryableAttribute[Any], Activity.weather)),
            )
            .where(Activity.route_id == route_id)
            .order_by(col(Activity.start_date).desc())
        ).all()
    )

    medoid_act = _find_medoid_activity(route, linked_activities)
    rep_elevation = None
    if medoid_act and medoid_act.elevation_profile and medoid_act.elevation_profile.status == "ok":
        rep_elevation = elevation_model_to_response(medoid_act.elevation_profile)
    else:
        for a in linked_activities:
            if a.elevation_profile and a.elevation_profile.status == "ok":
                rep_elevation = elevation_model_to_response(a.elevation_profile)
                break

    activities_list = []
    for a in linked_activities:
        weather_summary = None
        if a.weather is not None and a.weather.status == "ok":
            weather_summary = {
                "weather_code": a.weather.weather_code,
                "weather_label": a.weather.weather_label,
                "temp_max_c": a.weather.temp_max_c,
                "temp_min_c": a.weather.temp_min_c,
            }
        activities_list.append({
            "id": a.id,
            "name": a.name,
            "start_date": a.start_date,
            "distance_km": round(a.distance / 1000.0, 2) if a.distance else 0.0,
            "moving_time": a.moving_time,
            "total_elevation_gain": a.total_elevation_gain,
            "summary_polyline": a.summary_polyline,
            "strava_url": f"https://www.strava.com/activities/{a.id}",
            "weather": weather_summary,
        })

    return {
        "id": route.id,
        "name": route.name,
        "summary_polyline": route.summary_polyline,
        "activity_count": len(linked_activities),
        "representative_elevation_profile": rep_elevation,
        "activities": activities_list,
        "created_at": route.created_at,
        "updated_at": route.updated_at,
    }


def update_route_data(session: Session, route_id: int, route_update: RouteUpdate) -> Route:
    route = session.get(Route, route_id)
    if not route:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Route not found")

    if route_update.name is not None:
        route.name = route_update.name
    if route_update.summary_polyline is not None:
        route.summary_polyline = route_update.summary_polyline

    route.updated_at = utc_now_naive()
    session.add(route)
    session.commit()
    session.refresh(route)
    return route


def delete_route_data(session: Session, route_id: int) -> None:
    route = session.get(Route, route_id)
    if not route:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Route not found")

    linked_activities = session.exec(select(Activity).where(Activity.route_id == route_id)).all()
    for a in linked_activities:
        a.route_id = None
        session.add(a)

    session.delete(route)
    session.commit()
