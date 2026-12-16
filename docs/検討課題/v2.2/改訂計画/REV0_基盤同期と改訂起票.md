# REV-0: 基盤同期と改訂起票

- **対象優先度項目**: `P0-#2`（ガバナンス基盤同期）、`P1-#3`（旧ルール・ノイズ撤去）、`P1-#4` 一部（`.env.example` 作成）、`P2-#10` 一部（基準書配置）
- **主担当**: 👑 コンダクター (`conductor`)
- **前提**: `.env` の `APP_VERSION=2.2.0` 更新済み
- **基本計画**: [v2.2改訂基本計画書.md](./v2.2改訂基本計画書.md)

---

## 1. 実施目的

`state_manager.py start-revision` および最新 `harness_guard.py` が正常に機能する前提基盤（`scripts/`、台帳スキーマ `3.0.0`、`.env.example`、ノイズ除去済みリポジトリ）を整えた上で、v2.2 改訂サイクル（`REV-2.2.001`）を正式起票する。

---

## 2. 実行タスク一覧

### Task 0-1: 本番データの事前退避（コールドバックアップ）
1. ローカル `data/app.db` を `backup/v2.2.0_pre_upgrade_snapshot.db` へコピーする。
2. 主要テーブルのレコード件数を取得・記録し、改訂前後の比較基準とする。

### Task 0-2: `scripts/` の V3.1.3 最新同期 (`P0-#2`)
プラグイン正本 `~/.gemini/config/plugins/system-dev-pipeline/scripts/` から以下をプロジェクトの [scripts/](../../../../scripts/) 配下へ同期する。
- 新規配備: `state_core.py`, `state_probe.py`, `state_revision.py`
- 上書き更新: `state_manager.py`, `harness_guard.py`, `traceability_checker.py`
- 既存のプロジェクト固有運用スクリプト（`backup_db.py`, `debug_sqlite.py`, `restore_test_db.py`）は、`restore_test_db.py` の扱いを `REV-2` で整理するまで保持する。

### Task 0-3: `project_state.json` の `3.0.0` スキーマ移行 (`P0-#2`)
[project_state.json](../../../../project_state.json) を `~/.gemini/config/plugins/system-dev-pipeline/templates/project_state.schema.json` (`3.0.0`) 準拠へ更新し、`state_manager.py` 経由で [PROJECT_STATE.md](../../../../PROJECT_STATE.md) を再生成する。
- `schema_version`: `"2.6.0"` ➔ `"3.0.0"`
- `project_metadata.app_version`: `"2.1.0"` ➔ `"2.2.0"`
- `project_metadata.capability_traits`: `["local-api"]` を追加
- `project_metadata.session_mode`: `"DEV_PIPELINE"` を追加
- `metrics_summary.category_scores`: 日本語キー（`リソース効率` 等）を英語キー（`resource`, `quality`, `evolution`, `governance`）へ正規化
- `revisions.history`: 各要素をスキーマ必須項目（`id`, `title`, `status`, `started_at`, `completed_at`, `branch`）準拠へ正規化

### Task 0-4: 旧ルール・ノイズ資産の撤去と `.gitignore` 整備 (`P1-#3`)
1. **削除対象ファイル・ディレクトリ**:
   - [.agents/rules/system-revision.md](../../../../.agents/rules/system-revision.md)
   - `.agents/rules_legacy_backup/`（4ファイル一式）
   - [.gemini/rules/docker_reflection.md](../../../../.gemini/rules/docker_reflection.md)
   - ルート旧 [Dockerfile](../../../../Dockerfile)（本番は `Dockerfile.prod` に一本化）
2. **Git 追跡解除・削除**:
   - `backend/static/`（5ファイル）を `git rm -r --cached backend/static/` で追跡解除（ローカル作業用ディレクトリも必要に応じ削除）。
   - `backend/data/uploads/*.webp`（3ファイル）を `git rm --cached` ＆削除。
3. **[.gitignore](../../../../.gitignore) の更新**:
   - `dev-phase1-setup` 標準に基づき、`wiki/`, `metrics/`, `promotions/`, `backend/static/`, `backend/data/` の除外ルールを整理する。
   - 既に追跡中の `wiki/`・`metrics/`・`promotions/` については、運用方針（Git 管理から外してローカル Knowledge Hub 連携専用にするか、既存履歴を整理するか）を確定し `git rm -r --cached` で整合させる。

### Task 0-5: ルート規約・運用基準書の配置 (`P2-#10`)
`~/.gemini/config/plugins/system-dev-pipeline/templates/` から以下を配置・調整する。
- `rules_AGENTS.md.template` ➔ プロジェクトルート `AGENTS.md`（または `.agents/rules/project-rules.md`）
- `システム改訂運用基準書.md` ➔ `docs/システム改訂運用基準書.md`
- `Git運用基準書.md` ➔ `docs/Git運用基準書.md`

### Task 0-6: `.env.example` の新規作成 (`P1-#4`)
- `~/.gemini/config/plugins/system-dev-pipeline/templates/.env.template` と現行 [.env](../../../../.env) を突き合わせ、`.env` の全キー（`TZ`, `LOG_LEVEL`, `APP_VERSION`, `INTERNAL_AI_TOKEN`, `DATABASE_URL`, `SQL_ECHO`, `STRAVA_*`, `GOOGLE_PLACES_API_KEY`, `VITE_GOOGLE_MAPS_API_KEY`, `GCS_*`, `VITE_ENABLE_MOCK`, `DEBUG`, `ALLOW_LOCAL_AUTH_BYPASS`, `IAP_AUDIENCE` 等）を網羅した `.env.example` を作成する（機密値は必ずプレースホルダー化）。
- `.env` 側にも不足キー（例: `VITE_ENABLE_MOCK`, `DEBUG`, `ALLOW_LOCAL_AUTH_BYPASS`, `IAP_AUDIENCE` 等）があれば追加し、Dual Provisioning 同期を確立する。

### Task 0-7: 改訂起票 (`start-revision`)
- `python3 scripts/state_manager.py start-revision --id REV-2.2.001 --title "system-dev-pipeline V3.1.3 準拠改修 (v2.2.0)"` を実行し、`revision/REV-2.2.001` ブランチの作成と台帳の `ACTIVE` 化を完了する。

---

## 3. 完了条件・検証コマンド

```bash
python3 scripts/state_manager.py status
git status --short
# .env と .env.example のキー集合比較（不足・乖離がないこと）
```

- `project_state.json` が `schema_version: "3.0.0"`・`session_mode: "DEV_PIPELINE"`・`current_revision_status: "ACTIVE"` であること。
- `.agents/rules/system-revision.md`、`.gemini/rules/docker_reflection.md`、ルート `Dockerfile`、`backend/static/` の Git 追跡が解消されていること。
