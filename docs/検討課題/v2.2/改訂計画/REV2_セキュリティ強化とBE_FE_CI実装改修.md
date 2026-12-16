# REV-2: セキュリティ強化と BE / FE / CI 実装改修

- **対象優先度項目**: `P0-#1`、`P1-#4`（`docker-compose.yml`）、`P1-#5`、`P1-#6`、`P1-#7`、`P2-#8`、`P2-#9`、`P3-#11`（`cloudbuild.yaml`）
- **主担当**: 💻 `backend-engineer`、🎨 `ui-designer`、👑 `conductor`（Infra/CI）、🛡️ `qa-engineer`（`dev-review-code`）
- **基本計画**: [v2.2改訂基本計画書.md](./v2.2改訂基本計画書.md)

---

## 1. 実施方針（並列オーケストレーション）

本フェーズは影響範囲が広いため、責務境界に応じて以下の4トラックに分割し、`workflows/wf_parallel_build.py`（または BE/FE 並行 `invoke_subagent`）で並列実装する。各サブエージェントへの委譲時は **Target Brief 4要素** を必ず注入し、行数制限（BE 400 WARN / 550 BLOCK、FE 250 WARN / 350 BLOCK）を遵守する。

---

## 2. トラック別改修タスク

### Track A: バックエンド実装改修 (`backend-engineer`)

1. **Profile A IAP 認証・シークレット防御 (`P0-#1`)**
   - [auth.py](../../../../backend/app/core/auth.py):
     - `id_token.verify_token` に `certs_url="https://www.gstatic.com/iap/verify/public_key-jwk"` を追加。
     - `payload.get("iss") != "https://cloud.google.com/iap"` 検証を追加。
   - 全10保護対象ルーター（`activities.py`, `analytics.py`, `bikes.py`, `place_categories.py`, `places.py`, `routes.py`, `search.py`, `stay_logs.py`, `strava.py`, `tags.py`）へ `dependencies=[Depends(get_current_user)]` を適用する。
   - [config.py](../../../../backend/app/core/config.py):
     - `INTERNAL_AI_TOKEN: str = ""` とし、平文デフォルト値（`"ai_agent_secret_secure_token_2026"`）を撤去。本番起動時の空値・初期値拒否を維持。
     - 重複している `VERSION` を廃止し、`APP_VERSION` へ一元化（デフォルト `"2.2.0"`）。
     - `REV-1` で確定した外部 API キー検証ポリシーを反映。
2. **起動フェイルファスト・ヘルスチェック統一・Smart DB Resolver (`P1-#5`)**
   - [main.py](../../../../backend/app/main.py):
     - 非推奨の `@app.on_event("startup")` を廃止し、`@asynccontextmanager async def lifespan(app: FastAPI)` へ移行（起動時 `SELECT 1` フェイルファスト検証＋初期カテゴリシード）。
     - `FastAPI(...)` に `version=settings.APP_VERSION`, `docs_url="/docs" if settings.DEBUG else None`, `redoc_url=None` を設定。
     - `CORSMiddleware` の `allow_origins` を `["*"] if settings.DEBUG else []` に制限。
     - `/api/health` を `?deep=true` 対応の実 DB クエリ検証（`SELECT 1` + エラー時 503）へ統一し、[internal.py](../../../../backend/app/routers/internal.py) の `/api/internal/health` との重複を解消する。
   - [database.py](../../../../backend/app/core/database.py):
     - `Smart Database URL & Path Resolver` を実装し、ホスト実行（`./data/app.db`）とコンテナ実行（`/app/data/app.db`）のパス乖離を自動吸収する。
3. **Mypy 型チェック正常化 (`P2-#9`)**
   - [pyproject.toml](../../../../backend/pyproject.toml):
     - `[tool.mypy]` の `disable_error_code`（9種一括無効化）を段階的に削減・撤廃し、該当箇所の型アノテーションを修正して `mypy .` を通過させる。
     - `[tool.pytest.ini_options]`（`testpaths = ["tests"]`, `pythonpath = ["."]`）を追加する。

### Track B: フロントエンド実装改修 (`ui-designer`)

1. **OpenAPI 型自動同期 & `any` 排除 (`P2-#8`)**
   - [package.json](../../../../frontend/package.json):
     - `devDependencies` に `eslint` 系および `openapi-typescript` を追加し、`scripts` に `"lint"` と `"gen:types"` を定義する。
   - `frontend/src/types/api.generated.ts` を FastAPI OpenAPI スキーマから自動生成する。
   - [api.ts](../../../../frontend/src/services/api.ts) のリクエスト・レスポンス型から `any` を排除し、自動生成型と同期する。
2. **モック物理隔離の二重防御 (`P2-#8`)**
   - [main.tsx](../../../../frontend/src/main.tsx) L8 を `if (import.meta.env.DEV && import.meta.env.VITE_ENABLE_MOCK === 'true')` へ変更し、本番ビルドでの MSW 起動をコードレベルでも遮断する。
3. **HTML/CSS 準拠確認**:
   - `modern-web-guidance` に従い、新規・変更 UI のアクセシビリティと明暗ペア（`dark:`）を維持する。

