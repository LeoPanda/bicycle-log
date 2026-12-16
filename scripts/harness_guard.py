#!/usr/bin/env python3
"""
harness_guard.py - AI Harness Hard Gate Static Enforcement Engine (Profile E)
Enforces architectural invariants before commit and review phases.
"""
import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

FE_LINE_WARN, FE_LINE_BLOCK = 250, 350
BE_LINE_WARN, BE_LINE_BLOCK = 400, 550
SELF_CHECK_LINE_BLOCK = 400
RULE_BYTE_WARN, RULE_BYTE_BLOCK = 20000, 23500
IGNORE_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build", "coverage", ".agents", ".mypy_cache", ".pytest_cache", ".ruff_cache", "wiki", "metrics", "promotions", "backup"}

SECRET_PATTERNS = [
    (re.compile(r"AIza[0-9A-Za-z-_]{35}"), "Google API Key"),
    (re.compile(r"sk-[a-zA-Z0-9]{20,}"), "OpenAI API Key"),
    (re.compile(r"ghp_[0-9a-zA-Z]{36}"), "GitHub Personal Access Token"),
    (re.compile(r"\b(YOUR_API_KEY_HERE|CHANGE_ME)\b"), "Unreplaced Placeholder"),
]
RAW_DDL_PATTERN = re.compile(r"\b(CREATE|ALTER|DROP)\s+TABLE\b", re.IGNORECASE)
ABSOLUTE_PATH_PATTERN = re.compile(r"\[.*?\]\((file:///|/Users/|/home/|[A-Za-z]:\\).*?\)")

# HG-002: Direct mock and media dummy patterns
MOCK_CALL_PATTERN = re.compile(
    r"\b(mockUsers|dummyData|MOCK_[A-Z0-9_]+|generate_mock_[a-zA-Z0-9_]+|dummy_[a-zA-Z0-9_]+|Mock[A-Z0-9_]+)\b"
)
MEDIA_DUMMY_PATTERN = re.compile(r"\b(testsrc|sine=|anoisesrc|color=black)\b")
SILENT_MOCK_FALLBACK = re.compile(r"catch\s*(\(.*?\))?\s*\{\s*return\s+.*?(mock|dummy)", re.IGNORECASE | re.DOTALL)
DAYLIGHT_DARK_CLASSES = re.compile(r"\b(?<!dark:)(text-(slate|zinc|gray|neutral)-(200|300)|bg-(slate|zinc|gray|neutral)-(900|950)|bg-blue-950)\b")

# HG-010: Anti-Placeholder & empty handler patterns
EMPTY_JSX_HANDLER = re.compile(r"(on[A-Z][a-zA-Z]+)=\{\s*\(\)\s*=>\s*\{\s*\}\s*\}")
DUMMY_GEN_COMMENT = re.compile(r"(<!--\s*(?:Generated|TODO|Placeholder|ダミー)\s*-->|placeholder_output)", re.IGNORECASE)

# PAT-DOC-003: Mermaid bracketed unquoted label pattern
MERMAID_UNQUOTED_BRACKET_LABEL = re.compile(r"-->\|([^\"\|\n]*[\(\)\[\]\{\}【】][^\"\|\n]*)\|")
# PAT-DOC-002: Document individual version in title
DOC_TITLE_VERSION_PATTERN = re.compile(r"^#\s+.*?\([Vv]\d+(\.\d+)*\)")

def get_git_staged_files() -> list[str]:
    try:
        out = subprocess.check_output(["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"], text=True)
        return [f.strip() for f in out.splitlines() if f.strip()]
    except Exception:
        return []

def collect_all_files(root: Path) -> list[str]:
    result = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for f in filenames:
            rel = os.path.relpath(os.path.join(dirpath, f), root)
            result.append(rel)
    return result

class Violation:
    def __init__(self, rule_id: str, severity: str, file_path: str, message: str, line_no: int = 0, hint: str = ""):
        self.rule_id = rule_id
        self.severity = severity  # "BLOCK" or "WARN"
        self.file_path = file_path
        self.message = message
        self.line_no = line_no
        self.hint = hint

    def to_dict(self):
        return {
            "rule_id": self.rule_id, "severity": self.severity,
            "file": self.file_path, "line": self.line_no,
            "message": self.message, "hint": self.hint
        }

