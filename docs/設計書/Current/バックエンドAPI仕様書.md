# **バックエンドAPI仕様書 (BACKEND_SERVICES_SPEC)**

本ドキュメントは、「**bicycle-log**」システムで提供されている全バックエンドサービス（FastAPI APIエンドポイント）のURL構造、HTTPメソッド、リクエストパラメータ、ヘッダー、リクエストボディ、レスポンス形式、およびエラーハンドリング仕様を明記したものです。

- **対応要件**: `[REQ-F01]`, `[REQ-F02]`, `[REQ-F03]`, `[REQ-F04]`, `[REQ-F05]`, `[REQ-F06]`, `[REQ-F07]`, `[REQ-F-V23-ELEV-001]`, `[REQ-F-V23-ELEV-004]`, `[REQ-F-V23-WTH-003]`, `[REQ-F-V23-WTH-004]`, `[REQ-F-V23-GUARD-001]`, `[REQ-F-V23-GUARD-002]`, `[REQ-F-V23-GUARD-003]`, `[REQ-F-V23-GUARD-004]`, `[REQ-F-V23-GUARD-005]`, `[REQ-F-V23-EXCL-001]`, `[REQ-F-V23-EXCL-002]`, `[REQ-F-V23-UX-001]`, `[REQ-F-V23-UX-002]`, `[REQ-F-V23-UX-005]`, `[REQ-F-V23-UX-006]`, `[REQ-NF01]`, `[REQ-NF03]`, `[REQ-NF04]`, `[REQ-NF05]`, `[REQ-NF06]`, `[REQ-NF10]`, `[REQ-NF-V23-SEC-002]`, `[REQ-NF-V23-SEC-003]`, `[REQ-NF-V23-SEC-004]`, `[REQ-NF-V23-OPS-002]`, `[REQ-NF-V23-OPS-003]`, `[REQ-NF-V23-OPS-004]`
- **関連設計書**: [要件定義書](./要件定義書.md) / [テーブルスキーマ定義書](./テーブルスキーマ定義書.md) / [ビジネスロジック仕様書](./ビジネスロジック仕様書.md)

---

## **1. バックエンドサービス全般仕様**

### **1.1. 基本情報 & ベースURL**
- **フレームワーク**: FastAPI (Python 3.11+)
- **APIベースURL**: `/api`
- **標準データフォーマット**: JSON (`application/json`) ※画像アップロード時のみ `multipart/form-data`
- **標準タイムゾーン & 日時入出力規約 (`[REQ-NF06]`)**: DB 保存はすべて **Aware UTC (`+00:00`)** とする。API の日時入出力は **ISO 8601 形式（JST `+09:00` オフセット付与を標準とし、入力・内部出力を含め `+09:00` または `+00:00`/`Z` で UTC/JST を明示）** で統一し、タイムゾーンオフセット無しの曖昧な表記を禁止する（日付のみ項目は `YYYY-MM-DD` / JST 基準）。表示・構造化ログは JST (`Asia/Tokyo`) とする。
- **DTO分離 & 型同期 (`[REQ-NF04]`)**: すべてのエンドポイントは `schemas/` 配下の Pydantic スキーマを入出力モデルとし、OpenAPI 経由でフロントエンド TypeScript 型と自動同期。
- **行数制限 (`[REQ-NF01]`)**: 各 API モジュール・サービスは **400行 WARN / 550行 BLOCK（2段階制限）** を遵守し、ルーター・サービス・スキーマを物理分割する。
- **OpenAPI / Swagger UI 公開制御 (`[REQ-NF05]`)**: 開発環境（`DEBUG=True`）のみ `/docs`, `/redoc`, `/openapi.json` を有効化し、**本番環境（`DEBUG=False`）では `docs_url=None`, `redoc_url=None`, `openapi_url=None` により無効化**します。

### **1.2. 認証 & 認可制御**
1. **本番運用認証 (Cloud Run IAP) (`[REQ-NF05]`, `[REQ-NF-V23-SEC-003]`)**
   - 前段の Identity-Aware Proxy (IAP) より注入される HTTP ヘッダー（`X-Goog-IAP-JWT-Assertion` / `X-Goog-Authenticated-User-Email`）を通じてユーザーアクセス制御が行われます。バックエンド `core/auth.py` にて Google IAP 公開鍵（`certs_url`）・`audience`・`iss` の JWT 署名検証を実施します。
   - **認証エラー時の例外露出防止 (`[REQ-NF-V23-SEC-003]`)**: JWT 検証失敗時、本番環境（`DEBUG=False`）ではクライアントへ **`"Invalid IAP JWT assertion."`** の固定文言のみを返却し、例外メッセージ詳細は構造化サーバーログへ記録します。
   - **IAP 認証必須対象ルーター（13ルーター）**: `activities`, `analytics`, `auth`, `bikes`, `exclusion_zones`, `images`, `place_categories`, `places`, `routes`, `search`, `stay_logs`, `strava`, `tags`
2. **認証除外・別認証エンドポイント (`[REQ-NF05]`, `[REQ-NF10]`)**
   - **認証除外**: `GET /api/health`（`?deep=true` 含む）、`GET /api/system/version`、`GET /static/*`
   - **内部 AI・システム制御認証 (`X-AI-Token`)**: `/api/internal/*`（`POST /api/internal/logger/level`, `GET /api/internal/litestream/status`, `POST /api/internal/images/cleanup-orphans`）では、HTTP リクエストヘッダー `X-AI-Token` の検証を行います。環境変数 `INTERNAL_AI_TOKEN` と一致しない場合は `401 Unauthorized` を返却します。

### **1.3. 共通エラーレスポンス構造**
HTTP ステータスコードが 4xx / 5xx の場合、以下の標準形式でエラー詳細を返却します。500 系のエラーが発生した場合、構造化ログ検索用の `log_id` (UUIDv4) が付与されます。