### Track C: インフラ・CI・コンテナ改修 (`conductor`)

1. **[entrypoint.sh](../../../../entrypoint.sh) の堅牢化 (`P1-#6`)**
   - L18 の `litestream restore ... || true` を撤去し、リストア失敗時は split-brain 防止のためエラー出力して即 `exit 1` とする。
   - L34-35 の `2>/dev/null` を削除する（`INV-06` 遵守）。
   - L48 を `exec litestream replicate -config /etc/litestream.yml -exec "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"`（`PAT-SYS-011` 正規構文）へ修正する。
   - v1.2 向け `alembic stamp 0001` 過渡ロジックの必要性を見直し、不要であれば整理する。
2. **[Dockerfile.prod](../../../../Dockerfile.prod) のセキュリティ・軽量化 (`P2-#8`)**
   - Stage 3 へのフロントエンド成果物コピー後、`static/mockServiceWorker.js` が含まれている場合は削除（またはビルド時除外）し、本番静的配信領域へのモック資産混入を物理遮断する。
   - L37 の `COPY data/ ./data-backup/` を撤去し、Litestream + GCS リストアを唯一の正とする。
3. **[docker-compose.yml](../../../../docker-compose.yml) の環境透過 (`P1-#4`)**
   - `frontend` サービスへ `env_file: - .env` を追加し、`VITE_ENABLE_MOCK` 等の環境変数が `.env` から透過されるようにする。
4. **CI / GitHooks 更新 (`P1-#7`)**
   - [.github/workflows/ci.yml](../../../../.github/workflows/ci.yml):
     - `harness-guard` 先行ジョブを追加し、`backend-checks`・`frontend-checks` に `needs: harness-guard` を設定。
     - `push.branches` を `[ main, feature, "feature/**", "revision/**" ]` へ拡大。
     - `backend-checks` の `mypy app` を `mypy .` へ変更。
     - `frontend-checks` に `npm run lint` を追加。
   - [.githooks/pre-commit](../../../../.githooks/pre-commit): ヘッダコメントを `HG-001 - HG-009` へ更新。
5. **[cloudbuild.yaml](../../../../cloudbuild.yaml) の変数化 (`P3-#11`)**
   - ハードコードされた `:v2.1.0` を `$_APP_VERSION` 置換変数へ変更する（例: `app:${_APP_VERSION}`）。

### Track D: Stage 1 テスト基盤刷新 (`backend-engineer` / `qa-engineer`)

1. **UUID 一時実ファイル SQLite DB 化 (`P2-#9`)**
   - [conftest.py](../../../../backend/tests/conftest.py) を `sqlite:///:memory:` ＋ `StaticPool` から、テストごとの UUID 一時実ファイル SQLite DB（`WAL`・`PRAGMA foreign_keys=ON` 有効）＋アトミック破棄方式（`PAT-QA-003`）へ移行する。
   - 既存テストが `get_current_user` 導入後も動作するようテスト用認証オーバーライドまたはテストヘッダを整備する。
2. **IAP 認証テスト新設 (`P0-#1`)**
   - `backend/tests/test_auth_iap.py` を新規作成し、以下を検証する：
     - `DEBUG=False` かつ `X-Goog-IAP-JWT-Assertion` 欠落時に `401 Unauthorized` を返すこと。
     - 不正な署名・不正な `iss` のトークンで `401 Unauthorized` を返すこと。
     - `DEBUG=True` かつ `ALLOW_LOCAL_AUTH_BYPASS=True` 時のみローカルバイパスが機能すること。
3. **トートロジー／アリバイテストの実質化とルート `tests/` 整理 (`P2-#9`)**
   - [test_scenario_nonfunctional.py](../../../../backend/tests/test_scenario_nonfunctional.py):
     - `test_nonfunctional_secret_settings_validation`（トートロジー判定）、`test_nonfunctional_browser_sensor_console_error`、`test_nonfunctional_grand_design_tokens` を実モジュール・実挙動検証へ書き換える。
     - `test_nonfunctional_line_limit_violation_error` を V3.1.3 の 2段階行数制限（250 WARN / 350 BLOCK）に合わせて更新する。
   - ルート `tests/` 配下の `test_*.py` を `backend/tests/` 配下へ統合し、CI (`pytest` in `backend/`) で全テストが自動実行される状態にする。旧レポート（`V1.1`, `V1.2`）は `docs/reports/v1_legacy/` へ移動する。
   - 不要となった `scripts/restore_test_db.py` の扱いを整理する。

---

## 3. 完了条件・検証コマンド

```bash
# Backend 静的検証 & Stage 1 テスト
cd backend && ruff check . && mypy . && pytest

# Frontend 静的検証 & ビルド
cd frontend && npm run lint && npm run type-check && npm run build

# Harness Guard 全体検証
python3 scripts/harness_guard.py --all
```

- 上記コマンドがすべてエラー 0件で PASS すること。
- 🛡️ `qa-engineer` による `dev-review-code` が **`CLEAN`** 判定であること。
