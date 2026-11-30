"""T13 notification tests (offline)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.notifier import Notifier
from wqb_harness.core.storage import StorageManager


def test_notify_and_dedup(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "state.db")
    nt = Notifier(st, load_settings())
    a = nt.notify("review_backlog", "积压", "30 条待确认")
    b = nt.notify("review_backlog", "积压", "again")
    assert a is not None and b is None
    assert nt.unread_count() == 1
    assert nt.list_notifications()[0]["event"] == "review_backlog"


def test_webhook_payload(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("WQB_NOTIFY_WEBHOOK", "https://example.invalid/hook")
    calls: list[tuple[str, str]] = []
    st = StorageManager(db_path=tmp_path / "state.db")
    nt = Notifier(st, load_settings(), http_post=lambda url, body, timeout: calls.append((url, body)))
    nt.notify("quota_exhausted", "额度用完", "今日 16 条已用尽")
    assert len(calls) == 1
    assert "额度用完" in calls[0][1]