```json
{
  "detail": "エラーの具体的な詳細メッセージ",
  "log_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

---

## **2. エンドポイント一覧と対応要件マッピング**

| カテゴリ | HTTPメソッド | パス | 概要 | 認証 | 対応要件ID |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **ヘルスチェック** | `GET` | `/api/health` | バックエンド稼働確認（`?deep=true` で DB 疎通確認） | 不要 | `[REQ-NF05]`, `[REQ-NF10]` |
| **認証・ユーザー** | `GET` | `/api/auth/me` | ログインユーザー情報 (`user_id`, `email`, `auth_mode`) 取得 | IAP | `[REQ-F-V23-UX-001]`, `[REQ-NF-V23-SEC-003]` |
| **内部制御** | `POST` | `/api/internal/logger/level` | ロギングレベルの動的変更 | `X-AI-Token` | `[REQ-NF05]` |
| | `GET` | `/api/internal/litestream/status` | Litestream レプリケーション状態確認 | `X-AI-Token` | `[REQ-NF10]` |
| | `POST` | `/api/internal/images/cleanup-orphans` | 孤立画像ファイル掃除（既定 `dry_run=true`） | `X-AI-Token` | `[REQ-NF-V23-OPS-002]`, `[REQ-F-V23-GUARD-003]` |
| **自転車管理** | `GET` | `/api/bikes` | 自転車一覧取得 | IAP | `[REQ-F01]` |
| | `POST` | `/api/bikes` | 自転車新規登録 | IAP | `[REQ-F01]` |
| | `GET` | `/api/bikes/{bike_id}` | 自転車詳細取得 | IAP | `[REQ-F01]` |
| | `PUT` | `/api/bikes/{bike_id}` | 自転車情報更新 | IAP | `[REQ-F01]` |
| | `DELETE` | `/api/bikes/{bike_id}` | 自転車削除 (409保護) | IAP | `[REQ-F01]` |
| **カテゴリ管理** | `GET` | `/api/place-categories` | スポットカテゴリ一覧取得 | IAP | `[REQ-F07]` |
| | `POST` | `/api/place-categories` | スポットカテゴリ作成 | IAP | `[REQ-F07]` |
| | `GET` | `/api/place-categories/{category_id}` | スポットカテゴリ詳細取得 | IAP | `[REQ-F07]` |
| | `PUT` | `/api/place-categories/{category_id}` | スポットカテゴリ更新 | IAP | `[REQ-F07]` |
| | `DELETE` | `/api/place-categories/{category_id}` | スポットカテゴリ削除 (409保護) | IAP | `[REQ-F07]` |
| **スポット管理** | `GET` | `/api/places` | 滞在スポット一覧（検索・ページネーション） | IAP | `[REQ-F03]` |
| | `GET` | `/api/places/search-nearby` | 指定座標周辺の過去滞在スポット検索（距離順） | IAP | `[REQ-F03]`, `[REQ-F-V23-UX-006]`, `[REQ-NF-V23-OPS-004]` |
| | `POST` | `/api/places` | 滞在スポット新規登録（`exclusion_zones` 半径内自動除外判定含む） | IAP | `[REQ-F03]`, `[REQ-F-V23-EXCL-001]` |
| | `GET` | `/api/places/{place_id}` | 滞在スポット詳細取得（訪問履歴含む） | IAP | `[REQ-F03]`, `[REQ-F-V23-EXCL-001]` |
| | `PUT` | `/api/places/{place_id}` | 滞在スポット更新（分析除外手動トグル含む） | IAP | `[REQ-F03]`, `[REQ-F-V23-EXCL-001]`, `[REQ-F-V23-GUARD-005]` |
| | `PUT` | `/api/places/{place_id}/overwrite` | スポット統合・付け替え | IAP | `[REQ-F03]` |
| | `PUT` | `/api/places/{place_id}/tags` | スポットへのタグ一覧紐付け更新 | IAP | `[REQ-F03]`, `[REQ-F07]` |
| | `POST` | `/api/places/apply-exclusion-radius` | 除外半径一括適用（後方互換エンドポイント：`exclusion_zones` 参照） | IAP | `[REQ-F-V23-EXCL-001]`, `[REQ-F-V23-GUARD-003]`, `[REQ-F-V23-GUARD-005]` |
| | `DELETE` | `/api/places/{place_id}` | 滞在スポット削除 | IAP | `[REQ-F03]` |
| **除外拠点管理** | `GET` | `/api/exclusion-zones` | 登録済み名前付き除外拠点一覧取得（`stay_log_count` 含む） | IAP | `[REQ-F-V23-EXCL-001]`, `[REQ-F-V23-EXCL-002]` |
| | `POST` | `/api/exclusion-zones` | 名前付き除外拠点の新規作成（代表スポット自動作成） | IAP | `[REQ-F-V23-EXCL-002]` |
| | `PUT` | `/api/exclusion-zones/{zone_id}` | 除外拠点名・中心座標・半径更新（代表スポット同期更新） | IAP | `[REQ-F-V23-EXCL-002]` |
| | `DELETE` | `/api/exclusion-zones/{zone_id}` | 除外拠点の削除（`StayLog` 有無による履歴保全ルール適用） | IAP | `[REQ-F-V23-EXCL-002]` |
| | `POST` | `/api/exclusion-zones/apply` | 登録拠点半径内既存スポットの一括集約・旧スポット自動削除（`dry_run` 対応） | IAP | `[REQ-F-V23-EXCL-001]`, `[REQ-F-V23-EXCL-002]`, `[REQ-F-V23-GUARD-003]`, `[REQ-F-V23-GUARD-005]` |
| **アクティビティ** | `GET` | `/api/activities` | アクティビティ一覧（検索・Bike・`tag_id` 絞り込み） | IAP | `[REQ-F02]`, `[REQ-F-V23-UX-001]`, `[REQ-NF-V23-OPS-004]` |
| | `POST` | `/api/activities` | アクティビティ登録 | IAP | `[REQ-F02]` |
| | `GET` | `/api/activities/{activity_id}` | アクティビティ詳細取得（純粋読み取り：`elevation_profile`, `weather`, `tags` 含む） | IAP | `[REQ-F02]`, `[REQ-F03]`, `[REQ-F-V23-GUARD-004]` |
| | `PUT` | `/api/activities/{activity_id}` | アクティビティ更新 | IAP | `[REQ-F02]` |
| | `PUT` | `/api/activities/{activity_id}/tags` | アクティビティへのタグ付与・更新 | IAP | `[REQ-F-V23-UX-001]` |
| | `POST` | `/api/activities/{activity_id}/elevation-profile/fetch` | 高低差断面プロファイル オンデマンド取得・永続化 | IAP | `[REQ-F-V23-ELEV-001]`, `[REQ-F-V23-GUARD-004]`, `[REQ-F-V23-GUARD-005]` |
| | `POST` | `/api/activities/{activity_id}/weather/fetch` | 当日気象情報 オンデマンド取得・永続化 | IAP | `[REQ-F-V23-WTH-003]`, `[REQ-F-V23-WTH-004]`, `[REQ-F-V23-GUARD-004]`, `[REQ-F-V23-GUARD-005]` |
| | `DELETE` | `/api/activities/{activity_id}` | アクティビティ削除（関連滞在ログ・画像実ファイル連動削除） | IAP | `[REQ-F02]`, `[REQ-F04]`, `[REQ-NF-V23-OPS-002]` |
| **滞在ログ** | `GET` | `/api/stay-logs` | 滞在ログ一覧取得 | IAP | `[REQ-F03]` |
| | `POST` | `/api/stay-logs` | 滞在ログ登録 | IAP | `[REQ-F03]` |
| | `GET` | `/api/stay-logs/{stay_id}` | 滞在ログ詳細取得 | IAP | `[REQ-F03]` |
| | `PUT` | `/api/stay-logs/{stay_id}` | 滞在ログメモ更新 | IAP | `[REQ-F03]` |
| | `PUT` | `/api/stay-logs/{stay_id}/place` | 滞在ログの紐付けスポット変更 | IAP | `[REQ-F03]` |
| | `POST` | `/api/stay-logs/{stay_id}/images` | 滞在ログ写真追加（10MB上限・SSRF検証・WebP最適化） | IAP | `[REQ-F04]`, `[REQ-NF-V23-SEC-002]`, `[REQ-NF-V23-SEC-004]` |
| | `PUT` | `/api/stay-logs/images/{image_id}` | 滞在写真コメント更新 | IAP | `[REQ-F04]` |
| | `DELETE` | `/api/stay-logs/images/{image_id}` | 滞在写真削除（DB確定後の実ファイル連動削除） | IAP | `[REQ-F04]`, `[REQ-NF-V23-OPS-002]` |
| **タグ管理** | `GET` | `/api/tags` | タグ一覧取得 | IAP | `[REQ-F07]` |
| | `POST` | `/api/tags` | タグ新規登録 | IAP | `[REQ-F07]` |
| | `DELETE` | `/api/tags/{tag_id}` | タグ削除 | IAP | `[REQ-F07]` |
| **定番ルート管理** | `GET` | `/api/routes` | 定番ルート一覧取得 (配下アクティビティ数含む) | IAP | `[REQ-F05]` |
| | `POST` | `/api/routes/detect` | 定番ルート自動検出（既定 `scope="incremental"`, Medoid 化, `dry_run`） | IAP | `[REQ-F05]`, `[REQ-F-V23-UX-002]`, `[REQ-F-V23-GUARD-001]`, `[REQ-F-V23-GUARD-003]`, `[REQ-F-V23-GUARD-005]` |
| | `GET` | `/api/routes/{route_id}` | 定番ルート詳細取得（代表断面プロファイル・走行別気象サマリー含む） | IAP | `[REQ-F05]`, `[REQ-F-V23-ELEV-004]`, `[REQ-F-V23-WTH-003]` |
| | `PUT` | `/api/routes/{route_id}` | ルート名 (`name`) の更新・編集 | IAP | `[REQ-F05]` |
| | `DELETE` | `/api/routes/{route_id}` | 定番ルートの削除 | IAP | `[REQ-F05]` |
| **統計・分析** | `GET` | `/api/analytics/dashboard` | ダッシュボードサマリー＆ランキング取得（分析除外適用） | IAP | `[REQ-F06]`, `[REQ-F-V23-EXCL-001]`, `[REQ-NF-V23-OPS-004]` |
| | `GET` | `/api/analytics/metrics` | 期間別パフォーマンス統計（SQL集約） | IAP | `[REQ-F06]`, `[REQ-NF-V23-OPS-004]` |
| | `GET` | `/api/analytics/heatmap` | ルートポリライン＆スポットマーカー取得（分析除外適用） | IAP | `[REQ-F06]`, `[REQ-F-V23-EXCL-001]` |
| **Strava連携** | `POST` | `/api/strava/sync` | 非同期 Strava 同期ジョブ起動 (`202` + `job_id`, `dry_run` 見積り対応) | IAP | `[REQ-F02]`, `[REQ-F03]`, `[REQ-F-V23-GUARD-001]`, `[REQ-F-V23-GUARD-002]`, `[REQ-F-V23-GUARD-003]`, `[REQ-F-V23-GUARD-004]`, `[REQ-NF-V23-OPS-003]` |
| | `GET` | `/api/strava/sync/{job_id}` | 非同期 Strava 同期ジョブ進捗取得 | IAP | `[REQ-NF-V23-OPS-003]`, `[REQ-F-V23-UX-005]` |
| | `POST` | `/api/strava/backfill-enrichment` | 高度断面・当日気象一括バックフィル (`limit=25` / 上限50, `dry_run`) | IAP | `[REQ-F-V23-ELEV-001]`, `[REQ-F-V23-WTH-003]`, `[REQ-F-V23-GUARD-001]`, `[REQ-F-V23-GUARD-002]`, `[REQ-F-V23-GUARD-003]`, `[REQ-F-V23-GUARD-004]`, `[REQ-F-V23-GUARD-005]` |
| | `POST` | `/api/strava/backfill-endpoints` | 走行ログ発着点検出・補完 (`only_missing=true`, `limit=50`, `dry_run`) | IAP | `[REQ-F03]`, `[REQ-F-V23-UX-002]`, `[REQ-F-V23-GUARD-001]`, `[REQ-F-V23-GUARD-002]`, `[REQ-F-V23-GUARD-003]` |
| | `GET` | `/api/strava/oauth/authorize` | Strava OAuth 認可リダイレクト URL 発行 | IAP | `[REQ-F-V23-UX-005]`, `[REQ-NF-V23-SEC-003]` |
| | `GET` | `/api/strava/oauth/callback` | Strava OAuth コールバック・トークン暗号化保存 | IAP | `[REQ-F-V23-UX-005]`, `[REQ-NF-V23-SEC-003]` |
| | `GET` | `/api/strava/oauth/status` | Strava 連携ステータス取得（トークン値は非公開） | IAP | `[REQ-F-V23-UX-005]` |
| **横断検索** | `GET` | `/api/search` | 滞在スポットおよび定番ルート横断検索 | IAP | `[REQ-F06]` |
| **システムバージョン** | `GET` | `/api/system/version` | カレントバージョン取得 (`APP_VERSION`) | 不要 | `[REQ-NF05]` |
| **画像・静的配信** | `GET` | `/api/images/{object_path:path}` | 非公開 GCS バケット画像の IAP 保護プロキシ配信 | IAP | `[REQ-NF-V23-SEC-004]` |
| | `GET` | `/static/uploads/{filename}` | ローカル開発用アップロード画像配信 | 不要 | `[REQ-F04]` |

---

## **3. 各サービス・エンドポイント詳細仕様**

### **3.1. ヘルスチェック API**

#### **`GET /api/health`**
- **概要**: システムおよびコンテナの健全性を検証します。`system-dev-pipeline` V3.1.3（`[REQ-NF10]`）に準拠し、従来の `/api/internal/health` 相当の深いヘルスチェック責務を `GET /api/health?deep=true` へ統合・一本化しています。
- **クエリパラメータ**:
  | パラメータ名 | 型 | 必須 | デフォルト | 説明 |
  | :--- | :--- | :--- | :--- | :--- |
  | `deep` | `boolean` | 任意 | `false` | `true` 指定時に実 DB クエリ（`SELECT 1`）を実行して DB 疎通を検証 |
- **レスポンス (`deep=false` / `200 OK`)**:
  ```json
  {
    "status": "ok",
    "project": "bicycle-log",
    "version": "2.3.0"
  }
  ```
- **レスポンス (`deep=true` 正常時 / `200 OK`)**:
  ```json
  {
    "status": "ok",
    "db": "ok",
    "project": "bicycle-log",
    "version": "2.3.0"
  }
  ```
- **レスポンス (`deep=true` DB 異常時 / `503 Service Unavailable`)**:
  ```json
  {
    "status": "error",
    "db": "error",
    "project": "bicycle-log",
    "version": "2.3.0"
  }
  ```

---

### **3.2. 内部制御・ロギング API**

#### **`POST /api/internal/logger/level`**
- **概要**: サービスを再起動することなく、オンメモリでルートロガーの出力レベルを動的に更新します。
- **ヘッダー**:
  - `X-AI-Token` (string, 必須): 内部認証トークン
- **リクエストボディ (`JSON`)**:
  | フィールド名 | 型 | 必須 | 説明 |
  | :--- | :--- | :--- | :--- |
  | `level` | `string` | **必須** | 設定レベル (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
- **レスポンス (`200 OK`)**:
  ```json
  {
    "status": "success",
    "current_level": "DEBUG"
  }
  ```
- **エラーレスポンス**:
  - `401 Unauthorized`: ヘッダー未指定またはトークン不一致
  - `400 Bad Request`: 不正なログレベル文字列を指定した場合

#### **`GET /api/internal/litestream/status`** (`[REQ-NF10]`)
- **概要**: Litestream レプリケーション生成状況を照会します（`X-AI-Token` 必須）。
- **レスポンス (`200 OK`)**: `{"status": "active" | "disabled" | "degraded" | "unknown", "timestamp": "...", "output": "..."}`

#### **`POST /api/internal/images/cleanup-orphans`** (`[REQ-NF-V23-OPS-002]`, `[REQ-F-V23-GUARD-003]`)
- **概要**: DB (`stay_log_images`) に参照が存在しない GCS オブジェクトおよびローカル `uploads/` の孤立画像ファイルを検出し、削除またはプレビューします（`X-AI-Token` 必須）。
- **リクエストボディ / クエリパラメータ**:
  | パラメータ名 | 型 | 必須 | デフォルト | 説明 |
  | :--- | :--- | :--- | :--- | :--- |
  | `dry_run` | `boolean` | 任意 | **`true`** | **安全のため既定 `true`**。`true` 時は削除対象候補リストのみ返却し物理削除しない |
  | `min_age_hours` | `integer` | 任意 | **`24`** | 作成後指定時間以内のファイルは保護（アップロード中誤削除防止） |
  | `limit` | `integer` | 任意 | **`100`** | 1回の実行で処理する最大ファイル数（上限 `500`） |
- **レスポンス (`200 OK`)**:
  ```json
  {
    "dry_run": true,
    "scanned_count": 120,
    "orphan_count": 3,
    "deleted_count": 0,
    "skipped_recent_count": 1,
    "orphan_paths": ["stay_images/unused-uuid.webp"]
  }
  ```

---

### **3.3. 自転車管理サービス (Bikes API)**

#### **`GET /api/bikes`**
- **概要**: 登録されている自転車を一覧取得します（登録日時の降順）。
- **レスポンス (`200 OK`)**: `List[Bike]`

#### **`POST /api/bikes`**
- **概要**: 新規自転車を登録します。
- **リクエストボディ (`JSON`)**:
  | フィールド名 | 型 | 必須 | 説明 |
  | :--- | :--- | :--- | :--- |
  | `bike_code` | `string` | **必須** | ユニークな自転車識別コード（例: `BIKE-01`） |
  | `name` | `string` | **必須** | 自転車の名称（例: `メインロードバイク`） |
  | `brand` | `string` | 任意 | ブランド・メーカー名 |
  | `model` | `string` | 任意 | モデル名・年式 |
  | `registered_at` | `string` (datetime) | 任意 | 登録日時（ISO 8601 形式、JST `+09:00` または UTC `+00:00`/`Z` 明示） |
  | `notes` | `string` | 任意 | 備考・コンポーネント構成メモ |
- **レスポンス (`201 Created`)**: `Bike`
- **エラーレスポンス**:
  - `400 Bad Request`: 既に存在する `bike_code` を指定した場合

#### **`GET /api/bikes/{bike_id}`**
- **パスパラメータ**: `bike_id` (integer, **必須**): 自転車ID
- **レスポンス (`200 OK`)**: `Bike`

#### **`PUT /api/bikes/{bike_id}`**
- **パスパラメータ**: `bike_id` (integer, **必須**): 自転車ID
- **リクエストボディ (`JSON`)**: `BikeUpdate` (各項目任意更新)
- **レスポンス (`200 OK`)**: `Bike`

#### **`DELETE /api/bikes/{bike_id}`**
- **パスパラメータ**: `bike_id` (integer, **必須**): 自転車ID
- **レスポンス (`204 No Content`)**
- **エラーレスポンス**:
  - `409 Conflict`: 該当の自転車を参照しているアクティビティが存在する場合（参照整合性保護）

---

### **3.4. スポットカテゴリ管理サービス (Place Categories API)**

#### **`GET /api/place-categories`**
- **概要**: スポットカテゴリ一覧を取得します（ID昇順）。
- **レスポンス (`200 OK`)**: `List[PlaceCategory]`

#### **`POST /api/place-categories`**
- **リクエストボディ (`JSON`)**:
  | フィールド名 | 型 | 必須 | 説明 |
  | :--- | :--- | :--- | :--- |
  | `name` | `string` | **必須** | カテゴリ名（ユニーク） |
  | `description` | `string` | 任意 | 説明テキスト |
  | `icon` | `string` | 任意 | アイコン識別名（`coffee`, `store`, `utensils` 等） |
- **レスポンス (`201 Created`)**: `PlaceCategory`

#### **`GET /api/place-categories/{category_id}`**
- **パスパラメータ**: `category_id` (integer, **必須**)
- **レスポンス (`200 OK`)**: `PlaceCategory`

#### **`PUT /api/place-categories/{category_id}`**
- **パスパラメータ**: `category_id` (integer, **必須**)
- **リクエストボディ (`JSON`)**: `PlaceCategoryUpdate`
- **レスポンス (`200 OK`)**: `PlaceCategory`

#### **`DELETE /api/place-categories/{category_id}`**
- **パスパラメータ**: `category_id` (integer, **必須**)
- **レスポンス (`204 No Content`)**
- **エラーレスポンス**:
  - `409 Conflict`: 該当カテゴリを参照しているスポットが存在する場合

---

### **3.5. 滞在スポット管理サービス (Places API)**

#### **`GET /api/places`**
- **概要**: 滞在スポット一覧をキーワード検索・カテゴリ絞り込み・ページネーション付きで取得します。
- **クエリパラメータ**:
  | パラメータ名 | 型 | 必須 | デフォルト | 説明 |
  | :--- | :--- | :--- | :--- | :--- |
  | `q` | `string` | 任意 | `null` | 名前・住所のあいまい検索キーワード |
  | `category_id` | `integer` | 任意 | `null` | カテゴリIDフィルター |
  | `page` | `integer` | 任意 | `1` | ページ番号 (1以上) |
  | `per_page` | `integer` | 任意 | `20` | 1ページあたりの件数 (1〜100) |
- **レスポンス (`200 OK`)**:
  ```json
  {
    "items": [
      {
        "id": "ChIJN1t_tDeuEmsRUsoyG83frY4",
        "name": "清里カフェ",
        "category_id": 1,
        "address": "山梨県北杜市...",
        "latitude": 35.925,
        "longitude": 138.435,
        "exclude_from_analytics": false,
        "exclusion_locked": false,
        "created_at": "2026-08-23T10:00:00+09:00",
        "updated_at": "2026-08-23T10:00:00+09:00",
        "category_name": "カフェ",
        "category_icon": "coffee",
        "visit_count": 3
      }
    ],
    "total": 1,
    "page": 1,
    "per_page": 20,
    "total_pages": 1
  }
  ```

#### **`GET /api/places/search-nearby`** (`[REQ-F03]`, `[REQ-F-V23-UX-006]`, `[REQ-NF-V23-OPS-004]`)
- **概要**: 指定緯度経度（現在地等）の周辺に登録済みの過去滞在スポットを SQL BBox 空間絞り込み＋Haversine 距離順で検索します。
- **クエリパラメータ**: `lat` (float, 必須), `lng` (float, 必須), `radius` (float, 任意, 既定 `2000.0` m), `q` (string, 任意)
- **レスポンス (`200 OK`)**: `distance_m` を含む `Place` 一覧（距離昇順）

#### **`POST /api/places`** (`[REQ-F-V23-EXCL-001]`)
- **リクエストボディ (`JSON`)**:
  | フィールド名 | 型 | 必須 | 説明 |
  | :--- | :--- | :--- | :--- |
  | `id` | `string` | **必須** | Google Place ID または カスタムUUID |
  | `name` | `string` | **必須** | スポット名称 |
  | `category_id` | `integer` | 任意 | カテゴリID |
  | `address` | `string` | 任意 | 住所 |
  | `latitude` | `float` | **必須** | 緯度 |
  | `longitude` | `float` | **必須** | 経度 |
- **備考**: 新規登録時、登録済み除外拠点（`exclusion_zones`）のいずれかの半径内（Haversine 距離 `<= zone.radius_meters`）にある場合は `exclude_from_analytics = true` を自動付与します（`exclude_from_analytics` 明示指定時は指定値を優先）。
- **レスポンス (`201 Created`)**: `Place`

#### **`GET /api/places/{place_id}`**
- **パスパラメータ**: `place_id` (string, **必須**): スポットID
- **レスポンス (`200 OK`)**: スポット情報（`exclude_from_analytics`, `exclusion_locked`, `tags` 含む）に加え、カテゴリ情報および訪問ログ履歴 (`stay_logs`) を内包するオブジェクト

#### **`PUT /api/places/{place_id}`** (`[REQ-F-V23-EXCL-001]`, `[REQ-F-V23-GUARD-005]`)
- **パスパラメータ**: `place_id` (string, **必須**)
- **リクエストボディ (`JSON`)**: `PlaceUpdate`（`name`, `category_id`, `address`, `latitude`, `longitude`, `comment`, `exclude_from_analytics`）
- **備考**: `exclude_from_analytics` が変更された場合、手動設定保護として `exclusion_locked = true` を自動設定します。
- **レスポンス (`200 OK`)**: `Place`

#### **`PUT /api/places/{place_id}/overwrite`** (`[REQ-F03]`)
- **概要**: 指定スポットを別スポット情報へ統合・上書きし、旧 `place_id` に紐づく `stay_logs` を付け替えます。

#### **`PUT /api/places/{place_id}/tags`** (`[REQ-F03]`, `[REQ-F07]`)
- **リクエストボディ (`JSON`)**: `{"tag_ids": [1, 2]}`
- **レスポンス (`200 OK`)**: 更新後の `tags: List[Tag]`

#### **`POST /api/places/apply-exclusion-radius`** (`[REQ-F-V23-EXCL-001]`, `[REQ-F-V23-GUARD-003]`, `[REQ-F-V23-GUARD-005]`)
- **概要**: **後方互換エンドポイント**。内部で `exclusion_zones` テーブルの登録拠点を参照し、各拠点から指定半径以内のスポットへ `exclude_from_analytics = true` を一括適用します（固定名称 `'自宅'`, `'瑞江ルミエール'` ハードコード検索は廃止）。なお、拠点の代表スポットへの `StayLog` 付け替えおよび旧 `Place` 自動削除を伴う一括集約には **`POST /api/exclusion-zones/apply`**（3.17節）を使用します。
- **フェイルソフト設計方針**: `exclusion_zones` が DB に **0 件** しか存在しない場合でもエラーにせず、`matched_anchors`（登録拠点名一覧）と `updated_count` を返却して `200 OK` で正常終了します。
- **リクエストボディ (`JSON`)**:
  | パラメータ名 | 型 | 必須 | デフォルト | 説明 |
  | :--- | :--- | :--- | :--- | :--- |
  | `overwrite_manual` | `boolean` | 任意 | **`false`** | `true` の場合のみ `exclusion_locked = true` の手動設定スポットも上書き |
  | `radius_meters` | `float` | 任意 | **`600.0`** | 除外半径の上書き判定値（メートル、`> 0.0`。各拠点の `radius_meters` と連携） |
  | `dry_run` | `boolean` | 任意 | **`false`** | `true` 時は DB 更新せず対象スポットプレビューのみ返却 |
- **レスポンス (`200 OK`)**:
  ```json
  {
    "dry_run": false,
    "radius_meters": 600.0,
    "matched_anchors": ["自宅", "瑞江ルミエール"],
    "updated_count": 4,
    "skipped_locked_count": 1,
    "preview_places": []
  }
  ```

#### **`DELETE /api/places/{place_id}`**
- **パスパラメータ**: `place_id` (string, **必須**)
- **レスポンス (`204 No Content`)**

---

### **3.6. アクティビティ管理サービス (Activities API)**

#### **`GET /api/activities`** (`[REQ-F-V23-UX-001]`, `[REQ-NF-V23-OPS-004]`)
- **概要**: 走行アクティビティを一覧取得します（`selectinload` により N+1 クエリを排除）。
- **クエリパラメータ**:
  | パラメータ名 | 型 | 必須 | デフォルト | 説明 |
  | :--- | :--- | :--- | :--- | :--- |
  | `q` | `string` | 任意 | `null` | アクティビティ名のあいまい検索 |
  | `bike_id` | `integer` | 任意 | `null` | 自転車IDによる絞り込み |
  | `tag_id` | `integer` | 任意 | `null` | タグIDによる絞り込み (`activity_tags` JOIN) |
  | `sort_by` | `string` | 任意 | `"start_date"` | ソート列 (`start_date`, `distance`, `total_elevation_gain`, `stay_count`) |
  | `sort_order` | `string` | 任意 | `"desc"` | ソート順 (`asc` / `desc`) |
  | `page` | `integer` | 任意 | `1` | ページ番号 (1以上) |
  | `per_page` | `integer` | 任意 | `20` | 件数 (1〜100) |
- **レスポンス (`200 OK`)**: `{"items": [...], "total": int, "page": int, "per_page": int, "total_pages": int}`（各 item に `tags` 配列含む）

#### **`POST /api/activities`**
- **リクエストボディ (`JSON`)**:
  | フィールド名 | 型 | 必須 | 説明 |
  | :--- | :--- | :--- | :--- |
  | `id` | `integer` | **必須** | Strava Activity ID |
  | `name` | `string` | **必須** | ライド名 |
  | `bike_id` | `integer` | 任意 | 使用自転車ID |
  | `start_date` | `string` (datetime) | **必須** | 走行開始日時（ISO 8601 形式、例: `"2026-08-23T10:00:00+09:00"`。JST `+09:00` または UTC `+00:00`/`Z` 明示、DB へは Aware UTC へ変換して保存） |
  | `distance` | `float` | 任意 (`0.0`) | 走行距離（メートル） |
  | `moving_time` | `integer` | 任意 | 移動時間（秒） |
  | `elapsed_time` | `integer` | 任意 | 経過時間（秒） |
  | `total_elevation_gain` | `float` | 任意 (`0.0`) | 獲得標高（メートル） |
  | `calories` | `float` | 任意 | 消費カロリー (kcal) |
  | `summary_polyline` | `string` | 任意 | 圧縮ルートエンコード文字列 |
- **レスポンス (`201 Created`)**: `Activity`

#### **`GET /api/activities/{activity_id}`** (`[REQ-F-V23-GUARD-004]`, `[REQ-F-V23-UX-001]`)
- **パスパラメータ**: `activity_id` (integer, **必須**): アクティビティID
- **純粋読み取り原則 (`[REQ-F-V23-GUARD-004]`)**: 本 GET エンドポイント内では外部 API（Strava Streams / Open-Meteo）の自動取得や DB 書き込みを行いません。DB に未保存の場合は `elevation_profile: null` / `weather: null` を返却し、必要な補完は明示的な `POST .../fetch` エンドポイントで実施します。
- **レスポンス (`200 OK`)**: アクティビティ基本データに加え、自転車名、タグ一覧 (`tags`)、詳細な滞在スポットログ (`stay_logs` -> スポット情報・`stay_type`・写真一覧含む。`StayLogImage.image_url` はバックエンド層で `/api/images/...` 等へ正規化済み)、`elevation_profile`（nullable）、および `weather`（nullable）を返却します。各日時フィールド（`start_date`, `created_at`, `updated_at`, `fetched_at`, `arrived_at`, `left_at`）は ISO 8601 形式（JST `+09:00` オフセット付与）で返却します。

#### **`PUT /api/activities/{activity_id}`**
- **パスパラメータ**: `activity_id` (integer, **必須**)
- **リクエストボディ (`JSON`)**: `ActivityUpdate`
- **レスポンス (`200 OK`)**: `Activity`

#### **`PUT /api/activities/{activity_id}/tags`** (`[REQ-F-V23-UX-001]`)
- **パスパラメータ**: `activity_id` (integer, **必須**)
- **リクエストボディ (`JSON`)**: `{"tag_ids": [1, 2]}`
- **レスポンス (`200 OK`)**: 更新後の `tags: List[Tag]`

#### **`POST /api/activities/{activity_id}/elevation-profile/fetch`** (`[REQ-F-V23-ELEV-001]`, `[REQ-F-V23-GUARD-004]`, `[REQ-F-V23-GUARD-005]`)
- **概要**: 共通 `fetch_strava_streams` を用いて指定アクティビティの Strava Streams (`latlng,time,moving,distance,altitude,grade_smooth`) をオンデマンド取得し、最大 250 点にリサンプリング・勾配平滑化して `activity_elevation_profiles` へ保存・返却します。標高ストリーム (`altitude`) 欠損時は `status="no_data"` としてネガティブキャッシュ保存します。
- **クエリパラメータ**: `force` (boolean, 任意, 既定 `false` — `true` 時は既存キャッシュを上書き再取得)
- **レスポンス (`200 OK`)**: `ElevationProfileResponse`（`activity_id`, `status`, `points: [{"d": float, "a": float, "g": float}]`, `min_elevation_m`, `max_elevation_m`, `max_grade_pct`, `point_count`, `fetched_at`［ISO 8601 JST `+09:00`］）
- **Golden Fixtures**: 入力ストリーム契約 [strava_streams_sample.json](../../../tests/fixtures/golden/strava_streams_sample.json) / 期待出力契約 [elevation_profile_expected.json](../../../tests/fixtures/golden/elevation_profile_expected.json)

#### **`POST /api/activities/{activity_id}/weather/fetch`** (`[REQ-F-V23-WTH-003]`, `[REQ-F-V23-WTH-004]`, `[REQ-F-V23-GUARD-004]`, `[REQ-F-V23-GUARD-005]`)
- **概要**: 指定アクティビティの代表地点・乗車時間帯（DB の Aware UTC `start_date` を `ZoneInfo("Asia/Tokyo")` へ変換して照合）に基づき Open-Meteo Archive（直近5日は Forecast フォールバック）から気象情報を取得し、`activity_weather` へ保存・返却します。座標欠損時は `status="no_data"`、通信異常・タイムアウト時はフェイルソフトに `status="error"` を返却します。
- **クエリパラメータ**: `force` (boolean, 任意, 既定 `false`)
- **レスポンス (`200 OK`)**: `ActivityWeatherResponse`（`activity_id`, `status`, `latitude`, `longitude`, `weather_code`, `weather_label`, `temp_max_c`, `temp_min_c`, `humidity_max_pct`, `humidity_min_pct`, `wind_speed_max_ms`, `wind_direction_max_deg`, `wind_speed_min_ms`, `wind_direction_min_deg`, `provider`, `fetched_at`［ISO 8601 JST `+09:00`］）
- **Golden Fixtures**: Open-Meteo 応答入力契約 [open_meteo_archive_sample.json](../../../tests/fixtures/golden/open_meteo_archive_sample.json) / 期待集計契約 [activity_weather_expected.json](../../../tests/fixtures/golden/activity_weather_expected.json)

#### **`DELETE /api/activities/{activity_id}`** (`[REQ-NF-V23-OPS-002]`)
- **パスパラメータ**: `activity_id` (integer, **必須**)
- **概要**: アクティビティと関連滞在ログ (`stay_logs`)・写真レコード・高度断面・気象レコードをカスケード削除し、DB `commit()` 成功後に配下の GCS / ローカル実画像ファイルを `delete_image_file` で連動削除します。
- **レスポンス (`204 No Content`)**

---

### **3.7. 滞在ログ・写真管理サービス (Stay Logs API)**

#### **`GET /api/stay-logs`**
- **概要**: 全滞在ログを到着日時の降順で取得します（各日時フィールドは ISO 8601 形式 JST `+09:00`）。
- **レスポンス (`200 OK`)**: `List[StayLogDict]`

#### **`POST /api/stay-logs`**
- **リクエストボディ (`JSON`)**:
  | フィールド名 | 型 | 必須 | 説明 |
  | :--- | :--- | :--- | :--- |
  | `activity_id` | `integer` | **必須** | 紐付くアクティビティID |
  | `place_id` | `string` | **必須** | 紐付く滞在スポットID |
  | `arrived_at` | `string` (datetime) | **必須** | 到着日時（ISO 8601 形式、JST `+09:00` または UTC `+00:00`/`Z` 明示） |
  | `left_at` | `string` (datetime) | **必須** | 出発日時（ISO 8601 形式、JST `+09:00` または UTC `+00:00`/`Z` 明示） |
  | `stay_duration_seconds` | `integer` | **必須** | 滞在時間（秒） |
  | `stay_latitude` | `float` | **必須** | 検出緯度 |
  | `stay_longitude` | `float` | **必須** | 検出経度 |
  | `stay_type` | `string` | 任意（既定 `'stop'`） | 滞在種別（`'stop'`［途中滞在］ / `'start'`［出発点］ / `'end'`［到着点］） (`[REQ-F-V23-UX-002]`) |
  | `notes` | `string` | 任意 | 滞在時のメモ・感想 |
- **レスポンス (`201 Created`)**: `StayLog`

#### **`GET /api/stay-logs/{stay_id}`**
- **パスパラメータ**: `stay_id` (integer, **必須**)
- **レスポンス (`200 OK`)**: 滞在ログ詳細、関連スポット情報、写真添付一覧 (`images` — `image_url` はバックエンド層で正規化済み)

#### **`PUT /api/stay-logs/{stay_id}`**
- **パスパラメータ**: `stay_id` (integer, **必須**)
- **リクエストボディ (`JSON`)**: `{"notes": "メモ内容"}`
- **レスポンス (`200 OK`)**: `StayLog`

#### **`POST /api/stay-logs/{stay_id}/images`** (`[REQ-NF-V23-SEC-002]`, `[REQ-NF-V23-SEC-004]`)
- **概要**: 滞在ログに写真・画像を添付します。
- **Content-Type**: `multipart/form-data`
- **フォームパラメータ**:
  | パラメータ名 | 型 | 必須 | 説明 |
  | :--- | :--- | :--- | :--- |
  | `file` | `UploadFile` | 任意 | 写真画像ファイル（チャンク読込上限 **10MB**、Pillow `MAX_IMAGE_PIXELS = 25_000_000`、ASCII ファイル名サニタイズ、**700x700 center crop, WebP 80%** 変換後、非公開 GCS へ `gcs://stay_images/<uuid>.webp` またはローカル `/static/uploads/...` として保存） |
  | `image_url` | `string` | 任意 | 直リンク用外部画像URL（`https://` 限定［ローカル開発設定除く］、プライベート IP / `localhost` / メタデータ IP `169.254.169.254` の SSRF 拒否） |
  | `comment` | `string` | 任意 | 画像キャプション |
