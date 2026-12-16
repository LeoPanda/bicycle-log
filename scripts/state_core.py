#!/usr/bin/env python3
"""state_core.py - Core State Ledger I/O, Checksum, and Deterministic Markdown Rendering."""
import datetime
import hashlib
import json
import os
import sys
from pathlib import Path

STATE_JSON_PATH = Path("project_state.json")
STATE_MD_PATH = Path("PROJECT_STATE.md")
METRICS_JSON_PATH = Path("metrics/development-metrics-summary.json")

PHASE_ORDER = [
    "PHASE_1_SETUP", "PHASE_2_REQUIREMENTS", "PHASE_3_DESIGN",
    "PHASE_4_IMPLEMENTATION", "PHASE_5_WALKTHROUGH", "PHASE_5_5_CODE_REVIEW",
    "PHASE_6_TESTING", "PHASE_7_RELEASE", "PHASE_8_EVOLUTION", "PRODUCTION_ACTIVE",
]


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat()


def compute_checksum(text: str) -> str:
    return f"sha256:{hashlib.sha256(text.encode('utf-8')).hexdigest()}"


def atomic_write(path: Path, content: str):
    tmp = path.with_name(f"{path.name}.tmp_{os.getpid()}")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


def ensure_state_compat(state: dict) -> dict:
    """Backfill defaults for v3.1.1 and earlier project_state.json schemas."""
    meta = state.setdefault("project_metadata", {})
    meta.setdefault("session_mode", "DEV_PIPELINE")
    meta.setdefault("capability_traits", [])
    meta.setdefault("mock_mode", "ENABLED")
    meta.setdefault("app_version", "1.0.0")
    meta.setdefault("execution_mode", "GLOBAL_PLUGIN")
    meta.setdefault("template_source", "~/.gemini/config/plugins/system-dev-pipeline")
    meta.setdefault("knowledge_hub_status", "SYNCED")
    meta.setdefault("current_branch", "main")
    state.setdefault("review_gates", {
        "arch_review": {"verdict": "PENDING", "critical": 0, "high": 0, "medium": 0, "low": 0},
        "code_review": {"verdict": "PENDING", "critical": 0, "high": 0, "medium": 0, "low": 0},
        "system_review": {"verdict": "PENDING", "critical": 0, "high": 0, "medium": 0, "low": 0},
    })
    state.setdefault("metrics_summary", {"total_score": None, "grade": "-"})
    rev = state.setdefault("revisions", {})
    rev.setdefault("current_revision_status", "IDLE")
    rev.setdefault("active_revision_id", None)
    rev.setdefault("history", [])
    state.setdefault("open_questions", [])
    state.setdefault("decisions", [])
    return state


def load_state() -> dict:
    if not STATE_JSON_PATH.exists():
        print(f"❌ {STATE_JSON_PATH} が存在しません。'init' を実行してください。", file=sys.stderr)
        sys.exit(1)
    return ensure_state_compat(json.loads(STATE_JSON_PATH.read_text(encoding="utf-8")))


def normalize_phase_key(phase: str) -> str:
    p = phase.upper()
    if "5_5" in p or "55" in p:
        return "PHASE_5_5"
    for i in (1, 2, 3, 4, 5, 6, 7, 8):
        if p == f"PHASE_{i}" or p.startswith(f"PHASE_{i}_"):
            return f"PHASE_{i}"
    return phase


def save_and_render(state: dict, author: str = "conductor"):
    state["project_metadata"]["updated_at"] = now_iso()
    state["project_metadata"]["updated_by"] = author
    rendered_md = render_markdown(state)
    state["project_metadata"]["md_checksum"] = compute_checksum(rendered_md)
    atomic_write(STATE_JSON_PATH, json.dumps(state, ensure_ascii=False, indent=2))
    atomic_write(STATE_MD_PATH, rendered_md)
    print(f"✅ 台帳を更新し {STATE_MD_PATH} を再生成しました (Checksum: {state['project_metadata']['md_checksum'][:16]}...)")


