"""Unit tests for Task 3: SimBudgetTracker, batch scheduling, Same-Axis Filter, Early Stop, and Resume."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import WQBAdapter
from wqb_harness.pipelines.enhancer import SimBudgetTracker, TieredEnhancerPipeline


class _MockSimAdapter(WQBAdapter):
    """Offline mock adapter returning orthogonal synthetic PnLs so pruning & tiers are deterministic."""

    def __init__(self, tmp_path: Path, *, sharpe_fn: Any = None) -> None:
        super().__init__(data_dir=tmp_path, session=object(), legacy_root=tmp_path)
        self.batches_submitted: list[tuple[list[str], SimSettings]] = []
        self._counter = 0
        self._sharpe_fn = sharpe_fn or (lambda expr, idx: 1.05)
        self._dates = pd.bdate_range("2024-01-02", periods=120)
        rng = np.random.default_rng(2026)
        self._ortho_q, _ = np.linalg.qr(rng.normal(0, 1, size=(120, 60)))

    def submit_multi_simulation(
        self,
        expressions: list[str],
        shared_settings: SimSettings,
        **_kwargs: Any,
    ) -> list[SimResult]:
        assert 2 <= len(expressions) <= 10, f"Enhancer batch out of window: {len(expressions)}"
        self.batches_submitted.append((list(expressions), shared_settings))
        out: list[SimResult] = []
        for expr in expressions:
            self._counter += 1
            col = self._ortho_q[:, self._counter % self._ortho_q.shape[1]]
            cum = np.cumsum(col)
            pnl = {d.strftime("%Y-%m-%d"): float(v) for d, v in zip(self._dates, cum)}
            sh = float(self._sharpe_fn(expr, self._counter))
            out.append(
                SimResult(
                    alpha_id=f"M{self._counter:06d}",
                    expression=expr,
                    settings=shared_settings,
                    sharpe=sh,
                    fitness=max(0.5, sh * 0.75),
                    turnover=0.15,
                    margin_bps=15.0,
                    long_count=200,
                    short_count=200,
                    checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
                    pnl_series=pnl,
                )
            )
        return out


def _seed_n(storage: StorageManager, n: int, dataset_id: str = "fundamental6") -> None:
    for i in range(1, n + 1):
        storage.insert_seed_signal(
            region="USA",
            delay=1,
            universe="TOP3000",
            category="fundamental",
            dataset_id=dataset_id,
            expression=f"f{i} / assets",
            hypothesis=f"Hypothesis {i}",
            fields=[f"f{i}", "assets"],
        )


def test_budget_tracker_stops_gracefully_at_max_sims_8(tmp_path: Path) -> None:
    # Any positive sim budget is legal; only non-positive values are rejected.
    assert SimBudgetTracker(6).max_sims == 6
    with pytest.raises(ValueError):
        SimBudgetTracker(0)

    storage = StorageManager(db_path=tmp_path / "state.db")
    _seed_n(storage, 12)  # 12 seeds, unrestricted would be 2x10-sim batches

    adapter = _MockSimAdapter(tmp_path)
    pipeline = TieredEnhancerPipeline(adapter, storage)
    budget = SimBudgetTracker(8)

    summary = pipeline.run("USA", 1, "TOP3000", "fundamental6", budget=budget)

    # max_sims=8 -> one 8-expression batch (budget-sized), no third call
    assert len(adapter.batches_submitted) == 1
    assert len(adapter.batches_submitted[0][0]) == 8
    assert summary.sims_spent == 8
    assert summary.sims_remaining == 0
    assert summary.budget_exhausted is True


def test_tier2_filters_same_axis_double_neutralization_without_spending_quota(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "state.db")
    _seed_n(storage, 4)

    templates = {
        "tier1_templates": ["rank({x})"],
        "tier2_templates": [
            "group_neutralize(winsorize({x}, std=4), subindustry)",  # same axis as SUBINDUSTRY -> MUST SKIP
            "winsorize({x}, std=4)",
        ],
        "tier3_templates": [],
        "tier3_alt_neutralizations_by_region": {},
    }

    adapter = _MockSimAdapter(tmp_path, sharpe_fn=lambda expr, idx: 1.05)
    pipeline = TieredEnhancerPipeline(adapter, storage, templates=templates)
    summary = pipeline.run(
        "USA", 1, "TOP3000", "fundamental6",
        budget=SimBudgetTracker(16),
        neutralization="SUBINDUSTRY",
    )

    submitted_exprs = [e for batch, _ in adapter.batches_submitted for e in batch]
    assert not any("group_neutralize" in e for e in submitted_exprs)
    assert summary.same_axis_filtered_count >= 4


def test_early_stopping_skips_tier3_when_promising_target_reached(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "state.db")
    _seed_n(storage, 4)

    cfg = load_settings()
    cfg["phase2"]["target_promising_count"] = 4
    # T06: mock PnLs are 120 business days; lower overlap gate so scoring applies.
    cfg["portfolio_objective"]["min_overlap_days"] = 10
    cfg["portfolio_objective"]["min_delta_for_promising"] = -2.0

    templates = {
        "tier1_templates": ["rank({x})"],
        "tier2_templates": ["winsorize({x}, std=4)"],
        "tier3_templates": ["hump({x}, hump=0.01)"],
        "tier3_alt_neutralizations_by_region": {"USA": ["STATISTICAL"]},
    }

    # Tier 0 scores 0.8 (below promising), Tier 1 scores 1.5 (all 4 hit promising bar -> early stop!)
    adapter = _MockSimAdapter(
        tmp_path,
        sharpe_fn=lambda expr, idx: 1.5 if expr.startswith("rank(") else 0.8,
    )
    pipeline = TieredEnhancerPipeline(adapter, storage, config=cfg, templates=templates)
    summary = pipeline.run("USA", 1, "TOP3000", "fundamental6", budget=SimBudgetTracker(32))

    assert summary.early_stopped is True
    assert 3 not in summary.tiers_executed
    assert 2 not in summary.tiers_executed
    assert summary.promising_count >= 4


def test_resume_after_budget_interruption_skips_already_simulated_md5(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "state.db")
    _seed_n(storage, 8)  # 2 batches of 4

    adapter = _MockSimAdapter(tmp_path, sharpe_fn=lambda expr, idx: 0.7)
    templates = {"tier1_templates": [], "tier2_templates": [], "tier3_templates": []}

    # Run 1: budget=4 -> simulates seeds 1..4
    p1 = TieredEnhancerPipeline(adapter, storage, templates=templates)
    s1 = p1.run("USA", 1, "TOP3000", "fundamental6", budget=SimBudgetTracker(4))
    assert s1.sims_spent == 4
    first_batch_exprs = set(adapter.batches_submitted[0][0])

    # Run 2: resume with budget=4 -> skips seeds 1..4, simulates ONLY seeds 5..8
    p2 = TieredEnhancerPipeline(adapter, storage, templates=templates)
    s2 = p2.run("USA", 1, "TOP3000", "fundamental6", budget=SimBudgetTracker(4))
    assert s2.sims_spent == 4
    assert len(adapter.batches_submitted) == 2
    second_batch_exprs = set(adapter.batches_submitted[1][0])
    assert first_batch_exprs.isdisjoint(second_batch_exprs)
