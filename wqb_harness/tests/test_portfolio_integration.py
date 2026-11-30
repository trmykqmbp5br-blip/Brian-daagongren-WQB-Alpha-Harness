"""T06 integration checks: immediate scoring, PROMISING by score, rescore CLI."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.enhancer import SimBudgetTracker, TieredEnhancerPipeline
from wqb_harness.tests.test_enhancer import _MockSimAdapter, _seed_n


def _cfg() -> dict[str, Any]:
    cfg = load_settings()
    cfg["portfolio_objective"]["min_overlap_days"] = 10
    cfg["portfolio_objective"]["min_delta_for_promising"] = 0.0
    return cfg


def test_every_backtest_is_scored_and_stored(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "state.db")
    _seed_n(storage, 4)
    cfg = _cfg()
    templates = {"tier1_templates": ["rank({x})"], "tier2_templates": [], "tier3_templates": []}
    adapter = _MockSimAdapter(tmp_path)
    pipeline = TieredEnhancerPipeline(adapter, storage, config=cfg, templates=templates)
    pipeline.run("USA", 1, "TOP3000", "fundamental6", budget=SimBudgetTracker(4))
    with storage._connect() as conn:
        rows = conn.execute(
            "SELECT portfolio_score, score_version, scored_at, pnl_json FROM alphas_record WHERE tier < 9"
        ).fetchall()
    assert rows
    assert all(r["portfolio_score"] is not None for r in rows)
    assert all(r["score_version"] == "v1" and r["scored_at"] for r in rows)
    assert all(r["pnl_json"] for r in rows)


def test_overview_orders_by_score(tmp_path: Path) -> None:
    from wqb_harness.web.server import HarnessAppContext
    storage = StorageManager(db_path=tmp_path / "state.db")
    s = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")
    dates = pd.bdate_range("2024-01-02", periods=300)
    for aid, sh in [("LOW", 0.5), ("HIGH", 2.0)]:
        cum = np.cumsum(np.random.default_rng(1).normal(0, 0.01, len(dates)))
        pnl = {d.strftime("%Y-%m-%d"): float(v) for d, v in zip(dates, cum)}
        storage.record_sim_result(
            SimResult(alpha_id=aid, expression=f"rank({aid.lower()}_x)", settings=s, sharpe=sh, pnl_series=pnl),
            dataset_id="d",
        )
    storage.update_alpha_score("HIGH", type("R", (), {"delta_sharpe": 1.0, "score": 1.0, "max_corr": 0.0, "version": "v1"})())
    storage.update_alpha_score("LOW", type("R", (), {"delta_sharpe": -1.0, "score": -1.0, "max_corr": 0.0, "version": "v1"})())
    ctx = HarnessAppContext(data_dir=tmp_path, config=_cfg())
    # Copy records into the app's expected DB name.
    import shutil
    shutil.copy(tmp_path / "state.db", tmp_path / "wqb_dry_run_state.db")
    ov = ctx.build_overview(region="USA", dataset="d", dry_run=True)
    ids = [a["alpha_id"] for a in ov["alphas"]]
    assert ids[:2] == ["HIGH", "LOW"]
