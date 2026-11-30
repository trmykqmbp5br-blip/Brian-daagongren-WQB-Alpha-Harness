"""T05 portfolio scoring unit tests (offline)."""
from __future__ import annotations

import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from wqb_harness.core.local_corr import compute_portfolio_marginal_sharpe
from wqb_harness.core.portfolio_score import PortfolioBaseline, ScoreResult
from wqb_harness.core.storage import StorageManager


def _pnl(days: int, seed: int, drift: float = 1.0) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    start = date(2020, 1, 2)
    cum = 100.0
    out: dict[str, float] = {}
    for i in range(days):
        cum += drift + float(rng.normal(0, 1))
        out[str(start + timedelta(days=i))] = round(cum, 4)
    return out


def _cfg(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "portfolio_objective": {
            "scope": "all_regions", "rolling_years": 4, "min_overlap_days": 10,
            "decay_multiplier": 0.5, "corr_soft": 0.5, "corr_hard": 0.7,
            "min_delta_for_promising": 0.0, "min_delta_for_review": 0.01, "score_version": "v1",
        }
    }
    base["portfolio_objective"].update(overrides)
    return base


def _score(baseline: PortfolioBaseline, pnl: dict[str, float], **kw: Any) -> ScoreResult:
    return baseline.score(pnl, yearly_stats=kw.get("yearly_stats"), sharpe=kw.get("sharpe"),
                          turnover=kw.get("turnover"), expr=kw.get("expr", "rank(close)"))


def test_matches_legacy_marginal_sharpe() -> None:
    os_pnls = {"A": _pnl(600, 1), "B": _pnl(600, 2)}
    cand = _pnl(600, 3)
    baseline = PortfolioBaseline(os_pnls, _cfg())
    mine = _score(baseline, cand)
    legacy = compute_portfolio_marginal_sharpe(cand, os_pnls)
    assert mine.delta_sharpe is not None
    assert legacy["delta_portfolio_sharpe"] is not None
    assert abs(mine.delta_sharpe - float(legacy["delta_portfolio_sharpe"])) < 1e-4


def test_identical_candidate_delta_non_positive() -> None:
    pnl = _pnl(600, 7)
    baseline = PortfolioBaseline({"A": pnl}, _cfg())
    assert (_score(baseline, pnl).delta_sharpe or 0.0) <= 0.0


def test_uncorrelated_positive_candidate_delta_positive() -> None:
    os_pnls = {"A": _pnl(800, 10, drift=1.5)}
    cand = _pnl(800, 99, drift=1.5)
    baseline = PortfolioBaseline(os_pnls, _cfg())
    assert (_score(baseline, cand).delta_sharpe or 0.0) > 0.0


def test_empty_os_uses_own_sharpe() -> None:
    baseline = PortfolioBaseline({}, _cfg())
    r = _score(baseline, _pnl(600, 5))
    assert r.base_sharpe is None and r.max_corr == 0.0
    assert r.delta_sharpe is not None and r.delta_sharpe > 0.0


def test_corr_hard_force_score_zero() -> None:
    pnl = _pnl(600, 21)
    baseline = PortfolioBaseline({"A": pnl}, _cfg(corr_soft=0.4, corr_hard=0.6))
    r = _score(baseline, dict(pnl))
    # Identical to OS -> high corr, delta ~0, score <= 0
    assert (r.score or 0.0) <= 0.0


def test_min_overlap_none(tmp_path: Path) -> None:
    baseline = PortfolioBaseline({"A": _pnl(600, 31)}, _cfg(min_overlap_days=9999))
    assert _score(baseline, _pnl(600, 32)).score is None


def test_score_version_recorded_and_storage_roundtrip(tmp_path: Path) -> None:
    from wqb_harness.core.models import SimResult, SimSettings
    storage = StorageManager(db_path=tmp_path / "db.sqlite")
    pnls = {"A": _pnl(600, 41)}
    baseline = PortfolioBaseline(pnls, _cfg())
    s = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")
    storage.record_sim_result(SimResult(alpha_id="SCORE1", expression="rank(close)", settings=s, sharpe=1.5), dataset_id="d")
    r = _score(baseline, _pnl(600, 42))
    storage.update_alpha_score("SCORE1", r)
    with storage._connect() as conn:
        row = conn.execute("SELECT portfolio_score, score_version, scored_at FROM alphas_record WHERE alpha_id=?", ("SCORE1",)).fetchone()
    assert row and row["score_version"] == "v1" and row["scored_at"]
    assert storage.get_all_os_pnls() == {}
