# REV-2: 機能追加と弱点解消の BE / FE / Infra 実装改修

- **対象項目**: 新機能 2 件（`F-ELEV`, `F-WTH`）＋ 大量更新抑止ガードレール（`F-GUARD`）＋ 採用弱点 22 件すべての実装および Stage 1 単体・契約テスト
- **主担当**: 💻 `backend-engineer`、🎨 `ui-designer`、👑 `conductor`（Infra/Docs）、🛡️ `qa-engineer`（`dev-review-code`）
- **基本計画**: [v2.3改訂基本計画書.md](./v2.3改訂基本計画書.md)

---

## 1. 実施方針（5トラック並行・段階実行）

影響範囲が大きいため、責務境界と 2 段階行数制限（BE: 400 WARN / 550 BLOCK、FE: 250 WARN / 350 BLOCK）を厳守し、以下の 5 トラックで実装を進める。各サブエージェント委譲時は **Target Brief 4要素**（要件ID・対象パス・設計書行範囲・完了条件）を必ず注入する。

---

## 2. トラック別改修タスク

### Track A: バックエンド基盤・Alembic・セキュリティ改修 (`backend-engineer`)
1. **Alembic マイグレーション一式作成**:
   - `activity_elevation_profiles`, `activity_weather`, `sync_jobs`, `oauth_tokens` テーブル新設。
   - `places.exclude_from_analytics`（`DEFAULT 0`）および `places.exclusion_locked`（`DEFAULT 0`）追加 ＋ **初期データマイグレーションで「自宅」「瑞江ルミエール」および両地点から Haversine 距離 600m 以内の `places` に `exclude_from_analytics = 1` を設定**。
   - `activity_elevation_profiles.status` / `activity_weather.status`（`DEFAULT 'ok'`）をテーブル定義へ含める。
   - `stay_logs.stay_type`（`DEFAULT 'stop'`）追加 ＋ 既存 `notes` の `"(スタート地点)"` / `"(ゴール地点)"` から `'start'` / `'end'` へのバックフィル。
   - `places(latitude, longitude)`, `stay_logs(activity_id)`, `stay_logs(place_id)`, `activities(start_date)` インデックス追加。
2. **セキュリティ・認証・画像保全 (`W-2.2-2`, `W-2.2-3`, `W-2.2-4` 改善案A, `W-3.2-2`, `W-4.2-1`)**:
   - `auth.py`: `DEBUG=False` 時は `"Invalid IAP JWT assertion."` 固定返却。`GET /api/auth/me`（`user_id`, `email`, `auth_mode`）新設。
   - `stay_logs.py` / `image_service.py`: 10MB チャンク読込（超過時 413）、`Image.MAX_IMAGE_PIXELS = 25_000_000`、ファイル名サニタイズ、`image_url` の `https://` 限定＆プライベート IP/SSRF 拒否。
   - `W-2.2-4` 改善案A: GCS 非公開化対応として新規アップロードは `gcs://stay_images/<uuid>.webp`（ローカルは `/static/uploads/...`）を保存し、`GET /api/images/{object_path:path}`（IAP 保護＋パストラバーサル検証）で配信（旧 `https://storage.googleapis.com/...` URL 互換維持）。
   - `W-3.2-2`: `delete_image_file` 実装、`stay_log_service.py` / `activity_service.py` の DB コミット後削除連動、および `POST /api/internal/images/cleanup-orphans`（`dry_run=true` 既定, `min_age_hours=24`, `limit=100`）追加。

### Track B: バックエンド機能追加・同期・性能・除外ロジック (`backend-engineer`)
1. **新機能 1: 高低差断面グラフ (`F-ELEV`: `elevation_service.py`)**:
   - `strava_client.py` `fetch_strava_streams` の `keys` へ `distance,altitude,grade_smooth` 追加。
   - 動的距離間隔 `max(100m, total_m / 250)` のリサンプリング・勾配平滑化（ゼロ除算ガード）実装。
   - `GET /api/activities/{id}` 統合（純粋読み取り原則：未保存時は `null` 返却）＋`POST /api/activities/{id}/elevation-profile/fetch` 実装（GPS/標高欠損時は `status="no_data"` でネガティブキャッシュ保存）。