def render_markdown(s: dict) -> str:
    meta = s.get("project_metadata", {})
    rev = s.get("revisions", {})
    met = s.get("metrics_summary", {})
    scores = met.get("category_scores", {})
    res_score = scores.get("resource", scores.get("リソース効率", "-"))
    qual_score = scores.get("quality", scores.get("品質・堅牢性", "-"))
    evo_score = scores.get("evolution", scores.get("ナレッジ進化", "-"))
    gov_score = scores.get("governance", scores.get("ガバナンス", "-"))
    traits = meta.get("capability_traits", [])
    traits_str = f" + Trait: {', '.join(traits)}" if traits else ""

    lines = [
        "# プロジェクト進行状態管理票 (PROJECT_STATE)",
        "",
        f"- **プロジェクト名**: {meta.get('project_name', '')}",
        f"- **現在のステータス**: {s.get('current_status', 'PHASE_1_SETUP')}",
        "- **システム展開プロファイル (2.5層)**:",
        "  - 第1層 (定常コア): AGENTS.md §4.1 準拠 (2段階行数制限 FE 250/350・BE 400/550 / 型同期 / Pydantic Settings / Aware UTC / CI / モック制御)",
        f"  - 第2層 (展開プロファイル): {meta.get('deployment_profile', 'Profile A')}{traits_str}",
        f"- **モック動作モード (MOCK_MODE)**: {meta.get('mock_mode', 'ENABLED')}",
        f"- **セッション動作モード (SESSION_MODE)**: {meta.get('session_mode', 'DEV_PIPELINE')}",
        f"- **現行バージョン**: v{meta.get('app_version', '1.0.0')}",
        f"- **EXECUTION_MODE**: {meta.get('execution_mode', 'GLOBAL_PLUGIN')}",
        f"- **TEMPLATE_SOURCE**: {meta.get('template_source', '~/.gemini/config/plugins/system-dev-pipeline')}",
        f"- **Knowledge Hub 連携状態**: {meta.get('knowledge_hub_status', 'SYNCED')}",
        f"- **現在の作業ブランチ**: {meta.get('current_branch', 'main')}",
        f"- **最終更新日時**: {meta.get('updated_at', '')}",
        f"- **最終更新者**: 👑 プロジェクトコンダクター ({meta.get('updated_by', 'Single Writer')})",
        "", "---", "", "## 1. 開発フェーズ進捗一覧", "",
    ]
    for ph_key, ph_val in s.get("phases", {}).items():
        st = "x" if ph_val.get("status") == "COMPLETED" else " "
        appr = ph_val.get("approval_gate", {})
        appr_str = f" (承認日: {appr.get('approved_at', '')})" if appr.get("approved") else ""
        lines.append(f"- [{st}] **{ph_key}: {ph_val.get('title', ph_key)}**{appr_str}")
        for t in ph_val.get("tasks", []):
            mark = "x" if t.get("done") else " "
            lines.append(f"  - [{mark}] {t.get('title')}")

    lines.extend([
        "", "---", "", "## 2. プロジェクト定量メトリクスサマリ (最新集計)",
        f"- **総合健全性スコア**: {met.get('total_score', '未測定')} 点",
        f"- **総合品質グレード**: {met.get('grade', '-')}",
        "- **カテゴリ別スコア**:",
        f"  - リソース効率: {res_score} / 25.0 点",
        f"  - 品質・堅牢性: {qual_score} / 35.0 点",
        f"  - ナレッジ進化: {evo_score} / 15.0 点",
        f"  - ガバナンス  : {gov_score} / 25.0 点",
        f"- **通算トークン消費**: {met.get('total_tokens', '-')} tokens",
        f"- **通算ツール呼出数**: {met.get('total_tool_calls', '-')} 回",
        f"- **正味開発規模(LOC)**: {met.get('net_loc', '-')} 行",
        "- **成果物リンク**:",
        "  - [総合健全性診断レポート](./metrics/system_health_report.md)",
        "  - [開発フェーズ推移レポート](./metrics/development_phase_report.md)",
        "  - [定量メトリクス集計JSON](./metrics/development-metrics-summary.json)",
        "", "---", "", "## 3. システム改訂管理 (PHASE 8完了以降)",
        f"- **現在の改訂ステータス**: {rev.get('current_revision_status', 'IDLE')}",
        f"- **進行中の改訂依頼番号**: {rev.get('active_revision_id', 'なし')}",
        f"- **現行改訂ターン番号**: {rev.get('current_turn', '-')}",
        "", "### 改訂履歴テーブル",
        "| 改訂依頼番号 | 対象バージョン | ターン | ステータス | 主担当 | 概要 | 完了日 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ])
    for h in rev.get("history", []):
        lines.append(f"| {h.get('id')} | {h.get('version', '-')} | {h.get('turn', '-')} | {h.get('status')} | {h.get('author', 'conductor')} | {h.get('title')} | {h.get('completed_at', '-')} |")
    lines.extend(["", "---", "", "## 4. 未決事項 (Open Questions) & 決定事項 (Decisions)"])
    for q in s.get("open_questions", []):
        lines.append(f"- ❓ {q}")
    for d in s.get("decisions", []):
        lines.append(f"- 💡 [{d.get('date', '')}] {d.get('summary', '')}")
    lines.append("")
    return "\n".join(lines)
