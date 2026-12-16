# system-dev-pipeline V3.1.3 ギャップ分析・回収ポイントレポート

- **対象システム**: `bicycle-log`（現行バージョン `2.1.0` / 台帳スキーマ `2.6.0` / Immutable Core v2.6.0 時点）
- **比較基準**: `system-dev-pipeline` V3.1.3（`plugin.json` `3.1.3` / ルール `AGENTS.md` V3.1.2 / `project_state.schema.json` `3.0.0`）
- **分析日**: 2026-12-16
- **位置付け**: 次期改訂（v2.2）に向けた環境・コード・ドキュメント・ガバナンスの乖離洗い出しと回収計画

---

## 1. エグゼクティブサマリー

本プロジェクト（`bicycle-log`）は 2026年10月時点の `system-dev-pipeline` V2.6.0 を基準に構築・運用されている。その後、開発フレームワークは **V3.1.3** へと大幅にアップデートされ、2.5層プロファイル体系（Core Profile ＋ Capability Traits）、定常コア設計規範10項目、3ステージテスト体系（Stage 2 Live Probe 導入）、Profile A セキュリティ強化（IAP JWT 署名・Issuer 厳格検証、本番 `/docs` 無効化、CORS 制限）、および `hooks.json` による物理ガード（`HG-010` 空実装遮断、`HG-011` Scope Guard 等）が標準化された。

現行リポジトリに対して最新フレームワークの機械検証ツールを実行した結果、以下の通り重大な乖離が検出されている。

### 1.1 機械検証の実行結果サマリー

| 検証ツール | 実行結果 | 主な検出内訳 |
| :--- | :--- | :--- |
| 最新 `harness_guard.py --all` | **BLOCK (203件)** | `[HG-011]` Scope Guard 違反（`project_state.json` に `session_mode` 欠落＆`IDLE` 状態による本体・設計書ファイル検出が大半）<br>`[HG-002]` 直書きモック／サイレントフォールバック 7件（Git 追跡済み `backend/static/` 配下および `.mypy_cache` 等）<br>`[HG-007]` 平文シークレット／プレースホルダー 2件（`.env:12-13`）<br>`[HG-008]` Mermaid 未クォート矢印ラベル 2件（`PAT-DOC-003` サンプル記述） |
| 最新 `traceability_checker.py --mode full` | **PASS（警告 1件）** | RTM 要件カバレッジ・異常系比率は PASS だが、**トートロジーテスト 1件を検知・無効化**（`backend/tests/test_scenario_nonfunctional.py:test_nonfunctional_secret_settings_validation`） |

### 1.2 維持すべき良好な適合点（強み）

- **Anti-God Component / Module 行数制限の遵守**:
  - バックエンド最大ファイルは [route_service.py](../../../backend/app/services/route_service.py) の **290行**（V3.1.3 基準: 400行 WARN / 550行 BLOCK に対し余裕で適合）。
  - フロントエンド最大ファイルは [ItemDetailMap.tsx](../../../frontend/src/components/item_detail/ItemDetailMap.tsx) の **241行**（V3.1.3 基準: 250行 WARN / 350行 BLOCK に対し全ファイルが 250行未満で適合）。
- **設計書の一元化とタイトルバージョニング排除**:
  - [docs/設計書/Current/](../../設計書/Current/) 配下に最新設計書が集約され、ファイル名・タイトルへの個別バージョン番号混入排除（`PAT-DOC-002`）が維持されている。

### 1.3 全体ギャップ構造（優先度イメージ）

```mermaid
flowchart LR
    Current["現行環境 (V2.6.0 準拠)"] -->|"P0: セキュリティ・ゲート復旧"| Security["IAP厳格化 / 台帳V3.0 / スクリプト同期"]
    Security -->|"P1: 構造・CI・ノイズ排除"| Hygiene["旧ルール削除 / .env.example / lifespan / CI更新"]
    Hygiene -->|"P2: 型同期・テスト・設計書"| Quality["OpenAPI型生成 / 実ファイルDBテスト / 設計書V3.1同期"]
    Quality -->|"P3: 運用最適化"| Ops["cloudbuild変数化 / run_workflow適用"]
```

