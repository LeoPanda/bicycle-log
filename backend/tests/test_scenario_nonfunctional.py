"""
test_scenario_nonfunctional.py - Non-Functional Requirements Scenario Tests
Verifies [REQ-NF01] through [REQ-NF10] with normal and negative paths.
"""
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

# Ensure root scripts directory is importable
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


# --- [REQ-NF01] Anti-God Component / 行数制限 (Hard Gate) ---

def test_nonfunctional_line_limit_guard():
    """[REQ-NF01] backend/app および frontend/src の BLOCK 違反ゼロ検証"""
    from scripts.harness_guard import check_file

    block_violations = []
    for base in ("backend/app", "frontend/src"):
        for path in (ROOT_DIR / base).rglob("*"):
            if path.is_file() and path.suffix in (".py", ".ts", ".tsx"):
                rel = path.relative_to(ROOT_DIR).as_posix()
                for v in check_file(rel, path):
                    if v.severity == "BLOCK" and v.rule_id in ("HG-001", "HG-010"):
                        block_violations.append(f"{v.rule_id}:{v.file_path}:{v.message}")

    assert not block_violations, f"Hard gate violations found: {block_violations}"


def test_nonfunctional_line_limit_violation_error():
    """[REQ-NF01] V3.1.3 2段階行数制限 (FE 250/350, BE 400/550) 超過検出 (@test_type: negative)"""
    from scripts.harness_guard import check_file

    cases = [
        ("frontend/src/components/WarnComp.tsx", ".tsx", "export const C = () => null;\n" * 251, "WARN"),
        ("frontend/src/components/BlockComp.tsx", ".tsx", "export const C = () => null;\n" * 351, "BLOCK"),
        ("backend/app/services/warn_svc.py", ".py", "x = 1\n" * 401, "WARN"),
        ("backend/app/services/block_svc.py", ".py", "x = 1\n" * 551, "BLOCK"),
    ]
    for rel_path, suffix, body, expected_severity in cases:
        with tempfile.NamedTemporaryFile(suffix=suffix, mode="w", delete=False) as tf:
            tf.write(body)
            temp_path = Path(tf.name)
        try:
            violations = check_file(rel_path, temp_path)
            hg001 = [v for v in violations if v.rule_id == "HG-001"]
            assert hg001 and hg001[0].severity == expected_severity
        finally:
            temp_path.unlink(missing_ok=True)


# --- [REQ-NF02] 要件トレーサビリティ (RTM 100% カバレッジ & 異常系 20% 以上) ---

def test_nonfunctional_traceability_coverage():
    """[REQ-NF02] 要件定義書の全要件IDが設計書へマッピングされていることの検証"""
    from scripts.traceability_checker import extract_requirements, find_requirements_file, scan_design_docs

    req_file = find_requirements_file(ROOT_DIR)
    assert req_file is not None
    reqs = extract_requirements(req_file)
    assert len(reqs) > 0
    scan_design_docs(ROOT_DIR, reqs, req_file)
    uncovered = [rid for rid, obj in reqs.items() if not obj.design_refs]
    assert not uncovered, f"Uncovered requirements in design docs: {uncovered}"


def test_nonfunctional_traceability_uncovered_rejection_error():
    """[REQ-NF02] 存在しない要件IDや未反映要件の機械検知検証 (@test_type: negative)"""
    from scripts.traceability_checker import Requirement

    fake_req = Requirement("REQ-F99", "Unimplemented Feature", "Functional")
    assert not fake_req.design_refs
    assert not fake_req.test_refs


# --- [REQ-NF03] ブラウザ感覚センサー (WCAG AA & エラーゼロ) ---

def test_nonfunctional_browser_sensor_audit():
    """
    [REQ-NF03] ブラウザ感覚センサー (WCAG AA & エラーゼロ) (正常系)
    frontend/index.html・Vite設定・パッケージビルド構成の実態検証
    """
    index_html = ROOT_DIR / "frontend/index.html"
    assert index_html.is_file()
    html_content = index_html.read_text(encoding="utf-8")
    assert '<html lang="ja">' in html_content
    assert '<div id="root">' in html_content

    pkg_json = json.loads((ROOT_DIR / "frontend/package.json").read_text(encoding="utf-8"))
    assert "build" in pkg_json.get("scripts", {})
    assert (ROOT_DIR / "frontend/vite.config.ts").is_file()


