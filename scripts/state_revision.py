#!/usr/bin/env python3
"""state_revision.py - Revision Lifecycle (start-revision, complete-revision, Invariants Gate)."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from state_core import METRICS_JSON_PATH, load_state, now_iso, save_and_render


def _load_overlay_rules() -> str:
    candidates = [
        Path.home() / ".gemini" / "config" / "rules" / "LOCAL_FEEDBACK_RULES.md",
        Path.home() / ".gemini" / "knowledge-hub" / "overlay" / "LOCAL_FEEDBACK_RULES.md",
    ]
    for p in candidates:
        if p.is_file():
            try:
                txt = p.read_text(encoding="utf-8").strip()
                if txt:
                    return txt
            except Exception:
                pass
    return "（現在適用中の追加ローカルオーバーレイ規約はありません）"


def scaffold_revision_plan(rid: str, title: str):
    """start-revision 実行時に REV-1〜REV-6 準拠の計画スケルトンを自動生成する"""
    plans_dir = Path(f"docs/plans/{rid}改訂計画")
    plans_dir.mkdir(parents=True, exist_ok=True)
    overlay_rules_text = _load_overlay_rules()

    plan_file = plans_dir / "00_改訂基本計画書.md"
    if not plan_file.exists():
        plan_content = f"""# 改訂基本計画書: [{rid}] {title}

- **改訂依頼番号**: {rid}
- **改訂タイトル**: {title}
- **起票日時**: {now_iso()}
- **ステータス**: 計画策定中 (REV-1)

---

## 1. 改訂概要および目的
- 対象改訂の目的、スコープ、背景を簡潔に記載してください。

---

## 2. 標準改訂フェーズ (REV-1〜REV-6) チェックリスト

- [ ] **REV-1: 要件・設計・契約フィクスチャ精査 (Planning, Design & Contracts)**
  - [ ] 差分要件定義書起草・精査 (`[REQ-Fxx]`, `[REQ-NFxx]`)
  - [ ] 差分基本設計書起草（技術・スキーマ・ロジック・画面仕様書）
  - [ ] Executable Golden Fixtures (`tests/fixtures/golden/`) 配置
  - [ ] 基本設計レビュー (`dev-review-arch` / `traceability_checker.py --mode design`) PASS
- [ ] **REV-2: 実装・静的検証・Stage 1 スモーク (Implementation, Hard Gate & Smoke)**
  - [ ] バックエンド/フロントエンド差分実装（行数制限 2段階緩衝帯 250/350, 400/550 遵守、空実装排除）
  - [ ] OpenAPI型同期 (Contract-First MSW)
  - [ ] Stage 1 インプロセス実I/O・物理ファイル生成＆パーサー検証
  - [ ] コミット前 Hard Gate (`python3 scripts/harness_guard.py --all`) PASS
- [ ] **REV-3: 自動テスト・実結合E2E・Stage 2 Live Probe 検証 (Automated E2E & Live Probe)**
  - [ ] シナリオテスト拡充（異常系比率20%以上、3階層深層アサーション、トートロジー排除）
  - [ ] Stage 3 前提モックOFF (`VITE_ENABLE_MOCK=false`) 実データ一気通貫E2E検証
  - [ ] ブラウザ感覚センサー検証（コンソールエラー0件、WCAG AA 4.5:1）
  - [ ] `traceability_checker.py --mode full` PASS & `qa_runtime_evidence.json` 出力
  - [ ] Stage 2 Live Probe 検証 (`python3 scripts/state_manager.py verify-review-readiness`) PASS
- [ ] **REV-4: 開発サーバー起動・ユーザー実機レビュー・改修 (User Live Review & Refinement)**
  - [ ] 実結合モード開発サーバー起動・ユーザー実機テストレビュー・承認 (`record-approval --phase REV_4`)
- [ ] **REV-5: 本番総合監査・成果物ビルド (System Review & Production Build)**
  - [ ] コード品質 (`dev-review-code`) CLEAN / システム総合 (`dev-review-system`) RELEASE APPROVED / 本番成果物ビルド
- [ ] **REV-6: メトリクス・知見昇格・リリース (Metrics, Evolution & Closure)**
  - [ ] (Profile A) Cloud Run 本番デプロイ時 --no-allow-unauthenticated --quiet 厳守 & get-iam-policy で allUsers 非付与確認
  - [ ] 定量メトリクス集計 (`metrics_collector.py --all --sync-state`) / 知見昇格 / `complete-revision` PASS
  - [ ] GitHub push 前に `README.md` および `CHANGELOG.md` を最新バージョン・改訂内容へ更新

