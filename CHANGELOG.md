# Changelog

All notable changes to `bicycle-log` are documented in this file.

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
