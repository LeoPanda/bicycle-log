from sqlmodel import Session, col, or_, select

from app.models.activity import Activity
from app.models.category import PlaceCategory
from app.models.place import Place
from app.models.route import Route
from app.schemas.search import PlaceSearchResult, RouteSearchResult, SearchResponse


def search_spots_and_routes_data(session: Session, q: str) -> SearchResponse:
    keyword = q.strip()
    if not keyword:
        return SearchResponse(places=[], routes=[])

    search_pattern = f"%{keyword}%"

    # 1. 滞在スポットの検索 (Place.name, address, comment, もしくはカテゴリ名)
    matched_cat_ids = session.exec(
        select(PlaceCategory.id).where(col(PlaceCategory.name).like(search_pattern))
    ).all()

    place_query = select(Place).where(
        or_(
            col(Place.name).like(search_pattern),
            col(Place.address).like(search_pattern),
            col(Place.comment).like(search_pattern),
            col(Place.category_id).in_(matched_cat_ids) if matched_cat_ids else False
        )
    ).limit(10)

    found_places = session.exec(place_query).all()
    place_results = []
    for p in found_places:
        visit_count = len(p.stay_logs) if p.stay_logs else 0
        cat_name = p.category.name if p.category else "その他"
        cat_icon = p.category.icon if p.category else "map-pin"
        place_results.append(
            PlaceSearchResult(
                id=p.id,
                name=p.name,
                category_name=cat_name,
                category_icon=cat_icon,
                address=p.address,
                visit_count=visit_count
            )
        )

    # 2. 定番ルートの検索 (Route.name)
    route_query = select(Route).where(col(Route.name).like(search_pattern)).limit(10)
    found_routes = session.exec(route_query).all()
    route_results = []
    for r in found_routes:
        if r.id is None:
            continue
        linked_count = len(session.exec(select(Activity).where(Activity.route_id == r.id)).all())
        route_results.append(
            RouteSearchResult(
                id=r.id,
                name=r.name,
                activity_count=linked_count
            )
        )

    return SearchResponse(places=place_results, routes=route_results)
