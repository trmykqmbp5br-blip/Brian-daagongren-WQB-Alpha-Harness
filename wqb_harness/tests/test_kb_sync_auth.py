"""kb_sync auto-login helper tests (offline, fake runner)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.kb_sync import KBSyncManager


class _FakeProc:
    def __init__(self, rc: int = 0) -> None:
        self.returncode = rc
        self.stdout = "{}"
        self.stderr = ""


def test_ensure_cli_auth_uses_runner_without_writing_secrets(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("WQB_EMAIL", "agent@example.com")
    monkeypatch.setenv("WQB_PASSWORD", "secret-not-in-repo")
    kb = KBStore(kb_dir=tmp_path / "kb")
    calls: list[list[str]] = []

    def fake_runner(argv: list[str], **_kw: Any) -> _FakeProc:
        calls.append(argv)
        return _FakeProc(0)

    mgr = KBSyncManager(kb, which_fn=lambda _c: "wqb", runner=fake_runner)
    result = mgr._ensure_cli_auth("wqb")
    assert result["ok"] is True
    assert [c[1] if c[0] == "wqb" and c[1] == "config" else c[1] for c in calls] == ["config", "config", "auth"]
    assert "secret-not-in-repo" not in str(kb.kb_dir)