- **レスポンス (`200 OK`)**: `StayLogImage`
- **`StayLogImage.image_url` 保存・返却責務境界 (`[REQ-NF-V23-SEC-004]`)**:
  - **DB 保存形式**: 非公開 GCS への保存時は `gcs://stay_images/<uuid>.webp` をそのまま永続化する（ローカル保存時は `/static/uploads/<filename>`、外部直リンク時は `https://...`、既存移行前は `https://storage.googleapis.com/<bucket>/...`）。
  - **API レスポンス正規化責務**: ブラウザの `<img src>` は `gcs://` を直接解釈できず、非公開バケットの旧 GCS 直リンク URL も認証なしに取得できないため、**バックエンドのサービス / DTO シリアライズ層** で `StayLogImage.image_url` を以下のように正規化してクライアントへ返却する（フロントエンド側でのスキーム変換実装を不要化する）：
    - `gcs://<object_path>`（例: `gcs://stay_images/<uuid>.webp`）➔ `/api/images/<object_path>`（例: `/api/images/stay_images/<uuid>.webp`）
    - 旧 `https://storage.googleapis.com/<bucket>/<object_path>`（自バケット旧 URL）➔ `/api/images/<object_path>`
    - `/static/uploads/...` および外部 `https://...` URL ➔ そのまま返却
