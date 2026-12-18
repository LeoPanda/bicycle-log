# REV-0: 事前バックアップと改訂起票

- **対象項目**: 本番データ保全、環境変数同期（`W-3.2-6`, `W-5.2-1`, `W-6.2-3` 準備）、`v2.3.0` 改訂起票
- **主担当**: 👑 コンダクター (`conductor`)
- **基本計画**: [v2.3改訂基本計画書.md](./v2.3改訂基本計画書.md)

---

## 1. 実施目的

v2.2.0 稼働環境の本番相当データ（`data/app.db`）を安全に退避した上で、v2.3.0 で追加される環境変数キーを `.env` / `.env.example` 双方へ Dual Provisioning 同期し、`state_manager.py start-revision` により `v2.3.0` 改訂サイクルを正式起票する。

---

## 2. 実行タスク一覧

### Task 0-1: 改訂前コールドバックアップと現状件数記録
1. ローカル `data/app.db` を `backup/v2.3.0_pre_upgrade_snapshot.db` へ複製する。
2. 主要テーブル（`bikes`, `places`, `place_categories`, `activities`, `stay_logs`, `routes`, `tags`, `stay_log_images`, `api_cache`）のレコード件数を SQLite で確認・記録する。
3. `places` テーブル内に「自宅」および「瑞江ルミエール」が存在することを確認し、緯度・経度を記録しておく（`W-6.2-1` マイグレーション／初期除外ロジック検証の基準値とする）。

### Task 0-2: 環境変数 Dual Provisioning 同期 (`.env` / `.env.example`)
[`.env`](../../../../.env) と [`.env.example`](../../../../.env.example) の双方へ以下を追加・更新し、キー完全一致を維持する。
- `APP_VERSION=2.3.0`
- `VITE_APP_VERSION=2.3.0`
- `VITE_MAP_TILE_URL=https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png`
- `VITE_MAP_TILE_ATTRIBUTION=&copy; OpenStreetMap contributors`
- `VITE_MAP_TILE_MAX_ZOOM=19`
- `STRAVA_OAUTH_REDIRECT_URI=`（ローカル例: `http://localhost:8000/api/strava/oauth/callback`、本番は Cloud Run URL）
- `TOKEN_ENCRYPTION_KEY=`（OAuth トークン暗号化用 Fernet キー。本番未設定時は `INTERNAL_AI_TOKEN` 等からの安全導出または起動時検証ポリシーを `REV-1` で確定）

### Task 0-3: Git ブランチ整備 & 改訂起票 (`start-revision`)
1. `git status` がクリーンであることを確認し、`scripts/state_manager.py status` で v2.2.0 完了状態を確認する。
2. `python3 scripts/state_manager.py start-revision --id REV-2.3.001 --title "v2.3.0 高低差断面グラフ・当日気象情報追加およびv2.2.0客観評価弱点解消" --branch revision/v2.3.0` を実行して `project_state.json` および `PROJECT_STATE.md` を更新し、`revision/v2.3.0` ブランチへ切り替える。

---

## 3. 完了ゲート
- `backup/v2.3.0_pre_upgrade_snapshot.db` が存在し、テーブル件数が記録されていること。
- `.env` と `.env.example` のキー集合が一致していること。
- `python3 scripts/state_manager.py status` で `REV-2.3.001` が `in_progress` として表示されること。
