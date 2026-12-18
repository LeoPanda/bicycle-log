# プロジェクト固有開発規約 (Local Project Rules)

本ドキュメントは、本プロジェクト (`bicycle-log`) 固有の開発方針・業務制約・ローカルオーバーライドを定義する。
パイプライン共通規約（System Dev Pipeline Rules）はプラグイン環境から自動適用されるため、共通規約の転記は行わず、本プロジェクト独自の差分・例外事項のみを以下に記述する。

---

## 1. プロジェクト固有要件・制約
- **展開プロファイル**: Profile A（Cloud Run + SQLite WAL + Litestream + IAP）＋ Capability Trait (`+trait:local-api`)
- **外部API連携**: Strava API (`STRAVA_CLIENT_ID`, `STRAVA_CLIENT_SECRET`, `STRAVA_REFRESH_TOKEN`)、Google Places API (`GOOGLE_PLACES_API_KEY`)、Google Maps JavaScript API (`VITE_GOOGLE_MAPS_API_KEY`) を利用する。認証情報・トークンは `.env` で管理し、リポジトリへ平文コミットしない。
- **本番データ保全**: `data/app.db` および GCS Litestream レプリカ（`GCS_LITESTREAM_BACKUP_BUCKET`）を正本データとし、スキーマ変更は必ず Alembic マイグレーション経由で無停止・無損失に実施する。

## 2. 業務固有の例外事項・ローカルオーバーライド
- 現時点でパイプライン標準規約（`AGENTS.md` V3.1.4 / `INV-01`〜`INV-10`）に対するローカル例外事項はない。
