from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import delete as sa_delete
from sqlalchemy import update as sa_update
from sqlmodel import Session, col, func, select

from app.models.exclusion_zone import ExclusionZone
from app.models.place import Place
from app.models.stay_log import StayLog
from app.models.tag import PlaceTag
from app.services.stop_detection import haversine_distance

_CHUNK_SIZE = 500


def now_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def chunked_items(items: List[Any], size: int = _CHUNK_SIZE) -> List[List[Any]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def count_place_stay_logs(session: Session, place_ids: List[str]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for chunk in chunked_items(place_ids):
        rows = session.exec(
            select(StayLog.place_id, func.count(col(StayLog.id)))
            .where(col(StayLog.place_id).in_(chunk))
            .group_by(StayLog.place_id)
        ).all()
        for pid, cnt in rows:
            counts[str(pid)] = int(cnt or 0)
    return counts


def _select_apply_targets(
    zones: List[ExclusionZone],
    places: List[Place],
    overwrite_manual: bool,
) -> Tuple[List[Tuple[Place, float, ExclusionZone]], int]:
    anchor_place_ids = {z.anchor_place_id for z in zones}
    targets: List[Tuple[Place, float, ExclusionZone]] = []
    skipped_locked_count = 0

    for place in places:
        if place.id in anchor_place_ids:
            continue
        best_dist = float("inf")
        best_zone: Optional[ExclusionZone] = None
        for zone in zones:
            dist = haversine_distance(
                place.latitude, place.longitude, zone.latitude, zone.longitude
            )
            if dist <= zone.radius_meters and dist < best_dist:
                best_dist = dist
                best_zone = zone

        if best_zone is None:
            continue

        is_protected_manual = (not place.exclude_from_analytics) and place.exclusion_locked
        if is_protected_manual and not overwrite_manual:
            skipped_locked_count += 1
            continue

        targets.append((place, best_dist, best_zone))

    return targets, skipped_locked_count


def _collect_place_tag_migration(
    session: Session,
    target_entries: List[Tuple[Place, float, ExclusionZone]],
    anchor_place_ids: Set[str],
) -> List[Tuple[str, int]]:
    target_pids = [p.id for p, _, _ in target_entries]
    all_pids = list(set(target_pids) | anchor_place_ids)
    ptag_rows: List[PlaceTag] = []
    for chunk in chunked_items(all_pids):
        ptag_rows.extend(
            session.exec(select(PlaceTag).where(col(PlaceTag.place_id).in_(chunk))).all()
        )

    anchor_tag_sets: Dict[str, Set[int]] = {aid: set() for aid in anchor_place_ids}
    source_tags_map: Dict[str, List[int]] = {}
    for row in ptag_rows:
        if row.place_id in anchor_tag_sets:
            anchor_tag_sets[row.place_id].add(row.tag_id)
        else:
            source_tags_map.setdefault(row.place_id, []).append(row.tag_id)

    tags_to_insert: List[Tuple[str, int]] = []
    for place, _, best_zone in target_entries:
        target_anchor_id = best_zone.anchor_place_id
        anchor_tags = anchor_tag_sets.setdefault(target_anchor_id, set())
        for tid in source_tags_map.get(place.id, []):
            if tid not in anchor_tags:
                anchor_tags.add(tid)
                tags_to_insert.append((target_anchor_id, tid))
    return tags_to_insert


def _execute_zone_merge(
    session: Session,
    target_entries: List[Tuple[Place, float, ExclusionZone]],
    tags_to_insert: List[Tuple[str, int]],
    delete_merged_places: bool,
) -> Tuple[int, int]:
    now_naive = now_utc_naive()
    anchor_to_source_pids: Dict[str, List[str]] = {}
    target_pids: List[str] = []
    for place, _, best_zone in target_entries:
        target_pids.append(place.id)
        anchor_to_source_pids.setdefault(best_zone.anchor_place_id, []).append(place.id)

    reassigned_stay_logs_count = 0
    for anchor_id, source_pids in anchor_to_source_pids.items():
        for chunk in chunked_items(source_pids):
            res = session.exec(
                sa_update(StayLog)
                .where(col(StayLog.place_id).in_(chunk))
                .values(place_id=anchor_id, updated_at=now_naive)
            )
            reassigned_stay_logs_count += int(res.rowcount or 0)

    for chunk in chunked_items(target_pids):
        session.exec(
            sa_delete(PlaceTag).where(col(PlaceTag.place_id).in_(chunk))
        )

    for anchor_id, tag_id in tags_to_insert:
        session.add(PlaceTag(place_id=anchor_id, tag_id=tag_id))

    session.flush()

    deleted_places_count = 0
    if delete_merged_places and target_pids:
        remaining_pids: Set[str] = set()
        for chunk in chunked_items(target_pids):
            rows = session.exec(
                select(StayLog.place_id).where(col(StayLog.place_id).in_(chunk))
            ).all()
            remaining_pids.update(str(pid) for pid in rows)

        deletable_ids = [pid for pid in target_pids if pid not in remaining_pids]
        for chunk in chunked_items(deletable_ids):
            del_res = session.exec(
                sa_delete(Place).where(col(Place.id).in_(chunk))
            )
            deleted_places_count += int(del_res.rowcount or 0)

    session.commit()
    session.expire_all()
    return reassigned_stay_logs_count, deleted_places_count


def apply_exclusion_zones_data(
    session: Session,
    dry_run: bool = False,
    overwrite_manual: bool = False,
    delete_merged_places: bool = True,
) -> Dict[str, Any]:
    """Merge places inside exclusion zone radii into their nearest zone anchor Place."""
    zones = list(
        session.exec(select(ExclusionZone).order_by(col(ExclusionZone.id).asc())).all()
    )
    if not zones:
        return {
            "dry_run": dry_run,
            "zone_count": 0,
            "target_place_count": 0,
            "reassigned_stay_logs_count": 0,
            "migrated_place_tags_count": 0,
            "deleted_places_count": 0,
            "skipped_locked_count": 0,
            "preview_items": [],
        }

    all_places = list(session.exec(select(Place).order_by(col(Place.id).asc())).all())
    target_entries, skipped_locked_count = _select_apply_targets(
        zones, all_places, overwrite_manual
    )
    if not target_entries:
        return {
            "dry_run": dry_run,
            "zone_count": len(zones),
            "target_place_count": 0,
            "reassigned_stay_logs_count": 0,
            "migrated_place_tags_count": 0,
            "deleted_places_count": 0,
            "skipped_locked_count": skipped_locked_count,
            "preview_items": [],
        }

    target_pids = [p.id for p, _, _ in target_entries]
    stay_counts_map = count_place_stay_logs(session, target_pids)
    anchor_place_ids = {z.anchor_place_id for z in zones}
    tags_to_insert = _collect_place_tag_migration(
        session, target_entries, anchor_place_ids
    )

    if dry_run:
        preview_items = [
            {
                "place_id": place.id,
                "place_name": place.name,
                "stay_log_count": stay_counts_map.get(place.id, 0),
                "distance_m": round(dist, 1),
                "target_zone_id": int(best_zone.id) if best_zone.id is not None else 0,
                "target_zone_name": best_zone.name,
                "will_delete": bool(delete_merged_places),
            }
            for place, dist, best_zone in target_entries
        ]
        return {
            "dry_run": True,
            "zone_count": len(zones),
            "target_place_count": len(target_entries),
            "reassigned_stay_logs_count": sum(
                stay_counts_map.get(pid, 0) for pid in target_pids
            ),
            "migrated_place_tags_count": len(tags_to_insert),
            "deleted_places_count": len(target_entries) if delete_merged_places else 0,
            "skipped_locked_count": skipped_locked_count,
            "preview_items": preview_items,
        }

    reassigned_cnt, deleted_cnt = _execute_zone_merge(
        session=session,
        target_entries=target_entries,
        tags_to_insert=tags_to_insert,
        delete_merged_places=delete_merged_places,
    )
    return {
        "dry_run": False,
        "zone_count": len(zones),
        "target_place_count": len(target_entries),
        "reassigned_stay_logs_count": reassigned_cnt,
        "migrated_place_tags_count": len(tags_to_insert),
        "deleted_places_count": deleted_cnt,
        "skipped_locked_count": skipped_locked_count,
        "preview_items": [],
    }
