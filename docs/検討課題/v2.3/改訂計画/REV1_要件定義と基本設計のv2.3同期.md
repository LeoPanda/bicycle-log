# REV-1: 要件定義と基本設計の v2.3 同期

- **対象項目**: 新機能 2 件（`F-ELEV`, `F-WTH`）＋ 大量更新抑止ガードレール（`F-GUARD`）＋ 採用弱点 22 件の設計仕様化（`W-6.2-1` 特別仕様・`W-3.2-1` 移行基準含む）
- **主担当**: 📐 設計スペシャリスト (`architect`)、🛡️ 品質・監査スペシャリスト (`qa-engineer`)
- **基本計画**: [v2.3改訂基本計画書.md](./v2.3改訂基本計画書.md)
- **制約**: `architect` は `run_command` 実行絶対禁止（`INV-02`）。設計書間リンクはすべて相対パス（`INV-10`）。

---

## 1. 実施目的

`docs/設計書/Current/` 配下の唯一の正（SSOT）である要件定義書および 4 大基本設計書（DB / API / 画面 / インフラ）へ、v2.3 で追加する機能要件・DB スキーマ・API 契約・画面仕様を反映し、`dev-review-arch` および `traceability_checker.py --mode design` を通過した上でユーザー設計承認を取得する。

---

## 2. 設計同期タスク（`architect` 委譲）

### Task 1-1: 要件定義書への `[REQ-*]` 採番・反映
[要件定義書.md](../../../../docs/設計書/Current/要件定義書.md) へ以下を追記・更新する。
- **新機能要件**:
  - `[REQ-V23-ELEV-001]`〜`004`: 高低差断面グラフ（Strava Streams 拡張、距離ベース最大 250 点圧縮、半開区間 4 色：`g < 5.0` 青 / `5.0 <= g < 10.0` 黄 / `10.0 <= g < 15.0` 赤 / `g >= 15.0` 紫、軽量カスタム SVG 表示、代表アクティビティへの `RouteDetailModal` 拡張可否を確定）。
  - `[REQ-V23-WTH-001]`〜`004`: 当日の気象情報（Open-Meteo Archive / 直近5日 Forecast フォールバック、代表地点＋乗車時間帯集計：天気・風向風速 最大時:最小時・気温 最高:最低・湿度 最高:最低、DB キャッシュ＆フェイルソフト）。
- **横断要件（大量更新抑止ガードレール `F-GUARD`）**:
  - `[REQ-V23-GUARD-001]` デフォルト最小スコープ（`mode="latest"`, `only_missing=true`, `scope="incremental"`）。
  - `[REQ-V23-GUARD-002]` チャンク上限・期間指定（同期 `max_activities=30`/上限100、補完 `limit=25`/上限50、発着点 `limit=50`）。
  - `[REQ-V23-GUARD-003]` 事前見積りドライラン（`dry_run=true` による対象件数・推定外部 API コール数返却、`cleanup-orphans` は既定 `dry_run=true`）。
  - `[REQ-V23-GUARD-004]` 付帯処理の選択実行（同期時の `detect_stops`/`detect_endpoints`/`fetch_elevation`/`fetch_weather`/`match_routes` 個別切替、補完 `targets` 指定、`GET /api/activities/{id}` 純粋読み取り原則）。
  - `[REQ-V23-GUARD-005]` ネガティブキャッシュ（`status="no_data"`）および手動編集保護（`preserve_custom_names`, `preserve_manual_links`, `overwrite_manual=false` / `exclusion_locked`）。
- **弱点解消要件**:
  - セキュリティ（`W-2.2-1` DOM安全Popup、`W-2.2-2` 10MBチャンク上限/SSRF、`W-2.2-3` 例外隠蔽、`W-2.2-4` GCS非公開化プロキシ）
  - 運用・性能（`W-3.2-1` Alembic単一実行＆SQLite→PostgreSQL移行閾値、`W-3.2-2` 画像連動削除、`W-3.2-3` 非同期同期ジョブ＆429耐性、`W-3.2-4` N+1解消＆BBoxインデックス、`W-3.2-5` ApiCache Places二次キャッシュ、`W-3.2-6` タイル環境変数化）
  - 機能・UX（`W-4.2-1` タグUI＆`/api/auth/me`＆IAPログアウト、`W-4.2-4` Medoid＆`stay_type`、`W-5.2-1`〜`5` 常設ナビ・クラスタリング・Toast/ConfirmDialog・状態リセット、`W-6.2-1` **自宅・瑞江ルミエール＋周囲 600m 分析除外**、`W-6.2-2`〜`4` 日付ピッカー・進捗バー・OAuth再連携・PWA/周辺検索）
- **除外明記**: `W-4.2-3`（非 `Ride` 拡張）、`W-4.2-5`（GPX/FIT 入出力）、および `W-6.2-1` 改善案2（汎用プライバシーゾーン）は本改訂スコープ外（現行仕様維持）として明記する。

