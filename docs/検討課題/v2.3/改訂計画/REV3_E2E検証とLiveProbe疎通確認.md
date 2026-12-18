# REV-3: E2E 検証と Live Probe 疎通確認

- **対象項目**: Docker 再構成、Stage 3 フルスタック結合検証、ブラウザ感覚センサー検証、RTM 100%、Stage 2 Live Probe
- **主担当**: 🛡️ `qa-engineer`（検証・証跡発行）、👑 `conductor`（Docker 再構成・Live Probe 実行）
- **基本計画**: [v2.3改訂基本計画書.md](./v2.3改訂基本計画書.md)
- **制約**: `qa-engineer` は本体コード直接改変・`docker compose` 直接実行禁止（`INV-02`）。

---

## 1. Docker 再構成 (`conductor`)

`REV-2` 完了後、`conductor` がコンテナを再構成し、Alembic 単一実行（`SKIP_LIFESPAN_MIGRATION=true`）と本番相当フロントエンドビルド（`VITE_ENABLE_MOCK=false`）を確認する。
- `docker compose down && docker compose up --build -d`
- `GET /api/health?deep=true` が `200 OK` かつ DB 疎通正常であること。
- コンテナログで `alembic upgrade head` が 1 回のみ実行されていること。

---

## 2. Stage 3 フルスタック結合検証 (`qa-engineer` / `conductor`)

1. **新機能 2 大結合検証**:
   - アクティビティ詳細画面（`/items/:id?type=activity`）で高低差断面グラフ（青/黄/赤/紫 4色、ホバーツールチップ）と当日の気象情報カード（天気・風向風速 最大時:最小時・気温 最高:最低・湿度 最高:最低）が DB 永続化込みで表示されること。
   - 定番ルート詳細モーダル（`RouteDetailModal`）で代表コースの断面グラフと各走行日の天気サマリーが表示されること。
   - Open-Meteo タイムアウト擬似異常時に詳細画面・同期処理がクラッシュせず、再取得ボタンが表示されること。
2. **自宅・瑞江ルミエール 600m 除外検証 (`W-6.2-1`)**:
   - 「自宅」「瑞江ルミエール」および両地点から 600m 以内のスポットがダッシュボードの訪問回数ランキング・ヒートマップから除外されていること。
   - 600m 超の通常立ち寄りスポットは正常に表示・集計されること。
3. **セキュリティ・プロキシ・非同期同期・UX 検証**:
   - `GET /api/images/{object_path:path}` が認証ありで画像を返し、未認証時は `401` となること。
   - 画像削除時にローカル `uploads/` 実ファイルも連動削除されること。
   - `POST /api/strava/sync` が即座に `202` + `job_id` を返し、`QuickSyncWidget` で進捗バー・任意日付ピッカーが機能すること。
   - タグ付与・絞り込み、`/api/auth/me` 実ユーザー表示が正常動作すること。
4. **大量更新抑止ガードレール検証 (`F-GUARD`)**:
   - `QuickSyncWidget` / `ItemsPage` 双方から共通同期モーダルが開き、折りたたみ詳細オプション展開および `mode="all"` 選択時の `dry_run=true` 見積りプレビュー表示・キャンセル時非変更が確認できること。
   - `POST /api/strava/backfill-enrichment` で `targets` / `limit` 制限が機能し、GPS 欠損ライドが `status="no_data"` として保存され再実行時にスキップされること。
   - `POST /api/routes/detect` 既定 `scope="incremental"` でカスタムルート名が保持されること、`POST /api/places/apply-exclusion-radius` で手動解除済みスポットが `overwrite_manual=false` により保護されること、`POST /api/internal/images/cleanup-orphans` が既定 `dry_run=true` で実ファイルを削除しないこと。

---

## 3. ブラウザ感覚センサー検証 (`browser` + `chrome-devtools-plugin`)

- **`console.error` / ページエラー**: 全画面遷移（`/`, `/items`, `/items/:id`, `/analytics`, `/master`, `/settings`）で **0 件**。
- **アクセシビリティ・視認性**: ライト/ダークモード双方で WCAG AA (4.5:1) コントラスト、常設トップナビのキーボード操作、Toast/ConfirmDialog のフォーカス管理を確認。
- **Leaflet クラスタリング & PWA**: `leaflet.markercluster` 描画、画面遷移時のコンソールエラーなし（`map.remove()` 正常）、PWA Manifest 認識を確認。

---

## 4. 終了ゲート & セッション分割

1. `python3 scripts/traceability_checker.py --mode full` を実行し、RTM 100%・異常系比率 20% 以上を確認する。
2. `metrics/qa_runtime_evidence.json` を発行する。
3. 👑 `conductor` が Stage 2 Live Probe（`verify-review-readiness`）を実行し **PASS** を取得する。
4. **セッション分割**: `state_manager.py` へ状態を永続化し、Git Commit 後にセッションを区切る（`/compact` または新規セッション）。