- **エラーレスポンス**:
  - `400 Bad Request`: `file` と `image_url` 両方未指定、または不正/SSRF リスク URL
  - `413 Content Too Large`: アップロードファイルが 10MB を超過した場合

#### **`PUT /api/stay-logs/images/{image_id}`**
- **パスパラメータ**: `image_id` (integer, **必須**)
- **リクエストボディ (`JSON`)**: `{"comment": "更新後のコメント/キャプション"}`
- **レスポンス (`200 OK`)**: `StayLogImage`

#### **`DELETE /api/stay-logs/images/{image_id}`** (`[REQ-NF-V23-OPS-002]`)
- **パスパラメータ**: `image_id` (integer, **必須**)
- **概要**: 画像レコードを削除し、DB `commit()` 成功後に `delete_image_file` で GCS / ローカル実ファイルを連動削除します。
- **レスポンス (`204 No Content`)**

---

### **3.8. タグ管理サービス (Tags API)**

#### **`GET /api/tags`**
- **概要**: 全タグ一覧を取得します（名前順）。
- **レスポンス (`200 OK`)**: `List[Tag]`

#### **`POST /api/tags`**
- **リクエストボディ (`JSON`)**:
  | フィールド名 | 型 | 必須 | 説明 |
  | :--- | :--- | :--- | :--- |
  | `name` | `string` | **必須** | タグ名（一意） |
