"""T10 quota ledger tests (offline)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from wqb_harness.core.quota import QuotaGuard
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.enhancer import SimBudgetTracker


def _guard(tmp_path: Path, day: str = "2026-11-30", **cfg: Any) -> QuotaGuard:
    st = StorageManager(db_path=tmp_path / "state.db")
    cfg2 = {"quota": {"daily_sim_limit": 16, "reset_timezone": "UTC", "reserve_ratio_for_audit": 0.25}}
    cfg2["quota"].update(cfg)
    return QuotaGuard(st, cfg2, now_fn=lambda: datetime.fromisoformat(day + "T12:00:00+00:00"))


def test_reserve_commit_release(tmp_path: Path) -> None:
    g = _guard(tmp_path)
    assert g.today() == "2026-11-30"
    assert g.try_reserve(4) is True
    assert g.remaining_today() == 12
    g.release(4)
    assert g.remaining_today() == 16
    assert g.try_reserve(4) is True
    g.commit(4)
    assert g.remaining_today() == 12


def test_reserve_ratio_for_exploration(tmp_path: Path) -> None:
    g = _guard(tmp_path)
    # exploration cap = 16 * (1-0.25) = 12
    assert g.try_reserve(4, kind="enhance") is True
    assert g.try_reserve(4, kind="enhance") is True
    assert g.try_reserve(4, kind="enhance") is True
    assert g.try_reserve(4, kind="enhance") is False
    assert g.try_reserve(4, kind="audit") is True


def test_concurrent_reserve_never_exceeds(tmp_path: Path) -> None:
    import threading
    g = _guard(tmp_path)
    results: list[bool] = []
    barrier = threading.Barrier(6)

    def _w() -> None:
        barrier.wait()
        results.append(g.try_reserve(4, kind="audit"))

    ts = [threading.Thread(target=_w) for _ in range(6)]
    for t in ts: t.start()
    for t in ts: t.join()
    assert sum(results) == 4
    assert g.remaining_today() == 0


def test_cross_day_reset(tmp_path: Path) -> None:
    g = _guard(tmp_path, "2026-11-30")
    assert g.try_reserve(4) is True
    g.commit(4)
    assert g.remaining_today() == 12
    g2 = QuotaGuard(g.storage, g.cfg, now_fn=lambda: datetime.fromisoformat("2026-12-01T01:00:00+00:00"))
    assert g2.today() == "2026-12-01"
    assert g2.remaining_today() == 16


def test_exhausted_and_budget_integration(tmp_path: Path) -> None:
    g = _guard(tmp_path)
    g.mark_exhausted("platform")
    assert g.exhausted_today() is True
    assert g.try_reserve(4) is False
    g2 = _guard(tmp_path, "2026-12-02")
    tracker = SimBudgetTracker(8, quota=g2)
    assert tracker.can_spend(4) is True
