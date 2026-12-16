# REV-4 〜 REV-6: 実機承認・本番デプロイ・リリース完了

- **対象優先度項目**: `REV-4` ユーザー実機承認、`REV-5` 本番監査・デプロイ、`REV-6` メトリクス・知見昇格・リリース・`P3-#11` クリーンアップ
- **主担当**: 👤 ユーザー（`REV-4` 承認）、🛡️ `qa-engineer`（`dev-review-system`, Semantic Auditor）、👑 `conductor`（デプロイ・リリース・メトリクス）
- **基本計画**: [v2.2改訂基本計画書.md](./v2.2改訂基本計画書.md)

---

## 1. `REV-4`: ユーザー実機レビュー & 承認

### Task 4-1: 実機ブラウザデモと視認確認
- ローカル Docker 環境（`VITE_ENABLE_MOCK=false` 実結合モード）を起動した状態で、ユーザーによる実機操作レビューを実施する。
- **主な確認観点**:
  - ダッシュボード、走行ログ一覧・詳細、滞在スポット編集、ヒートマップ・定番ルート、マスタ設定の動作。
  - ヘッダー／システム情報上のバージョン表記が **`v2.2.0`** であること。
  - ライト/ダークモード切替時の視認性・レイアウト崩れがないこと。

### Task 4-2: フィードバック修正と承認記録
- ユーザーから修正指摘があった場合は、コンダクター統括のもと専任エージェントへ委譲し、再ビルド（`docker compose down && docker compose up --build -d`）と再確認を行う（自律修復上限 5回以内）。
- ユーザーの合格承認を得た時点で、`state_manager.py` に `REV-4` 承認を記録する（`INV-07` 遵守）。

---

## 2. `REV-5`: 本番監査・ビルド・Cloud Run デプロイ

### Task 5-1: ドキュメント第2段階精査 (`dev-doc-reviewer`)
- `REV-1`〜`REV-4` の対話・改修で生じた差分を `docs/設計書/Current/` へ反映し、`dev-doc-reviewer` による整合性チェック（リンク相対パス `INV-10`、Mermaid クォート `HG-008`、コードとの一致）を PASS させる。

### Task 5-2: システム総合レビュー (`dev-review-system`)
- 🛡️ `qa-engineer` へ委譲し、`dev-review-system` を実行して **`RELEASE APPROVED`** を取得する。
- **必須監査項目**:
  - 本番モック OFF 二重防御（`VITE_ENABLE_MOCK=false`、`import.meta.env.DEV` ガード、`Dockerfile.prod` での `mockServiceWorker.js` 排除）。
  - IAP JWT 署名・Issuer 検証の全ルーター適用、`INTERNAL_AI_TOKEN` 平文デフォルト排除、本番 `/docs` 無効化・CORS 制限。
  - `entrypoint.sh` の Litestream 失敗時 `exit 1` および `-config /etc/litestream.yml` 構文。
  - `metrics/qa_runtime_evidence.json` の存在と有効性。

### Task 5-3: Cloud Build ＆ Cloud Run 本番デプロイ (`conductor`)
1. **本番ビルド**:
   - `cloudbuild.yaml`（`$_APP_VERSION=v2.2.0`）を用いて本番統合コンテナイメージをビルド・プッシュする。
2. **デプロイ実行（既存本番データ保全）**:
   - Cloud Run へデプロイ（`max-instances=1` 維持、環境変数 `ENV=production`, `DEBUG=False`, `ALLOW_LOCAL_AUTH_BYPASS=False`, `IAP_AUDIENCE`, `INTERNAL_AI_TOKEN`, `LITESTREAM_BUCKET` 等の設定確認）。
3. **本番疎通・セキュリティ検証**:
   - IAP 未認証リクエストが適切に遮断されること。
   - `/api/health?deep=true` が正常（SQLite DB 疎通 OK）を返すこと。
   - `/api/internal/litestream/status` が `active` であること。
   - 既存データ（自転車・走行ログ・滞在スポット）が欠損なく参照できること。

---

## 3. `REV-6`: メトリクス集計・知見昇格・リリース

### Task 6-1: 定量メトリクス集計 & 台帳同期
- `dev-metrics-collector` を実行し、`metrics/development-metrics-summary.json`、`metrics/development_phase_report.md`、`metrics/system_health_report.md` を生成する。
- `state_manager.py` 経由で `project_state.json`（英語キー `category_scores`）と `PROJECT_STATE.md` へ同期する。

### Task 6-2: 知見標準化 (`wiki-proposer` & `wiki-compactor`)
- 本改訂で得られた汎用知見を Tier 2 (`wiki/patterns/universal/`) から `CLAIM-*.md` として `~/.gemini/knowledge-hub/inbox/` へ投函する（`PAT-SYS-*` / `PAT-DOC-*` 等の重複がないことを事前確認）。
- `wiki-compactor` によりプロジェクト内 Wiki の重複排除・整理を行う。

### Task 6-3: 5大 Invariants Gate 通過 (`complete-revision`)
- `python3 scripts/state_manager.py complete-revision` を実行し、改訂完了時の全 Invariants 機械検証ゲート（成果物・メトリクス・Promotion 原票・状態整合性）を通過させる。

### Task 6-4: `README.md` 改訂と改訂記録一覧 (`CHANGELOG.md`) の策定
1. **[README.md](../../../../README.md) の改訂**:
   - `bicycle-log` v2.2.0（`system-dev-pipeline` V3.1.3 準拠）に合わせて、システム構成・Mermaid 図（矢印ラベル・ノードのダブルクォート準拠）、`.env.example` を用いたローカルセットアップ手順、`VITE_ENABLE_MOCK` 切替手順、テスト・型生成コマンド（`openapi-typescript`, `pytest`, `harness_guard.py`）、Cloud Run / IAP / Litestream 本番構成を最新化する。
   - `CHANGELOG.md` への相対リンクを追記する。
2. **改訂記録一覧 (`CHANGELOG.md`) の策定**:
   - リポジトリルートに `CHANGELOG.md` を新規作成し、`project_state.json` の改訂履歴および `docs/reports/` 配下の過去改訂レポートを元に、`v1.0` ➔ `v1.1` ➔ `v1.2` ➔ `v2.1.0` ➔ `v2.2.0` までの全バージョン改訂履歴（追加・変更・修正・セキュリティ・廃止）を時系列で一覧化する。

### Task 6-5: Git 本番リリース & 最終クリーンアップ (`dev-git-release` & `P3-#11`)
1. `README.md` および `CHANGELOG.md` の変更を含め、`dev-git-release` を実行して `revision/REV-2.2.001`（または `feature`）の変更を `main` へ squash マージし、バージョンタグ **`v2.2.0`** を付与して `commit & push` する。
2. `feature` ブランチを最新の `main` から再作成する。
3. 残存ローカルノイズ（`github_errorlog/`, `revise-log/`）を最終整理し、ワークスペースをクリーンな状態に保つ。