- **レスポンス (`201 Created`)**: `Tag`
- **エラーレスポンス**:
  - `400 Bad Request`: タグ名が重複した場合

#### **`DELETE /api/tags/{tag_id}`**
- **パスパラメータ**: `tag_id` (integer, **必須**)
- **レスポンス (`204 No Content`)**

---

### **3.9. 統計・分析・ダッシュボードサービス (Analytics API)**

#### **`GET /api/analytics/dashboard`** (`[REQ-F-V23-EXCL-001]`, `[REQ-NF-V23-OPS-004]`)
- **概要**: ダッシュボード表示用の統計サマリー、直近5アクティビティ、訪問数トップ10スポットランキングを一括取得します。スポット数・訪問数ランキングは `places.exclude_from_analytics == False` のみ集計します（SQL `GROUP BY` / `COUNT` / `SUM` 集約）。
- **レスポンス (`200 OK`)**:
  ```json
  {
    "summary": {
      "total_distance_km": 1540.2,
      "total_elevation_gain_m": 12450.0,
      "total_ride_count": 24,
      "total_stay_spots": 18
    },
    "recent_activities": [
      {
        "id": 1234567,
        "name": "富士五湖周遊ライド",
        "start_date": "2026-08-20T07:30:00+09:00",
        "bike_name": "メインロードバイク",
        "distance_km": 115.4,
        "elevation_gain": 1420.0
      }
    ],
    "ranking": [
      {
        "place_id": "ChIJ...",
        "place_name": "富士山5合目レストハウス",
        "category_name": "道の駅",
        "visit_count": 6,
        "last_visited_at": "2026-08-20T11:45:00+09:00"
      }
    ]
  }
  ```