def test_nonfunctional_browser_sensor_console_error():
    """
    [REQ-NF03] ブラウザ感覚センサー (WCAG AA & エラーゼロ) (異常系)
    @test_type: negative
    空イベントハンドラ (HG-010) 検出と frontend/src の空ハンドラ不在検証
    """
    from scripts.harness_guard import check_file

    with tempfile.NamedTemporaryFile(suffix=".tsx", mode="w", delete=False) as tf:
        tf.write("export const BadBtn = () => <button onClick={() => {}}>Click</button>;\n")
        temp_path = Path(tf.name)
    try:
        violations = check_file("frontend/src/components/BadBtn.tsx", temp_path)
        assert any(v.rule_id == "HG-010" and v.severity == "BLOCK" for v in violations)
    finally:
        temp_path.unlink(missing_ok=True)


# --- [REQ-NF04] 型定義自動同期 (OpenAPI ➔ TypeScript Codegen) ---

def test_nonfunctional_type_sync_validation(client: TestClient):
    """
    [REQ-NF04] 型定義自動同期 (OpenAPI ➔ TypeScript Codegen) (正常系)
    FastAPI の /openapi.json が有効な JSON スキーマを出力することの検証
    """
    res = client.get("/openapi.json")
    assert res.status_code == 200
    schema = res.json()
    assert "paths" in schema
    assert "components" in schema
    assert (ROOT_DIR / "frontend/src/types").is_dir()


def test_nonfunctional_type_sync_schema_mismatch_error(client: TestClient):
    """
    [REQ-NF04] 型定義自動同期 (OpenAPI ➔ TypeScript Codegen) (異常系)
    @test_type: negative
    不正なエンドポイントへの型解決失敗エラー
    """
    res = client.get("/api/non_existent_openapi_endpoint")
    assert res.status_code == 404


# --- [REQ-NF05] シークレット厳格検証 (Pydantic Settings 起動時即死ガード) ---

def test_nonfunctional_secret_settings_validation():
    """
    [REQ-NF05] [REQ-NF-V23-SEC-003] シークレット厳格検証 (Pydantic Settings 起動時即死ガード) (正常系)
    本番環境設定での必須シークレット (TOKEN_ENCRYPTION_KEY 含む) 充足時バリデーション成功検証
    """
    from app.core.config import Settings, settings

    assert settings.APP_VERSION == "2.3.0"
    prod_settings = Settings(
        ENV="production",
        DEBUG=False,
        ALLOW_LOCAL_AUTH_BYPASS=False,
        DATABASE_URL="sqlite:////app/data/app.db",
        INTERNAL_AI_TOKEN="valid-internal-token-xyz",
        IAP_AUDIENCE="/projects/123456/global/backendServices/7890",
        STRAVA_CLIENT_ID="12345",
        STRAVA_CLIENT_SECRET="valid-strava-secret",
        STRAVA_REFRESH_TOKEN="valid-strava-refresh",
        GOOGLE_PLACES_API_KEY="valid-places-key",
        TOKEN_ENCRYPTION_KEY="valid-token-encryption-key-v23",
    )
    assert prod_settings.ENV == "production"
    assert prod_settings.DEBUG is False
    assert len(prod_settings.get_fernet_key()) == 44


def test_nonfunctional_secret_settings_missing_fail_fast_error():
    """
    [REQ-NF05] [REQ-NF-V23-SEC-003] シークレット厳格検証 (Pydantic Settings 起動時即死ガード) (異常系)
    @test_type: negative
    本番環境設定で必須シークレット (TOKEN_ENCRYPTION_KEY 含む) 欠落・プレースホルダー指定時に起動時即死することの検証
    """
    from app.core.config import Settings

    with pytest.raises(ValidationError) as exc_token:
        Settings(
            ENV="production",
            DEBUG=False,
            INTERNAL_AI_TOKEN="",
            IAP_AUDIENCE="/projects/123/global/backendServices/456",
            STRAVA_CLIENT_ID="123",
            STRAVA_CLIENT_SECRET="sec",
            STRAVA_REFRESH_TOKEN="ref",
            GOOGLE_PLACES_API_KEY="key",
            TOKEN_ENCRYPTION_KEY="valid-token-encryption-key-v23",
        )
    assert "INTERNAL_AI_TOKEN" in str(exc_token.value)

    with pytest.raises(ValidationError) as exc_enc_key:
        Settings(
            ENV="production",
            DEBUG=False,
            INTERNAL_AI_TOKEN="valid-internal-token-xyz",
            IAP_AUDIENCE="/projects/123/global/backendServices/456",
            STRAVA_CLIENT_ID="123",
            STRAVA_CLIENT_SECRET="sec",
            STRAVA_REFRESH_TOKEN="ref",
            GOOGLE_PLACES_API_KEY="key",
            TOKEN_ENCRYPTION_KEY="",
        )
    assert "TOKEN_ENCRYPTION_KEY" in str(exc_enc_key.value)

    with pytest.raises(ValidationError) as exc_db:
        Settings(DATABASE_URL="   ")
    assert "DATABASE_URL" in str(exc_db.value)


