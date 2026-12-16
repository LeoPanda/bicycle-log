#!/usr/bin/env python3
"""
state_manager.py - Deterministic State Ledger Manager CLI Entrypoint (Profile E)
Manages project_state.json and renders PROJECT_STATE.md atomically.
"""
import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from state_core import (  # noqa: E402
    METRICS_JSON_PATH,
    STATE_JSON_PATH,
    STATE_MD_PATH,
    compute_checksum,
    ensure_state_compat,
    load_state,
    normalize_phase_key,
    now_iso,
    save_and_render,
)
from state_probe import (  # noqa: E402
    check_review_readiness,
    cmd_verify_review_readiness,
    run_live_invariant_probe,
)
from state_revision import cmd_complete_revision, cmd_start_revision  # noqa: E402


def cmd_init(args):
    traits = [t.strip() for t in args.traits.split(",") if t.strip()] if getattr(args, "traits", None) else []
    state = {
        "schema_version": "3.0.0",
        "project_metadata": {
            "project_name": args.name or Path.cwd().name,
            "app_version": args.version or "1.0.0",
            "deployment_profile": args.profile or "Profile A",
            "capability_traits": traits,
            "session_mode": "DEV_PIPELINE",
            "mock_mode": "ENABLED",
            "execution_mode": "GLOBAL_PLUGIN",
            "template_source": "~/.gemini/config/plugins/system-dev-pipeline",
            "knowledge_hub_status": "SYNCED (Immutable Core v3.1.2 + Local Overlay)",
            "current_branch": "main",
            "updated_at": now_iso(),
            "updated_by": "conductor",
            "md_checksum": "",
        },
        "current_status": "PHASE_1_SETUP",
        "phases": {
            "PHASE_1": {"status": "IN_PROGRESS", "title": "プロジェクトの準備", "tasks": [
                {"id": "P1-T01", "title": "ディレクトリ・環境設定展開 (dev-phase1-setup)", "done": True},
                {"id": "P1-T02", "title": "Central Knowledge Hub 初期化 & 未処理原票確認", "done": True},
                {"id": "P1-T03", "title": "静的スケルトン基盤展開", "done": True},
                {"id": "P1-T04", "title": "環境変数初期化 (.env)", "done": True},
            ]},
            "PHASE_2": {"status": "PENDING", "title": "要件定義", "approval_gate": {"required": True, "approved": False}, "tasks": [
                {"id": "P2-T01", "title": "要件定義書作成・精査 (REQ-ID付与)", "done": False},
            ]},
            "PHASE_3": {"status": "PENDING", "title": "基本設計書の作成と整合性チェック", "approval_gate": {"required": True, "approved": False}, "tasks": [
                {"id": "P3-T01", "title": "4大基本設計書作成", "done": False},
                {"id": "P3-T02", "title": "基本設計レビュー (dev-review-arch) PASS", "done": False},
            ]},
            "PHASE_4": {"status": "PENDING", "title": "開発環境とシステム構築", "tasks": [
                {"id": "P4-T01", "title": "Docker/環境構築 & BE/FE実装", "done": False},
                {"id": "P4-T02", "title": "Git初期化 (dev-git-init)", "done": False},
                {"id": "P4-T03", "title": "Hard Gate (harness_guard.py) & CI検証 PASS", "done": False},
            ]},
            "PHASE_5": {"status": "PENDING", "title": "ウォークスルー動作確認とデバッグ", "approval_gate": {"required": True, "approved": False}, "tasks": [
                {"id": "P5-T01", "title": "ブラウザ感覚センサー検証 (`browser` & `chrome-devtools-plugin`)", "done": False},
                {"id": "P5-T02", "title": "モック切替検証 & API仕様書同期", "done": False},
            ]},
            "PHASE_5_5": {"status": "PENDING", "title": "コード品質・整合性レビュー", "tasks": [
                {"id": "P55-T01", "title": "dev-review-code (CLEAN判定)", "done": False},
            ]},
            "PHASE_6": {"status": "PENDING", "title": "スルーテスト環境の構築と実施", "approval_gate": {"required": True, "approved": False}, "tasks": [
                {"id": "P6-T01", "title": "シナリオテスト & RTM検証 (traceability_checker.py)", "done": False},
            ]},
            "PHASE_7": {"status": "PENDING", "title": "本番リリース", "approval_gate": {"required": True, "approved": False}, "tasks": [
                {"id": "P7-T01", "title": "dev-review-system (RELEASE APPROVED)", "done": False},
                {"id": "P7-T02", "title": "本番デプロイ & セキュリティ検証", "done": False},
            ]},
            "PHASE_8": {"status": "PENDING", "title": "知見自己進化・メトリクス集計", "approval_gate": {"required": True, "approved": False}, "tasks": [
                {"id": "P8-T01", "title": "メトリクス集計 & 知見原票投函 (CLAIM-*)", "done": False},
                {"id": "P8-T02", "title": "本番リリース (dev-git-release)", "done": False},
            ]},
        },
        "review_gates": {
            "arch_review": {"verdict": "PENDING", "critical": 0, "high": 0, "medium": 0, "low": 0},
            "code_review": {"verdict": "PENDING", "critical": 0, "high": 0, "medium": 0, "low": 0},
            "system_review": {"verdict": "PENDING", "critical": 0, "high": 0, "medium": 0, "low": 0},
        },
        "metrics_summary": {"total_score": None, "grade": "-"},
        "revisions": {"current_revision_status": "IDLE", "active_revision_id": None, "current_turn": None, "history": []},
        "open_questions": [],
        "decisions": [],
        "infrastructure": {"git_commit": "-", "remote_url": "-", "container_status": "STOPPED", "production_url": "-"},
    }
    save_and_render(state)