#### **`GET /api/analytics/metrics`**
- **概要**: 指定した期間単位（週/月/年）および自転車で集計した走行パフォーマンス指標データを取得します。
- **クエリパラメータ**:
  | パラメータ名 | 型 | 必須 | デフォルト | 説明 |
  | :--- | :--- | :--- | :--- | :--- |
  | `range_type` | `string` | 任意 | `"monthly"` | 集計単位 (`annual`, `monthly`, `weekly`) |
  | `bike_id` | `integer` | 任意 | `null` | 特定自転車IDフィルター |
- **レスポンス (`200 OK`)**:
  ```json
  {
    "range_type": "monthly",
    "metrics": [
      {
        "period": "2026-08",
        "distance_km": 420.8,
        "elevation_m": 3400.0,
        "moving_hours": 18.25,
        "ride_count": 6,
        "calories_kcal": 8450.0
      }
    ]
  }
  ```

#### **`GET /api/analytics/heatmap`** (`[REQ-F-V23-EXCL-001]`, `[REQ-NF-V23-OPS-004]`)
- **概要**: 走行ルートポリラインデータ一覧と滞在スポットマーカーデータを集約取得します（`places.exclude_from_analytics == False` のスポットのみ `markers` へ含めます）。
- **レスポンス (`200 OK`)**:
  ```json
  {
    "polylines": [
      {
        "activity_id": 1234567,
        "name": "富士五湖周遊ライド",
        "start_date": "2026-08-20T07:30:00+09:00",
        "polyline": "a~l~F..._pE",
        "strava_url": "https://www.strava.com/activities/1234567"
      }
    ],
    "markers": [
      {
        "place_id": "ChIJ...",
        "name": "富士山5合目レストハウス",
        "address": "山梨県...",
        "latitude": 35.36,
        "longitude": 138.73,
        "category_name": "道の駅",
        "category_icon": "shopping-bag",
        "visit_count": 6
      }
    ]
  }
  ```

---

### **3.10. Strava 連携・補完・OAuth サービス (Strava Sync & OAuth API)**

#### **`POST /api/strava/sync`** (`[REQ-F-V23-GUARD-001]`, `[REQ-F-V23-GUARD-002]`, `[REQ-F-V23-GUARD-003]`, `[REQ-F-V23-GUARD-004]`, `[REQ-NF-V23-OPS-003]`)
- **概要**: Strava アクティビティ同期を非同期ジョブ (`sync_jobs`) として起動し、即座に `202 Accepted` + `job_id` を返却します（`dry_run=true` 時はジョブを起動せず事前見積り結果を `200 OK` で返却）。
- **リクエストボディ (`JSON` / `StravaSyncRequest`)**:
  | フィールド名 | 型 | デフォルト | 説明 |
  | :--- | :--- | :---: | :--- |
  | `mode` | `enum` | **`"latest"`** | `"latest"`（DB最新以降） / `"days"` / `"range"` / `"all"` |
  | `days` | `integer` (nullable) | `null` | `mode="days"` 時の対象日数（例: `7`, `30`、`1` 以上の整数） |
  | `after_date` / `before_date` | `date` (ISO 8601) | `null` | `mode="range"` 時の期間指定（`YYYY-MM-DD`, JST 基準） |
  | `max_activities` | `integer` | **`30`** | 1ジョブあたり最大取込件数（上限 **`100`**） |
  | `skip_existing` | `boolean` | **`true`** | 既登録 `Activity.id` をスキップ |
  | `detect_stops` | `boolean` | **`true`** | 滞在検知＋Google Places 照会実行有無 |
  | `detect_endpoints` | `boolean` | **`true`** | 発着点（`start`/`end`）登録有無 |
  | `fetch_elevation` | `boolean` | **`true`** | 高低差断面 (`activity_elevation_profiles`) 生成有無 |
  | `fetch_weather` | `boolean` | **`true`** | 当日気象 (`activity_weather`) 取得有無 |
  | `match_routes` | `boolean` | **`true`** | 定番ルート照合有無 |
  | `dry_run` | `boolean` | **`false`** | `true` 時は対象件数・推定外部 API コール数のみ見積り返却 |
- **補足 (`StravaSyncRequest.days`)**: `days: integer | null` として定義し、画面上の「直近7日」「直近30日」は `mode="days"` かつ `days=7` / `days=30` を送信する（任意期間指定時は `mode="range"` と `after_date` / `before_date` を使用）。
- **レスポンス (`202 Accepted` / `dry_run=false`)**:
  ```json
  {
    "job_id": "550e8400-e29b-41d4-a716-446655440000",
    "status": "queued"
  }
  ```
- **レスポンス (`200 OK` / `dry_run=true`)**:
  ```json
  {
    "dry_run": true,
    "estimated_new_activities": 12,
    "estimated_strava_requests": 26,
    "estimated_meteo_requests": 12
  }
  ```

#### **`GET /api/strava/sync/{job_id}`** (`[REQ-NF-V23-OPS-003]`, `[REQ-F-V23-UX-005]`)
- **概要**: 指定した同期ジョブの実行進捗・結果・エラー情報を取得します。
- **レスポンス (`200 OK`)**: `SyncJobResponse` (`id`, `status`, `after_ts`, `before_ts`, `total_items`, `processed_items`, `new_count`, `detected_stops`, `created_places`, `current_activity_name`, `error_message`, `started_at`, `finished_at` — 日時は ISO 8601 形式 JST `+09:00` オフセット付与、未設定時は `null`)

#### **`POST /api/strava/backfill-enrichment`** (`[REQ-F-V23-ELEV-001]`, `[REQ-F-V23-WTH-003]`, `[REQ-F-V23-GUARD-001]`, `[REQ-F-V23-GUARD-002]`, `[REQ-F-V23-GUARD-003]`, `[REQ-F-V23-GUARD-004]`, `[REQ-F-V23-GUARD-005]`)
- **概要**: 既存アクティビティに対して高度断面プロファイルおよび／または当日気象情報を一括補完します。
- **リクエストボディ (`JSON`)**:
  | フィールド名 | 型 | デフォルト | 説明 |
  | :--- | :--- | :---: | :--- |
  | `targets` | `list[str]` | **`["elevation", "weather"]`** | 補完対象種別 |
  | `limit` | `integer` | **`25`** | 1回の最大処理アクティビティ数（上限 **`50`**） |
  | `after_date` / `before_date` | `date` (ISO 8601) | `null` | 対象期間絞り込み（`YYYY-MM-DD`, JST 基準） |
  | `order` | `enum` | **`"newest_first"`** | `"newest_first"` / `"oldest_first"` |
  | `only_missing` | `boolean` | **`true`** | 未取得のみ補完 |
  | `skip_no_gps` | `boolean` | **`true`** | `summary_polyline` 欠損（インドア等）を除外 |
  | `retry_failed` | `boolean` | **`false`** | 過去の `no_data`/`error` を再試行するか |
  | `dry_run` | `boolean` | **`false`** | `true` 時は対象件数（高度/気象別）・スキップ数のみ返却 |
- **レスポンス (`200 OK`)**: `{"dry_run": bool, "target_count": int, "processed_count": int, "elevation_updated": int, "weather_updated": int, "no_data_marked": int, "failed_count": int, "skipped_count": int}`

#### **`GET /api/strava/oauth/authorize`** (`[REQ-F-V23-UX-005]`, `[REQ-NF-V23-SEC-003]`)
- **概要**: HMAC 署名付き CSRF `state` パラメータを付与した Strava OAuth 認可画面 URL へ `302 Redirect`（または `response_mode=json` 時は `{"authorize_url": "..."}` 返却）します。