def check_file(rel_path: str, full_path: Path) -> list[Violation]:
    violations = []
    norm = rel_path.replace("\\", "/")
    if not full_path.is_file() or full_path.stat().st_size > 2 * 1024 * 1024:
        return violations

    try:
        content = full_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return violations
    lines = content.splitlines()
    line_count = len(lines)

    # HG-012: Rule file byte budget (20,000B WARN / 23,500B BLOCK)
    if norm.endswith(".md") and (
        norm == "AGENTS.md" or norm.endswith(("rules/AGENTS.md", "LOCAL_FEEDBACK_RULES.md")) or ".agents/rules/" in norm
    ):
        bsize = len(content.encode("utf-8"))
        if bsize > RULE_BYTE_BLOCK:
            violations.append(Violation("HG-012", "BLOCK", norm, f"ルールファイルバイト上限超過 ({bsize}B > {RULE_BYTE_BLOCK}B)",
                                        hint="24KB自動読込上限によるサイレント切り捨てを防ぐため 15,000B 以下へ圧縮してください。"))
        elif bsize > RULE_BYTE_WARN:
            violations.append(Violation("HG-012", "WARN", norm, f"ルールファイルバイト警告閾値超過 ({bsize}B > {RULE_BYTE_WARN}B)",
                                        hint="15,000B 以下への圧縮を推奨します。"))

    # HG-001: Two-Tier Line Limit (WARN: soft limit / BLOCK: hard limit)
    is_test = any(k in norm for k in ["/tests/", "/__tests__/", ".test.", ".spec."])
    is_gen = norm.endswith(".generated.ts") or "migrations/" in norm or "alembic/" in norm
    if not is_test and not is_gen:
        if (norm.startswith("frontend/src/") or norm.startswith("src/")) and norm.endswith((".tsx", ".ts", ".jsx", ".js")):
            if line_count > FE_LINE_BLOCK:
                violations.append(Violation("HG-001", "BLOCK", norm, f"フロントエンド行数ハード上限超過 ({line_count}行 > {FE_LINE_BLOCK}行)", hint="Hooksやサブコンポーネントへ物理分割してください。"))
            elif line_count > FE_LINE_WARN:
                violations.append(Violation("HG-001", "WARN", norm, f"フロントエンド行数ソフト上限超過 ({line_count}行 > {FE_LINE_WARN}行)", hint="Hooks/サブコンポーネントへの分割を推奨します。"))
        elif (norm.startswith("backend/") and norm.endswith(".py")) or (norm.startswith("src-tauri/") and norm.endswith(".rs")):
            if line_count > BE_LINE_BLOCK:
                violations.append(Violation("HG-001", "BLOCK", norm, f"バックエンド行数ハード上限超過 ({line_count}行 > {BE_LINE_BLOCK}行)", hint="DTOやサービス層へモジュールを物理分割してください。"))
            elif line_count > BE_LINE_WARN:
                violations.append(Violation("HG-001", "WARN", norm, f"バックエンド行数ソフト上限超過 ({line_count}行 > {BE_LINE_WARN}行)", hint="サービス層/モジュール分割を推奨します。"))

    # HG-002: Direct mock in production code (FE / BE / Desktop)
    is_prod_code = any(norm.startswith(p) for p in [
        "src/components/", "src/pages/", "src/hooks/", "src/services/",
        "frontend/src/components/", "frontend/src/pages/", "frontend/src/hooks/", "frontend/src/services/",
        "backend/", "src-tauri/"
    ])
    is_exempt = "src/mocks/" in norm or is_test or any(k in norm for k in ["/.venv/", "/tests/", "/alembic/", "/migrations/"])
    if is_prod_code and not is_exempt:
        if MOCK_CALL_PATTERN.search(content):
            violations.append(Violation("HG-002", "BLOCK", norm, "直書きモック識別子を検出", hint="MSW (src/mocks/) または Fixtures へ移行してください。"))
        if SILENT_MOCK_FALLBACK.search(content):
            violations.append(Violation("HG-002", "BLOCK", norm, "サイレントモックフォールバック (catch return mock) を検出", hint="本番通信エラー時は例外を即スローしてください。"))
        if MEDIA_DUMMY_PATTERN.search(content):
            violations.append(Violation("HG-002", "BLOCK", norm, "メディアダミー生成記述 (testsrc/sine=/anoisesrc/color=black) を検出", hint="Golden Fixtures または実メディア生成ロジックを使用してください。"))

    # HG-003: Absolute paths in Markdown
    if norm.endswith(".md"):
        for idx, line in enumerate(lines, 1):
            if ABSOLUTE_PATH_PATTERN.search(line):
                violations.append(Violation("HG-003", "BLOCK", norm, "Markdown内絶対パスリンクを検出", line_no=idx, hint="ファイル間の相対パスに書き換えてください。"))

    # HG-004: Raw SQL DDL in BE
    if norm.startswith("backend/") and norm.endswith(".py") and not any(k in norm for k in ["/tests/", "/alembic/", "/migrations/", "/.venv/"]):
        for idx, line in enumerate(lines, 1):
            if RAW_DDL_PATTERN.search(line) and not line.strip().startswith("#"):
                violations.append(Violation("HG-004", "BLOCK", norm, "生SQL DDL (CREATE/ALTER/DROP TABLE) を検出", line_no=idx, hint="SQLAlchemyモデル定義およびAlembicを使用してください。"))

    # HG-005: AST fitness for BE
    if norm.startswith("backend/") and norm.endswith(".py") and not any(k in norm for k in ["/tests/", "/alembic/", "/migrations/", "/.venv/"]):
        violations.extend(check_ast_fitness(norm, content))

    # HG-006: Daylight theme contrast static warning
    if norm.endswith((".tsx", ".jsx")) and not is_test:
        for idx, line in enumerate(lines, 1):
            if "className=" in line and DAYLIGHT_DARK_CLASSES.search(line):
                violations.append(Violation("HG-006", "WARN", norm, "Tailwind デイライト視認性違反の疑い (dark: なしの単独指定)", line_no=idx, hint="明暗ペア指定を使用してください。"))

    # HG-007: Plaintext secrets & placeholders
    if not norm.endswith((".example", ".sample", ".schema.json", ".template")) and not norm.startswith(("docs/", "wiki/", "metrics/", "skeletons/", "templates/", "doc_samples/")) and norm != "scripts/harness_guard.py" and Path(norm).name not in (".env", ".env.local"):
        for pattern, label in SECRET_PATTERNS:
            for idx, line in enumerate(lines, 1):
                if pattern.search(line) and not line.strip().startswith("#"):
                    violations.append(Violation("HG-007", "BLOCK", norm, f"平文シークレット/プレースホルダー検出 ({label})", line_no=idx, hint="環境変数 (.env) へ外出ししてください。"))

    # HG-008 (PAT-DOC-003): Mermaid bracketed unquoted label check
    if norm.endswith(".md") and not norm.startswith(("docs/設計書/v", "docs/設計書/V", "docs/検討課題/")):
        in_mermaid = False
        for idx, line in enumerate(lines, 1):
            if line.strip().startswith("```mermaid"):
                in_mermaid = True
                continue
            elif in_mermaid and line.strip().startswith("```"):
                in_mermaid = False
                continue
            if in_mermaid:
                m = MERMAID_UNQUOTED_BRACKET_LABEL.search(line)
                if m:
                    violations.append(Violation("HG-008", "BLOCK", norm, f"Mermaid矢印ラベル内の特殊記号が未クォート: |{m.group(1)}|", line_no=idx, hint='矢印ラベル全体をダブルクォートで囲んでください (例: -->|"ラベル (補足)"|)。'))

    # HG-009 (PAT-DOC-002): Document hygiene & versioning invariants
    if norm.startswith("docs/設計書/") and norm.endswith(".md") and norm.count("/") == 2:
        violations.append(Violation("HG-009", "BLOCK", norm, "docs/設計書/ 直下に未整理の仕様書が放置されています", hint="docs/設計書/Current/ 等へ整理してください。"))

    if norm.startswith("docs/設計書/Current/"):
        fname = Path(norm).name
        fname_lower = fname.lower()
        if re.search(r"(_v\d+(\.\d+)*|-v\d+(\.\d+)*|\bv\d+(\.\d+)*)\.md$", fname_lower):
            violations.append(Violation("HG-009", "BLOCK", norm, f"正本設計書ファイル名に個別バージョン番号が含まれています: {fname}", hint="個別バージョン番号を排除してください。"))
        if fname_lower.endswith((".bak", ".tmp", ".swp")) or "draft" in fname_lower:
            violations.append(Violation("HG-009", "BLOCK", norm, f"正本設計書ディレクトリ内に一時ファイル・下書きが残存: {fname}", hint="docs/検討課題/ へ移動するか削除してください。"))
        if norm.endswith(".md"):
            for idx, line in enumerate(lines[:10], 1):
                if DOC_TITLE_VERSION_PATTERN.search(line):
                    violations.append(Violation("HG-009", "BLOCK", norm, f"正本設計書タイトルに個別バージョン番号が含まれています: {line.strip()}", line_no=idx, hint="SemVer (APP_VERSION) で一元管理してください。"))

    # HG-010: Anti-Placeholder & empty JSX handlers (FE/BE common)
    if not is_test and not is_gen and not norm.startswith(("docs/", "wiki/", "metrics/", "skeletons/", "templates/", "doc_samples/")) and norm != "scripts/harness_guard.py":
        for idx, line in enumerate(lines, 1):
            if EMPTY_JSX_HANDLER.search(line):
                violations.append(Violation("HG-010", "BLOCK", norm, f"空JSXイベントハンドラ直書きを検出: {line.strip()}", line_no=idx, hint="実イベント処理を実装してください。"))
            if DUMMY_GEN_COMMENT.search(line):
                violations.append(Violation("HG-010", "BLOCK", norm, f"ダミー・プレースホルダー生成コメントを検出: {line.strip()}", line_no=idx, hint="実ロジックを実装してください。"))

    return violations

