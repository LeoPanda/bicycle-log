import re
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple, TypedDict

from app.services.polyline_utils import (
    calculate_fast_similarity,
    decode_polyline,
    resample_points,
)

SIMILARITY_THRESHOLD = 0.70
_DEFAULT_ROUTE_NAME_RE = re.compile(r"^定番ルート #\d+$")


def is_default_route_name(name: str) -> bool:
    return bool(_DEFAULT_ROUTE_NAME_RE.match((name or "").strip()))


def match_best_route(
    act_meta: "PrecomputedPolyline",
    route_protos: Dict[int, "PrecomputedPolyline"],
    threshold: float = SIMILARITY_THRESHOLD,
) -> Optional[int]:
    best_rid: Optional[int] = None
    best_sim = 0.0
    for rid, r_meta in route_protos.items():
        if not passes_pruning(act_meta, r_meta):
            continue
        sim = calculate_fast_similarity(
            act_meta["pts"],
            r_meta["pts"],
            distance_threshold_m=150.0,
            min_similarity=threshold,
        )
        if sim >= threshold and sim > best_sim:
            best_sim = sim
            best_rid = rid
    return best_rid


class PrecomputedPolyline(TypedDict):
    pts: List[Tuple[float, float]]
    min_lat: float
    max_lat: float
    min_lng: float
    max_lng: float
    distance: float


@dataclass
class ClusterInput:
    activity_id: int
    start_date: datetime
    meta: PrecomputedPolyline


@dataclass
class MedoidCluster:
    medoid_id: int
    member_ids: List[int]


def precompute_polyline_meta(
    polyline: Optional[str],
    distance: float = 0.0,
) -> Optional[PrecomputedPolyline]:
    """Decode polyline, resample every 150m, and precompute bounding box."""
    if not polyline:
        return None
    raw_pts = decode_polyline(polyline)
    if not raw_pts:
        return None
    pts = resample_points(raw_pts, sample_interval_m=150.0)
    if len(pts) < 3:
        return None
    lats = [p[0] for p in raw_pts]
    lngs = [p[1] for p in raw_pts]
    return {
        "pts": pts,
        "min_lat": min(lats),
        "max_lat": max(lats),
        "min_lng": min(lngs),
        "max_lng": max(lngs),
        "distance": float(distance or 0.0),
    }


def passes_pruning(meta_i: PrecomputedPolyline, meta_j: PrecomputedPolyline) -> bool:
    """Fast distance ratio and bounding box overlap pruning."""
    dist_i = meta_i["distance"]
    dist_j = meta_j["distance"]
    if dist_i > 0.0 and dist_j > 0.0:
        if min(dist_i, dist_j) / max(dist_i, dist_j) < 0.68:
            return False
    if (
        meta_i["max_lat"] < meta_j["min_lat"] - 0.05
        or meta_i["min_lat"] > meta_j["max_lat"] + 0.05
        or meta_i["max_lng"] < meta_j["min_lng"] - 0.05
        or meta_i["min_lng"] > meta_j["max_lng"] + 0.05
    ):
        return False
    return True


def _connected_components(
    node_ids: List[int],
    adj: Dict[int, Set[int]],
    allowed_set: Optional[Set[int]] = None,
) -> List[List[int]]:
    visited: Set[int] = set()
    components: List[List[int]] = []
    for nid in node_ids:
        if nid in visited:
            continue
        if allowed_set is not None and nid not in allowed_set:
            continue
        comp: List[int] = []
        queue = [nid]
        visited.add(nid)
        while queue:
            curr = queue.pop(0)
            comp.append(curr)
            for nb in adj.get(curr, ()):
                if nb not in visited and (allowed_set is None or nb in allowed_set):
                    visited.add(nb)
                    queue.append(nb)
        if len(comp) >= 2:
            components.append(comp)
    return components