2. **新機能 2: 当日の気象情報 (`F-WTH`: `weather_service.py`)**:
   - Open-Meteo Archive（直近5日は Forecast フォールバック）クライアント（`timeout=10s`、`wind_speed_unit=ms`）実装。
   - `summary_polyline` 中間点（フォールバック: 初回 `StayLog`）＋乗車時間帯集計（WMO 天気コード日本語化、最大/最小風速＋対応風向、最高/最低気温、最高/最低湿度）実装（座標欠損時は `status="no_data"` でネガティブキャッシュ保存）。
   - `POST /api/activities/{id}/weather/fetch` および `POST /api/strava/backfill-enrichment`（`targets`, `limit=25` [上限 50], `after_date`/`before_date`, `order="newest_first"`, `only_missing=true`, `skip_no_gps=true`, `retry_failed=false`, `dry_run=false`）実装。
3. **非同期同期・性能・キャッシュ・アルゴリズム (`F-GUARD`, `W-3.2-3`, `W-3.2-4`, `W-3.2-5`, `W-4.2-4`, `W-6.2-1`, `W-6.2-3`)**:
   - `sync_jobs` による非同期 `POST /api/strava/sync`（`202`：`mode="latest"`, `after_date`/`before_date`, `max_activities=30` [上限 100], `skip_existing=true`, 付帯処理スキップフラグ, `dry_run=false`）＋`GET /api/strava/sync/{job_id}`、`X-RateLimit-Usage` 監視＆`429` バックオフ、1件単位コミット。
   - `analytics_service.py` / `activity_service.py` / `stay_log_service.py` / `places_service.py` の `selectinload` / SQL `GROUP BY` 集約、緯度経度 BBox フィルタ化。
   - `google_places_client.py` への `ApiCache` 二次キャッシュ（TTL 30日）接続。
   - `route_service.py` の Medoid 基準クラスタリング導入（`scope="incremental"` 既定 / `"full_rebuild"`, `preserve_custom_names=true`, `preserve_manual_links=true`, `delete_orphans=false`, `dry_run=false`）、および `strava_parser.py` の `stay_type` 判定移行（`backfill-endpoints` に `only_missing=true`, `after_date`/`before_date`, `limit=50`, `force_update=false`, `dry_run=false` 追加）。
   - `W-6.2-1`: `analytics_service.py`（スポットランキング・ヒートマップ）で `exclude_from_analytics == False` フィルタ適用。新規登録スポットが「自宅」「瑞江ルミエール」から 600m 以内の場合も自動除外対象とするヘルパー＋再適用エンドポイント `POST /api/places/apply-exclusion-radius`（`overwrite_manual=false` / `exclusion_locked` 保護, `radius_meters=600.0`, `dry_run=false`）実装。
   - `W-6.2-3`: Strava OAuth 認可・コールバック＆`oauth_tokens` Fernet 暗号化保存・優先参照実装。

### Track C: フロントエンド品質・UX・セキュリティ・地図改修 (`ui-designer`)
1. **XSS 対策・タイル・依存整理 (`W-2.2-1`, `W-3.2-6`, `W-5.2-5`)**:
   - `HeatmapMapSection.tsx` のポップアップを `document.createElement` + `textContent`（`utils/leafletPopup.ts`）へ置換。
   - `frontend/src/config/mapConfig.ts` で `VITE_MAP_TILE_URL` 等を読み込むよう統一。
   - `@googlemaps/js-api-loader` と `@types/google.maps` を `package.json` からアンインストール。
2. **ナビ・ダイアログ・状態管理・クラスタリング (`W-4.2-1`, `W-5.2-1`, `W-5.2-2`, `W-5.2-3`, `W-5.2-4`)**:
   - `Header.tsx`: デスクトップ常設ナビ追加、`<Link to="/">` 化、`VITE_APP_VERSION` 統一。
   - `HamburgerMenu.tsx`: `/api/auth/me` 実メール表示＋IAP ログアウト（`/_gcp_iap/clear_login_cookie`）接続。
   - `ToastContext.tsx` & `ConfirmDialog.tsx` 導入、`ItemsPage.tsx` / `useDashboard.ts` の `alert`/`confirm`/`reload()` 全廃、同期ボタンローディング化（`ItemsPage.tsx` の無引数 `api.post('/strava/sync')` を廃止し `QuickSyncWidget` と共通モーダルへ統一）。
   - `QuickSyncWidget.tsx` 再オープン初期化、`DashboardPage.tsx` 検索から `/analytics?routeId=` 直遷移、`ItemsPage.tsx` Empty State＆行クリック遷移。
   - `ItemDetailPage.tsx` / `ItemsPage.tsx` へのタグ付与・絞り込み UI 接続。
   - `leaflet.markercluster` 導入＆`HeatmapMapSection.tsx` アンマウント時 `map.remove()` 実装。