def check_ast_fitness(norm: str, content: str) -> list[Violation]:
    violations = []
    try:
        tree = ast.parse(content, filename=norm)
    except SyntaxError:
        return violations

    is_router = any(k in norm for k in ["/routers/", "/api/"]) or norm.startswith(("backend/app/routers", "backend/app/api", "backend/routers", "backend/api"))
    dto_count = 0

    for node in ast.walk(tree):
        # レイヤーバイパス: routers から models 直接参照
        if is_router:
            if isinstance(node, ast.ImportFrom):
                if node.module and ("models" in node.module.split(".") or node.module.endswith("models")):
                    violations.append(Violation("HG-005", "BLOCK", norm, "レイヤーバイパス: router から models への直接import",
                                                line_no=node.lineno, hint="services 層経由でアクセスしてください。"))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if "models" in alias.name.split("."):
                        violations.append(Violation("HG-005", "BLOCK", norm, "レイヤーバイパス: router から models への直接import",
                                                    line_no=node.lineno, hint="services 層経由でアクセスしてください。"))
            if isinstance(node, ast.ClassDef):
                for base in node.bases:
                    if (isinstance(base, ast.Name) and "BaseModel" in base.id) or \
                       (isinstance(base, ast.Attribute) and "BaseModel" in base.attr):
                        dto_count += 1

        # 例外握りつぶし / サイレントモックフォールバック
        if isinstance(node, ast.ExceptHandler):
            is_pass = len(node.body) == 1 and (
                isinstance(node.body[0], ast.Pass) or
                (isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None), ast.Constant) and node.body[0].value.value is Ellipsis)
            )
            if is_pass:
                violations.append(Violation("HG-005", "BLOCK", norm, "例外握りつぶし (except: pass / ...) を検出",
                                            line_no=node.lineno, hint="例外型を限定し、ログ記録または適切な例外再送出を行ってください。"))

            # HG-002: Python サイレントモックフォールバック検知 (except 節内での mock/dummy 返却)
            for stmt in node.body:
                if isinstance(stmt, ast.Return) and stmt.value:
                    val_str = ast.unparse(stmt.value) if hasattr(ast, "unparse") else ""
                    if re.search(r"\b(mock|dummy|MOCK_)", val_str, re.IGNORECASE):
                        violations.append(Violation("HG-002", "BLOCK", norm, f"Pythonサイレントモックフォールバックを検出 (except節内でモック/ダミー返却: {val_str})",
                                                    line_no=stmt.lineno, hint="Fail-Fast原則に従い、本番通信・処理エラー時は例外を即スローしてください。"))

    if is_router and dto_count > 2:
        violations.append(Violation("HG-005", "BLOCK", norm, f"DTO過多 ({dto_count}個): router内にBaseModelが直書き定義されています",
                                    hint="schemas/ などの独立モジュールへDTOを物理分離してください。"))

    # HG-010: Python AST empty function / placeholder detection
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            is_abs = any((isinstance(d, ast.Name) and d.id in ("abstractmethod", "overload")) or (isinstance(d, ast.Attribute) and d.attr in ("abstractmethod", "overload")) for d in node.decorator_list)
            if not is_abs:
                body = [n for n in node.body if not (isinstance(n, ast.Expr) and isinstance(getattr(n, "value", None), ast.Constant) and isinstance(n.value.value, str))]
                if len(body) == 1:
                    stmt = body[0]
                    is_empty = isinstance(stmt, ast.Pass) or (isinstance(stmt, ast.Expr) and isinstance(getattr(stmt, "value", None), ast.Constant) and stmt.value.value is Ellipsis) or (
                        isinstance(stmt, ast.Raise) and ((isinstance(stmt.exc, ast.Call) and isinstance(stmt.exc.func, ast.Name) and stmt.exc.func.id == "NotImplementedError") or (isinstance(stmt.exc, ast.Name) and stmt.exc.id == "NotImplementedError"))
                    )
                    if is_empty:
                        violations.append(Violation("HG-010", "BLOCK", norm, f"明白な空実装・未実装関数を検出 ({node.name}: pass / ... / NotImplementedError)", line_no=node.lineno, hint="実ロジックを実装してください。"))
    return violations