---

## 2. 観点1: ディレクトリ構造・設定ファイルの不足・冗長化・ノイズ

### 2.1 不足している必須ファイル・設定

| 項目 | 現状 | 最新フレームワーク (`V3.1.3`) の要求 | 影響・リスク |
| :--- | :--- | :--- | :--- |
| **`.env.example` の欠落** | ルートに `.env` のみ存在し、`.env.example` が存在しない | Dual Provisioning 原則（`PAT-ENV-001`）により、Git 管理用の `.env.example` とローカル実体 `.env` のペア配置・同期が必須 | 新規環境構築・CI 再現性が損なわれ、`harness_guard.py` の同期検証に不適合 |
| **`scripts/` のモジュール欠落・陳腐化** | [scripts/](../../../scripts/) に `harness_guard.py`, `state_manager.py`, `traceability_checker.py` のみ存在（V2.6.0 相当） | `state_core.py`, `state_probe.py`, `state_revision.py` を含むモジュール構成へ分割され、`verify-review-readiness` や `HG-010`/`HG-011` に対応 | Stage 2 Live Probe が実行不能。旧ガードスクリプトでは V3.1 違反を検知できない |
| **ルート規約・運用基準書の欠落** | ルート `AGENTS.md`（または `.agents/rules/project-rules.md`）、`docs/システム改訂運用基準書.md`、`docs/Git運用基準書.md` が未配置 | `dev-phase1-setup` で `rules_AGENTS.md.template`、`システム改訂運用基準書.md`、`Git運用基準書.md` の配置を標準化 | 代わりに旧 V1/V2 ルール（後述の `.agents/rules/system-revision.md` 等）が残存し誤動作を誘発 |
| **`project_state.json` のスキーマ乖離** | [project_state.json](../../../project_state.json) が `schema_version: "2.6.0"`。`capability_traits`, `session_mode`, `revisions.rev_phases` が欠落。`metrics_summary.category_scores` が日本語キー（`リソース効率` 等）、`revisions.history` に v1系 (`author`/`version`) と v2系 (`branch`/`started_at`) が混在 | `templates/project_state.schema.json` (`3.0.0`) では `project_metadata.capability_traits`, `project_metadata.session_mode` (`DEV_PIPELINE` / `CONTENT_PRODUCTION`), `revisions.rev_phases` を定義し、`category_scores` は英語キー (`resource`, `quality`, `evolution`, `governance`) を要求 | `session_mode` 欠落により最新 `harness_guard.py` で全ファイルが `[HG-011]` 違反扱いとなる。メトリクス集計・台帳検証が破綻 |
| **`.github/workflows/ci.yml` の不足** | [ci.yml](../../../.github/workflows/ci.yml) に `harness-guard` ジョブが無く、`push.branches` が `[ main, feature/* ]` のみ。`backend-checks` は `mypy app`、`frontend-checks` に `npm run lint` が無い | `skeletons/common/.github/workflows/ci.yml` は `harness-guard` 先行ジョブ、`branches: [ main, feature, "feature/**", "revision/**" ]`、`mypy .`、`npm run lint` を標準配備 | `revision/**` ブランチでの CI 未作動、CI 上での `harness_guard` / ESLint チェック抜け |
| **`.githooks/pre-commit` の陳腐化** | [.githooks/pre-commit](../../../.githooks/pre-commit) のヘッダコメントが `HG-001 - HG-007` のまま | 最新スケルトンは `HG-001 - HG-009` に対応 | 実処理は `scripts/harness_guard.py` 呼び出しだが、ドキュメント・認識齟齬の原因 |
| **`frontend/package.json` のスクリプト不足** | [package.json](../../../frontend/package.json) に `lint` スクリプトおよび `openapi-typescript` による型自動生成スクリプト（`gen:types` 等）が未定義 | `ci.yml` で `npm run lint` を実行し、`AGENTS.md §4.1 #5` で `openapi-typescript` 自動同期を要求 | CI 更新時に `npm run lint` が失敗する。型同期が手動のまま維持される |
| **`docker-compose.yml` の `env_file` 不足** | [docker-compose.yml](../../../docker-compose.yml) の `backend` には `env_file: - .env` があるが、`frontend` サービスに `env_file` が無い | ルート `.env` の `VITE_ENABLE_MOCK` をフロントエンドコンテナへ透過させる構成 | モックモード切替（`VITE_ENABLE_MOCK=true/false`）が Docker Compose 経由で反映されない |

