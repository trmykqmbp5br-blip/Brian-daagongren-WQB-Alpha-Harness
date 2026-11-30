"""T20 ops helper tests (offline)."""
from __future__ import annotations

from pathlib import Path

from wqb_harness.core.logging_setup import configure
from wqb_harness.core.ops import backup_kb, check_disk, write_heartbeat
from wqb_harness.core.storage import StorageManager


def test_logging_rotating(tmp_path: Path) -> None:
    root = configure(tmp_path / "logs")
    assert (tmp_path / "logs" / "harness.log").exists()
    # calling twice must not duplicate handlers
    before = len(root.handlers)
    configure(tmp_path / "logs")
    assert len(root.handlers) == before


def test_backup_kb_and_disk(tmp_path: Path) -> None:
    kb = tmp_path / "kb"
    kb.mkdir()
    (kb / "a.md").write_text("x", encoding="utf-8")
    z = backup_kb(kb, tmp_path / "backups")
    assert z is not None and z.exists()
    free, low = check_disk(tmp_path)
    assert free >= 0 and isinstance(low, bool)


def test_heartbeat(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "state.db")
    write_heartbeat(st)
    with st._connect() as conn:
        assert conn.execute("SELECT value FROM daemon_state WHERE key='heartbeat'").fetchone()