SYSTEM_CODE_PREFIXES = ("backend/", "frontend/", "src/", "src-tauri/", "docs/設計書/Current/")

def check_scope_guard(root: Path, target_files: list[str]) -> list[Violation]:
    """HG-011 / PAT-SYS-016: 非開発モード・改訂未起票時のシステム本体コード変更遮断"""
    state_file = root / "project_state.json"
    if not state_file.is_file():
        return []
    try:
        s = json.loads(state_file.read_text(encoding="utf-8"))
    except Exception:
        return []
    session_mode = s.get("project_metadata", {}).get("session_mode", "DEV_PIPELINE")
    rev_status = s.get("revisions", {}).get("current_revision_status", "IDLE")
    if rev_status != "IDLE" or (s.get("current_status", "") != "PRODUCTION_ACTIVE" and session_mode != "CONTENT_PRODUCTION"):
        return []
    violations = []
    for f in target_files:
        norm = f.replace("\\", "/")
        if any(norm.startswith(prefix) for prefix in SYSTEM_CODE_PREFIXES):
            violations.append(Violation("HG-011", "BLOCK", norm, "Scope Guard Violation: 非開発モードまたは改訂未起票状態での本体コード改変を検出",
                                        hint="python3 scripts/state_manager.py start-revision --id <ID> で自律昇格してください。"))
    return violations

