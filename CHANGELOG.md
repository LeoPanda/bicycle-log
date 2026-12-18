# Changelog

All notable changes to `bicycle-log` are documented in this file.

## [2.3.0] - 2026-12-18 (`REV-2.3.001`)

### Added
- **高低差断面グラフ (4色SVG) ＆ 地図ルート位置クリック同期** (`[REQ-F-V23-ELEV-001]`〜`[REQ-F-V23-ELEV-004]`):
  - Strava Streams 取得対象へ `distance`, `altitude`, `grade_smooth` を追加し、動的距離ステップによる最大 250 点圧縮・勾配平滑化結果を `activity_elevation_profiles` テーブルへ永続化。
  - `frontend/src/components/ElevationProfileChart.tsx` に O(1) メモ化キャッシュを備えた勾配半開区間 4 色（青 `<5%` / 黄 `5–10%` / 赤 `10–15%` / 紫 `>=15%`）カスタム SVG グラフを実装し、`RouteDetailModal` でも代表アクティビティの断面図を再利用表示。
  - `ElevationProfileChart` 上の地点クリックに応じて `ItemDetailMap`（`frontend/src/utils/itemDetailMapLayers.ts`）上の対応ルート座標へハイライトマーカー＆ツールチップを同期描画（範囲外自動パン・選択解除対応）する機能を追加。
  - オンデマンド取得 API（`POST /api/activities/{id}/elevation-profile/fetch`）および一括補完 API（`POST /api/strava/backfill-enrichment`）を追加。
- **Open-Meteo 当日の気象情報カード** (`[REQ-F-V23-WTH-001]`〜`[REQ-F-V23-WTH-004]`):
  - API キー不要の Open-Meteo（5日前以前は Archive API、直近5日以内／欠損時は Forecast API `past_days=7` へフォールバック）から代表地点・乗車時間帯の気象を集計し、`activity_weather` テーブルへ永続化。
  - 詳細画面の `ActivityWeatherCard` および `RouteDetailModal` 配下アクティビティ一覧の天気・最高/最低気温バッジ、ならびに `POST /api/activities/{id}/weather/fetch` オンデマンド取得（タイムアウト・エラー時フェイルソフト＆手動再取得導線付き）を追加。
- **名前付き除外拠点・一括スポット集約 ＆ 分析除外トグル** (`[REQ-F-V23-EXCL-001]`, `[REQ-F-V23-EXCL-002]`):
  - Alembic `0004_add_exclusion_zones.py`（`down_revision = "0003"`）により `exclusion_zones` テーブルを新設し、代表スポット（アンカー `Place`: `zone_anchor_<12hex>`）自動同期および削除時履歴保全ルールを実装。
  - `/api/exclusion-zones`（CRUD）および `POST /api/exclusion-zones/apply`（`dry_run=true` 一覧プレビュー付き `StayLog` / `PlaceTag` 付け替え＆旧近隣スポット自動削除）を追加。
  - 設定画面（`/master?tab=settings`）に `ExclusionZonesSection.tsx` / `ExclusionZoneModal.tsx`（既存スポット座標引用補助付き）を新設し、Strava 同期時の `start`/`stop`/`end` 全種別最優先集約に対応。
  - `places.exclude_from_analytics` / `places.exclusion_locked` による手動除外トグル（`PlaceEditModal`）および一覧画面（`/items`）の「分析除外」バッジを追加。
- **Strava OAuth アプリ内再連携 ＆ 同期ガードレール二層 UI・`dry_run` 確認** (`[REQ-F-V23-UX-005]`, `[REQ-F-V23-GUARD-001]`〜`[REQ-F-V23-GUARD-005]`, `[REQ-NF-V23-OPS-003]`):
  - `GET /api/strava/oauth/authorize`, `callback`, `status` および `oauth_tokens` テーブル（Fernet 暗号化永続化、`TOKEN_ENCRYPTION_KEY` 本番必須・開発導出ポリシー）を追加。
  - `sync_jobs` テーブルによる非同期 Strava 同期（`202 Accepted` + `GET /api/strava/sync/{job_id}` 進捗バー）、1 アクティビティ単位コミット・`429` バックオフ途中再開性を実装。
  - `QuickSyncWidget.tsx` を「前回同期以降 (`latest`)」「直近7日」「直近30日」「期間指定（任意日付ピッカー）」「全期間 (`all`)」の 5 モード＋折りたたみ「詳細オプション」の二層 UI へ刷新し、大量・全件操作時の `dry_run=true` 事前見積り → `ConfirmDialog` 二段階確認フローを導入。
  - 一括処理の最小スコープ既定値（`mode="latest"`, `only_missing=true`, `scope="incremental"`, `dry_run=true`）・チャンク上限・付帯処理個別フラグ・`status="no_data"` ネガティブキャッシュを追加。