### 2.2 冗長化・ノイズとなっているファイル・ディレクトリ

| 対象パス | 状態 | 問題点 | 推奨アクション |
| :--- | :--- | :--- | :--- |
| [.agents/rules/system-revision.md](../../../.agents/rules/system-revision.md) | Git 追跡済み | 存在しない `rules/システム改訂ルール.md` を参照し、旧 V1 の `revise-log` 作成や `cp -r dist/* ../backend/static/` を強制する有害な旧ルール | **削除**し、最新の `docs/システム改訂運用基準書.md` へ一本化 |
| `.agents/rules_legacy_backup/` | ローカル残存（4ファイル） | V1 時代の `AGENTS.md`, `GEMINI.md`, `dev-process-standards.md`, `システム改訂ルール.md` の残骸 | **削除** |
| [.gemini/rules/docker_reflection.md](../../../.gemini/rules/docker_reflection.md) | Git 追跡済み | フロントエンド変更時に `cp -r dist/* ../backend/static/` を毎回強制し、`backend/static/` 汚染と `HG-002` 違反の温床となっている | **削除**（Docker 再構成規範はグローバル `AGENTS.md §7` に統合済み） |
| `backend/static/`（5ファイル） | **Git 追跡済み** | `index.html`, `mockServiceWorker.js`, `assets/*.js`, `assets/*.css` のビルド成果物が Git 管理されており、最新 `harness_guard.py` で `[HG-002]`（直書きモック・サイレントフォールバック）を誘発 | **Git 追跡解除（`git rm -r --cached`）＆ `.gitignore` 追加**。ビルド成果物は Docker マルチステージビルド時のみ生成する |
| `backend/data/uploads/*.webp`（3ファイル） | **Git 追跡済み** | テスト・検証用画像（`5ecdc292..._large.webp` 等）がリポジトリにコミットされている | **Git 追跡解除＆削除** |
| [Dockerfile](../../../Dockerfile)（ルート） | Git 追跡済み | V1 時代の旧マルチステージ `Dockerfile`（`node:18-alpine`、`COPY backend/ ./app/`、`VITE_ENABLE_MOCK=false`・Litestream・Alembic 非対応）。本番は [Dockerfile.prod](../../../Dockerfile.prod) を使用 | **削除**（本番 `Dockerfile.prod` への一本化） |
| [.gitignore](../../../.gitignore) と追跡状態の乖離 | 設定不整合 | `dev-phase1-setup` で除外必須の `wiki/`, `metrics/`, `promotions/` が `.gitignore` に未記載（`metrics/turns/` のみ除外）で、多数のファイルが Git 追跡済み。逆に `.agents/` は `.gitignore` に記載あるが追跡ファイルが残存 | `.gitignore` に `wiki/`, `metrics/`, `promotions/`, `backend/static/`, `backend/data/` を整理し、不要な追跡を整理 |
| `tests/`（ルート） | 二重配置・旧レポート混在 | `V1.1シナリオテスト結果レポート.md`, `V1.2シナリオテスト結果レポート.md` が混在。また `tests/test_*.py` と `backend/tests/test_*.py` が二重配置され、CI (`working-directory: backend`) はルート `tests/` を実行しない | 旧レポートは `docs/reports/v1_legacy/` 等へ移動または整理し、Python テストは `backend/tests/` 配下へ統合 |
| `github_errorlog/`, `revise-log/`, `backup/` | ローカルノイズ | 過去作業ログやバックアップの残存ディレクトリ | 不要であれば整理・削除 |

