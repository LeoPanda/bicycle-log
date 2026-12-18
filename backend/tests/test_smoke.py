from types import SimpleNamespace

from app.core.config import settings
from app.routers import internal as internal_router


def test_health_check(client):
    """[REQ-NF10] 基本ヘルスチェックが 200 OK を返すこと"""
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["project"] == "bicycle-log"
    assert data["version"] == settings.APP_VERSION


def test_system_version(client):
    """[REQ-NF05] システムバージョン取得 API が 2.3.0 を返すこと"""
    response = client.get("/api/system/version")
    assert response.status_code == 200
    data = response.json()
    assert "version" in data
    assert data["version"] == "2.3.0"
    assert data["version"] == settings.APP_VERSION


def test_health_deep(client):
    """[REQ-NF10] Deep ヘルスチェック (/api/health?deep=true) が実DB疎通結果を返すこと"""
    response = client.get("/api/health?deep=true")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["db"] == "ok"
    assert data["version"] == "2.3.0"


def test_internal_litestream_status_uses_generations_command(client, monkeypatch):
    """[REQ-NF10] /api/internal/litestream/status が litestream generations を呼び出し active を返すこと"""
    captured_cmds: list[list[str]] = []

    def mock_run(cmd, **kwargs):
        captured_cmds.append(cmd)
        return SimpleNamespace(returncode=0, stdout="name generation lag\n", stderr="")

    monkeypatch.setenv("INTERNAL_AI_TOKEN", "test_ai_token")
    monkeypatch.setattr(internal_router.settings, "GCS_LITESTREAM_BACKUP_BUCKET", "test-bucket")
    monkeypatch.setattr(internal_router.subprocess, "run", mock_run)

    res = client.get("/api/internal/litestream/status", headers={"X-AI-Token": "test_ai_token"})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "active"
    assert len(captured_cmds) == 1
    assert captured_cmds[0][:3] == ["litestream", "generations", "-config"]