- **常設トップナビ・Toast / ConfirmDialog・PWA・現在地周辺検索・タグ UI・非公開 GCS プロキシ** (`[REQ-F-V23-UX-001]`, `[REQ-F-V23-UX-003]`, `[REQ-F-V23-UX-004]`, `[REQ-F-V23-UX-006]`, `[REQ-NF-V23-SEC-004]`, `[REQ-NF-V23-OPS-002]`, `[REQ-NF-V23-OPS-006]`):
  - `Header.tsx` にデスクトップ幅常設ナビを追加し、`GET /api/auth/me` による実メールアドレス表示および IAP ログアウト連携（`/_gcp_iap/clear_login_cookie`）を実装。
  - `ToastContext.tsx` / `ConfirmDialog.tsx`、詳細画面タグ付与 UI（`PUT /api/activities/{id}/tags`）・一覧タグ絞り込み、検索からの `/analytics?routeId=` 直遷移、一覧画面 Empty State・行クリック遷移を追加。
  - `vite-plugin-pwa`（`frontend/vite.config.ts`）による PWA Manifest / Service Worker 生成と、ダッシュボード「現在地周辺を探す」（`GET /api/places/search-nearby`）を追加。
  - 非公開 GCS 画像プロキシ `GET /api/images/{object_path:path}`（`gcs://` キー保存・旧 URL 互換）、孤立画像掃除 `POST /api/internal/images/cleanup-orphans`、および初回 GCS レプリカ初期化スクリプト `scripts/init_gcs_replica.sh` を追加。
  - Alembic `0003` により v2.3.0 新規テーブル・`stay_logs.stay_type` カラム＆バックフィル・4 必須インデックス（`places(latitude, longitude)`, `stay_logs(activity_id)`, `stay_logs(place_id)`, `activities(start_date)`）を追加。

### Changed
- **定番ルート Medoid クラスタリング ＆ `stay_type` 移行** (`[REQ-F-V23-UX-002]`): 連結成分内 Medoid 基準の分離で Chaining Effect を抑制し、`preserve_custom_names` / `preserve_manual_links` を既定保護。発着点重複判定を `notes` 文字列依存から `stay_logs.stay_type` 判定へ移行。
- **`GET /api/activities/{id}` 純粋読み取り原則化** (`[REQ-F-V23-GUARD-004]`): 詳細取得時の外部 API 呼び出し・DB 書込副作用を廃止し、フロントエンドから明示的にオンデマンド取得 API を呼び出す構成へ変更。
- **滞在検知閾値・同期導線の統一** (`W-4.2-2`, `[REQ-F-V23-UX-004]`): 滞在自動検知閾値を 15 分（900 秒）として設計・動作を統一し、`ItemsPage` の直接同期を廃止して `QuickSyncWidget` 共通同期モーダル／`isSyncing` 二重送信制御へ一本化。
- **Leaflet 環境変数外出し ＆ 依存整理** (`[REQ-F-V23-UX-003]`, `[REQ-NF-V23-OPS-006]`): タイル URL・帰属・最大ズームを `frontend/src/config/mapConfig.ts`（`VITE_MAP_TILE_*`）へ外出しし、`HeatmapMapSection` へ `leaflet.markercluster` を導入。未使用の `@googlemaps/js-api-loader` および `@types/google.maps` を削除。
- **Alembic 単一実行・性能最適化・二次キャッシュ接続** (`[REQ-NF-V23-OPS-001]`, `[REQ-NF-V23-OPS-004]`, `[REQ-NF-V23-OPS-005]`): `entrypoint.sh` で `SKIP_LIFESPAN_MIGRATION=true` を設定しコールドスタート時の二重実行を解消。SQLite→PostgreSQL 定量移行基準を策定。N+1 解消（`selectinload` / SQL `GROUP BY`）、BBox 空間絞り込み、および `google_places_client.py` への L1 + L2 `api_cache`（TTL 30 日）接続を実施。
- **画像削除時の実ファイル連動削除** (`[REQ-NF-V23-OPS-002]`): 滞在画像・アクティビティ削除時に DB `commit()` 成功後の GCS オブジェクト／ローカル実ファイル連動削除を実装。

