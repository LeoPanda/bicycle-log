#!/usr/bin/env python3
"""state_probe.py - Stage 2 Readiness Live Invariant Probe for REV-4 transition."""
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from state_core import load_state


def check_review_readiness(state: dict) -> list[str]:
    """REV-4 実機レビュー突入前の前提条件を機械検証する (Readiness Hard Gate)"""
    violations: list[str] = []
    root = Path.cwd()

    guard_script = Path(__file__).resolve().parent / "harness_guard.py"
    if guard_script.is_file():
        res = subprocess.run([sys.executable, str(guard_script), "--all"], capture_output=True, text=True)
        if res.returncode != 0:
            err_msg = res.stderr.strip() or res.stdout.strip()
            violations.append(f"[READINESS-HG] Harness Guard 規約違反が検出されました:\n{err_msg}")

    docs_dir = root / "docs" / "設計書"
    if docs_dir.is_dir():
        for f in docs_dir.glob("*.md"):
            violations.append(f"[READINESS-DOC] docs/設計書/ 直下に未整理のファイルが放置されています: {f.name}")
        current_dir = docs_dir / "Current"
        if current_dir.is_dir():
            for f in current_dir.iterdir():
                fn = f.name.lower()
                if fn.endswith((".bak", ".tmp", ".swp")) or "draft" in fn or re.search(r"(_v\d+(\.\d+)*|-v\d+(\.\d+)*|\bv\d+(\.\d+)*)\.md$", fn):
                    violations.append(f"[READINESS-DOC] docs/設計書/Current/ 配下に不正な一時・バージョン付きファイルが存在します: {f.name}")

    env_mock = None
    env_file = root / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s.startswith("VITE_ENABLE_MOCK="):
                env_mock = s.split("=", 1)[1].strip().strip('"\'').lower()
                break
    mock_mode_meta = state.get("project_metadata", {}).get("mock_mode", "").upper()
    if env_mock != "false":
        violations.append(f"[READINESS-MOCK] .env の VITE_ENABLE_MOCK が false ではありません (現状: {env_mock})。")
    if mock_mode_meta != "DISABLED":
        violations.append(f"[READINESS-MOCK] project_state.json の mock_mode が DISABLED ではありません (現状: {mock_mode_meta})。")

    qa_path = root / "metrics" / "qa_runtime_evidence.json"
    if not qa_path.is_file():
        violations.append("[READINESS-QA] 実結合QA実行証跡 (metrics/qa_runtime_evidence.json) が存在しません。")
    else:
        try:
            qa_data = json.loads(qa_path.read_text(encoding="utf-8"))
            stored_cs = qa_data.get("sha256_checksum") or qa_data.get("evidence_checksum")
            payload = {k: v for k, v in qa_data.items() if k not in ("sha256_checksum", "evidence_checksum")}
            calc_cs = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            if not stored_cs or stored_cs != calc_cs:
                violations.append("[READINESS-QA] metrics/qa_runtime_evidence.json のSHA-256署名検証に失敗しました。")
            if not qa_data.get("mock_mode_disabled"):
                violations.append("[READINESS-QA] metrics/qa_runtime_evidence.json で mock_mode_disabled が true になっていません。")
            if qa_data.get("overall_status") != "PASS":
                violations.append(f"[READINESS-QA] overall_status が PASS ではありません (現状: {qa_data.get('overall_status')})。")
        except Exception as e:
            violations.append(f"[READINESS-QA] metrics/qa_runtime_evidence.json の解析に失敗しました: {e}")

    violations.extend(run_live_invariant_probe(root))
    return violations


def run_live_invariant_probe(root: Path) -> list[str]:
    """Stage 2: Live Invariant Probe - バックエンド独立プロセス一時起動＆実DBクエリ疎通検証"""
    backend_dirs = [
        (root / "backend" / "app" / "main.py", "backend.app.main:app", root),
        (root / "backend" / "core" / "main.py", "core.main:app", root / "backend"),
        (root / "backend" / "main.py", "backend.main:app", root),
    ]
    target_entry = next(((fp, ms, cd) for fp, ms, cd in backend_dirs if fp.is_file()), None)
    if not target_entry:
        return []

    _, module_spec, cwd_dir = target_entry
    probe_port = 8999
    for p in range(8999, 9050):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                probe_port = p
                break

    env = os.environ.copy()
    cur_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = os.pathsep.join([str(root), str(root / "backend")] + ([cur_pp] if cur_pp else []))
    cmd = [sys.executable, "-m", "uvicorn", module_spec, "--port", str(probe_port)]
    process, violations = None, []
    try:
        process = subprocess.Popen(cmd, cwd=str(cwd_dir), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        start_time, timeout, success, last_error = time.time(), 15.0, False, ""
        probe_urls = [
            f"http://127.0.0.1:{probe_port}/api/health?deep=true",
            f"http://127.0.0.1:{probe_port}/health?deep=true",
        ]
        while time.time() - start_time < timeout:
            ret = process.poll()
            if ret is not None:
                last_error = f"プロセスが予期せず終了しました (Exit Code: {ret}):\n{process.stderr.read().strip()}"
                break
            for url in probe_urls:
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=1.0) as resp:
                        if resp.status == 200:
                            data = json.loads(resp.read().decode("utf-8"))
                            db_info = data.get("database", {})
                            db_ok = db_info.get("connected", True) if isinstance(db_info, dict) else (db_info == "connected")
                            if data.get("status") in ("healthy", "ok") and db_ok:
                                success = True
                                break
                except Exception as e:
                    last_error = str(e)
            if success:
                break
            time.sleep(0.5)
        if not success:
            if not last_error and process.poll() is None:
                last_error = "15秒以内に Deep Health Probe (HTTP 200 OK) に応答しませんでした。"
            violations.append(f"[READINESS-PROBE] Live Invariant Probe に失敗しました:\n{last_error}")
    except Exception as e:
        violations.append(f"[READINESS-PROBE] Live Invariant Probe 実行中に例外が発生しました: {e}")
    finally:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
    return violations


def cmd_verify_review_readiness(_args):
    state = load_state()
    violations = check_review_readiness(state)
    if violations:
        print("🚨 [READINESS BLOCKED] 実機レビュー準備検査 (verify-review-readiness) で違反を検出しました:", file=sys.stderr)
        for v in violations:
            print(f"  • {v}", file=sys.stderr)
        sys.exit(1)
    print("✅ [READINESS PASS] 実機レビュー (REV-4) 移行準備検査をすべてクリアしました。")
    sys.exit(0)
