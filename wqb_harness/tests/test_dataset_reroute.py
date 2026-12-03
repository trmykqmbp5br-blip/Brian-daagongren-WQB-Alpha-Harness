"""AI abandon verdicts must change scheduling, but only inside a circuit breaker."""
from __future__ import annotations

from pathlib import Path

from wqb_harness.core.config import load_settings
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.dataset_reroute import (
    breaker_status,
    candidate_pool,
    record_reroute,
    reroute_target,
    reset_consecutive,
)

CFG = load_settings()


def _mk(tmp_path: Path) -> StorageManager:
    return StorageManager(db_path=tmp_path / "r.db", config=CFG)


def _seed_fields(st: StorageManager, dataset: str, n: int = 30) -> None:
    with st._connect() as conn:
        for i in range(n):
            conn.execute(
                "INSERT OR IGNORE INTO datafields_cache (region,delay,universe,"
                "instrument_type,dataset_id,field_id,field_type,description,updated_at) "
                "VALUES ('DEU',1,'TOP500','EQUITY',?,?,'MATRIX','f',datetime('now'))",
                (dataset, f"{dataset}_f{i}"),
            )


def test_breaker_trips_after_max_consecutive(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    assert breaker_status(st, region="DEU", delay=1, cfg=CFG)["tripped"] is False
    for i in range(CFG["dataset_reroute"]["max_consecutive"]):
        record_reroute(
            st, region="DEU", delay=1, from_dataset=f"a{i}", to_dataset=f"b{i}",
            reason="test", cfg=CFG,
        )
    b = breaker_status(st, region="DEU", delay=1, cfg=CFG)
    assert b["tripped"] is True
    assert b["consecutive"] >= CFG["dataset_reroute"]["max_consecutive"]


def test_daily_budget_caps_reroutes(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    cap = CFG["dataset_reroute"]["max_per_day"]
    for i in range(cap):
        record_reroute(st, region="DEU", delay=1, from_dataset=f"a{i}",
                       to_dataset=f"b{i}", reason="test", cfg=CFG)
        # reset the streak so only the daily budget is under test
        reset_consecutive(st, region="DEU", delay=1)
    b = breaker_status(st, region="DEU", delay=1, cfg=CFG)
    assert b["used_today"] == cap
    assert b["tripped"] is True
    assert "used today" in b["reason"]


def test_scopes_are_independent(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    for _ in range(CFG["dataset_reroute"]["max_consecutive"]):
        record_reroute(st, region="DEU", delay=1, from_dataset="a", to_dataset="b",
                       reason="test", cfg=CFG)
    assert breaker_status(st, region="DEU", delay=1, cfg=CFG)["tripped"] is True
    # a different delay keeps its own budget
    assert breaker_status(st, region="DEU", delay=0, cfg=CFG)["tripped"] is False
    assert breaker_status(st, region="USA", delay=1, cfg=CFG)["tripped"] is False


def test_reset_clears_consecutive_only(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    record_reroute(st, region="DEU", delay=1, from_dataset="a", to_dataset="b",
                   reason="t", cfg=CFG)
    reset_consecutive(st, region="DEU", delay=1)
    b = breaker_status(st, region="DEU", delay=1, cfg=CFG)
    assert b["consecutive"] == 0
    assert b["used_today"] == 1      # daily spend is NOT refunded by a reset


def test_candidate_pool_includes_cached_datasets(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    _seed_fields(st, "bigds", 40)
    _seed_fields(st, "tinyds", 3)      # below min_fields -> excluded
    pool = candidate_pool(st, region="DEU", delay=1, cfg=CFG)
    assert "bigds" in pool
    assert "tinyds" not in pool


def test_reroute_target_never_returns_an_abandoned_dataset(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    for ds in ("a", "b", "c", "d"):
        _seed_fields(st, ds, 40)
    abandoned = {"a", "b", "c"}
    for _ in range(20):
        pick = reroute_target(
            st, region="DEU", delay=1, abandonded=abandoned, cfg=CFG,
        )
        assert pick is not None
        assert pick not in abandoned


def test_reroute_target_returns_none_when_pool_exhausted(tmp_path: Path) -> None:
    """With every candidate abandoned the caller must fall back to a warning."""
    from wqb_harness.pipelines.dataset_reroute import candidate_pool

    st = _mk(tmp_path)
    _seed_fields(st, "only", 40)
    every = set(candidate_pool(st, region="DEU", delay=1, cfg=CFG)) | {"only"}
    assert every, "the curated candidate_targets pool is never empty"
    assert reroute_target(
        st, region="DEU", delay=1, abandonded=every, cfg=CFG,
    ) is None


def test_disabled_reroute_is_honoured(tmp_path: Path) -> None:
    """enabled=false must fall back to warning-only, not reroute."""
    from wqb_harness.core.task_exchange import TaskExchange
    from wqb_harness.pipelines.orchestrator import compute_next_action

    cfg = dict(CFG)
    cfg["dataset_reroute"] = {**CFG["dataset_reroute"], "enabled": False}
    st = StorageManager(db_path=tmp_path / "o.db", config=cfg)
    # The conductor resolves its target from radar.candidate_targets first, so the
    # abandoned dataset must be one it would actually pick.
    target = str(CFG["radar"]["candidate_targets"][2]).split("/")[3]  # DEU/1/.../model109
    _seed_fields(st, target, 40)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)
    st.record_dataset_verdict(
        region="DEU", delay=1, dataset_id=target, verdict="abandon", reason="dead",
    )
    res = compute_next_action(st, ex, region="DEU", delay=1, cfg=cfg)
    assert res.get("dataset_reroute") is None
    # Either the conductor picked the abandoned one (warning fires) or it picked another
    # candidate on merit; the contract under test is only "no reroute happened".
    assert str(res.get("dataset_id")) == target or res.get("warning") is None