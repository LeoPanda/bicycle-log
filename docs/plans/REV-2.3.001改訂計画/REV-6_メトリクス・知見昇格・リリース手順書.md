# REV-6: メトリクス集計・知見昇格・Invariants検証・リリースの手順

- 改訂依頼番号: REV-2.3.001
- ステータス: 準備中

---

## 1. Knowledge Hub 知見昇格タスク（`wiki-proposer` 連携）
- 本改訂の `REV-6` 知見昇格フェーズにおいて、`system-dev-pipeline` プラグインの `harness_guard.py` に対する以下の汎用改善案を `CLAIM-*` 原票として起票し、Knowledge Hub (`~/.gemini/knowledge-hub/inbox/`) へ投函すること。
  1. **`IGNORE_DIRS` へのツールキャッシュ追加**: `.mypy_cache`、`.pytest_cache`、`.ruff_cache` を走査除外ディレクトリへ追加し、`[HG-002]` 誤検知を防止する。
  2. **`.gitignore` 保護済み `.env` の `[HG-007]` 除外**: Git 未追跡かつ `.gitignore` 対象のローカル `.env`（および `.env.*`）ファイルを `HG-007` 平文シークレット検知対象から除外する（または `git ls-files` ベースで追跡対象ファイルのみを検査する）。