def cmd_set_mode(args):
    state = load_state()
    mode = args.mode.upper()
    if mode not in ("DEV_PIPELINE", "CONTENT_PRODUCTION"):
        print(f"❌ 不正なセッションモードです: {mode}", file=sys.stderr)
        sys.exit(1)
    state.setdefault("project_metadata", {})["session_mode"] = mode
    save_and_render(state)
    print(f"🔄 セッションモードを {mode} に更新しました。")


def cmd_set_traits(args):
    state = load_state()
    traits = [t.strip() for t in args.traits.split(",") if t.strip()]
    state.setdefault("project_metadata", {})["capability_traits"] = traits
    save_and_render(state)
    print(f"🔄 Capability Traits を更新しました: {traits}")


def cmd_set_phase(args):
    state = load_state()
    target = args.phase
    norm_target = normalize_phase_key(target)

    if norm_target in ("REV_4", "REV-4"):
        violations = check_review_readiness(state)
        if violations:
            print("🚨 [GATE BLOCKED] REV-4 移行前提条件未達成のため遷移できません:", file=sys.stderr)
            for v in violations:
                print(f"  • {v}", file=sys.stderr)
            sys.exit(1)
    elif norm_target == "PHASE_4":
        arch_v = state.get("review_gates", {}).get("arch_review", {}).get("verdict")
        if arch_v not in ("PASS", "CONDITIONAL PASS"):
            print(f"🚨 [GATE BLOCKED] 基本設計レビュー未合格 (現状: {arch_v})", file=sys.stderr)
            sys.exit(1)
    elif norm_target == "PHASE_6":
        code_v = state.get("review_gates", {}).get("code_review", {}).get("verdict")
        if code_v != "CLEAN":
            print(f"🚨 [GATE BLOCKED] コード品質レビュー未合格 (現状: {code_v})", file=sys.stderr)
            sys.exit(1)
    elif norm_target == "PHASE_7":
        sys_v = state.get("review_gates", {}).get("system_review", {}).get("verdict")
        if sys_v != "RELEASE APPROVED":
            print(f"🚨 [GATE BLOCKED] システム総合レビュー未合格 (現状: {sys_v})", file=sys.stderr)
            sys.exit(1)

    state["current_status"] = target
    for k, v in state.get("phases", {}).items():
        if k == norm_target:
            v["status"] = "IN_PROGRESS"
    save_and_render(state)