def select_medoid_id(
    component_ids: List[int],
    input_map: Dict[int, ClusterInput],
    sim_cache: Dict[Tuple[int, int], float],
) -> int:
    """Select the node maximizing mean similarity to all other members in the component."""
    if len(component_ids) == 1:
        return component_ids[0]

    def _pair_sim(a_id: int, b_id: int) -> float:
        if a_id == b_id:
            return 1.0
        key = (a_id, b_id) if a_id < b_id else (b_id, a_id)
        if key not in sim_cache:
            meta_a = input_map[a_id].meta
            meta_b = input_map[b_id].meta
            if not passes_pruning(meta_a, meta_b):
                sim_cache[key] = 0.0
            else:
                sim_cache[key] = calculate_fast_similarity(
                    meta_a["pts"],
                    meta_b["pts"],
                    distance_threshold_m=150.0,
                    min_similarity=0.0,
                )
        return sim_cache[key]

    best_id = component_ids[0]
    best_avg = -1.0
    best_date = input_map[best_id].start_date
    for uid in component_ids:
        total_sim = sum(_pair_sim(uid, vid) for vid in component_ids if vid != uid)
        avg_sim = total_sim / (len(component_ids) - 1)
        u_date = input_map[uid].start_date
        if (
            avg_sim > best_avg + 1e-9
            or (abs(avg_sim - best_avg) <= 1e-9 and (u_date > best_date or (u_date == best_date and uid < best_id)))
        ):
            best_avg = avg_sim
            best_id = uid
            best_date = u_date
    return best_id


def _split_component_by_medoid(
    component_ids: List[int],
    input_map: Dict[int, ClusterInput],
    adj: Dict[int, Set[int]],
    sim_cache: Dict[Tuple[int, int], float],
    threshold: float,
) -> List[MedoidCluster]:
    if len(component_ids) < 2:
        return []

    medoid_id = select_medoid_id(component_ids, input_map, sim_cache)
    core: List[int] = []
    outliers: List[int] = []

    for uid in component_ids:
        if uid == medoid_id:
            core.append(uid)
            continue
        key = (medoid_id, uid) if medoid_id < uid else (uid, medoid_id)
        if sim_cache.get(key, 0.0) >= threshold:
            core.append(uid)
        else:
            outliers.append(uid)

    clusters: List[MedoidCluster] = []
    if len(core) >= 2:
        clusters.append(MedoidCluster(medoid_id=medoid_id, member_ids=core))

    if len(outliers) >= 2:
        outlier_set = set(outliers)
        for sub_comp in _connected_components(outliers, adj, allowed_set=outlier_set):
            clusters.extend(
                _split_component_by_medoid(sub_comp, input_map, adj, sim_cache, threshold)
            )
    return clusters


def cluster_activities_with_medoid(
    inputs: List[ClusterInput],
    threshold: float = 0.70,
) -> List[MedoidCluster]:
    """Group activities into Medoid-centered clusters, splitting chaining-effect outliers."""
    if len(inputs) < 2:
        return []

    input_map = {item.activity_id: item for item in inputs}
    adj: Dict[int, Set[int]] = {item.activity_id: set() for item in inputs}
    sim_cache: Dict[Tuple[int, int], float] = {}

    n = len(inputs)
    for i in range(n):
        item_i = inputs[i]
        for j in range(i + 1, n):
            item_j = inputs[j]
            if not passes_pruning(item_i.meta, item_j.meta):
                continue
            sim = calculate_fast_similarity(
                item_i.meta["pts"],
                item_j.meta["pts"],
                distance_threshold_m=150.0,
                min_similarity=threshold,
            )
            if sim >= threshold:
                key = (
                    (item_i.activity_id, item_j.activity_id)
                    if item_i.activity_id < item_j.activity_id
                    else (item_j.activity_id, item_i.activity_id)
                )
                sim_cache[key] = sim
                adj[item_i.activity_id].add(item_j.activity_id)
                adj[item_j.activity_id].add(item_i.activity_id)

    components = _connected_components([item.activity_id for item in inputs], adj)
    clusters: List[MedoidCluster] = []
    for comp in components:
        clusters.extend(_split_component_by_medoid(comp, input_map, adj, sim_cache, threshold))
    return clusters