### Task 1-2: DB 設計書（ER 図・テーブル定義）の更新
- **新設テーブル**:
  1. `activity_elevation_profiles`（`activity_id` PK/FK CASCADE, `status TEXT NOT NULL DEFAULT 'ok'` [`'ok' | 'no_data' | 'error'`], `profile_json`, `min_elevation_m`, `max_elevation_m`, `max_grade_pct`, `point_count`, `fetched_at`）
  2. `activity_weather`（`activity_id` PK/FK CASCADE, `status TEXT NOT NULL DEFAULT 'ok'` [`'ok' | 'no_data' | 'error'`], `latitude`, `longitude`, `weather_code`, `weather_label`, `temp_max_c`, `temp_min_c`, `humidity_max_pct`, `humidity_min_pct`, `wind_speed_max_ms`, `wind_direction_max_deg`, `wind_speed_min_ms`, `wind_direction_min_deg`, `provider`, `fetched_at`）
  3. `sync_jobs`（`id` UUID/TEXT PK, `status`, `after_ts`, `before_ts`, `total_items`, `processed_items`, `new_count`, `error_message`, `started_at`, `finished_at`）
  4. `oauth_tokens`（`provider` PK, `encrypted_refresh_token`, `updated_at`）
- **既存テーブル拡張・インデックス**:
  - `places`: `exclude_from_analytics BOOLEAN NOT NULL DEFAULT 0`, `exclusion_locked BOOLEAN NOT NULL DEFAULT 0`
  - `stay_logs`: `stay_type TEXT NOT NULL DEFAULT 'stop'`（`'stop' | 'start' | 'end'`）
  - インデックス追加: `places(latitude, longitude)`, `stay_logs(activity_id)`, `stay_logs(place_id)`, `activities(start_date)`

### Task 1-3: API 設計書・画面設計書・インフラ設計書の更新
- **API 設計書**:
  - `GET /api/auth/me`、`GET /api/images/{object_path:path}`、`GET /api/activities/{id}` 拡張（`elevation_profile`, `weather`, `tags` — **純粋読み取りとし、未取得時は `null` を返却して明示 `POST .../fetch` で補完**）、`POST /api/activities/{id}/elevation-profile/fetch`、`POST /api/activities/{id}/weather/fetch`。
  - `POST /api/strava/sync`（`202 Accepted` + `job_id`：`mode="latest"`, `after_date`/`before_date`, `max_activities=30` [上限 100], `skip_existing=true`, 付帯処理フラグ `detect_stops`/`detect_endpoints`/`fetch_elevation`/`fetch_weather`/`match_routes`, `dry_run=false`）、`GET /api/strava/sync/{job_id}`。
  - `POST /api/strava/backfill-enrichment`（`targets=["elevation","weather"]`, `limit=25` [上限 50], `after_date`/`before_date`, `order="newest_first"`, `only_missing=true`, `skip_no_gps=true`, `retry_failed=false`, `dry_run=false`）。
  - `POST /api/strava/backfill-endpoints`（`only_missing=true`, `after_date`/`before_date`, `limit=50`, `force_update=false`, `dry_run=false`）。
  - `POST /api/routes/detect`（`scope="incremental"|"full_rebuild"`, `preserve_custom_names=true`, `preserve_manual_links=true`, `delete_orphans=false`, `dry_run=false`）。
  - `GET /api/strava/oauth/authorize` & `GET /api/strava/oauth/callback`、`POST /api/places/apply-exclusion-radius`（自宅・瑞江ルミエール周囲 600m 除外一括適用：`overwrite_manual=false`, `radius_meters=600.0`, `dry_run=false`）、`POST /api/internal/images/cleanup-orphans`（`dry_run=true` 既定, `min_age_hours=24`, `limit=100`）。
- **画面設計書**:
  - 常設トップナビ、Toast/ConfirmDialog、タグ付与・絞り込み UI、日付ピッカー＆同期進捗バー、`ElevationProfileChart`（4色SVG）、`ActivityWeatherCard`、「分析から除外」トグル＆600m 再適用導線、Strava OAuth 再連携カード、PWA＆現在地周辺スポット検索。
  - **二層 UI ＆ 二段階確認（`F-GUARD`）**: 基本ビュー（安全な既定値で実行）＋折りたたみ「詳細オプション」、`ItemsPage` 同期ボタンの共通モーダル統一、`all`/`force_update`/`full_rebuild`/実削除時は `dry_run=true` プレビュー → `ConfirmDialog` 確定フローを採用する。
- **インフラ設計書**:
  - `W-3.2-1` SQLite→PostgreSQL 定量移行基準（DB > 500MB / 同時書込ユーザー > 1 / ロック競合 週1回以上）、`W-2.2-4` GCS 非公開バケット運用を明記。

---

## 3. 設計レビュー & 第1回承認ゲート

1. 🛡️ `qa-engineer` により `python3 scripts/traceability_checker.py --mode design` を実行し、全 `[REQ-*]` の網羅を確認する。
2. 🛡️ `qa-engineer` により `dev-review-arch` を実行し、`PASS`（または `CONDITIONAL PASS` 解消）を取得する。
3. 👤 **ユーザー設計承認**: `v2.3` 要件・DB/API/画面設計（および確認事項の最終回答）を提示し、承認を記録する。
4. **セッション分割**: `state_manager.py` 更新・Git Commit 後にセッションを区切る。