def cmd_complete_task(args):
    state = load_state()
    tid, found = args.id, False
    for ph in state.get("phases", {}).values():
        for t in ph.get("tasks", []):
            if t.get("id") == tid or (args.keyword and args.keyword.lower() in t.get("title", "").lower()):
                t["done"] = True
                found = True
                print(f"✅ タスク完了マーク: [{t.get('id')}] {t.get('title')}")
    if not found:
        print(f"⚠️ タスク ID '{tid}' が見つかりませんでした。", file=sys.stderr)
    save_and_render(state)


def cmd_record_review(args):
    state = load_state()
    rg = state.setdefault("review_gates", {})
    rg[f"{args.type}_review"] = {
        "verdict": args.verdict, "critical": args.critical or 0, "high": args.high or 0,
        "medium": args.medium or 0, "low": args.low or 0, "report_path": args.report or "",
        "updated_at": now_iso(),
    }
    save_and_render(state)


def cmd_record_approval(args):
    state = load_state()
    p_norm = args.phase.upper().replace("-", "_")
    approver = args.approver or "user"
    if p_norm.startswith("REV_"):
        rev_target = state.setdefault("revisions", {}).setdefault("rev_phases", {}).setdefault(p_norm, {})
        rev_target.update({"approved": True, "approved_at": now_iso(), "approver": approver, "status": "COMPLETED"})
        save_and_render(state)
        print(f"✅ 改訂フェーズ {p_norm} のユーザー承認を記録しました (Approver: {approver})")
        return
    ph = state.get("phases", {}).get(args.phase, {})
    ph.setdefault("approval_gate", {}).update({"approved": True, "approved_at": now_iso(), "approver": approver})
    ph["status"] = "COMPLETED"
    save_and_render(state)


def cmd_sync_metrics(args):
    state = load_state()
    m_path = Path(args.path) if args.path else METRICS_JSON_PATH
    if not m_path.exists():
        print(f"⚠️ メトリクス集計ファイル {m_path} が存在しません。", file=sys.stderr)
        return
    m_data = json.loads(m_path.read_text(encoding="utf-8"))
    summary, resources, artifacts = m_data.get("summary", m_data), m_data.get("resources", {}), m_data.get("artifacts", {})
    cat_scores = summary.get("category_scores", {})
    key_mapping = {"resource": ["resource", "リソース効率"], "quality": ["quality", "品質・堅牢性"], "evolution": ["evolution", "ナレッジ進化"], "governance": ["governance", "ガバナンス"]}
    scores = {}
    for eng_k, cands in key_mapping.items():
        val = next(((cat_scores[c].get("weighted_score", cat_scores[c]) if isinstance(cat_scores[c], dict) else cat_scores[c]) for c in cands if c in cat_scores), None)
        scores[eng_k] = val if val is not None else "-"
    state["metrics_summary"] = {
        "total_score": summary.get("total_score", summary.get("total_health_score")),
        "grade": summary.get("grade", summary.get("overall_grade", "-")),
        "category_scores": scores,
        "total_tokens": summary.get("total_tokens") or resources.get("total_tokens_consumed", "-"),
        "total_tool_calls": summary.get("total_tool_calls") or resources.get("tool_calls_total", "-"),
        "net_loc": summary.get("net_loc") or artifacts.get("git_net_loc_added", "-"),
        "last_collected_at": now_iso(),
    }
    save_and_render(state)