#### **`GET /api/strava/oauth/callback`** (`[REQ-F-V23-UX-005]`, `[REQ-NF-V23-SEC-003]`)
- **概要**: Strava からの認可コールバック (`code`, `state`) を検証し、`https://www.strava.com/oauth/token` で交換した `refresh_token` を `TOKEN_ENCRYPTION_KEY` で Fernet 暗号化して `oauth_tokens` テーブルへ保存します。成功時は `/master?tab=settings&strava_oauth=success` へリダイレクトします。

#### **`GET /api/strava/oauth/status`** (`[REQ-F-V23-UX-005]`)
- **概要**: 現在の Strava トークン連携ソース（`oauth_tokens` DB / `.env` / 未設定）および最終更新日時（ISO 8601 形式 JST `+09:00` オフセット付与）を返却します（トークン文字列自体は返却しません）。

---

### **3.11. 定番ルート管理サービス (Routes API)**

#### **`GET /api/routes`**
- **概要**: 登録されている定番ルートマスタ一覧（配下アクティビティ数含む）を取得します。
- **レスポンス (`200 OK`)**:
  ```json
  [
    {
      "id": 1,
      "name": "定番ルート #1",
      "summary_polyline": "a~l~F..._pE",
      "activity_count": 5,
      "created_at": "2026-08-20T00:00:00+09:00",
      "updated_at": "2026-08-20T00:00:00+09:00"
    }
  ]
  ```

#### **`POST /api/routes/detect`** (`[REQ-F05]`, `[REQ-F-V23-UX-002]`, `[REQ-F-V23-GUARD-001]`, `[REQ-F-V23-GUARD-003]`, `[REQ-F-V23-GUARD-005]`)
- **概要**: Medoid 基準クラスタリングを用いて定番ルートの検出・グループ化を実行します。
- **リクエストボディ (`JSON`)**:
  | フィールド名 | 型 | デフォルト | 説明 |
  | :--- | :--- | :---: | :--- |
  | `scope` | `enum` | **`"incremental"`** | `"incremental"`（未紐付けのみ既存照合＆新規クラスタ） / `"full_rebuild"`（全件再構築） |
  | `preserve_custom_names` | `boolean` | **`true`** | デフォルト名（`定番ルート #N`）以外のユーザー改名を保持 |
  | `preserve_manual_links` | `boolean` | **`true`** | 手動調整された紐付けを上書きしない |
  | `delete_orphans` | `boolean` | **`false`** | 2件未満となったルートの自動削除有無 |
  | `dry_run` | `boolean` | **`false`** | `true` 時は変更・作成・削除予定数のプレビューのみ返却 |
- **レスポンス (`200 OK`)**:
  ```json
  {
    "status": "success",
    "dry_run": false,
    "detected_routes": 2,
    "grouped_activities": 8,
    "deleted_orphans": 0
  }
  ```

#### **`GET /api/routes/{route_id}`** (`[REQ-F05]`, `[REQ-F-V23-ELEV-004]`, `[REQ-F-V23-WTH-003]`)
- **パスパラメータ**: `route_id` (integer, **必須**): ルートID
- **レスポンス (`200 OK`)**: ルート基本データ、代表 Polyline、**`representative_elevation_profile`（代表アクティビティの `ElevationProfileResponse`、存在しない場合 `null`）**、および配下アクティビティ一覧（各行に **`weather`: `{weather_code, weather_label, temp_max_c, temp_min_c}` または `null`** を含む。日時フィールドは ISO 8601 形式 JST `+09:00` オフセット付与）を返却します。
- **`representative_elevation_profile` 選出優先順位 (`[REQ-F-V23-ELEV-004]`)**: まず当該ルートの **Medoid アクティビティ** が `status="ok"` の高低差断面を保持していれば優先採用し、保持していない場合は配下アクティビティのうち `status="ok"` を保持する **最新（`start_date` 降順）アクティビティ** を選出します（いずれも該当しない場合は `null`）。

#### **`PUT /api/routes/{route_id}`**
- **パスパラメータ**: `route_id` (integer, **必須**)
- **リクエストボディ (`JSON`)**: `{"name": "変更後のルート名"}`
- **レスポンス (`200 OK`)**: `Route`

#### **`DELETE /api/routes/{route_id}`**
- **パスパラメータ**: `route_id` (integer, **必須**)
- **概要**: 定番ルートを削除します（配下アクティビティの `route_id` は NULL に設定されます）。
- **レスポンス (`200 OK`)**: `{"status": "deleted", "id": 1}`

---

### **3.12. 画像プロキシ・静的ファイル配信・コンテンツ配信**

#### **`GET /api/images/{object_path:path}`** (`[REQ-NF-V23-SEC-004]`)
- **概要**: 非公開化された GCS 画像バケット上の画像を IAP 認証 (`Depends(get_current_user)`) 保護下でストリーム配信するプロキシエンドポイントです。パストラバーサル（`..` 等）を検証して拒否し、`Cache-Control: private, max-age=86400` を付与して返却します。バックエンドのサービス/DTO 層により `gcs://<object_path>` および旧 `https://storage.googleapis.com/<bucket>/<object_path>` 形式から `/api/images/<object_path>` へ正規化された画像 URL を受け取り配信します。
- **エラーレスポンス**:
  - `401 Unauthorized` / `403 Forbidden`: 未認証または不正パス
  - `404 Not Found`: 対象オブジェクトが存在しない場合

#### **`GET /static/uploads/{filename}`**
- **概要**: ローカル開発時にアップロードおよび最適化（700x700 Center Crop, WebP）された画像静的ファイルを配信します。

#### **`GET /static/...`**
- **概要**: 本番環境で単一コンテナ化された際の React フロントエンド成果物（HTML, JS, CSS）を静的配信します。

---

### **3.13. システム情報・バージョン API**

#### **`GET /api/system/version`**
- **概要**: システムのカレントバージョン（`settings.APP_VERSION`）を取得します。
- **レスポンス (`200 OK`)**:
  ```json
  {
    "version": "2.3.0"
  }
  ```

---

### **3.14. 横断検索サービス (Search API)**

#### **`GET /api/search`**
- **概要**: 滞在スポット（Place）および定番ルート（Route）をキーワードで横断検索します。
- **クエリパラメータ**:
  | パラメータ名 | 型 | 必須 | デフォルト | 説明 |
  | :--- | :--- | :--- | :--- | :--- |
  | `q` | `string` | 必須 | `""` | 検索キーワード |
- **レスポンス (`200 OK`)**:
  ```json
  {
    "places": [
      {
        "id": "ChIJ...",
        "name": "見山の郷",
        "category_name": "休憩スポット",
        "category_icon": "coffee",
        "address": "日本、〒568-0088 大阪府茨木市長谷１１３１",
        "visit_count": 26
      }
    ],
    "routes": [
      {
        "id": 1,
        "name": "見山の郷〜高山周回コース",
        "activity_count": 17
      }
    ]
  }
  ```

---

### **3.15. 走行ログ発着点検出 (Backfill Endpoints API)**

#### **`POST /api/strava/backfill-endpoints`** (`[REQ-F03]`, `[REQ-F-V23-UX-002]`, `[REQ-F-V23-GUARD-001]`, `[REQ-F-V23-GUARD-002]`, `[REQ-F-V23-GUARD-003]`)
- **概要**: アクティビティの `summary_polyline` から開始点および終了点を抽出し、滞在スポットおよび StayLog（`stay_type='start'|'end'`、滞在時間0秒）を生成・登録します。
- **リクエストボディ / クエリパラメータ**:
  | パラメータ名 | 型 | デフォルト | 説明 |
  | :--- | :--- | :---: | :--- |
  | `only_missing` | `boolean` | **`true`** | `stay_type IN ('start', 'end')` が欠損しているアクティビティのみ対象 |
  | `after_date` / `before_date` | `date` | `null` | 対象期間絞り込み |
  | `limit` | `integer` | **`50`** | 1回の最大処理件数（上限 **`200`**） |
  | `force_update` | `boolean` | **`false`** | 既登録の発着点を再生成するか（通常 `false`） |
  | `dry_run` | `boolean` | **`false`** | `true` 時は対象件数のみ見積り返却 |
- **レスポンス (`200 OK`)**:
  ```json
  {
    "status": "success",
    "dry_run": false,
    "processed_activities": 12,
    "created_endpoint_logs": 24
  }
  ```

---

### **3.16. 認証・ユーザー情報サービス (Auth API)**

#### **`GET /api/auth/me`** (`[REQ-F-V23-UX-001]`, `[REQ-NF-V23-SEC-003]`)
- **概要**: 現在ログイン中のユーザー情報（`Depends(get_current_user)`）および認証モードを返却します。`HamburgerMenu` の実メールアドレス表示およびログアウト挙動分岐（IAP クッキー破棄 vs ローカルバイパス通知）に使用します。
- **レスポンス (`200 OK`)**:
  ```json
  {
    "user_id": "accounts.google.com:1234567890",
    "email": "rider@example.com",
    "auth_mode": "iap"
  }
  ```

---

### **3.17. 名前付き除外拠点管理サービス (Exclusion Zones API)** (`[REQ-F-V23-EXCL-001]`, `[REQ-F-V23-EXCL-002]`)

