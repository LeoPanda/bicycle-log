# REV-3: E2E 検証と Stage 2 Live Probe 疎通確認

- **対象優先度項目**: 3ステージテスト体系（Stage 2 & Stage 3）、ブラウザ感覚センサー検証、`PAT-TEST-004`
- **主担当**: 🛡️ 品質・監査スペシャリスト (`qa-engineer`)、👑 コンダクター (`conductor`)
- **基本計画**: [v2.2改訂基本計画書.md](./v2.2改訂基本計画書.md)

---

## 1. 実施目的

`REV-2` で改修したバックエンド・フロントエンド・コンテナ構成を実際の Docker 環境上で統合起動し、モック有効／無効両モードでの一気通貫 E2E テスト、ブラウザ感覚センサー検証、要件トレーサビリティ 100% 検証、および Stage 2 Live Probe (`verify-review-readiness`) を通過させる。

---

## 2. 実行タスク一覧

### Task 3-1: Docker Compose 再構成と稼働確認 (`conductor`)
1. `docker compose down && docker compose up --build -d` を実行し、最新ソースをコンテナへ反映する。
2. `docker compose ps` で `backend` および `frontend` コンテナが `Up` であることを確認する。
3. コンテナ起動ログにエラーやマイグレーション失敗がないことを確認する。

### Task 3-2: モック ON / OFF 透過切替 & E2E ジャーニー検証 (`qa-engineer`)
1. **モック有効モード (`VITE_ENABLE_MOCK=true`)**:
   - 主要画面（ダッシュボード、走行ログ一覧、アイテム詳細、統計分析、マスタ設定）が MSW ハンドラー経由で正常描画・操作できることを確認する。
2. **モック無効・実結合モード (`VITE_ENABLE_MOCK=false`)**:
   - 実バックエンド + 実 SQLite DB に対して、作成・検索・更新・削除・定番ルート照合・統計集計の一気通貫 E2E ユーザージャーニー（`PAT-TEST-004`）を検証する。
   - 通信エラー時にサイレントモックフォールバックが発生せず、適切なエラーハンドリングが行われることを確認する。

### Task 3-3: ブラウザ感覚センサー検証 (`qa-engineer`)
- `browser` サブエージェントおよび `chrome-devtools-plugin` を使用して以下を実測検証する：
  - `console.error` が **0件** であること。
  - ネットワークタブで意図しない 4xx/5xx エラーが発生していないこと。
  - WCAG 2.1 AA コントラスト比（4.5:1 以上）、ライト/ダーク両モードの視認性、A11y ツリー（ARIA ラベル・キーボード操作）に重大な問題がないこと。

### Task 3-4: 要件トレーサビリティ完全検証 (`traceability_checker.py`)
- `python3 scripts/traceability_checker.py --mode full` を実行し、以下を確認する：
  - 全 `[REQ-*]` 要件の設計・テストカバレッジが **100%** であること。
  - 異常系・境界値テスト比率が **20% 以上** であること。
  - トートロジーテスト検知が **0件** であること。
  - `metrics/qa_runtime_evidence.json` が正常に発行されること。

### Task 3-5: Stage 2 Live Probe (`verify-review-readiness`) 実行 (`conductor`)
- `python3 scripts/state_manager.py verify-review-readiness` を実行し、独立サブプロセス起動下での実 HTTP / 実 DB 疎通（`/api/health?deep=true`）が **PASS** することを機械検証する。

---

## 3. 終了ゲート（セッション分割ポイント）

1. `traceability_checker.py --mode full` PASS および `verify-review-readiness` PASS を確認する。
2. 👑 コンダクターが `state_manager.py` で `REV-3` 完了と証跡を永続化し、Git Commit を実施する。
3. **セッション分割**: Orchestrator 原則に従い、ここで `/compact` または新規セッションへ区切り、`REV-4`（ユーザー実機レビュー）へ引き継ぐ。