def enforce_dual_provisioning(root: Path):
    """PAT-ENV-001: Ensure .env exists if .env.example exists (Self-Healing)."""
    env_example = root / ".env.example"
    env_file = root / ".env"
    if env_example.is_file() and not env_file.exists():
        try:
            shutil.copy(env_example, env_file)
            print("🔧 [HARNESS GUARD Self-Healing] .env.example から .env を自動生成補完しました (Dual Provisioning).")
        except Exception as e:
            print(f"⚠️ [HARNESS GUARD] .env の自動生成補完に失敗しました: {e}", file=sys.stderr)

def run_self_check(root: Path) -> list[Violation]:
    """Dogfooding mode: verify pipeline Python scripts <= 400 lines and rule byte budgets."""
    violations: list[Violation] = []
    plugin_dir = root / ".agents" / "plugins" / "system-dev-pipeline"
    if not plugin_dir.is_dir():
        return violations
    for sub in ("scripts", "hooks", "workflows", "skills/dev-metrics-collector/scripts"):
        d = plugin_dir / sub
        if not d.is_dir():
            continue
        for py_file in sorted(d.glob("*.py")):
            rel = py_file.relative_to(root).as_posix()
            lc = len(py_file.read_text(encoding="utf-8", errors="ignore").splitlines())
            if lc > SELF_CHECK_LINE_BLOCK:
                violations.append(Violation("HG-001", "BLOCK", rel, f"パイプラインスクリプト行数上限超過 ({lc}行 > {SELF_CHECK_LINE_BLOCK}行)",
                                            hint="責務別モジュール分割またはリファクタリングで 400行以下に整理してください。"))
    for rfile in [plugin_dir / "rules" / "AGENTS.md", root / "AGENTS.md", *sorted((root / ".agents" / "rules").glob("*.md") if (root / ".agents" / "rules").is_dir() else [])]:
        if rfile.is_file():
            rel = rfile.relative_to(root).as_posix() if rfile.is_relative_to(root) else str(rfile)
            violations.extend(check_file(rel, rfile))
    return violations