#### **`GET /api/exclusion-zones`** (`[REQ-F-V23-EXCL-001]`, `[REQ-F-V23-EXCL-002]`)
- **概要**: 登録済みの名前付き除外拠点一覧と、各拠点の `anchor_place_id` に紐づく集約済み滞在回数（`stay_log_count`）を取得します。
- **レスポンス (`200 OK`)**:
  ```json
  [
    {
      "id": 1,
      "name": "自宅",
      "latitude": 34.8492,
      "longitude": 135.6169,
      "radius_meters": 600.0,
      "anchor_place_id": "zone_anchor_1a2b3c4d5e6f",
      "stay_log_count": 566,
      "created_at": "2026-12-17T10:00:00+09:00",
      "updated_at": "2026-12-17T10:00:00+09:00"
    }
  ]
  ```

#### **`POST /api/exclusion-zones`** (`[REQ-F-V23-EXCL-002]`)
- **概要**: 名前付き除外拠点を新規登録し、同一トランザクション内で `places` テーブルへ対応する代表スポット（`id = zone_anchor_<12hex>`, `exclude_from_analytics = true`, `exclusion_locked = true`, `category_id` = `未分類` ID）を自動作成します。
- **リクエストボディ (`JSON` / `ExclusionZoneCreate`)**:
  | フィールド名 | 型 | 必須 | 制約 / デフォルト | 説明 |
  | :--- | :--- | :---: | :--- | :--- |
  | `name` | `string` | **必須** | 1文字以上、ユニーク | 拠点名（例: `自宅`, `瑞江ルミエール`） |
  | `latitude` | `float` | **必須** | `-90.0 <= latitude <= 90.0` | 中心緯度 |
  | `longitude` | `float` | **必須** | `-180.0 <= longitude <= 180.0` | 中心経度 |
  | `radius_meters` | `float` | 任意 | 既定 `600.0` (`50.0 <= radius_meters <= 5000.0`) | 除外・集約半径（メートル） |
- **レスポンス (`201 Created`)**: `ExclusionZoneResponse`（`stay_log_count: 0` を含む）
- **エラーレスポンス**:
  - `409 Conflict`: 同一 `name` の除外拠点が既に登録されている場合
  - `422 Unprocessable Entity`: 拠点名が空、または緯度・経度・半径が許容範囲外の場合

#### **`PUT /api/exclusion-zones/{zone_id}`** (`[REQ-F-V23-EXCL-002]`)
- **概要**: 除外拠点の名称・中心座標・半径を更新します。`name` / `latitude` / `longitude` を変更した場合、連動して `anchor_place` の `name` / `latitude` / `longitude`（および既定住所 `"除外拠点: {name}"`）も同一トランザクション内で同期更新し、過去の全 `StayLog` の表示名を追従させます。
- **パスパラメータ**: `zone_id` (integer, **必須**): 除外拠点 ID
- **リクエストボディ (`JSON` / `ExclusionZoneUpdate`)**: `name`, `latitude`, `longitude`, `radius_meters`（いずれも任意・範囲制約は作成時と同一）
- **レスポンス (`200 OK`)**: `ExclusionZoneResponse`
- **エラーレスポンス**:
  - `404 Not Found`: 指定 `zone_id` が存在しない場合
  - `409 Conflict`: 更新後の `name` が他の除外拠点と重複する場合
  - `422 Unprocessable Entity`: 座標または半径が許容範囲外の場合

#### **`DELETE /api/exclusion-zones/{zone_id}`** (`[REQ-F-V23-EXCL-002]`)
- **概要**: 名前付き除外拠点を削除します。履歴保全ルールに従い、`anchor_place` に紐づく `StayLog` が **0 件** の場合は `exclusion_zone` と `anchor_place` の両方を削除し、**1 件以上** ある場合は `exclusion_zone` のみを削除して `anchor_place`（`exclude_from_analytics = true` 維持）を `places` テーブルに保持します。
- **パスパラメータ**: `zone_id` (integer, **必須**): 除外拠点 ID
- **レスポンス (`200 OK` または `204 No Content`)**:
  ```json
  {
    "status": "deleted",
    "id": 1,
    "anchor_place_deleted": true
  }
  ```
- **エラーレスポンス**:
  - `404 Not Found`: 指定 `zone_id` が存在しない場合

#### **`POST /api/exclusion-zones/apply`** (`[REQ-F-V23-EXCL-001]`, `[REQ-F-V23-EXCL-002]`, `[REQ-F-V23-GUARD-003]`, `[REQ-F-V23-GUARD-005]`)
- **概要**: 登録済み全 `exclusion_zones` の半径内にある既存 `Place`（アンカー自身を除く。複数重複時は最短距離の拠点へ割り当て）を抽出し、`StayLog.place_id` および `PlaceTag`（重複回避）を `anchor_place_id` へ付け替え、参照 `StayLog` が 0 件となった旧 `Place` をマスタから自動削除します。
- **手動ロック（`exclusion_locked`）保護仕様**: `overwrite_manual = false`（既定）時は **「手動で分析対象に固定したスポット（`exclude_from_analytics == false` かつ `exclusion_locked == true`）」のみスキップ** し、既に分析除外済みのスポット（`exclude_from_analytics == true`）は集約対象に含めます。
- **リクエストボディ (`JSON` / `ApplyExclusionZonesRequest`)**:
  | フィールド名 | 型 | 必須 | デフォルト | 説明 |
  | :--- | :--- | :---: | :---: | :--- |
  | `dry_run` | `boolean` | 任意 | **`false`** | `true` 時は DB 更新せず、対象スポット一覧・付け替え対象 `StayLog` 件数・削除予定 `Place` 件数をプレビュー返却 |
  | `overwrite_manual` | `boolean` | 任意 | **`false`** | `true` 指定時のみ「手動で分析対象に固定したスポット」も集約対象に含める |
  | `delete_merged_places` | `boolean` | 任意 | **`true`** | 集約により参照 `StayLog` が `0` 件となった旧 `Place` をマスタから自動削除するか |
- **レスポンス (`200 OK` / `ApplyExclusionZonesResponse`)**:
  ```json
  {
    "dry_run": true,
    "zone_count": 2,
    "target_place_count": 6,
    "reassigned_stay_logs_count": 663,
    "migrated_place_tags_count": 0,
    "deleted_places_count": 6,
    "skipped_locked_count": 0,
    "preview_items": [
      {
        "place_id": "ChIJ...",
        "place_name": "西之川原一丁目 地蔵尊",
        "stay_log_count": 228,
        "distance_m": 185.4,
        "target_zone_id": 1,
        "target_zone_name": "自宅",
        "will_delete": true
      }
    ]
  }
  ```

---

## **4. ドキュメント改訂履歴**

| バージョン | 改定日 | 改訂依頼番号 | 改定内容 |
| :--- | :--- | :--- | :--- |
| 1.0.0 | 2026-08-23 | - | 初版作成：全バックエンドサービス（11カテゴリ、25+ エンドポイント）のURL・パラメータ・レスポンス仕様の文書化 |
| 1.1.0 | 2026-08-30 | - | 定番ルート管理サービス (Routes API) およびカテゴリ表示順 (`sort_order`) 仕様の追加・一元化 |
| 1.1 | 2026-09-02 | 1.1.001 | Placeモデルへの `comment` 列追加および `PUT /api/stay-logs/images/{image_id}` 写真コメント更新APIの追加 |
| 1.2 | 2026-09-30 | 1.2.001 | システムバージョンAPI、横断検索API（`/api/search`）、発着点検出API（`/api/strava/backfill-endpoints`）の追加 |
| 2.1.0 | 2026-10-28 | 2.1.001 | system-dev-pipeline V2.6 準拠: 全エンドポイントへの要件ID (`[REQ-F01]`〜`[REQ-F07]`, `[REQ-NFxx]`) の完全バインド |
| 2.2.0 | 2026-12-16 | REV-2.2.001 | system-dev-pipeline V3.1.3 準拠: `/api/health?deep=true` 仕様追加（`/api/internal/health` 統合）、IAP 必須10ルーターと認証除外/別認証 (`X-AI-Token`) 明確化、本番 `DEBUG=False` 時の `/docs` 無効化明記 |
| 2.3.0 | 2026-12-17 | REV-2.3.001 | v2.3.0 統合改訂：`/api/auth/me`, `/api/images/{object_path:path}`, `/api/activities/{id}` 純粋読み取り拡張, `.../elevation-profile/fetch`, `.../weather/fetch`, `/api/activities/{id}/tags`, `/api/places/apply-exclusion-radius`, 非同期 `/api/strava/sync` (202 + `job_id`) & `/sync/{job_id}`, `/api/strava/backfill-enrichment`, `/api/strava/oauth/*`, `/api/routes/{id}` 拡張, `/api/internal/images/cleanup-orphans` 追加、画像10MB/SSRF・例外露出防止・大量更新抑止ガードレール (`F-GUARD`)・フェイルソフト仕様を反映 |
| 2.3.0 | 2026-12-17 | REV-2.3.001 (追加改訂) | 名前付き除外拠点管理サービス (`/api/exclusion-zones` CRUD および `/api/exclusion-zones/apply`) を追加、IAP 対象ルーターに `exclusion_zones` (13ルーター) を追加、`POST /api/places` および後方互換 `POST /api/places/apply-exclusion-radius` の `exclusion_zones` 参照仕様へ更新 |
