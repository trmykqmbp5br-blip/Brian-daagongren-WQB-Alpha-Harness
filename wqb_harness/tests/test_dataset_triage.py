"""Dataset triage must stop the harness pouring simulations into dead datasets."""
from __future__ import annotations

from pathlib import Path

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.dataset_triage import (
    dataset_effectiveness,
    exhausted_dataset_ids,
    format_triage_md,
    triage_datasets,
)

CFG = load_settings()


def _mk(tmp_path: Path) -> StorageManager:
    return StorageManager(db_path=tmp_path / "t.db", config=CFG)


def _add(st: StorageManager, dataset: str, n: int, *, sharpe: float,
         region: str = "DEU", delay: int = 1, minute: int = 0) -> None:
    """Insert n simulated rows for one dataset at one batch minute."""
    with st._connect() as conn:
        for i in range(n):
            conn.execute(
                "INSERT INTO alphas_record (md5_hash, alpha_id, expression, "
                "canonical_expression, region, delay, universe, neutralization, decay, "
                "truncation, dataset_id, sharpe, status, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    f"{dataset}-{minute}-{i}", f"A{dataset}{minute}{i}",
                    f"rank(f{i})", f"rank(f{i})", region, delay, "TOP500",
                    "INDUSTRY", 6, 0.03, dataset,
                    sharpe, "QUICK_SIMULATED",
                    f"2026-12-03 04:{minute:02d}:00",
                ),
            )


def test_dead_dataset_flagged_exhausted(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    _add(st, "good", 40, sharpe=1.9, minute=1)
    _add(st, "dead", 80, sharpe=0.3, minute=2)
    res = triage_datasets(st, region="DEU", delay=1, cfg=CFG)
    by_id = {r["dataset_id"]: r for r in res["datasets"]}
    assert by_id["dead"]["verdict"] == "exhausted"
    assert by_id["good"]["verdict"] == "continue"
    skipped = exhausted_dataset_ids(st, region="DEU", delay=1, cfg=CFG)
    assert "dead" in skipped
    assert "good" not in skipped


def test_thin_sample_is_not_condemned(tmp_path: Path) -> None:
    """0 hits out of a handful of sims is unknown, not dead.

    The baseline is the region-wide hit rate, so a realistic mix is needed: with a
    single all-hit dataset the baseline is 100% and even 0/20 looks conclusive.
    """
    st = _mk(tmp_path)
    _add(st, "good", 20, sharpe=1.9, minute=1)
    _add(st, "meh", 300, sharpe=0.4, minute=2)
    _add(st, "thin", 20, sharpe=0.4, minute=3)
    res = triage_datasets(st, region="DEU", delay=1, cfg=CFG)
    by_id = {r["dataset_id"]: r for r in res["datasets"]}
    assert by_id["thin"]["verdict"] == "continue", by_id["thin"]
    # ...while a dataset with a long, wholly barren history IS condemned.
    assert by_id["meh"]["verdict"] == "exhausted", by_id["meh"]


def test_barren_streak_triggers_triage_not_exhaustion(tmp_path: Path) -> None:
    """A dataset with an earlier hit but two barren batches goes to triage."""
    st = _mk(tmp_path)
    _add(st, "good", 40, sharpe=0.9, minute=1)
    _add(st, "mixed", 30, sharpe=1.9, minute=2)
    _add(st, "mixed", 30, sharpe=0.5, minute=3)
    _add(st, "mixed", 30, sharpe=0.5, minute=4)
    res = triage_datasets(st, region="DEU", delay=1, cfg=CFG)
    by_id = {r["dataset_id"]: r for r in res["datasets"]}
    assert by_id["mixed"]["hits"] == 30
    assert by_id["mixed"]["consecutive_barren_batches"] >= 2
    assert by_id["mixed"]["verdict"] == "triage", by_id["mixed"]


def test_effectiveness_ranks_by_hit_rate(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    _add(st, "low", 40, sharpe=0.2, minute=1)
    _add(st, "high", 40, sharpe=1.9, minute=2)
    rows = dataset_effectiveness(st, region="DEU", delay=1, min_sims=10, cfg=CFG)
    assert [r["dataset_id"] for r in rows][0] == "high"
    assert rows[0]["hit_rate"] == 1.0


def test_report_renders_buckets(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    _add(st, "good", 40, sharpe=1.9, minute=1)
    _add(st, "dead", 90, sharpe=0.2, minute=2)
    md = format_triage_md(triage_datasets(st, region="DEU", delay=1, cfg=CFG))
    assert "Exhausted" in md and "dead" in md and "Continue" in md
    assert "simulations spent on exhausted datasets" in md


def test_waste_ratio_reported(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    _add(st, "good", 20, sharpe=1.9, minute=1)
    _add(st, "dead", 60, sharpe=0.2, minute=2)
    s = triage_datasets(st, region="DEU", delay=1, cfg=CFG)["summary"]
    assert s["sims_wasted_on_exhausted"] == 60
    assert s["waste_ratio"] == pytest.approx(60 / 80, abs=0.01)