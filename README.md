# 🚲 bicycle-log

> **サイクリング・ポタリングのアクティビティデータと立ち寄りスポット（カフェ・道の駅・公園など）の滞在記録を自動抽出し、高低差断面（地図ルート連動）・当日気象・走行軌跡ヒートマップ・定番ルートと共に可視化・一元管理する Web / PWA プラットフォーム（現行バージョン: v2.3.0）**

[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18-61DAFB?style=flat-square&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.0-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-3.3-38B2AC?style=flat-square&logo=tailwind-css&logoColor=white)](https://tailwindcss.com/)
[![Leaflet](https://img.shields.io/badge/Leaflet-1.9-199900?style=flat-square&logo=leaflet&logoColor=white)](https://leafletjs.com/)
[![SQLite](https://img.shields.io/badge/SQLite-3_WAL-003B57?style=flat-square&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Litestream](https://img.shields.io/badge/Litestream-GCS_Replication-4285F4?style=flat-square)](https://litestream.io/)
[![Google Cloud Run](https://img.shields.io/badge/Google_Cloud_Run-IAP_Secured-4285F4?style=flat-square&logo=google-cloud&logoColor=white)](https://cloud.google.com/run)

---

## 📖 概要

**bicycle-log**（v2.3.0）は、個人の自転車走行ログ（ライド記録）と、走行中に立ち寄ったスポット（カフェ、レストラン、道の駅、観光名所など）の滞在情報を Strava API、Google Places API、Open-Meteo API と連携して自動抽出・補完し、地図やグラフで直感的に一元管理・可視化するパーソナル・サイクリング・ログ管理システムです。

v2.3.0 では、**勾配4色表示の高低差断面グラフ（地図ルート位置クリック同期対応）**、**Open-Meteo 当日気象情報カード**、**名前付き除外拠点管理・一括スポット集約＆分析除外トグル**、**Strava OAuth アプリ内再連携＆同期ガードレール二層 UI（`dry_run` 事前見積り・非同期進捗バー）**、**常設トップナビ・PWA 対応・現在地周辺検索・非公開 GCS 画像プロキシ・Leaflet XSS 防御** を統合しています。

---

## 🌟 主な機能

### 1. 🚴 Strava 連携・非同期同期 & 滞在自動検知 (Stop Detection)
- **手動・非同期同期ジョブ (`sync_jobs`) & 同期ガードレール二層 UI**:
  - ダッシュボード (`QuickSyncWidget`) および一覧画面共通の同期モーダルから実行（`POST /api/strava/sync` で `202 Accepted` + `job_id` を返却し、進捗バーでリアルタイム進捗を表示）。
  - 「前回同期以降 (`latest`)」「直近7日」「直近30日」「期間指定（任意日付ピッカー）」「全期間 (`all`)」の 5 モードと折りたたみ「詳細オプション」を備え、`mode="all"` 等の大量処理時は `dry_run=true` 事前見積り → `ConfirmDialog` 二段階確認を実施。
  - `mode="latest"`・チャンク件数上限・付帯処理個別選択フラグ・`429` バックオフ＆1アクティビティ単位コミットにより安全な差分同期と途中再開を実現。
- **Strava OAuth2 アプリ内再連携**: 設定画面（`/master?tab=settings`）から Strava 認可フローを起動し、リフレッシュトークンを `oauth_tokens` テーブルへ Fernet 暗号化して永続化。
- **時空間クラスタリングによる滞在検知 & 発着点記録**:
  - Strava Streams API（`latlng`, `time`, `moving`, `distance`, `altitude`, `grade_smooth`）を解析し、半径 50m 以内に **15分（900秒）以上** 留まった区間を滞在スポットとして自動抽出。
  - 走行開始・終了地点を `stay_type`（`'start' | 'end' | 'stop'`）として自動記録し、過去データ向けの一括補完（`backfill-endpoints` / `backfill-enrichment`）を提供。
- **名前付き除外拠点最優先集約 & 多層キャッシュ**:
  - 滞在・発着点登録時は登録済み `exclusion_zones` の半径内判定を最優先し、該当時は Google Places API を呼ばずに代表スポットへ自動集約。
  - 範囲外のみ L1 メモリ → SQLite `places`（SQL BBox + 半径 50m）→ L2 `api_cache`（TTL 30日）→ Google Places API (Nearby Search) の多層キャッシュで API コストとレイテンシを最小化。

### 2. ⛰️ 高低差断面グラフ & 当日の気象情報 (v2.3.0)
- **勾配4色 高低差断面グラフ (`ElevationProfileChart`) ＆ 地図ルート位置クリック同期**:
  - 動的距離ステップにより最大 250 点へリサンプリング・勾配平滑化した標高プロファイル（`activity_elevation_profiles`）を、O(1) メモ化キャッシュを備えた軽量カスタム SVG で描画。
  - 勾配半開区間 4 色（青 `<5%` / 黄 `5–10%` / 赤 `10–15%` / 紫 `>=15%`）表示、最低/最高標高・最大勾配サマリー、ホバー/タップツールチップを実装。
  - **グラフ上の任意地点をクリックすると、詳細地図（`ItemDetailMap`）上の対応ルート座標にハイライトマーカー＆ツールチップが同期表示**され、画面外座標への自動パンおよび選択解除に対応。定番ルート詳細モーダル（`RouteDetailModal`）でも代表アクティビティの断面図を再利用表示。
- **Open-Meteo 当日の気象情報カード (`ActivityWeatherCard`)**:
  - API キー不要の Open-Meteo（5日前以前は Archive API、直近5日以内/欠損時は Forecast API `past_days=7`）からコース中間点・乗車時間帯の気象を集計（WMO 天気ラベル・最高/最低気温・最高/最低湿度・最大/最小風速＆風向）し、`activity_weather` へ永続化。
  - タイムアウトや通信エラー時も詳細画面・同期を止めないフェイルソフト設計＋手動再取得ボタンを備え、`RouteDetailModal` 配下の各ライド行にも天気・気温サマリーバッジを表示。
  - `GET /api/activities/{id}` は純粋読み取りとし、未取得時はオンデマンド取得 API と `no_data` ネガティブキャッシュで無限リトライを防止。

### 3. 🗺️ 滞在記録マップ・現在地周辺検索 & 除外拠点管理
- **インタラクティブ Leaflet マップ & XSS 防御**:
  - Leaflet + `leaflet.markercluster` によるマーカークラスタリング、環境変数外出しタイル設定（`VITE_MAP_TILE_*`）、`document.createElement` + `textContent` ベースの DOM 安全ポップアップ（`leafletPopup.ts`）による XSS 根絶、アンマウント時 `map.remove()` クリーンアップを徹底。
- **現在地周辺の過去スポット検索**: ダッシュボードの「現在地周辺を探す」から Geolocation API を用いて周辺スポットを距離順に表示（`GET /api/places/search-nearby`）。
- **名前付き除外拠点管理・一括集約 & 分析除外トグル**:
  - `/master?tab=settings` で複数の名前付き除外拠点（拠点名・中心座標・半径 50〜5000m、既存スポット座標引用補助）を管理し、`dry_run=true` プレビュー確認後に旧近隣スポットの `StayLog` / `PlaceTag` 付け替え＆自動削除を実行可能。
  - 個別スポット詳細モーダルの「分析から除外」手動トグル（`exclusion_locked` 保護）および一覧画面（`/items`）の「分析除外」バッジにより、統計・ランキング・ヒートマップ表示対象を柔軟に制御。
- **インライン編集・タグ管理・非公開 GCS 画像プロキシ**:
  - アクティビティ詳細へのタグ付与 UI と一覧での `tag_id` 絞り込み、スポット名・コメント・写真キャプションのインライン編集。
  - 写真アップロード（10MB チャンク上限・展開爆弾対策・SSRF 検証）は 700×700px Center Crop & WebP (品質 80%) 圧縮後に非公開 GCS バケット（`gcs://` キー保存）へ格納し、IAP 保護プロキシ（`GET /api/images/{object_path}`）経由で安全配信。削除時は DB コミット後に実ファイルを連動削除（孤立画像掃除 API 完備）。

### 4. 🔥 走行軌跡ヒートマップ & 定番ルート自動検知 (Medoid)
- **ヒートマップ描画**: 全アクティビティの Polyline を地図上に重ね合わせて描画。グレースケール表示（デフォルト有効）、全画面拡大時 `invalidateSize()` 追従、横断検索からの `/analytics?routeId=<id>` 直遷移に対応。
- **Medoid 基準定番ルートクラスタリング**: 球面距離（Haversine）類似度 70% 以上＋連結成分内 Medoid 分離により Chaining Effect を抑制。既定増分検出（`scope="incremental"`）、カスタム名称・手動紐付け保護（`preserve_custom_names` / `preserve_manual_links`）、全件再構築時の `dry_run` 二段階確認を実装。

### 5. 📊 ダッシュボード & 走行データ可視化
- **主要サマリー & 滞在スポットランキング**: 総走行距離、総上昇量、総移動時間、総ライド回数、消費カロリーの 5 大カードと、分析除外フラグ反映済みの訪問回数ランキング上位 10 件を表示。
- **多角的メトリクス分析**: 所有バイク別・タイムレンジ別（年間 / 月間 / 週間）の横棒カプセル型プログレスバーで推移を可視化。

### 6. 🎨 モダン UI/UX・常設ナビ・PWA 対応
- **常設トップナビ & 認証連携**: デスクトップ幅（`md:` 以上）での主要 4 画面常設ナビ、`GET /api/auth/me` による実ユーザー表示＆ IAP ログアウト連携（`/_gcp_iap/clear_login_cookie`）。
- **共通 Toast & ConfirmDialog**: `window.alert` / `window.confirm` / `window.location.reload()` を全廃し、Toast 通知・非同期 `ConfirmDialog`・`refetch()` による SPA 更新へ統一。
- **PWA 対応 (`vite-plugin-pwa`)**: Web App Manifest と Service Worker によりホーム画面追加および App Shell・直近読み取り API レスポンスのオフライン閲覧に対応。
- **3 モードテーマ & グランドデザイン**: `Light` / `Dark` / `System (OS設定連動)` 切替、4px / 8px グリッド、WCAG 2.1 AA コントラスト準拠。

---

## 🏗️ システム構成 (Architecture)

本システムは、ローカル Docker 環境での迅速な反復開発と、Google Cloud Run 上での低コスト・高信頼・堅牢な本番運用を両立する **Profile A + `+trait:local-api`** 構成を採用しています。

```mermaid
flowchart TB
    subgraph Client ["Client Layer"]
        Browser["Web Browser / PWA (PC / Mobile)"]
    end

    subgraph GCP ["Google Cloud Platform (Production)"]
        IAP["Identity-Aware Proxy (IAP)\nGoogle アカウント認証"]

        subgraph CloudRun ["Cloud Run Container (max-instances=1)"]
            Frontend["Frontend Static\n(React / Vite / PWA Build)"]
            FastAPI["Backend API\n(FastAPI / Python 3.11)"]
            SQLite[("SQLite 3 (WAL)\n/app/data/app.db\n+ Alembic Migrations")]
            Litestream["Litestream Sidecar Process"]
        end

        GCS_Bucket[("GCS Bucket\n・Litestream WAL Backup\n・Private WebP Images")]
        SecretManager["Secret Manager\nAPIキー・トークン一元管理"]
    end

    subgraph External ["External Services"]
        Strava["Strava API v3\n(Activities, Streams, OAuth)"]
        Places["Google Places API\n(Nearby Search)"]
        OpenMeteo["Open-Meteo API\n(Archive / Forecast Weather)"]
    end

    Browser -->|"HTTPS Request"| IAP
    IAP -->|"JWT & User Email Header"| CloudRun
    Frontend <-->|"REST API / IAP Image Proxy"| FastAPI
    FastAPI <-->|"SQLAlchemy ORM"| SQLite
    SQLite -.->|"WAL Replication"| Litestream
    Litestream -->|"Realtime Backup"| GCS_Bucket
    FastAPI -->|"Private Image Upload & Proxy Read"| GCS_Bucket
    FastAPI -->|"Async Sync & OAuth"| Strava
    FastAPI -->|"Nearby Search (Fallback)"| Places
    FastAPI -->|"Weather Fetch (Fail-Soft)"| OpenMeteo
    SecretManager -.->|"Inject Env"| CloudRun
```

### アーキテクチャの特長
1. **SQLite 3 (WAL) + Litestream + Alembic による高信頼・低コスト運用**:
   - SQLite 3 (WAL モード) を単一ファイルで運用し、Litestream が GCS バケットへ秒単位で WAL レプリケーションを実行（Cloud Run は `max-instances=1` 制限、リストア失敗時は `exit 1` の split-brain 防止ガードを装備）。
   - スキーマ変更は Alembic マイグレーション（`0004_add_exclusion_zones` まで適用）で一元管理し、`entrypoint.sh` での単一実行（`SKIP_LIFESPAN_MIGRATION=true`）、Smart Database URL & Path Resolver、FastAPI `lifespan` 初期 DB 疎通検証および `GET /api/health?deep=true` を標準配備。
   - DB ファイルサイズ `> 500 MB`・同時書き込みユーザー `> 1`・ロック競合週 1 回以上のいずれかに達した時点で PostgreSQL (Profile B) へ移行する定量基準を規定。
2. **非公開 GCS 画像プロキシ & 多層セキュリティ強化**:
   - GCS 画像バケットのインターネット公開を廃止し、DB へ `gcs://` キーを保存した上で IAP 認証付きプロキシ `GET /api/images/{object_path}` から安全に配信。
   - 前段 IAP + バックエンド `core/auth.py` による JWT ES256 署名・`audience`・`iss` 厳格検証（`DEBUG=False` 時エラー文言固定化・Swagger UI 無効化・CORS 制限）、10MB チャンク/展開爆弾/SSRF 防御、Fernet (`TOKEN_ENCRYPTION_KEY`) による OAuth トークン暗号化、Leaflet DOM 安全ポップアップを実装。
3. **外部 API 保護・多層キャッシュ・大量更新抑止ガードレール**:
   - 名前付き除外拠点（`exclusion_zones`）の最優先判定と L1 メモリ / DB `places` / L2 `api_cache`（30日 TTL）により Google Places API 重複課金を抑止。
   - 一括処理 API の最小スコープ既定値・チャンク上限・`dry_run=true` 見積り＆二段階確認、`GET /api/activities/{id}` 純粋読み取り原則、および `no_data` ネガティブキャッシュを徹底。
4. **AI駆動・構造化 JSON ロギング**:
   - Twelve-Factor App 準拠で標準出力へ JSON 構造化ログ（JST 統一、UUIDv4 `log_id` 付与）を出力し、動的ログレベル切替 API（`X-AI-Token` 保護）を具備。

---

## 💻 技術スタック (Tech Stack)

| レイヤ | 技術 / ライブラリ | 用途 / 備考 |
| :--- | :--- | :--- |
| **Frontend** | React 18, TypeScript 5 | SPA（シングルページアプリケーション）UI 実装 |
| | Vite 4, `vite-plugin-pwa` | 高速ビルド、開発サーバー、PWA Manifest / Service Worker 生成 |
| | Tailwind CSS 3 | ユーティリティファースト CSS（明暗ペア・4px/8px グリッド） |
| | Lucide React | アイコンセット |
| | Leaflet 1.9, `leaflet.markercluster` | 地図描画、クラスタリング、高低差位置同期マーカー、DOM安全ポップアップ |
| | MSW 2, `openapi-typescript` | Contract-First モックアダプター、OpenAPI からの TypeScript 型自動生成 |
| **Backend** | Python 3.11+ | バックエンドランタイム |
| | FastAPI | 高速非同期 RESTful Web API フレームワーク |
| | SQLModel / SQLAlchemy | ORM / データベースモデリング（`selectinload`・SQL 集約対応） |
| | Alembic | スキーママイグレーション・インデックス・バックフィル管理 |
| | Pydantic Settings | 型安全な環境変数・本番起動時 Fail-Fast 検証 |
| | Pillow / Pillow-Heif | 画像最適化（WebP 80% 変換、Center Crop 700×700、展開爆弾保護） |
| | HTTPX | 外部 API（Strava, Google Places, Open-Meteo）非同期 HTTP クライアント |
| | PyJWT[crypto] / google-auth / cryptography | IAP JWT ES256 署名検証、OAuth トークン Fernet 暗号化 |
| **Database** | SQLite 3 (WAL) | 軽量組み込みリレーショナルデータベース |
| | Litestream | SQLite WAL ログの GCS リアルタイムレプリケーション |
| **External APIs** | Strava API v3 | アクティビティ・拡張 Streams 取得、OAuth 2.0 連携 |
| | Google Places API | Nearby Search によるスポット名称・カテゴリ補完 |
| | Open-Meteo API | Archive / Forecast による乗車時間帯気象取得（APIキー不要） |
| **Infrastructure** | Google Cloud Run | サーバーレス単一統合コンテナ実行環境 (`max-instances=1`) |
| | Identity-Aware Proxy (IAP) | Google アカウントによる認証・認可ゲートウェイ |
| | Google Cloud Storage (GCS) | 非公開画像アセット保管（IAPプロキシ配信）および Litestream バックアップ保管 |
| | Google Secret Manager | 本番 API キー・暗号鍵・シークレットの安全な一元注入 |
| | Docker / Docker Compose | 開発環境および本番マルチステージビルド（非特権 `appuser` 実行） |

---

## 📁 ディレクトリ構造

```text
bicycle-log/
├── .env                    # ローカル環境変数定義ファイル (非公開)
├── .env.example            # 環境変数テンプレート
├── AGENTS.md               # プロジェクト固有開発規約
├── CHANGELOG.md            # バージョン別変更履歴
├── docker-compose.yml      # ローカル開発用 Docker Compose 設定
├── Dockerfile              # ローカル・共通コンテナビルド定義
├── Dockerfile.prod         # 本番 Cloud Run 用マルチステージビルド定義
├── entrypoint.sh           # コンテナ起動用スクリプト (Litestream / Alembic 単一実行)
├── litestream.yml          # Litestream バックアップ設定
│
├── backend/                # バックエンド (FastAPI) ソースコード
│   ├── alembic/            # Alembic マイグレーション (0004_add_exclusion_zones 等)
│   ├── app/
│   │   ├── core/           # 設定 (config), DB解決 (database), 認証 (auth), キャッシュ, ロガー
│   │   ├── models/         # SQLModel データベースモデル定義
│   │   ├── routers/        # REST API ルーター (activities, exclusion_zones, images, strava 等)
│   │   ├── schemas/        # Pydantic 入出力 DTO スキーマ
│   │   └── services/       # 滞在検知, 高低差/気象, 除外拠点集約, ルート検出, 画像処理等
│   ├── tests/              # バックエンド単体・結合・契約テスト
│   └── requirements.txt    # Python 依存ライブラリ
│
├── frontend/               # フロントエンド (React + TypeScript + PWA) ソースコード
│   ├── src/
│   │   ├── components/     # 再利用可能 UI (ElevationProfileChart, ConfirmDialog, Map 等)
│   │   ├── config/         # 地図タイル設定 (mapConfig.ts) 等
│   │   ├── contexts/       # 共通状態コンテキスト (ToastContext)
│   │   ├── hooks/          # データ取得・操作カスタムフック
│   │   ├── mocks/          # MSW モックハンドラー・フィクスチャ
│   │   ├── pages/          # 画面コンポーネント (Dashboard, Items, ItemDetail, Master, Analytics)
│   │   ├── services/       # バックエンド API 通信クライアント
│   │   ├── types/          # TypeScript 型定義 (OpenAPI 自動生成含む)
│   │   └── utils/          # 幾何計算 (elevationChart, polyline), DOM安全Popup 等
│   ├── package.json
│   ├── tailwind.config.js
│   └── vite.config.ts      # Vite + VitePWA 設定
│
├── docs/                   # システム仕様書・設計ドキュメント群
│   ├── 設計書/Current/     # 現行バージョン (v2.3.0) の正本設計書群
│   ├── plans/              # 改訂計画・テスト計画・RTM
│   └── reports/            # レビュー結果報告書
│
├── tests/                  # Golden Fixtures・E2E 検証リソース
└── scripts/                # 状態台帳・Hard Gate・RTM 検証・GCS 初期化 (init_gcs_replica.sh)
```

---

## 🚀 クイックスタート (ローカル開発環境)

### 1. 前提条件
- Docker および Docker Compose がインストールされていること。
- Node.js (v18+) および Python (3.11+) （ローカルで直接スクリプトやテストを実行する場合）。

### 2. 環境変数の準備
リポジトリ直下の `.env.example` を参考に `.env` ファイルを作成し、必要な設定・API キーを設定します。

```env
# Application Core Settings
APP_VERSION=2.3.0
TZ=Asia/Tokyo
LOG_LEVEL=DEBUG
ENV=development
DEBUG=true
ALLOW_LOCAL_AUTH_BYPASS=true

# Mock Control (開発時モック有効、本番リリース時 false)
VITE_ENABLE_MOCK=true

# Database & Storage (Profile A / SQLite WAL)
DATABASE_URL=sqlite:///./data/app.db
SQL_ECHO=false

# Internal AI / Monitoring & IAP Auth
INTERNAL_AI_TOKEN=your_secure_ai_token
IAP_AUDIENCE=your_iap_audience

# External API Keys & Credentials
STRAVA_CLIENT_ID="your_strava_client_id"
STRAVA_CLIENT_SECRET="your_strava_client_secret"
STRAVA_REFRESH_TOKEN="your_strava_refresh_token"
GOOGLE_PLACES_API_KEY="your_google_places_api_key"

# Cloud Storage / Litestream Backup
GCS_BUCKET_NAME_IMAGES="your-bucket-images"
GCS_LITESTREAM_BACKUP_BUCKET="your-bucket-litestream"

# v2.3.0 Frontend & Map Tile Settings
VITE_APP_VERSION=2.3.0
VITE_MAP_TILE_URL=https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png
VITE_MAP_TILE_ATTRIBUTION=&copy; OpenStreetMap contributors
VITE_MAP_TILE_MAX_ZOOM=19

# v2.3.0 Strava OAuth & Token Encryption
STRAVA_OAUTH_REDIRECT_URI=http://localhost:8000/api/strava/oauth/callback
TOKEN_ENCRYPTION_KEY=
```

> ※ `TOKEN_ENCRYPTION_KEY` は本番環境（`ENV=production` かつ `DEBUG=false`）では設定必須です。開発/CI 環境で未設定時は `INTERNAL_AI_TOKEN` から安全に SHA-256 導出されます。

### 3. Docker コンテナの起動
Docker Compose を使用して、バックエンドとフロントエンドを起動します（初回起動時に Alembic マイグレーションが自動適用されます）。

```bash
docker compose up -d --build
```

### 4. 動作確認
- **フロントエンド UI**: [http://localhost:3000](http://localhost:3000)
- **バックエンド API ドキュメント (Swagger UI)**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **API ヘルスチェック**: [http://localhost:8000/api/health?deep=true](http://localhost:8000/api/health?deep=true)

### 5. フロントエンド静的ファイルのビルド（コンテナ反映時）
コード変更をバックエンド単一コンテナや静的ファイル提供へ反映する際は、以下のビルド手順を実施します。

```bash
cd frontend
npm run build
cp -r dist/* ../backend/static/
```

---

## 📚 ドキュメント一覧

詳細な仕様および設計については、`docs/設計書/Current/` 配下の各ドキュメントを参照してください。

- [要件定義書](docs/設計書/Current/要件定義書.md): システムの全体目的、機能要件（v2.3.0 改訂要件含む）、非機能要件
- [技術要件定義書](docs/設計書/Current/技術要件定義書.md): 技術スタック、外部連携仕様（Strava / Google Places / Open-Meteo / GCS 非公開プロキシ）、セキュリティ方針
- [画面仕様書](docs/設計書/Current/画面仕様書.md): 各画面のレイアウト、コンポーネント構成、インタラクション 4 列契約
- [バックエンドAPI仕様書](docs/設計書/Current/バックエンドAPI仕様書.md): RESTful API エンドポイント、リクエスト/レスポンス仕様
- [テーブルスキーマ定義書](docs/設計書/Current/テーブルスキーマ定義書.md): SQLite テーブル定義（`exclusion_zones` 等）、リレーション、インデックス、Alembic 方針
- [ビジネスロジック仕様書](docs/設計書/Current/ビジネスロジック仕様書.md): 滞在検知・除外拠点優先集約アルゴリズム、高低差/気象計算、定番ルート Medoid 判定ロジック
- [本番適用作業手順書](docs/設計書/Current/本番適用作業手順書.md): Google Cloud Run / IAP / Secret Manager / Litestream 本番デプロイ手順

---

## 🔒 ライセンス・運用ルール

- 本システムは個人用途向けのプライベートプロジェクトです。
- システムの改訂および保守運用については、AI駆動システム開発プロセス標準規約 (System Dev Pipeline Rule V3.1.4 / Core Profile A + `+trait:local-api`) に規定された改訂ライフサイクル（`REV-1`〜`REV-6`・Single Writer 台帳管理・Shift-Left Hard Gate）に準拠します。変更履歴は [CHANGELOG.md](./CHANGELOG.md) を参照してください。
