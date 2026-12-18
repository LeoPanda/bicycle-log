# REV-5: コード/システム総合レビュー合格および本番バイナリ/成果物ビルドの手順

- 改訂依頼番号: REV-2.3.001
- ステータス: 準備中

---

## 1. Hard Gate (`harness_guard.py --all`) 監査結果の記載方針
- `dev-review-code` および `dev-review-system` の監査実施時、`harness_guard.py --all` において `.env`（12・13行目）に対する `[HG-007]` 2件が残存する場合は、以下の事実を確認した上でレビュー報告書へ明記すること。
  1. `git ls-files .env` が空であり、`.gitignore`（27行目）により Git 追跡対象外として保護されていること。
  2. ローカル開発および Live Probe 動作のため `.env` 内の API キーは削除不可であり、当該 2件はローカル環境変数ファイル本体に対するスクリプト既知の誤検知であること。
  3. 追跡対象ファイルおよび `harness_guard.py --staged` において `BLOCK` 違反が 0件であること。