### Fixed
- **セキュリティ修正 (`[REQ-NF-V23-SEC-001]`)**: Leaflet `bindPopup` の HTML 文字列補間を廃止し、`frontend/src/utils/leafletPopup.ts`（`document.createElement` + `textContent`）による DOM 安全構築へ移行して XSS リスクを解消。
- **セキュリティ修正 (`[REQ-NF-V23-SEC-002]`)**: 画像アップロードの 10MB チャンク上限超過時 `HTTP 413` 返却、Pillow `MAX_IMAGE_PIXELS = 25_000_000` 展開爆弾対策、ASCII ファイル名サニタイズ、および `image_url` 指定時の SSRF 検証（`HTTP 400` 拒否）を実装。
- **セキュリティ修正 (`[REQ-NF-V23-SEC-003]`)**: `DEBUG=False` 本番環境での IAP JWT 検証失敗時レスポンスを `"Invalid IAP JWT assertion."` 固定文言へ制限し、内部例外文字列の露出を解消。
- **SPA 遷移・UX 不具合修正 (`[REQ-F-V23-UX-003]`, `[REQ-F-V23-UX-004]`)**: アプリ全域の `window.alert` / `window.confirm` / `window.location.reload()` を廃止し、`Header` ロゴの `<Link to="/">` 化と `VITE_APP_VERSION` 初期値統一によりフルリロードおよび `'1.2'` バージョンちらつきを解消。`QuickSyncWidget` 再オープン時の前回結果残存を修正。
- **地図ライフサイクル・フェイルソフト修正**: Leaflet マップ再描画／アンマウント時の `map.remove()`・`_leaflet_id` クリーンアップおよび全画面拡大時 `invalidateSize()` 追従を修正。また `exclusion_zones` 0 件環境におけるマイグレーション・同期・一括適用時のエラーを防止（フェイルソフト化）。

## [2.2.0] - 2026-12-16 (`REV-2.2.001`)

### Added
- `system-dev-pipeline` V3.1.3 (Core Profile A + `+trait:local-api`) 準拠の非機能要件 `[REQ-NF09]`（Smart Database URL & Path Resolver）および `[REQ-NF10]`（`lifespan` 起動時 DB フェイルファスト検証・`GET /api/health?deep=true` 実DBクエリヘルスチェック）を追加。
- `tests/fixtures/golden/` 配下に Executable Golden Fixtures（GPX / 滞在検知 / 定番ルート契約フィクスチャ）を配備。
- `backend/tests/test_auth_iap.py` に `PyJWT[crypto]` + EC P-256 鍵ペア＋JWK JSON を用いた IAP JWT ES256 実署名検証テスト（正常系・不正 `iss` 拒否異常系）を追加。

### Changed
- `Dockerfile.prod`: `ENV=production`, `DEBUG=false`, `ALLOW_LOCAL_AUTH_BYPASS=false` の本番安全側既定値を固定し、非特権ユーザー `appuser` (`uid=10001`) 実行へ移行。`data-backup/` 同梱を廃止し GCS Litestream リストア前提へ統一。
- `entrypoint.sh`: GCS リストア失敗時の `exit 1`（split-brain 防止ガード）および Alembic マイグレーション自動適用を強化。
- `backend/app/services/image_service.py`: `RESOLVED_DB_PATH` 基準のパス解決および Cloud Run ADC 環境での GCS 画像永続化（本番失敗時 Fail-Fast）へ対応。
- `docs/設計書/Current/本番適用作業手順書.md`: `--no-allow-unauthenticated --quiet`・`get-iam-policy` 確認手順および障害時ロールバック手順（Cloud Run / Alembic / Litestream 時点復元）を整備。
- `frontend/src/components/item_detail/ItemDetailMap.tsx`: Leaflet マップのアンマウント時クリーンアップを強化。

### Fixed
- `backend/app/routers/internal.py`: `GET /api/internal/litestream/status` のサブコマンドを Litestream v0.3.13 正規コマンド `litestream generations` へ修正。
- `.dockerignore`: `.env`, `.env.*`, `!.env.example` の除外ルールを追加。

## [2.1.0] - 2026-10-28 (`2.1.001`)

### Changed
- `system-dev-pipeline` V2.6 準拠へ全面改訂（SQLModel + Alembic マイグレーション統合、2段階行数制限準拠コンポーネント分割、走行ヒートマップ・定番ルート検出高速化、RTM 100% 整備）。

## [1.2.0] - 2026-09-30 (`1.2.001`)

### Added
- 発着点滞在スポット自動検知、バージョン表記、検索窓、走行軌跡ヒートマップ拡張。

## [1.1.0] - 2026-09-27 (`1.1.001`)

### Added
- 走行ログ削除機能、DB/GCS 整合性確保、確認ダイアログ UI。
