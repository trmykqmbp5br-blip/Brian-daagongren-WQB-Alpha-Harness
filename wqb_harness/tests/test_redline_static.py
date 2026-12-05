"""§5.4: constitution / redline static checks."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_constitution_command_passes():
    proc = subprocess.run(
        [sys.executable, "-m", "wqb_harness.cli", "state", "check-constitution"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "AGENTS.md:" in proc.stdout and "[OK]" in proc.stdout


def test_unified_cli_never_calls_submit_authorized_alphas():
    """The only submission outlet is the Web confirmation desk."""
    cli = (ROOT / "wqb_harness" / "cli.py").read_text(encoding="utf-8")
    assert "submit_authorized_alphas" not in cli
    # Legacy harness_cli may call it only behind explicit human authorization.
    legacy = (ROOT / "wqb_harness" / "pipelines" / "harness_cli.py").read_text(encoding="utf-8")
    assert "i_authorize_submit" in legacy
