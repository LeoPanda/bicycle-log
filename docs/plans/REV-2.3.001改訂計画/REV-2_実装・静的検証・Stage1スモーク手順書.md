# REV-2: 実装・2段階行数制限・harness_guard・Stage 1実I/Oスモーク検証の手順

- 改訂依頼番号: REV-2.3.001
- ステータス: 完了 (Stage 1 & Hard Gate PASS)

---

## 1. v3.1.4 準拠・実装時留意事項
- **FE APIエラー握りつぶし禁止**: 一覧・ダッシュボード・詳細取得等のAPI呼び出し失敗時（`401` / `5xx` 等）に `.catch(console.error)` で空リスト・空状態を描画せず、必ず明示的なエラーバナーおよびリトライUIを表示すること。

## 2. Hard Gate (`harness_guard.py`) 検証手順
1. **コミット前検証（必須）**:
   - Git ステージ済み変更を対象に `harness_guard.py --staged` を実行し、`All Invariants Passed` (Exit Code 0) を確認する。
2. **全量スキャン (`--all`) 時のキャッシュ・`.env` 誤検知対策**:
   - `mypy` 実行後に `backend/.mypy_cache/` が生成されていると `[HG-002]` が誤検知されるため、`--all` 実行前に `rm -rf backend/.mypy_cache` を実施するか、`mypy --cache-dir=/tmp/mypy_cache` でワークスペース外へキャッシュを逃がすこと。
   - `.env`（12・13行目）に対する `[HG-007]` 2件は、`.gitignore` 保護済み・Git未追跡のローカル実体に対するスクリプト既知の誤検知であるため、実コード・追跡対象ファイルに違反がないことを確認する（`.env` からキーを削除しないこと）。
