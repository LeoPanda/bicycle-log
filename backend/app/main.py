import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlmodel import Session

from app.core.config import settings
from app.core.database import RESOLVED_DB_PATH, engine, get_session, init_db
from app.core.exceptions import generic_exception_handler
from app.core.logger import setup_logging
from app.routers import (
    activities,
    analytics,
    auth,
    bikes,
    exclusion_zones,
    images,
    internal,
    place_categories,
    places,
    routes,
    search,
    stay_logs,
    strava,
    tags,
)
from app.services.category_service import seed_initial_categories

logger = logging.getLogger("app.main")

# Setup JSON logging
setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.SKIP_LIFESPAN_MIGRATION:
        init_db()
    else:
        logger.info("SKIP_LIFESPAN_MIGRATION is enabled; skipping Alembic migration in lifespan.")
    with Session(engine) as session:
        session.execute(text("SELECT 1"))
        seed_initial_categories(session)
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
    lifespan=lifespan,
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_cors_allow_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global Exception Handler
app.add_exception_handler(Exception, generic_exception_handler)

# Include Routers
app.include_router(internal.router)
app.include_router(auth.router)
app.include_router(bikes.router)
app.include_router(place_categories.router)
app.include_router(places.router)
app.include_router(exclusion_zones.router)
app.include_router(activities.router)
app.include_router(stay_logs.router)
app.include_router(tags.router)
app.include_router(analytics.router)
app.include_router(strava.router)
app.include_router(routes.router)
app.include_router(search.router)
app.include_router(images.router)

# Mount Uploads directory for images
base_data_dir = os.path.dirname(RESOLVED_DB_PATH) if RESOLVED_DB_PATH else "./data"
uploads_dir = os.path.join(base_data_dir or ".", "uploads")
os.makedirs(uploads_dir, exist_ok=True)
app.mount("/static/uploads", StaticFiles(directory=uploads_dir), name="uploads")

# Mount production React build static directory if available
production_static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
if os.path.exists(production_static_dir):
    assets_dir = os.path.join(production_static_dir, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")
    app.mount("/static", StaticFiles(directory=production_static_dir, html=True), name="static")


@app.get("/api/health")
def health_check(deep: bool = False, session: Session = Depends(get_session)):
    if not deep:
        return {"status": "ok", "project": settings.PROJECT_NAME, "version": settings.APP_VERSION}
    try:
        session.execute(text("SELECT 1"))
        return {
            "status": "ok",
            "db": "ok",
            "project": settings.PROJECT_NAME,
            "version": settings.APP_VERSION,
        }
    except Exception:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "db": "error",
                "project": settings.PROJECT_NAME,
                "version": settings.APP_VERSION,
            },
        )

@app.get("/api/system/version")
def get_system_version():
    return {"version": settings.APP_VERSION}

@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not Found")
    static_root = os.path.realpath(production_static_dir)
    target_file = os.path.realpath(os.path.join(static_root, full_path))
    if os.path.commonpath([static_root, target_file]) != static_root:
        raise HTTPException(status_code=403, detail="Forbidden")
    if os.path.isfile(target_file):
        return FileResponse(target_file)
    index_file = os.path.join(static_root, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return HTMLResponse(content="<h1>bicycle-log Backend API Server</h1>")