def cmd_verify_integrity(args):
    state = load_state()
    if not STATE_MD_PATH.exists():
        print(f"❌ {STATE_MD_PATH} が存在しません。", file=sys.stderr)
        sys.exit(1)
    cur_text = STATE_MD_PATH.read_text(encoding="utf-8")
    actual_hash = compute_checksum(cur_text)
    expected_hash = state.get("project_metadata", {}).get("md_checksum", "")
    if actual_hash == expected_hash:
        print(f"✅ [INTEGRITY OK] {STATE_MD_PATH} と {STATE_JSON_PATH} の整合性は完全です ({actual_hash[:16]}...)")
        sys.exit(0)
    print(f"⚠️ [INTEGRITY MISMATCH] 手動直接編集を検知しました (Expected: {expected_hash[:12]}, Actual: {actual_hash[:12]})")
    if args.reconcile:
        qs = re.findall(r"- ❓ (.*?)$", cur_text, re.MULTILINE)
        if qs:
            state["open_questions"] = list(dict.fromkeys(state.get("open_questions", []) + qs))
        save_and_render(state)
        print(f"🔄 手動追記分を {STATE_JSON_PATH} へマージ逆同期しました。")
        sys.exit(0)
    sys.exit(1)


def main():
    p = argparse.ArgumentParser(description="AI Harness Deterministic State Ledger Manager")
    sub = p.add_subparsers(dest="cmd", required=True)
    p_init = sub.add_parser("init")
    p_init.add_argument("--name", type=str); p_init.add_argument("--profile", type=str); p_init.add_argument("--version", type=str)
    p_init.add_argument("--traits", type=str, help="Comma-separated capability traits")
    p_mode = sub.add_parser("set-mode")
    p_mode.add_argument("--mode", type=str, required=True, choices=["DEV_PIPELINE", "CONTENT_PRODUCTION"])
    p_traits = sub.add_parser("set-traits")
    p_traits.add_argument("--traits", type=str, required=True)
    p_phase = sub.add_parser("set-phase")
    p_phase.add_argument("phase", type=str)
    p_task = sub.add_parser("complete-task")
    p_task.add_argument("--id", type=str, required=True); p_task.add_argument("--keyword", type=str)
    p_rev = sub.add_parser("record-review")
    p_rev.add_argument("--type", choices=["arch", "code", "system"], required=True)
    p_rev.add_argument("--verdict", type=str, required=True)
    for lvl in ["critical", "high", "medium", "low"]:
        p_rev.add_argument(f"--{lvl}", type=int)
    p_rev.add_argument("--report", type=str)
    p_app = sub.add_parser("record-approval")
    p_app.add_argument("--phase", type=str, required=True); p_app.add_argument("--approver", type=str)
    p_sync = sub.add_parser("sync-metrics")
    p_sync.add_argument("--path", type=str)
    p_int = sub.add_parser("verify-integrity")
    p_int.add_argument("--reconcile", action="store_true")
    sub.add_parser("verify-review-readiness", help="Verify readiness for REV-4 review")
    p_srev = sub.add_parser("start-revision")
    p_srev.add_argument("--id", type=str, required=True); p_srev.add_argument("--title", type=str, default="機能改訂")
    p_crev = sub.add_parser("complete-revision")
    p_crev.add_argument("--id", type=str); p_crev.add_argument("--title", type=str); p_crev.add_argument("--version", type=str)
    p_crev.add_argument("--turn", type=str, default="1"); p_crev.add_argument("--author", type=str, default="conductor")
    p_crev.add_argument("--skip-invariants-check", action="store_true")

    args = p.parse_args()
    cmds = {
        "init": cmd_init, "set-mode": cmd_set_mode, "set-traits": cmd_set_traits,
        "set-phase": cmd_set_phase, "complete-task": cmd_complete_task,
        "record-review": cmd_record_review, "record-approval": cmd_record_approval,
        "sync-metrics": cmd_sync_metrics, "verify-integrity": cmd_verify_integrity,
        "verify-review-readiness": cmd_verify_review_readiness,
        "start-revision": cmd_start_revision, "complete-revision": cmd_complete_revision,
    }
    cmds[args.cmd](args)


if __name__ == "__main__":
    main()