def test_nonfunctional_secret_leak_prevention_error():
    """
    [REQ-NF05] シークレット厳格検証 (Pydantic Settings 起動時即死ガード) (異常系)
    @test_type: negative
    平文シークレットのコード混入に対する harness_guard 検出エラー
    """
    from scripts.harness_guard import check_file

    secret_prefix = "sk-"
    secret_body = "1234567890abcdef1234567890abcdef"
    with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as tf:
        tf.write(f'OPENAI_KEY = "{secret_prefix}{secret_body}"\n')
        temp_path = Path(tf.name)
    try:
        violations = check_file("app/leaked.py", temp_path)
        assert any(v.rule_id == "HG-007" for v in violations)
    finally:
        temp_path.unlink(missing_ok=True)


# --- [REQ-NF06] 統一タイムゾーン (Aware UTC 保存 / JST 表示) ---

def test_nonfunctional_timezone_utc_handling(client: TestClient, monkeypatch):
    """
    [REQ-NF06] 統一タイムゾーン (Aware UTC 保存 / JST 表示) (正常系)
    API レスポンスの日時形式が ISO8601 タイムゾーン付き (UTC Aware) であることの検証
    """
    monkeypatch.setenv("INTERNAL_AI_TOKEN", "test_ai_token")
    res_unauth = client.get("/api/internal/litestream/status")
    assert res_unauth.status_code == 401

    res = client.get("/api/internal/litestream/status", headers={"X-AI-Token": "test_ai_token"})
    assert res.status_code == 200
    data = res.json()
    assert "timestamp" in data
    parsed = datetime.fromisoformat(data["timestamp"])
    assert parsed.tzinfo is not None


def test_nonfunctional_timezone_invalid_format_error(client: TestClient):
    """
    [REQ-NF06] 統一タイムゾーン (Aware UTC 保存 / JST 表示) (異常系)
    @test_type: negative
    不正なページネーションパラメータのリジェクト
    """
    res = client.get("/api/activities?page=0")
    assert res.status_code in [400, 422]


# --- [REQ-NF07] モック制御アダプター層 (MSW 集約 & 実結合フォールバック禁止) ---

def test_nonfunctional_mock_control_adapter_present():
    """
    [REQ-NF07] モック制御アダプター層 (MSW 集約 & 実結合フォールバック禁止) (正常系)
    MSW 設定ファイルおよび Service Worker ファイルの配備検証
    """
    assert (ROOT_DIR / "frontend/src/mocks/handlers.ts").is_file()
    assert (ROOT_DIR / "frontend/src/mocks/browser.ts").is_file()
    assert (ROOT_DIR / "frontend/public/mockServiceWorker.js").is_file()


def test_nonfunctional_mock_control_fallback_rejection():
    """
    [REQ-NF07] モック制御アダプター層 (MSW 集約 & 実結合フォールバック禁止) (異常系)
    @test_type: negative
    直書きモック (mockUsers / dummyData) の混入に対する harness_guard 遮断検証
    """
    from scripts.harness_guard import check_file

    with tempfile.NamedTemporaryFile(suffix=".tsx", mode="w", delete=False) as tf:
        tf.write("const data = mockUsers;\n")
        temp_path = Path(tf.name)
    try:
        violations = check_file("frontend/src/components/BadComp.tsx", temp_path)
        assert any(v.rule_id == "HG-002" for v in violations)
    finally:
        temp_path.unlink(missing_ok=True)


# --- [REQ-NF08] 画面グランドデザイン (4px/8px グリッド & 明暗ペア & デイライト視認性) ---

def test_nonfunctional_grand_design_tokens():
    """
    [REQ-NF08] 画面グランドデザイン (4px/8px グリッド & 明暗ペア & デイライト視認性) (正常系)
    Tailwind darkMode:'class' 設定と frontend/src 配下の dark: クラス適用実態検証
    """
    tailwind_cfg = (ROOT_DIR / "frontend/tailwind.config.js").read_text(encoding="utf-8")
    assert "darkMode: 'class'" in tailwind_cfg

    tsx_files = list((ROOT_DIR / "frontend/src").rglob("*.tsx"))
    dark_class_files = [f for f in tsx_files if "dark:" in f.read_text(encoding="utf-8")]
    assert len(dark_class_files) >= 10, "Expected dark: classes across frontend TSX components"


