import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlmodel import Session, col, select

from app.models.exclusion_zone import ExclusionZone
from app.models.place import Place
from app.services.stop_detection import haversine_distance

BASE_EXCLUSION_PLACE_NAMES = ("自宅", "瑞江ルミエール")
DEFAULT_EXCLUSION_RADIUS_METERS = 600.0


def compute_bbox(
    lat: float,
    lng: float,
    radius_meters: float,
) -> Tuple[float, float, float, float]:
    """Compute SQL bounding box (min_lat, max_lat, min_lng, max_lng) for radius in meters."""
    delta_lat = (radius_meters / 111320.0) * 1.02 + 1e-5
    cos_lat = max(0.01, abs(math.cos(math.radians(lat))))
    delta_lng = (radius_meters / (111320.0 * cos_lat)) * 1.02 + 1e-5
    return (lat - delta_lat, lat + delta_lat, lng - delta_lng, lng + delta_lng)


def should_exclude_place_by_proximity(
    session: Session,
    name: str,
    lat: float,
    lng: float,
    radius_meters: float = DEFAULT_EXCLUSION_RADIUS_METERS,
) -> bool:
    """Return True if (lat, lng) is within any exclusion_zone or legacy base anchor."""
    zones = session.exec(select(ExclusionZone)).all()
    for zone in zones:
        if haversine_distance(lat, lng, zone.latitude, zone.longitude) <= zone.radius_meters:
            return True

    if name in BASE_EXCLUSION_PLACE_NAMES:
        return True
    anchors = session.exec(
        select(Place).where(col(Place.name).in_(list(BASE_EXCLUSION_PLACE_NAMES)))
    ).all()
    for anchor in anchors:
        if haversine_distance(lat, lng, anchor.latitude, anchor.longitude) <= radius_meters:
            return True
    return False


def apply_exclusion_radius_data(
    session: Session,
    overwrite_manual: bool = False,
    radius_meters: float = DEFAULT_EXCLUSION_RADIUS_METERS,
    dry_run: bool = False,
    radius_override: Optional[float] = None,
) -> Dict[str, Any]:
    """Fail-soft batch analytics exclusion using exclusion_zones (with legacy fallback)."""
    zones = list(session.exec(select(ExclusionZone).order_by(col(ExclusionZone.id).asc())).all())
    if zones:
        anchor_entries: List[Tuple[str, str, float, float, float]] = [
            (
                z.anchor_place_id,
                z.name,
                z.latitude,
                z.longitude,
                radius_override if radius_override is not None else z.radius_meters,
            )
            for z in zones
        ]
    else:
        legacy_anchors = session.exec(
            select(Place).where(col(Place.name).in_(list(BASE_EXCLUSION_PLACE_NAMES)))
        ).all()
        anchor_entries = [
            (a.id, a.name, a.latitude, a.longitude, radius_meters)
            for a in legacy_anchors
        ]

    matched_anchors = [name for _, name, _, _, _ in anchor_entries]
    if not anchor_entries:
        return {
            "dry_run": dry_run,
            "radius_meters": radius_meters,
            "matched_anchors": [],
            "updated_count": 0,
            "skipped_locked_count": 0,
            "preview_places": [],
        }

    anchor_ids = {aid for aid, _, _, _, _ in anchor_entries}
    all_places = session.exec(select(Place)).all()
    skipped_locked_count = 0
    updated_count = 0
    preview_places: List[Dict[str, Any]] = []

    for place in all_places:
        if place.id in anchor_ids:
            if zones:
                continue
            min_dist = 0.0
        else:
            matching_dists = [
                dist
                for _, _, a_lat, a_lon, a_rad in anchor_entries
                if (dist := haversine_distance(place.latitude, place.longitude, a_lat, a_lon)) <= a_rad
            ]
            if not matching_dists:
                continue
            min_dist = min(matching_dists)

        if place.exclusion_locked and not overwrite_manual:
            skipped_locked_count += 1
            continue

        if not place.exclude_from_analytics:
            if dry_run:
                preview_places.append({
                    "id": place.id,
                    "name": place.name,
                    "distance_m": round(min_dist, 1),
                    "exclude_from_analytics": place.exclude_from_analytics,
                    "exclusion_locked": place.exclusion_locked,
                })
            else:
                place.exclude_from_analytics = True
                place.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                session.add(place)
                updated_count += 1

    if not dry_run and updated_count > 0:
        session.commit()

    return {
        "dry_run": dry_run,
        "radius_meters": radius_meters,
        "matched_anchors": matched_anchors,
        "updated_count": updated_count,
        "skipped_locked_count": skipped_locked_count,
        "preview_places": preview_places if dry_run else [],
    }
