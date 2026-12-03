"""Dataset yield is an OBSERVATION surface, not a verdict engine.

An earlier revision decided which datasets were "exhausted" and skipped them
automatically. It was reverted: the corpus spans 4 days and each dataset was
explored for 1-2 of them, so zero yield meant "not shipped yet" far more often
than "dead". These tests pin the weaker, correct contract.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.dataset_triage import (
    dataset_effectiveness,
    dataset_report,
    dataset_yield_view,
    format_report_md,
)

CFG = load_settings()


def _mk(tmp_path: Path) -> StorageManager:
    return StorageManager(db_path=tmp_path / "t.db", config=CFG)


def _add(st: StorageManager, dataset: str, n: int, *, sharpe: float,
         day: str = "2026-12-03", region: str = "DEU", delay: int = 1) -> None:
    with st._connect() as conn:
        for i in range(n):
            conn.execute(
                "INSERT INTO alphas_record (md5_hash, alpha_id, expression, "
                "canonical_expression, region, delay, universe, neutralization, decay, "
                "truncation, dataset_id, sharpe, status, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (f"{dataset}-{day}-{i}", f"A{dataset}{day}{i}",
                 f"rank(f{i})", f"rank(f{i})", region, delay, "TOP500",
                 "INDUSTRY", 6, 0.03, dataset, sharpe, "QUICK_SIMULATED",
                 f"{day} 04:00:00"),
            )


def test_effectiveness_ranks_by_hit_rate(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    _add(st, "low", 40, sharpe=0.2)
    _add(st, "high", 40, sharpe=1.9)
    rows = dataset_effectiveness(st, region="DEU", delay=1, min_sims=10, cfg=CFG)
    assert [r["dataset_id"] for r in rows][0] == "high"
    assert rows[0]["hit_rate"] == 1.0


def test_thin_sample_is_marked_too_early_not_dead(tmp_path: Path) -> None:
    """One day of exploration is not evidence - the module must say so."""
    st = _mk(tmp_path)
    _add(st, "fresh", 60, sharpe=0.3, day="2026-12-03")
    rep = dataset_report(st, region="DEU", delay=1, cfg=CFG)
    row = {r["dataset_id"]: r for r in rep["datasets"]}["fresh"]
    assert row["days_explored"] == 1
    assert row["evidence_sufficient"] is False
    assert row["needs_review"] is False
    assert "too early" in row["note"]


def test_deep_zero_yield_is_flagged_for_review_but_not_banned(tmp_path: Path) -> None:
    """With enough evidence it is worth a look - but nothing is blocked."""
    st = _mk(tmp_path)
    for d in ("2026-12-01", "2026-12-02", "2026-12-03"):
        _add(st, "deepdead", 120, sharpe=0.2, day=d)
    rep = dataset_report(st, region="DEU", delay=1, cfg=CFG)
    row = {r["dataset_id"]: r for r in rep["datasets"]}["deepdead"]
    assert row["evidence_sufficient"] is True
    assert row["needs_review"] is True
    assert "worth a look" in row["note"]
    # the report never returns a block/abandon signal
    assert "exhausted" not in row
    assert "verdict" not in row


def test_report_renders_table(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    _add(st, "good", 40, sharpe=1.9)
    md = format_report_md(dataset_report(st, region="DEU", delay=1, cfg=CFG))
    assert "Dataset Yield" in md and "good" in md and "days" in md


def test_yield_view_is_constant_size(tmp_path: Path) -> None:
    """KB 45182799569559: the L2 digest must not grow with the corpus."""
    st = _mk(tmp_path)
    small = dataset_yield_view(st, region="DEU", delay=1, cfg=CFG)
    assert len(small["digest_markdown"].splitlines()) <= 20
    for i in range(30):
        _add(st, f"ds{i}", 5, sharpe=0.5 + i % 3)
    big = dataset_yield_view(st, region="DEU", delay=1, cfg=CFG)
    assert len(big["digest_markdown"].splitlines()) <= 20


def test_no_auto_skip_helper_remains() -> None:
    """The auto-skip entry points must be gone, not merely unused."""
    import wqb_harness.pipelines.dataset_triage as dt

    assert not hasattr(dt, "exhausted_dataset_ids")
    assert not hasattr(dt, "triage_datasets")