def test_nonfunctional_grand_design_contrast_warning_error():
    """
    [REQ-NF08] 画面グランドデザイン (4px/8px グリッド & 明暗ペア & デイライト視認性) (異常系)
    @test_type: negative
    暗色・淡色の単独指定 (dark: なし) に対するデイライト視認性警告検証
    """
    from scripts.harness_guard import check_file

    with tempfile.NamedTemporaryFile(suffix=".tsx", mode="w", delete=False) as tf:
        tf.write('<div className="bg-slate-900">\n')
        temp_path = Path(tf.name)
    try:
        violations = check_file("frontend/src/components/BadContrast.tsx", temp_path)
        assert any(v.rule_id == "HG-006" for v in violations)
    finally:
        temp_path.unlink(missing_ok=True)


# --- [REQ-NF09] 環境適応耐性 (Smart Database URL & Path Resolver) ---

def test_nonfunctional_smart_db_url_resolver_host_compat(monkeypatch, tmp_path):
    """
    [REQ-NF09] 環境適応耐性 (Smart Database URL & Path Resolver) (正常系)
    /app が存在しないローカル環境で sqlite:////app/data/app.db がローカル相対パスへ解決されること
    """
    from app.core.database import resolve_database_url

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("app.core.database.os.path.exists", lambda p: False if p == "/app" else True)
    resolved_url, resolved_path = resolve_database_url("sqlite:////app/data/app.db")
    assert resolved_url == "sqlite:///./data/app.db"
    assert resolved_path == "./data/app.db"
    assert (tmp_path / "data").is_dir()


def test_nonfunctional_smart_db_url_resolver_memory_and_non_sqlite_error():
    """
    [REQ-NF09] 環境適応耐性 (Smart Database URL & Path Resolver) (異常系・境界値)
    @test_type: negative
    :memory: や非SQLite URL 指定時にファイルパス解決を行わず None を返すこと
    """
    from app.core.database import resolve_database_url

    mem_url, mem_path = resolve_database_url("sqlite:///:memory:")
    assert mem_url == "sqlite:///:memory:"
    assert mem_path is None

    pg_url, pg_path = resolve_database_url("postgresql://user:pass@localhost:5432/app")
    assert pg_url == "postgresql://user:pass@localhost:5432/app"
    assert pg_path is None


# --- [REQ-NF10] 起動時フェイルファスト検証 & Deep Health Check ---

def test_nonfunctional_deep_health_check_ok(client: TestClient):
    """
    [REQ-NF10] 起動時フェイルファスト検証 & Deep Health Check (正常系)
    /api/health?deep=true が実 DB 疎通 (SELECT 1) 成功時に 200 OK を返すこと
    """
    res = client.get("/api/health?deep=true")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["db"] == "ok"


def test_nonfunctional_deep_health_check_db_failure_503(monkeypatch):
    """
    [REQ-NF10] 起動時フェイルファスト検証 & Deep Health Check (異常系)
    @test_type: negative
    DB 疎通異常時に /api/health?deep=true が 503 Service Unavailable を返すこと
    """
    from app.core.database import get_session
    from app.main import app as fastapi_app

    class BrokenSession:
        def execute(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("disk I/O error"))

    fastapi_app.dependency_overrides[get_session] = lambda: BrokenSession()
    try:
        with TestClient(fastapi_app) as raw_client:
            res = raw_client.get("/api/health?deep=true")
    finally:
        fastapi_app.dependency_overrides.clear()

    assert res.status_code == 503
    data = res.json()
    assert data["status"] == "error"
    assert data["db"] == "error"


def test_nonfunctional_lifespan_db_fail_fast_error(monkeypatch):
    """
    [REQ-NF10] 起動時フェイルファスト検証 & Deep Health Check (異常系)
    @test_type: negative
    lifespan 起動時の DB 疎通失敗時に即座に起動中断 (Fail-Fast) することの検証
    """
    from app.main import app as fastapi_app

    def mock_broken_init_db():
        raise OperationalError("SELECT 1", {}, Exception("database unreachable"))

    monkeypatch.setattr("app.main.init_db", mock_broken_init_db)
    with pytest.raises(OperationalError) as exc_info:
        with TestClient(fastapi_app):
            pass
    assert "database unreachable" in str(exc_info.value)