### Track D: フロントエンド新機能 2 大 UI・除外・同期・PWA (`ui-designer`)
1. **新機能 UI (`F-ELEV`, `F-WTH`)**:
   - `ElevationProfileChart.tsx`（250行以内・メモ化カスタム SVG・青/黄/赤/紫 4色凡例・ホバーツールチップ・サマリー）実装。
   - `ActivityWeatherCard.tsx`（天気アイコン、風向風速 最大時:最小時、気温 最高:最低、湿度 最高:最低、未取得時再取得ボタン）実装。
   - `ItemDetailPage.tsx`（地図直下）および `RouteDetailModal.tsx`（代表コース断面＋一覧天気サマリー）へ統合。
2. **ユーザー価値向上 UI (`W-6.2-1`, `W-6.2-2`, `W-6.2-3`, `W-6.2-4`)**:
   - スポット詳細/編集 UI へ「分析・ランキングから除外」トグル、および設定画面へ「自宅・瑞江ルミエール周囲 600m 一括除外実行」ボタン配置。
   - `QuickSyncWidget.tsx` へ任意日付ピッカー（`before_202509` 廃止）＋非同期ジョブ進捗プログレスバー＋折りたたみ詳細オプション（`max_activities`, 付帯処理スキップフラグ）を実装。`useDashboard.ts` の `backfillEndpoints(true)` 固定呼出を `only_missing=true`/`limit=50` 対応へ改め、`RouteSettingsTab.tsx` に `scope`（既定 `incremental` / `full_rebuild`）選択肢を追加し、大量・再計算操作時は `dry_run=true` 見積り → `ConfirmDialog` 二段階確認を実装。
   - 設定画面へ Strava OAuth 再連携ボタン配置。
   - `vite-plugin-pwa` 導入＋現在地周辺スポット検索（Geolocation 距離順）UI 実装。
3. **型同期 & MSW モック (`api.generated.ts`, `mocks/handlers.ts`)**:
   - `npm run gen:types` 実行、MSW モックへ新機能・新規エンドポイント追加（`import.meta.env.DEV && VITE_ENABLE_MOCK === 'true'` 厳守）。

### Track E: インフラ・ドキュメント同期 (`conductor`)
1. `entrypoint.sh`: `alembic upgrade head` 成功後に `export SKIP_LIFESPAN_MIGRATION=true` を設定し、`main.py` の `lifespan` で重複実行をスキップ (`W-3.2-1`)。
2. `Dockerfile.prod` / `docker-compose.yml`: 新規 `VITE_MAP_TILE_*` / `VITE_APP_VERSION` のビルド引数・環境透過。
3. `scripts/init_gcs_replica.sh`: 初回 GCS Litestream レプリカ初期化スクリプト整備 (`W-6.2-3`)。
4. `README.md`: 滞在検知閾値（`900秒 = 15分`）・手動同期・新機能仕様へ同期 (`W-4.2-2`)。

---

## 3. Stage 1 テスト ＆ コード品質レビューゲート

- **静的・境界検証**: `python3 scripts/harness_guard.py --all` PASS、FE `npm run lint && npm run type-check && npm run build` PASS、BE `mypy .` PASS。
- **Stage 1 単体・契約テスト**:
  - 高低差 4 色分類境界値テスト（4.9%, 5.0%, 9.9%, 10.0%, 14.9%, 15.0%, 負値）、250 点圧縮テスト。
  - Open-Meteo 集計・直近 5 日フォールバック・タイムアウト異常系テスト。
  - 画像 10MB 超過 (413) / SSRF 拒否 / プロキシ配信 / 削除連動テスト。
  - 自宅・瑞江ルミエール 600m 除外テスト、Medoid クラスタリング、`stay_type` 移行、非同期同期 `429` リトライテスト。
  - 大量更新抑止ガードレール（`F-GUARD`）テスト：`dry_run=true` 非変更検証、`limit`/`max_activities` 上限検証、`status="no_data"` ネガティブキャッシュ再呼出抑止、`scope="incremental"` 改名保護、`cleanup-orphans` 既定 `dry_run=true`・`min_age_hours` 保護、`overwrite_manual=false` 保護。
  - Vitest（XSS 無害化、グラフ 4 色描画、気象カード、Toast/ConfirmDialog）。
- **コード品質ゲート**: 🛡️ `qa-engineer` による `dev-review-code` を実行し **`CLEAN`** 判定を取得する。
