# REV-4 〜 REV-6: 実機承認と本番リリース

- **対象項目**: ユーザー実機レビュー・承認 (`REV-4`)、総合監査・GCS非公開化・本番デプロイ (`REV-5`)、メトリクス集計・知見昇格・リリース (`REV-6`)
- **主担当**: 👤 ユーザー (`REV-4` 承認)、👑 `conductor`、🛡️ `qa-engineer`
- **基本計画**: [v2.3改訂基本計画書.md](./v2.3改訂基本計画書.md)

---

## 1. REV-4: ユーザー実機レビュー & 承認

実機ブラウザ上で以下の項目をユーザーへ実機デモし、指摘事項があれば修正サイクルを回した上で **最終実機承認** を取得する（`INV-07`）。

### 実機デモチェックリスト
- [ ] **高低差断面グラフ**: アクティビティ詳細画面および定番ルート詳細モーダルで、距離×高度の断面グラフが青/黄/赤/紫の 4 色で正しく色分けされ、ホバーで距離・標高・勾配が確認できること。
- [ ] **当日の気象情報**: 乗車時間帯の天気・風向風速（最大時：最小時）・気温（最高：最低）・湿度（最高：最低）が表示されること。
- [ ] **自宅・瑞江ルミエール周囲 600m 除外**: ダッシュボードのランキング・ヒートマップから「自宅」「瑞江ルミエール」および周囲 600m のスポットが除外されていること。
- [ ] **UX 刷新**: デスクトップ常設トップナビ、Toast 通知＆確認モーダル、タグ付与・絞り込み、任意日付ピッカー＆同期進捗バーがスムーズに動作すること。
- [ ] **セキュリティ・保守性**: `/api/auth/me` の実ユーザー表示、画像プロキシ表示、PWA ホーム画面追加確認。
- [ ] **大量更新抑止ガードレール (`F-GUARD`)**: 同期モーダルの基本ビュー（既定差分）＋折りたたみ詳細オプション、`ItemsPage` 同期ボタンのモーダル統一、大量/再計算選択時の `dry_run` 見積りプレビュー＆確認モーダル動作。

---

## 2. REV-5: 本番監査・GCS 非公開化・Cloud Run デプロイ

1. **ドキュメント第 2 段階精査 & システム総合レビュー (`qa-engineer`)**:
   - 実装結果と設計書・`README.md` の最終整合を確認し、`dev-review-system` を実行して **`RELEASE APPROVED`** を取得する（本番モック OFF 二重防御、IAP JWT、`APP_VERSION=2.3.0`、Alembic 起動保証）。
2. **本番ビルド & デプロイ (`conductor`)**:
   - GCS Litestream バックアップの健全性を確認した上で、Cloud Build (`_APP_VERSION=2.3.0`) を実行し Cloud Run へデプロイする。
   - コンテナ起動ログで Alembic マイグレーション（新規 4 テーブル＋`exclude_from_analytics` / `exclusion_locked` / `stay_type` / `status` 移行・600m 初期除外）が 1 回正常完了したことを確認する。
3. **GCS 画像バケット非公開化 (`W-2.2-4` 改善案A 完了)**:
   - 本番環境で `GET /api/images/{object_path:path}` による画像表示（新規・既存 URL 双方）を確認した後、GCS 画像バケットから `allUsers` の公開読み取り IAM 権限を削除し、インターネット直アクセスを遮断する。
4. **本番ヘルス & Litestream 監視**:
   - IAP 認証経由で `GET /api/health?deep=true`（`200 OK`）および `GET /api/internal/litestream/status` を確認する。

---

## 3. REV-6: メトリクス集計・知見昇格・`v2.3.0` リリース

1. **メトリクス集計 & 知見昇格 (`qa-engineer` / `conductor`)**:
   - `dev-metrics-collector` により定量メトリクスを集計する。
   - 汎用知見があれば `wiki-proposer` で `CLAIM-*.md` を Knowledge Hub へ投函し、3 段階意味的整合性監査（`reconciler_core.py`）を実施する。
2. **改訂完了ゲート (`complete-revision`)**:
   - `python3 scripts/state_manager.py complete-revision --id REV-2.3.001` を実行し、5 大 Invariants Gate を通過させる。
3. **リリース仕上げ (`conductor`)**:
   - `CHANGELOG.md` へ `v2.3.0` の変更点（新機能 2 件・弱点解消 22 件）を追記する。
   - `dev-git-release` により `revision/v2.3.0` を `main` へ統合し、`v2.3.0` タグを付与して push する。
