"""T08 scheduler/planner/daemon tests (offline)."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.harness_cli import main as cli_main
from wqb_harness.pipelines.planner import Planner
from wqb_harness.pipelines.scheduler import Scheduler


def _sched(tmp_path: Path) -> Scheduler:
    cfg = load_settings()
    st = StorageManager(db_path=tmp_path / "state.db", config=cfg)
    return Scheduler(st, cfg, adapter_factory=lambda: None, llm_factory=lambda: None, stop_file=tmp_path / "STOP")


def test_atomic_claim_single_winner(tmp_path: Path) -> None:
    s = _sched(tmp_path)
    jid = s.enqueue("enhance", {"dataset": "d"}, pool="sim")
    assert jid is not None
    results: list[dict | None] = []
    barrier = threading.Barrier(2)

    def _claim() -> None:
        barrier.wait()
        results.append(s.claim("sim", "w"))

    ts = [threading.Thread(target=_claim) for _ in range(2)]
    for t in ts: t.start()
    for t in ts: t.join()
    winners = [r for r in results if r is not None]
    assert len(winners) == 1


def test_dedup_and_backoff(tmp_path: Path) -> None:
    s = _sched(tmp_path)
    a = s.enqueue("backup", {}, dedup_key="backup:fixed")
    b = s.enqueue("backup", {}, dedup_key="backup:fixed")
    assert a is not None and b is None
    job = s.claim("misc", "w")
    assert job is not None
    s.fail(int(job["id"]), "boom")
    with s.storage._connect() as conn:
        row = conn.execute("SELECT status, not_before, attempts FROM job_queue WHERE id=?", (job["id"],)).fetchone()
    assert row["status"] == "PENDING" and row["attempts"] == 1 and row["not_before"]


def test_recover_stale(tmp_path: Path) -> None:
    s = _sched(tmp_path)
    jid = s.enqueue("backup", {}, pool="misc")
    assert jid is not None
    with s.storage._connect() as conn:
        conn.execute("UPDATE job_queue SET status='RUNNING', heartbeat_at=? WHERE id=?", ("2000-01-01", jid))
    assert s.recover_stale(stale_after_s=60) == 1
    with s.storage._connect() as conn:
        assert conn.execute("SELECT status FROM job_queue WHERE id=?", (jid,)).fetchone()["status"] == "PENDING"


def test_planner_enqueues_daily_and_seed(tmp_path: Path) -> None:
    s = _sched(tmp_path)
    p = Planner(s, s.cfg)
    p.tick()
    stats = s.queue_stats()
    assert stats.get("PENDING", 0) >= 2
    # second tick respects dedup
    p.tick()
    assert s.queue_stats().get("PENDING", 0) <= stats.get("PENDING", 0) + 2


def test_planner_no_daily_backup(tmp_path: Path) -> None:
    cfg = load_settings()
    s = Scheduler(StorageManager(db_path=tmp_path / "state.db", config=cfg), cfg,
                  adapter_factory=lambda: None, llm_factory=lambda: None,
                  stop_file=tmp_path / "STOP")
    Planner(s, cfg).tick()
    with s.storage._connect() as conn:
        rows = conn.execute("SELECT job_type FROM job_queue").fetchall()
    assert all(str(r["job_type"]) != "backup" for r in rows)


def test_planner_weekly_kb_sync_due(tmp_path: Path) -> None:
    cfg = load_settings()
    cfg["daemon"]["kb_sync_weekly_enabled"] = True
    cfg["daemon"]["kb_sync_weekday"] = 0  # Monday, Beijing time
    cfg["daemon"]["kb_sync_hour"] = 2
    s = Scheduler(StorageManager(db_path=tmp_path / "state.db", config=cfg), cfg,
                  adapter_factory=lambda: None, llm_factory=lambda: None,
                  stop_file=tmp_path / "STOP")
    p = Planner(s, cfg)
    from wqb_harness.pipelines import planner as planner_mod

    bj = timezone(timedelta(hours=8))
    fixed = datetime(2026, 12, 1, 3, 0, tzinfo=bj)  # Tuesday 03:00 Beijing

    class _FixedDT:
        @staticmethod
        def now(tz=None):
            return fixed.astimezone(tz) if tz else fixed

        @staticmethod
        def fromisoformat(text):
            return datetime.fromisoformat(text)

    orig = planner_mod.datetime
    planner_mod.datetime = _FixedDT
    try:
        p._set_daemon_state("last_kb_sync", "2026-11-20T18:00:00+00:00")
        p.tick()
    finally:
        planner_mod.datetime = orig
    with s.storage._connect() as conn:
        rows = conn.execute("SELECT job_type, dedup_key FROM job_queue WHERE job_type='kb_sync'").fetchall()
    assert len(rows) == 1
    assert rows[0]["dedup_key"] == "kb-sync"

    planner_mod.datetime = _FixedDT
    try:
        p.tick()
    finally:
        planner_mod.datetime = orig
    with s.storage._connect() as conn:
        rows2 = conn.execute("SELECT id FROM job_queue WHERE job_type='kb_sync'").fetchall()
    assert len(rows2) == 1


def test_daemon_once_cli(tmp_path: Path) -> None:
    db = tmp_path / "dry.db"
    code = cli_main([
        "daemon", "--dry-run", "--once", "--db-path", str(db),
        "--reports-dir", str(tmp_path / "reports"),
    ])
    assert code == 0
    st = StorageManager(db_path=db)
    with st._connect() as conn:
        rows = conn.execute("SELECT job_type, status FROM job_queue").fetchall()
    assert rows
    assert any(r["status"] in {"DONE", "PENDING"} for r in rows)
