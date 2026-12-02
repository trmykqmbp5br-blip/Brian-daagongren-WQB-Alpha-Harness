"""Mirror code + docs from wqb_harness into the Google Drive sync folder.

Single source of truth for the git hooks (and manual one-off runs).
Used by: .git/hooks/post-commit, .git/hooks/post-merge.

Run manually:  python scripts/gdrive_sync.py
Install hooks: python scripts/gdrive_sync.py --install
"""
from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "wqb_harness"
DST = Path(r"G:\我的云端硬盘\wqb_harness_sync")
EXCLUDED_DIRS = [".git", ".venv", "venv", "__pycache__", ".pytest_cache",
                 "data", "kb", "_archive", "logs", "reports", "workspace"]
EXCLUDED_FILES = ["*.db", "*.db-wal", "*.db-shm", "*.sqlite", "*.pyc", "*.lock", "*.log"]
# The knowledge base as a whole stays local (it holds a ~1 GB community DB and
# runtime-generated playbooks), but kb/rules/ is source: AGENTS.md points at it, so a
# mirror without it leaves the backup with a dangling reference. Mirror exactly those
# files, matching the .gitignore allow-list.
INCLUDE_DIRS = [("kb/rules", "kb/rules")]
HOOK_BODY = """#!/bin/sh
# Auto-mirror code + docs into Google Drive after each commit/merge.
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
PY="$ROOT/.venv/Scripts/python.exe"
SCRIPT="$ROOT/scripts/gdrive_sync.py"
if [ -x "$PY" ] && [ -f "$SCRIPT" ]; then
  "$PY" "$SCRIPT" || true   # never block a commit
fi
exit 0
"""


def mirror() -> int:
    if not SRC.is_dir():
        print(f"[gdrive-sync] source missing: {SRC}", file=sys.stderr)
        return 0  # never block a commit
    DST.mkdir(parents=True, exist_ok=True)
    cmd = ["robocopy", str(SRC), str(DST), "/MIR", "/NFL", "/NDL", "/NJH", "/NP"]
    cmd += ["/XD"] + EXCLUDED_DIRS + ["/XF"] + EXCLUDED_FILES
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    r = subprocess.run(cmd, capture_output=True, env=env, timeout=300)
    ok = r.returncode < 8  # robocopy 0-7 = success
    for rel_src, rel_dst in INCLUDE_DIRS:
        src_dir = SRC / rel_src
        if not src_dir.is_dir():
            continue
        dst_dir = DST / rel_dst
        dst_dir.mkdir(parents=True, exist_ok=True)
        sub_cmd = ["robocopy", str(src_dir), str(dst_dir), "/MIR",
                   "/NFL", "/NDL", "/NJH", "/NP", "/XF", "*.pyc"]
        sub = subprocess.run(sub_cmd, capture_output=True, env=env, timeout=300)
        if sub.returncode >= 8:
            ok = False
            print(f"[gdrive-sync] FAILED to mirror {rel_src}", file=sys.stderr)
    tail = [line.strip() for line in r.stdout.decode("utf-8", "replace").splitlines() if line.strip()]
    summary = " | ".join(tail[-4:])
    status = "OK" if ok else "FAIL"
    # Force ASCII output: hook runs under git/msys where stdout can be GBK.
    safe = lambda s: s.encode("ascii", "replace").decode("ascii")
    print(safe(f"[gdrive-sync] {status} (rc={r.returncode}) -> {DST}"))
    if summary:
        print(safe(f"[gdrive-sync] {summary}"))
    if not ok:
        print(safe(r.stderr.decode("utf-8", "replace")[:500]), file=sys.stderr)
    return 0


def install_hooks() -> int:
    hooks = ROOT / ".git" / "hooks"
    if not hooks.is_dir():
        print(f"[gdrive-sync] no hooks dir: {hooks}", file=sys.stderr)
        return 1
    for name in ("post-commit", "post-merge"):
        p = hooks / name
        p.write_text(HOOK_BODY, encoding="utf-8", newline="\n")
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        print(f"[gdrive-sync] installed {p}")
    return 0


def main() -> int:
    if "--install" in sys.argv:
        return install_hooks()
    return mirror()


if __name__ == "__main__":
    raise SystemExit(main())