---

## 3. 観点2: プログラム・ドキュメント内の冗長化・未使用記述

### 3.1 バックエンドコードの冗長化・未使用箇所

1. **未使用の認証依存性（アリバイ実装状態）**
   - [auth.py](../../../backend/app/core/auth.py) L17 に `get_current_user` が定義されているが、`backend/app/routers/` 配下のどのルーターからも一切参照（`Depends(get_current_user)`）されていない。実質的に認証なしの状態になっている。
2. **バージョン変数の二重定義と混在参照**
   - [config.py](../../../backend/app/core/config.py) L7-8 に `VERSION: str = "2.1.0"` と `APP_VERSION: str = "2.1.0"` が二重定義されている。
   - [main.py](../../../backend/app/main.py) L35 では `version=settings.VERSION`、L87・L91 では `settings.APP_VERSION` を参照しており一貫性がない。最新規約（`AGENTS.md §9`）の `APP_VERSION` 一元管理へ統一すべきである。
3. **ヘルスチェックエンドポイントの重複・分散**
   - [main.py](../../../backend/app/main.py) L85-87 の `/api/health` は DB 疎通確認を行わず固定 JSON (`{"status": "ok", ...}`) を返すのみ。
   - 一方、[internal.py](../../../backend/app/routers/internal.py) L41-57 の `/api/internal/health` は `session.exec(text("SELECT 1"))` を実行している。
   - 最新 V3.1.3（`AGENTS.md §4.1 #10`・`state_probe.py`）は `/api/health?deep=true` による実 DB クエリヘルスチェックを標準としており、統合が必要である。
4. **移行期レガシー処理の残存**
   - [entrypoint.sh](../../../entrypoint.sh) L31-40 に v1.2 DB 向けの `alembic stamp 0001` 自動付与ロジックが残っている。本番環境は既に v2.1.0 へ移行済み（`project_state.json` `decisions` 2026-10-28 記録）であるため、役割を終えた過渡的コードとして整理対象となる。

### 3.2 ドキュメント・スクリプト内の記述ズレ・旧表記

1. **[技術要件定義書.md](../../設計書/Current/技術要件定義書.md) L66-75 の実態乖離**
   - レイヤー構造に `routers/ ➔ services/ ➔ repositories/ / models/` と記載されているが、実コードに `repositories/` ディレクトリは存在しない。
   - 主要モジュールとして `services/clustering_service.py`、`services/route_matching_service.py` を記載しているが、実ファイル名はそれぞれ [stop_detection.py](../../../backend/app/services/stop_detection.py)、[route_service.py](../../../backend/app/services/route_service.py) ＋ [polyline_utils.py](../../../backend/app/services/polyline_utils.py) である。
2. **プロファイル体系・定常コア要件数の旧表記**
   - [要件定義書.md](../../設計書/Current/要件定義書.md) L14-16 および L89、ならびに [技術要件定義書.md](../../設計書/Current/技術要件定義書.md) L6 が「`system-dev-pipeline V2.6` の2層プロファイル体系」「定常コア8項目」のままとなっている（最新は **V3.1 2.5層プロファイル体系**＋**定常コア10項目**）。
3. **[cloudbuild.yaml](../../../cloudbuild.yaml) のバージョンハードコード**
   - L3, L6 に `:v2.1.0` が直書きされており、バージョンアップのたびに手動編集が必要。Cloud Build の置換変数（`$_APP_VERSION` 等）への置換が望ましい。
4. **テストデータ初期化スクリプトの旧方式残存**
   - [restore_test_db.py](../../../scripts/restore_test_db.py) は固定のローカル DB に対して直接初期化を行う方式であり、最新 V3.1.3（`PAT-QA-003`）が求める「テストごとの UUID 分離された一時実ファイル DB とアトミック破棄」と整合しない。

---