---

## 3. 適用必須ガードレール一覧 (起草時点 Overlay スナップショット)

```markdown
{overlay_rules_text}
```
"""
        plan_file.write_text(plan_content, encoding="utf-8")
        print(f"📄 改訂計画スケルトンを自動生成しました: {plan_file}")

    step_templates = [
        ("REV-1_要件・設計・契約フィクスチャ精査手順書.md", "REV-1: 要件定義・基本設計・Golden Fixture・RTM設計カバレッジ検証の手順"),
        ("REV-2_実装・静的検証・Stage1スモーク手順書.md", "REV-2: 実装・2段階行数制限・harness_guard・Stage 1実I/Oスモーク検証の手順"),
        ("REV-3_テスト・実結合E2E・Stage2LiveProbe検証手順書.md", "REV-3: シナリオテスト・モックOFF実結合E2E・感覚センサー・Stage 2 Live Probe検証の手順"),
        ("REV-4_開発サーバー起動・ユーザー実機レビュー・改修手順書.md", "REV-4: 開発サーバー起動・ユーザー実機テストレビュー・対話的改修の手順"),
        ("REV-5_本番総合監査・成果物ビルド手順書.md", "REV-5: コード/システム総合レビュー合格および本番バイナリ/成果物ビルドの手順"),
        ("REV-6_メトリクス・知見昇格・リリース手順書.md", "REV-6: メトリクス集計・知見昇格・Invariants検証・リリースの手順"),
    ]
    for filename, step_desc in step_templates:
        step_p = plans_dir / filename
        if not step_p.exists():
            step_p.write_text(f"# {step_desc}\n\n- 改訂依頼番号: {rid}\n- ステータス: 準備中\n", encoding="utf-8")


def validate_revision_closure_invariants(state: dict):
    """改訂クローズ時の前提条件を決定論的に機械検証する (Invariants Hard Gate)"""
    violations: list[str] = []
    profile = state.get("project_metadata", {}).get("deployment_profile", "")

    if "Profile D" in profile or Path("src-tauri").is_dir():
        has_artifact = any(
            f.is_file() and not f.name.endswith((".d", ".rlib", ".rmeta"))
            for bdir in (Path("src-tauri/target/release/bundle"), Path("src-tauri/target/release"))
            if bdir.is_dir()
            for f in bdir.rglob("*")
        )
        if not has_artifact:
            violations.append("[INV-REL-01] Profile D 本番アプリ成果物が未ビルドです (npm run tauri build)。")
    elif "Profile A" in profile:
        if not any(Path(p).exists() for p in ("Dockerfile", "Dockerfile.prod", "docker-compose.yml")):
            violations.append("[INV-REL-01] Profile A 本番コンテナ構成ファイルが存在しません。")

    if not METRICS_JSON_PATH.exists():
        violations.append("[INV-MET-01] 定量メトリクス集計ファイル (metrics/development-metrics-summary.json) が存在しません。")
    else:
        try:
            m_data = json.loads(METRICS_JSON_PATH.read_text(encoding="utf-8"))
            summary = m_data.get("summary", m_data)
            if summary.get("total_score", summary.get("total_health_score")) is None:
                violations.append("[INV-MET-02] メトリクス集計JSONに total_score が算出されていません。")
        except Exception as e:
            violations.append(f"[INV-MET-03] メトリクス集計JSONの構文解析に失敗しました: {e}")

    promo_file = Path("TEMPLATE_PROMOTIONS.md")
    if promo_file.exists():
        content = promo_file.read_text(encoding="utf-8")
        if "[ ] 承認待ち" in content or "INBOX_PENDING" in content:
            violations.append("[INV-HUB-01] TEMPLATE_PROMOTIONS.md に未承認・未処理の昇格知見原票が残存しています。")

    rev_4 = state.get("revisions", {}).get("rev_phases", {}).get("REV_4", {})
    if not rev_4.get("approved"):
        violations.append("[INV-REV-04] REV-4 ユーザー実機レビューの承認が記録されていません。")

    qa_evidence_path = Path("metrics/qa_runtime_evidence.json")
    if qa_evidence_path.is_file():
        try:
            qa_data = json.loads(qa_evidence_path.read_text(encoding="utf-8"))
            if not qa_data.get("mock_mode_disabled"):
                violations.append("[INV-QA-01] metrics/qa_runtime_evidence.json で mock_mode_disabled が true になっていません。")
            if qa_data.get("overall_status") != "PASS":
                violations.append(f"[INV-QA-01] overall_status が PASS ではありません (現状: {qa_data.get('overall_status')})。")
            cur_rid = state.get("revisions", {}).get("active_revision_id")
            ev_rid = qa_data.get("active_revision_id")
            if cur_rid and ev_rid and cur_rid != ev_rid:
                violations.append(f"[INV-QA-01] active_revision_id ({ev_rid}) が現在の改訂ID ({cur_rid}) と一致しません。")
            stored_cs = qa_data.get("sha256_checksum") or qa_data.get("evidence_checksum")
            payload = {k: v for k, v in qa_data.items() if k not in ("sha256_checksum", "evidence_checksum")}
            calc_cs = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            if not stored_cs or stored_cs != calc_cs:
                violations.append("[INV-QA-01] metrics/qa_runtime_evidence.json のSHA-256署名チェックサム検証に失敗しました。")
        except Exception as e:
            violations.append(f"[INV-QA-01] metrics/qa_runtime_evidence.json の解析に失敗しました: {e}")
    else:
        violations.append("[INV-QA-01] 実結合QA実行証跡 (metrics/qa_runtime_evidence.json) が存在しません。")

    if violations:
        print("❌ [HARD GATE BLOCKED] 改訂完了前提条件 (Invariants) 違反を検出しました:", file=sys.stderr)
        for v in violations:
            print(f"  • {v}", file=sys.stderr)
        sys.exit(1)


def cmd_start_revision(args):
    state = load_state()
    state.setdefault("project_metadata", {})["session_mode"] = "DEV_PIPELINE"
    rev = state.setdefault("revisions", {})
    rev["current_revision_status"] = "ACTIVE"
    rev["active_revision_id"] = args.id
    rev["rev_phases"] = {
        "REV_1": {"title": "要件・設計・契約フィクスチャ精査", "status": "IN_PROGRESS"},
        "REV_2": {"title": "実装・静的検証・Stage 1 スモーク", "status": "PENDING"},
        "REV_3": {"title": "自動テスト・実結合E2E・Stage 2 Live Probe 検証", "status": "PENDING"},
        "REV_4": {"title": "開発サーバー起動・ユーザー実機レビュー・改修", "status": "PENDING", "approved": False, "approved_at": None, "approver": None},
        "REV_5": {"title": "本番総合監査・成果物ビルド", "status": "PENDING"},
        "REV_6": {"title": "メトリクス・知見昇格・リリース", "status": "PENDING"},
    }
    branch_name = f"revision/{args.id}"
    try:
        subprocess.run(["git", "checkout", "-b", branch_name], check=False)
        state["project_metadata"]["current_branch"] = branch_name
    except Exception:
        pass
    print(f"🚀 改訂起票: [{args.id}] {args.title} (Branch: {branch_name}, SessionMode: DEV_PIPELINE)")
    scaffold_revision_plan(args.id, args.title)
    save_and_render(state)


def cmd_complete_revision(args):
    state = load_state()
    if not getattr(args, "skip_invariants_check", False):
        validate_revision_closure_invariants(state)
    rev = state.setdefault("revisions", {})
    rid = args.id or rev.get("active_revision_id")
    target_version = args.version or state.get("project_metadata", {}).get("app_version", "1.0.0")
    if args.version:
        state["project_metadata"]["app_version"] = args.version
    turn = getattr(args, "turn", "1") or "1"
    author = getattr(args, "author", "conductor") or "conductor"
    rev.setdefault("history", []).append({
        "id": rid, "title": args.title or "機能改訂", "version": target_version,
        "turn": turn, "author": author, "status": "COMPLETED",
        "started_at": state.get("project_metadata", {}).get("updated_at", ""),
        "completed_at": now_iso(),
        "branch": state.get("project_metadata", {}).get("current_branch", "main"),
    })
    rev["current_revision_status"] = "IDLE"
    rev["active_revision_id"] = None
    save_and_render(state, author=author)
    print(f"✅ 改訂完了: [{rid}] {args.title or '機能改訂'} (Version: {state.get('project_metadata', {}).get('app_version', '')})")
