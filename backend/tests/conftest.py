import os
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

# Ensure backend directory is in sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import app.models  # noqa: F401 - ensure models are imported
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.database import get_session, set_sqlite_pragma
from app.main import app as fastapi_app


def _cleanup_sqlite_files(db_path: Path) -> None:
    """Remove SQLite database file and associated WAL/SHM files atomically."""
    for suffix in ("", "-wal", "-shm"):
        target = Path(f"{db_path}{suffix}")
        target.unlink(missing_ok=True)


@pytest.fixture(name="session")
def session_fixture(tmp_path: Path):
    """Provide an isolated per-test UUID file-based SQLite DB in WAL mode."""
    db_path = tmp_path / f"test_{uuid.uuid4().hex}.db"
    db_url = f"sqlite:///{db_path}"
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False, "timeout": 5.0},
    )
    event.listen(engine, "connect", set_sqlite_pragma)
    SQLModel.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()
        _cleanup_sqlite_files(db_path)


@pytest.fixture(name="client")
def client_fixture(session: Session):
    """Provide a TestClient with isolated DB session and authenticated test user."""
    def get_session_override():
        return session

    def get_current_user_override():
        return AuthenticatedUser(
            user_id="test-user-001",
            email="test@example.com",
        )

    fastapi_app.dependency_overrides[get_session] = get_session_override
    fastapi_app.dependency_overrides[get_current_user] = get_current_user_override
    with TestClient(fastapi_app) as test_client:
        yield test_client
    fastapi_app.dependency_overrides.clear()