## 4. 観点3: プログラム構造・ドキュメント記述の矛盾と追加すべき記述

### 4.1 Profile A セキュリティ強化（V3.1.3）との致命的ギャップ

最新 `skeletons/profile-a/` と比較して、本システムの本番セキュリティ構成には以下の重大な矛盾・欠落がある。

| 対象 | 現行実装 | 最新 Profile A スケルトン要求 | 重大度 |
| :--- | :--- | :--- | :--- |
| [auth.py](../../../backend/app/core/auth.py) | `id_token.verify_token` に `certs_url` 指定がなく、`payload.get("iss")` の検証も無い。さらに全ルーターで `get_current_user` 未使用 | `certs_url="https://www.gstatic.com/iap/verify/public_key-jwk"` 指定、`iss == "https://cloud.google.com/iap"` 検証必須、保護対象 API ルーターへ `Depends(get_current_user)` を強制 | **Critical** |
| [config.py](../../../backend/app/core/config.py) L16 | `INTERNAL_AI_TOKEN: str = "ai_agent_secret_secure_token_2026"` と平文デフォルト値を直書き | 機密トークンに平文デフォルトを持たせず、環境変数未設定時は空または本番起動時バリデーションで即死させる | **Critical** |
| [main.py](../../../backend/app/main.py) L33-45 | `FastAPI(...)` に `docs_url` 制限がなく本番でも `/docs` が公開状態。`CORSMiddleware` も `allow_origins=["*"]` 固定 | `docs_url="/docs" if settings.DEBUG else None`, `redoc_url=None`、`allow_origins=["*"] if settings.DEBUG else []` | **High** |

### 4.2 定常コア設計規範10項目（`AGENTS.md §4.1`）との矛盾・欠落

1. **#3 3ステージテスト体系 & Stage 2 Live Probe**:
   - `scripts/state_probe.py` 未配備、`/api/health?deep=true` 未実装のため、改訂 `REV-4` 突入の必須条件である `verify-review-readiness`（独立サブプロセス起動＋実 HTTP/DB 疎通）を実行できない。
2. **#5 型同期 (`openapi-typescript`)**:
   - [要件定義書.md](../../設計書/Current/要件定義書.md) `[REQ-NF04]`（L104-106）および [技術要件定義書.md](../../設計書/Current/技術要件定義書.md)（L33-34）では「OpenAPI ➔ TypeScript 自動生成・`any` 型禁止・手動二重定義の排除」を明記している。
   - しかし実装では [frontend/src/types/index.ts](../../../frontend/src/types/index.ts) が手動定義であり、[frontend/src/services/api.ts](../../../frontend/src/services/api.ts) でも `any` 型が多用されている（設計書とコードの直接矛盾）。
3. **#7 モック物理隔離二重防御 (`INV-04`)**:
   - [frontend/src/main.tsx](../../../frontend/src/main.tsx) L8 は `if (import.meta.env.VITE_ENABLE_MOCK === 'true')` のみで、`import.meta.env.DEV &&` によるビルドモード二重防御が無い。
   - また `frontend/public/mockServiceWorker.js` が [Dockerfile.prod](../../../Dockerfile.prod) の `npm run build` 経由で本番静的ファイルへ同梱される恐れがある。
4. **#9 環境適応耐性 (`Smart Database URL & Path Resolver`)**:
   - [database.py](../../../backend/app/core/database.py) L14 は `settings.DATABASE_URL.replace("sqlite:///", "")` の単純置換のみであり、ホスト実行（`./data/app.db`）とコンテナ実行（`/app/data/app.db`）のパス乖離を自律吸収する Resolver が未実装。
5. **#10 起動時フェイルファスト検証 (`lifespan` & `/api/health?deep=true`)**:
   - [main.py](../../../backend/app/main.py) L76 は FastAPI 非推奨の `@app.on_event("startup")` を使用しており、`lifespan` コンテキストマネージャによる起動時 `SELECT 1` フェイルファスト検証が未実装。