def main():
    parser = argparse.ArgumentParser(description="AI Harness Hard Gate Static Enforcement Engine")
    parser.add_argument("--all", action="store_true", help="Scan entire workspace")
    parser.add_argument("--staged", action="store_true", help="Scan git staged files only")
    parser.add_argument("--file", type=str, help="Scan a single file path (lightweight hook mode)")
    parser.add_argument("--quiet", action="store_true", help="Suppress OK/WARN stdout output")
    parser.add_argument("--self-check", action="store_true", help="Dogfooding check for pipeline scripts and rule byte limits")
    parser.add_argument("--json-out", type=str, help="Output report to JSON file")
    args = parser.parse_args()

    root = Path.cwd()
    if not args.file:
        enforce_dual_provisioning(root)

    all_violations: list[Violation] = []
    if args.file:
        fp = Path(args.file)
        full = fp if fp.is_absolute() else (root / fp)
        try:
            rel = full.resolve().relative_to(root.resolve()).as_posix()
        except Exception:
            rel = str(args.file)
        all_violations.extend(check_scope_guard(root, [rel]))
        if full.is_file():
            all_violations.extend(check_file(rel, full))
    else:
        files = get_git_staged_files() if args.staged else collect_all_files(root)
        all_violations.extend(check_scope_guard(root, files))
        for rel in files:
            full = root / rel
            if full.is_file():
                all_violations.extend(check_file(rel, full))
    if args.self_check:
        all_violations.extend(run_self_check(root))

    block_violations = [v for v in all_violations if v.severity == "BLOCK"]
    warn_violations = [v for v in all_violations if v.severity == "WARN"]

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps({"summary": {"total": len(all_violations), "block": len(block_violations), "warn": len(warn_violations)}, "violations": [v.to_dict() for v in all_violations]}, ensure_ascii=False, indent=2), encoding="utf-8")

    if not all_violations:
        if not args.quiet:
            print("✅ [HARNESS GUARD] 規約違反は検出されませんでした (All Invariants Passed).")
        sys.exit(0)

    if warn_violations and not block_violations:
        if not args.quiet:
            print(f"⚠️ [HARNESS GUARD WARN] {len(warn_violations)} 件の警告があります (Phase 5で実測検証):")
            for w in warn_violations[:5]:
                print(f"  [{w.rule_id}] {w.file_path}:{w.line_no} - {w.message}")
        sys.exit(0)

    print(f"\n🚨 [HARNESS GUARD BLOCKED] {len(block_violations)} 件のアーキテクチャ規約違反を検出しました:", file=sys.stderr)
    for v in block_violations:
        loc = f"{v.file_path}:{v.line_no}" if v.line_no else v.file_path
        print(f"[{v.rule_id}] {v.message} ({loc})", file=sys.stderr)
        if v.hint:
            print(f"  - 対処指示: {v.hint}", file=sys.stderr)
    sys.exit(1)

if __name__ == "__main__":
    main()
