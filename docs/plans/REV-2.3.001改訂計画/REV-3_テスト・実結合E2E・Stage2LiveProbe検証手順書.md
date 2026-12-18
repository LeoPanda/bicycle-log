# REV-3: シナリオテスト・モックOFF実結合E2E・感覚センサー・Stage 2 Live Probe検証の手順

- **改訂依頼番号**: REV-2.3.001
- **対象バージョン**: v2.3.0
- **ステータス**: 完了 (Stage 3 E2E / 感覚センサー / RTM / Stage 2 Live Probe PASS)

---

## 1. シナリオテスト計画書更新・自動テスト・ビルド検証
1. **シナリオテスト計画書更新 (`qa-engineer`)**:
   - [シナリオテスト計画書.md](../シナリオテスト計画書.md) を v2.3.0 準拠（全 47 要件・MSW/実API両モード・3階層深層アサーション・感覚センサー・Alembic `0003` 検証）へ更新。
   - `git diff --name-only` により本体コード未変更を確認済み。
2. **バックエンド pytest**:
   - `.venv/bin/python -m pytest backend/tests/ -q` ➔ **112 passed**
3. **Alembic マイグレーション確認**:
   - `alembic current` ➔ **`0003 (head)`**
4. **フロントエンド型チェック・Lint・本番ビルド**:
   - `npm run type-check && npm run lint && npm run build` ➔ **PASS**（`dist/sw.js` 含む PWA ビルド成功）

---

## 2. Stage 3 モックOFF (`VITE_ENABLE_MOCK=false`) 実結合 E2E & 感覚センサー検証
- **構成**: バックエンド (`uvicorn backend.app.main:app --port 8000`) + フロントエンド (`VITE_ENABLE_MOCK=false npm run dev --port 3000`)、`/api/health?deep=true` (`status: ok, db: ok, version: 2.3.0`) 確認後、`browser` サブエージェントにて検証。
- **画面別検証結果**:
  - **Dashboard (`/`)**: 常設トップナビ (`<Link>`)、`v2.3.0` 表記、実サマリ（`22,325.7 km` / `516` ライド / `562` スポット）、`QuickSyncWidget` モーダル（デフォルト `前回同期以降`、期間指定日付ピッカー、詳細オプション展開）を確認（PASS）。
  - **走行ログ一覧 (`/items`)**: 実データ一覧（10件/52ページ）、検索バー・バイク/タグフィルタ、詳細遷移を確認（PASS）。
  - **走行ログ詳細 (`/items/:id`)**: 地図ポリライン・マーカー、`ElevationProfileChart` / `ActivityWeatherCard` 未取得時フォールバック UI、タグ選択 UI、滞在スポット一覧を確認（PASS）。
  - **分析・ヒートマップ (`/analytics`)**: サマリ・年次棒グラフ・ヒートマップ・定番ルート一覧・`RouteDetailModal` 開閉を確認（PASS）。
  - **マスタ設定 (`/master`)**: 全 5 タブ（自転車・カテゴリ・タグ・定番ルート・システム設定/連携）切替描画、現在地周辺スポット検索モーダル起動を確認（PASS）。
- **感覚センサー検証**:
  - ブラウザ `console.error` / 未処理例外: **0件**
  - バックエンド API HTTP 4xx/5xx エラー: **0件**
  - デイライトモード（ライトテーマ）視認性・コントラスト比・A11y 構造: **PASS**

---

## 3. RTM フル充足・文書衛生・Stage 2 Live Probe
- **RTM 検証 (`python3 scripts/traceability_checker.py --mode full`)**:
  - 全 47 要件 100% カバー、112 テスト中異常系 48 件（42.9%）、[qa_runtime_evidence.json](../../../metrics/qa_runtime_evidence.json) 生成（`overall_status: "PASS"`, `mock_mode_disabled: true`）。
- **文書衛生**: `docs/設計書/` 直下に `.md` なし、`docs/設計書/Current/` に一時・バージョン付きファイルなし。
- **Stage 2 Live Probe (`.venv/bin/python scripts/state_manager.py verify-review-readiness`)**: **PASS**