6. **`[REQ-NF05]` Pydantic Settings 必須項目検証の設計書矛盾**:
   - [要件定義書.md](../../設計書/Current/要件定義書.md) L109 は `STRAVA_CLIENT_ID`, `STRAVA_CLIENT_SECRET`, `GOOGLE_MAPS_API_KEY` 等の未設定時即死を謳うが、[config.py](../../../backend/app/core/config.py) には `DATABASE_URL`, `APP_VERSION`, `INTERNAL_AI_TOKEN`, `IAP_AUDIENCE` のバリデータしか存在せず、外部 API キーは空文字デフォルトのまま起動する。

### 4.3 ドキュメントへ追加すべき記述

- **2.5層プロファイル体系の明記**: Core Profile A に加え、適用する `Capability Traits`（本システムではローカルAPI疎通検証・実DB起動を伴う `+trait:local-api` 等の明示）を要件定義書・技術要件定義書へ追記する。
- **定常コア非機能要件の10項目化**: 現行 `[REQ-NF01]`〜`[REQ-NF08]` に加え、V3.1.3 の標準要件（2段階行数制限 FE 250/350・BE 400/550、空実装遮断 `HG-010`、3ステージテスト体系、Smart DB URL Resolver、`lifespan` & `/api/health?deep=true`、ドキュメント2段階精査）を反映する。
- **サブ要件IDの細分化 (`PAT-TEST-002`)**: 要件IDとテストケースの1対1〜1対多対応の精度を高めるため、必要に応じてサブ要件ID（例: `REQ-F03-01` 等）への展開を検討する。

---

## 5. 観点4: バージョンアップ途上で禁止・回避された構造や記述の残存

フレームワーク進化の過程でアンチパターン・回避策として禁止された構造が、以下の通りコードベース内に残存している。

1. **Mypy 型チェックの実質無効化（[backend/pyproject.toml](../../../backend/pyproject.toml) L41）**
   - `disable_error_code = ["attr-defined", "name-defined", "assignment", "arg-type", "union-attr", "call-overload", "return-value", "dict-item", "index"]` と9種もの主要型エラーコードが一括無効化されている。型安全性を回避した過渡的設定であり、段階的撤廃が必要。
2. **[entrypoint.sh](../../../entrypoint.sh) に残存する禁止・非推奨パターン**
   - **L18**: `litestream restore -if-replica-exists /app/data/app.db || true` — GCS からのリストア失敗を `|| true` で握りつぶしており、本番起動時の split-brain（空 DB 上書き）を引き起こす重大リスク。最新スケルトンは失敗時に即 `exit 1` する。
   - **L34-35**: `2>/dev/null` の使用 — `INV-06` および `cli-safety-guard` で禁止された標準エラー出力の破棄が残存。
   - **L48**: `exec litestream replicate -exec "uvicorn ..."` — `PAT-SYS-011` で標準化された `-config /etc/litestream.yml` 引数が明示されていない。
3. **トートロジーテスト・アリバイテストの残存（`PAT-SYS-010` / `PAT-TEST-003`）**
   - [test_scenario_nonfunctional.py](../../../backend/tests/test_scenario_nonfunctional.py):
     - `test_nonfunctional_secret_settings_validation`（L120-127）: 最新 `traceability_checker.py` により「実 API・DB・モジュール呼出を伴わないローカル自己完結トートロジーテスト」として機械検知・警告対象となっている。
     - `test_nonfunctional_browser_sensor_console_error`（L84-91）: `missing_file.exists()` が False であることを確認するだけの空疎な異常系テスト。
     - `test_nonfunctional_grand_design_tokens`（L204-209）: `tailwind.config.js` のファイル存在確認のみ。
     - `test_nonfunctional_line_limit_violation_error`（L38）: 251行で `HG-001` 発火を期待しているが、V3.1.3 の2段階制限（FE 250 WARN / 350 BLOCK）では BLOCK 判定基準が 350行超へ変更されており、最新 `harness_guard.py` 導入時にテスト仕様の見直しが必要。
