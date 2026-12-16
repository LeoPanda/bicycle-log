# REV-1: 要件定義と基本設計の V3.1.3 同期

- **対象優先度項目**: `P2-#10`（設計書の V3.1.3 同期）
- **主担当**: 📐 設計スペシャリスト (`architect`)、🛡️ 品質・監査スペシャリスト (`qa-engineer`)
- **基本計画**: [v2.2改訂基本計画書.md](./v2.2改訂基本計画書.md)

---

## 1. 実施目的

`REV-2` の実装改修に先立ち、`docs/設計書/Current/` 配下の要件定義書および基本設計書群を `system-dev-pipeline` V3.1.3 規約（2.5層プロファイル体系、定常コア10項目、実コードモジュール構成、Profile A セキュリティ強化仕様）と 100% 同期させ、`dev-review-arch` (`PASS`) および設計トレーサビリティ検証 (`PASS`) を通過する。

---

## 2. サブエージェント委譲時の Target Brief 4要素

`architect` へ委譲する際は以下を必ず注入する（`run_command` 実行禁止を徹底）。

1. **要件ID**: `[REQ-F01]`〜`[REQ-F07]`, `[REQ-NF01]`〜`[REQ-NF10]`
2. **対象パス**: `docs/設計書/Current/要件定義書.md`, `技術要件定義書.md`, `バックエンドAPI仕様書.md`, `本番適用作業手順書.md`
3. **設計書行範囲**: 各ファイルの改定対象セクション（例: `要件定義書.md` L14-159、`技術要件定義書.md` L1-116）
4. **完了条件**: V3.1.3 準拠記述への更新、実モジュール名との一致、相対パス遵守（`INV-10`）、Mermaid クォート遵守（`HG-008`）

---

## 3. 実行タスク一覧

### Task 1-1: [要件定義書.md](../../../設計書/Current/要件定義書.md) の更新
1. **2.5層プロファイル体系の明記**:
   - L14-16 の「V2.6 2層プロファイル体系」を「**V3.1 2.5層プロファイル体系: Core Profile A ＋ Capability Trait (`+trait:local-api`)**」へ更新し、ローカル API 疎通検証（Stage 1/2）の必須化を記載する。
2. **定常コア非機能要件の10項目化**:
   - 現行 `[REQ-NF01]`〜`[REQ-NF08]` を V3.1.3 の定常コア10項目へ拡張・更新する：
     - `[REQ-NF01]`: 2段階行数制限（FE 250 WARN / 350 BLOCK、BE 400 WARN / 550 BLOCK）および空実装・縮退実装遮断（`HG-010`）を追記。
     - `[REQ-NF02]`: 3ステージテスト体系（Stage 1 Unit/Contract、Stage 2 Live Probe、Stage 3 E2E/Sensorial）と RTM・異常系比率 20%以上を明記。
     - `[REQ-NF04]`: `openapi-typescript` による型自動生成と `any` 排除を明確化。
     - `[REQ-NF05]`: 外部 API キー未設定時の起動時即死ポリシー（本番環境必須 vs 開発/CI 許容）を設計判断に基づき明確化。
     - `[REQ-NF09]`（新規）: **環境適応耐性**（`Smart Database URL & Path Resolver` によるホスト/コンテナ間パス乖離吸収）。
     - `[REQ-NF10]`（新規）: **起動時フェイルファスト検証**（`lifespan` フックでの `SELECT 1` 検証および `/api/health?deep=true` 標準配備）。
3. **サブ要件ID細分化 (`PAT-TEST-002`)**:
   - 必要に応じて機能要件・非機能要件のテスト粒度に合わせたサブ要件IDを付与する。

### Task 1-2: [技術要件定義書.md](../../../設計書/Current/技術要件定義書.md) の更新
1. **実ファイル・モジュール構成への修正（L66-75）**:
   - 実在しない `repositories/` 層表記を削除し、`routers/ ➔ services/ ➔ models/` に修正。
   - `services/clustering_service.py` ➔ `services/stop_detection.py` へ修正。
   - `services/route_matching_service.py` ➔ `services/route_service.py` ＋ `services/polyline_utils.py` へ修正。
2. **Profile A セキュリティ強化仕様の追記**:
   - `core/auth.py` における Google IAP 公開鍵 (`certs_url="https://www.gstatic.com/iap/verify/public_key-jwk"`) 署名検証および `iss == "https://cloud.google.com/iap"` 検証。
   - 本番環境（`DEBUG=False`）における `/docs` 無効化および `CORSMiddleware` `allow_origins` 制限。
   - `INTERNAL_AI_TOKEN` の平文デフォルト排除方針。
3. **運用・起動仕様の更新**:
   - `lifespan` フック、`/api/health?deep=true`、Smart Database URL Resolver、Litestream 正規構文（`exec litestream replicate -config /etc/litestream.yml -exec ...`）を明記。

### Task 1-3: [バックエンドAPI仕様書.md](../../../設計書/Current/バックエンドAPI仕様書.md) 及び [本番適用作業手順書.md](../../../設計書/Current/本番適用作業手順書.md) の更新
1. **API仕様書**:
   - `/api/health?deep=true` のレスポンス仕様を定義（`/api/internal/health` との統合方針を反映）。
   - `X-Goog-IAP-JWT-Assertion` ヘッダ必須対象ルーター（10ルーター）と認証除外/別認証エンドポイント（`/api/health`, `/api/system/version`, `/api/internal/*` の `X-AI-Token`）を明確化。
2. **本番適用作業手順書**:
   - `Dockerfile.prod` での `COPY data/ ./data-backup/` 廃止に伴う、GCS Litestream からのリストア前提の初回・更新デプロイ手順へ改訂。
   - `cloudbuild.yaml` の `_APP_VERSION=v2.2.0` 指定手順へ更新。

### Task 1-4: 基本設計レビュー (`dev-review-arch`) & 設計 RTM 検証
- 🛡️ `qa-engineer` へ委譲し、`dev-review-arch` を実施（`PASS` / `CONDITIONAL PASS` 必須）。
- `python3 scripts/traceability_checker.py --mode design` を実行し PASS を確認する。

---

## 4. 終了ゲート（第1回 ユーザー承認ゲート）

1. `dev-review-arch` PASS および `traceability_checker.py --mode design` PASS の結果をユーザーへ報告し、**設計承認**を取得する。
2. 👑 コンダクターが `state_manager.py` で `REV-1` 完了を記録し、Git Commit を実施する。
3. **セッション分割**: コンテキスト肥大化を防ぐため、ここで `/compact` または新規セッションへの区切りを行う。
