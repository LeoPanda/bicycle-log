from typing import List

from fastapi import APIRouter, Body, Depends
from sqlmodel import Session

from app.core.auth import get_current_user
from app.core.database import get_session
from app.schemas.route import (
    RouteDetailResponse,
    RouteDetectRequest,
    RouteDetectResponse,
    RouteListItem,
    RouteResponse,
    RouteUpdate,
)
from app.services import route_service

router = APIRouter(prefix="/api/routes", tags=["routes"], dependencies=[Depends(get_current_user)])


@router.get("", response_model=List[RouteListItem])
def list_routes(session: Session = Depends(get_session)):
    return route_service.list_routes_data(session=session)


@router.post("/detect", response_model=RouteDetectResponse)
def trigger_route_detection(
    req: RouteDetectRequest = Body(default_factory=RouteDetectRequest),
    session: Session = Depends(get_session),
):
    return route_service.detect_and_group_routes(
        session=session,
        scope=req.scope,
        preserve_custom_names=req.preserve_custom_names,
        preserve_manual_links=req.preserve_manual_links,
        delete_orphans=req.delete_orphans,
        dry_run=req.dry_run,
    )


@router.get("/{route_id}", response_model=RouteDetailResponse)
def get_route_detail(route_id: int, session: Session = Depends(get_session)):
    return route_service.get_route_detail_data(session=session, route_id=route_id)


@router.put("/{route_id}", response_model=RouteResponse)
def update_route(route_id: int, route_update: RouteUpdate, session: Session = Depends(get_session)):
    return route_service.update_route_data(session=session, route_id=route_id, route_update=route_update)


@router.delete("/{route_id}")
def delete_route(route_id: int, session: Session = Depends(get_session)):
    route_service.delete_route_data(session=session, route_id=route_id)
    return {"status": "success", "message": f"Route {route_id} deleted and linked activities unlinked"}