4. **インメモリ SQLite テストの残存（`PAT-QA-003`）と IAP 認証テスト欠落**
   - [conftest.py](../../../backend/tests/conftest.py) L18-26 が `sqlite:///:memory:` ＋ `StaticPool` を使用している。最新スケルトンはテストごとに UUID で分離された一時実ファイル SQLite DB を作成し、WAL・外部キー制約・マイグレーション実挙動を検証した上でアトミック破棄する方式を採用。
   - また最新スケルトン標準の `test_auth_iap.py` が存在しない。
5. **Mermaid 未クォート矢印ラベルの残存（`HG-008`）**
   - [PAT-DOC-003_mermaid_label_quoting.md](../../../wiki/patterns/universal/PAT-DOC-003_mermaid_label_quoting.md) L47-48 内の「禁止例」コードブロックが最新 `harness_guard.py` のスキャン対象となり、`[HG-008]` 違反として検出されている。
6. **本番コンテナへのローカル DB 焼き込み（[Dockerfile.prod](../../../Dockerfile.prod) L37）**
   - `COPY data/ ./data-backup/` によりローカル開発 DB を本番イメージに同梱している。本番データは Litestream + GCS からのリストアを正とする運用へ統一すべきであり、ローカルデータの誤混入・イメージ肥大化リスクがある。

---

## 6. 観点5: より良く適合させるための追加推奨事項 & 優先度別改修ロードマップ

`bicycle-log` を `system-dev-pipeline` V3.1.3 へ安全かつ確実に適合させるため、次期改訂（v2.2）では以下の優先度順で改修を実施することを推奨する。

### 6.1 優先度別改修ポイント一覧

#### P0: Critical（セキュリティ・ゲート復旧・最優先）
1. **Profile A IAP 認証・シークレット防御の完全実装**
   - `backend/app/core/auth.py` に `certs_url` および `iss == "https://cloud.google.com/iap"` 検証を追加し、全保護対象 API ルーターへ `Depends(get_current_user)` を適用する。`backend/tests/test_auth_iap.py` を追加する。
   - `backend/app/core/config.py` から `INTERNAL_AI_TOKEN` の平文デフォルト値を撤去する。
   - `backend/app/main.py` で本番時の `/docs` 無効化および `CORS allow_origins` 制限を実装する。
2. **ガバナンス基盤（`scripts/` & `project_state.json`）の V3.1.3 同期**
   - `~/.gemini/config/plugins/system-dev-pipeline/scripts/` から `state_core.py`, `state_probe.py`, `state_revision.py`, `state_manager.py`, `harness_guard.py`, `traceability_checker.py` を `scripts/` へ同期する。
   - `project_state.json` を `schema_version: "3.0.0"` 準拠へマイグレーションする（`capability_traits`, `session_mode: "DEV_PIPELINE"`, `metrics_summary.category_scores` の英語キー化、`revisions.history` スキーマ統一）。

#### P1: High（構造・起動耐性・CI・ノイズ排除）
3. **旧ルール・ノイズ資産の撤去と `.gitignore` 整備**
   - 削除対象: `.agents/rules/system-revision.md`、`.agents/rules_legacy_backup/`、`.gemini/rules/docker_reflection.md`、ルート旧 `Dockerfile`、`github_errorlog/`、`revise-log/`。
   - Git 追跡解除: `backend/static/`、`backend/data/uploads/`、および `.gitignore` 対象とすべき `wiki/`, `metrics/`, `promotions/` の整理。
4. **Dual Provisioning & Docker Compose 環境透過**
   - `.env.example` を新規作成し、`.env` とのキー同期を確立する。
   - `docker-compose.yml` の `frontend` サービスへ `env_file: - .env` を追加する。
5. **起動フェイルファスト (`lifespan`)・`/api/health?deep=true`・Smart DB Resolver**
   - `backend/app/main.py` の `@app.on_event("startup")` を `lifespan` へ移行し、起動時 `SELECT 1` 検証を実装。`VERSION` / `APP_VERSION` を `APP_VERSION` に統一。
   - `/api/health?deep=true` を標準配備し、`/api/internal/health` との重複を解消する。
   - `backend/app/core/database.py` に `Smart Database URL & Path Resolver` を実装する。
6. **`entrypoint.sh` の堅牢化**
   - `litestream restore ... || true` を撤去して失敗時 `exit 1` とし、`2>/dev/null` を削除、`exec litestream replicate -config /etc/litestream.yml -exec ...` へ修正する。
7. **CI ワークフロー更新**
   - `.github/workflows/ci.yml` に `harness-guard` ジョブ、`npm run lint`、`mypy .`、対象ブランチ（`feature`, `revision/**`）を追加する。

#### P2: Medium（型同期・テスト品質・ドキュメント整合）
8. **フロントエンド型自動同期 & モック二重防御**
   - `frontend/package.json` に `eslint` (`lint`) と `openapi-typescript` (`gen:types`) を導入し、`frontend/src/types/api.generated.ts` を生成して `api.ts` の `any` を排除する。
   - `frontend/src/main.tsx` に `import.meta.env.DEV &&` ガードを追加し、`Dockerfile.prod` での `mockServiceWorker.js` 混入排除と `COPY data/` 廃止を実施する。
9. **テスト品質・型チェックの正常化**
   - `backend/pyproject.toml` の `disable_error_code` を段階的に削減し、`[tool.pytest.ini_options]` を追加する。
   - `backend/tests/conftest.py` を UUID 一時実ファイル SQLite DB 方式へ移行し、ルート `tests/` を `backend/tests/` へ整理統合する。
   - `backend/tests/test_scenario_nonfunctional.py` のトートロジー・アリバイテストを実 I/O・実状態検証へ書き換える。
10. **設計書・基準書の V3.1.3 同期**
    - ルート `AGENTS.md`（または `.agents/rules/project-rules.md`）、`docs/システム改訂運用基準書.md`、`docs/Git運用基準書.md` を配置する。
    - [要件定義書.md](../../設計書/Current/要件定義書.md) および [技術要件定義書.md](../../設計書/Current/技術要件定義書.md) を 2.5層プロファイル・定常コア10項目・実モジュール構成に合わせて更新する。

#### P3: Low（運用最適化）
11. **デプロイ・オーケストレーション最適化**
    - `cloudbuild.yaml` のイメージタグを置換変数化する。
    - 改修作業時は V3.1.3 の `REV-1`〜`REV-6` ライフサイクル（`run_workflow` による並列監査・ビルド、Stage 2 `verify-review-readiness` 実行後の `REV-4` ユーザー実機承認）を適用する。

### 6.2 推奨される実施手順（v2.2 改訂フロー）

1. **基盤同期（事前準備）**: `scripts/` を V3.1.3 最新版へ同期し、`project_state.json` を `3.0.0` スキーマへ移行する。
2. **改訂起票**: `python3 scripts/state_manager.py start-revision --id REV-2.2.001 --title "system-dev-pipeline V3.1.3 準拠改修"` を実行する。
3. **`REV-1`（要件・設計）**: `architect` へ委譲し、`docs/設計書/Current/` を V3.1.3（2.5層・コア10項目・実構成）へ更新。
4. **`REV-2`（実装・静的検証・Stage 1）**: P0/P1/P2 のコード・設定改修を `backend-engineer` / `ui-designer` へ委譲し、`harness_guard.py --all` および Stage 1 テストを通過させる。
5. **`REV-3`（E2E・感覚センサー・Stage 2 Live Probe）**: `qa-engineer` によるモック OFF E2E 検証、`traceability_checker.py --mode full`、およびコンダクターによる `verify-review-readiness` を通過させる。
6. **`REV-4`〜`REV-6`（実機承認・本番監査・リリース）**: ユーザー実機承認後、`dev-review-system` (`RELEASE APPROVED`) を経てリリース・メトリクス集計・Knowledge Hub 連携を完了する。
