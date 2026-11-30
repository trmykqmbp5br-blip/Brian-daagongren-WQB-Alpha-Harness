"""Unit tests for Task 4: Local Vectorized SelfCorr and GM Multi-Channel Decay Pruning."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.local_corr import compute_local_self_corr, multichannel_decay_prune
from wqb_harness.core.models import SimResult, SimSettings


def _make_cum_pnl(daily_returns: np.ndarray, start: str = "2022-01-03") -> dict[str, float]:
    dates = pd.bdate_range(start=start, periods=len(daily_returns) + 1)
    cum = np.concatenate([[0.0], np.cumsum(daily_returns)])
    return {d.strftime("%Y-%m-%d"): float(v) for d, v in zip(dates, cum)}


def test_compute_local_self_corr_perfect_and_independent() -> None:
    rng = np.random.default_rng(42)
    n = 600
    base_ret = rng.normal(0.001, 0.01, size=n)
    indep_ret = rng.normal(0.001, 0.01, size=n)

    cand_pnl = _make_cum_pnl(base_ret)
    os_pnls = {
        "OS_PERFECT": _make_cum_pnl(base_ret * 2.5),  # scaled identical daily returns -> corr == 1.0
        "OS_INDEP": _make_cum_pnl(indep_ret),
    }

    max_corr, best_id = compute_local_self_corr(cand_pnl, os_pnls, rolling_years=4, pnl_is_cumulative=True)
    assert best_id == "OS_PERFECT"
    assert max_corr == pytest.approx(1.0, abs=1e-6)

    # Against only the independent series, correlation should be near 0.0
    indep_corr, indep_id = compute_local_self_corr(
        cand_pnl, {"OS_INDEP": os_pnls["OS_INDEP"]}, rolling_years=4, pnl_is_cumulative=True
    )
    assert indep_id == "OS_INDEP"
    assert abs(indep_corr) < 0.12

    # Empty OS history returns (0.0, None)
    assert compute_local_self_corr(cand_pnl, {}) == (0.0, None)


def test_compute_local_self_corr_respects_rolling_years_window() -> None:
    # 6 years of trading days (~1560 business days)
    # First 2 years (outside 4y window): perfectly correlated
    # Last 4 years (inside 4y window): independent/orthogonal
    rng = np.random.default_rng(7)
    n_old = 520
    n_recent = 1040
    old_shared = rng.normal(0, 1, size=n_old)
    recent_a = rng.normal(0, 1, size=n_recent)
    # Make recent_b strictly orthogonal to recent_a
    recent_b = rng.normal(0, 1, size=n_recent)
    recent_b = recent_b - (np.dot(recent_b, recent_a) / np.dot(recent_a, recent_a)) * recent_a

    cand = _make_cum_pnl(np.concatenate([old_shared, recent_a]), start="2020-01-01")
    os_alpha = _make_cum_pnl(np.concatenate([old_shared, recent_b]), start="2020-01-01")

    corr_4y, _ = compute_local_self_corr(cand, {"OS_OLD_MATCH": os_alpha}, rolling_years=4)
    assert abs(corr_4y) < 0.08


def _correlated_series(base: np.ndarray, target_corr: float, rng: np.random.Generator) -> np.ndarray:
    """Construct a unit-variance vector with exact sample correlation ``target_corr`` to ``base``."""
    b = base - base.mean()
    b = b / np.linalg.norm(b)
    noise = rng.normal(0, 1, size=len(base))
    noise = noise - noise.mean()
    noise = noise - np.dot(noise, b) * b
    noise = noise / np.linalg.norm(noise)
    return target_corr * b + np.sqrt(1.0 - target_corr**2) * noise


def test_multichannel_decay_prune_thresholds_and_union() -> None:
    cfg = load_settings()
    settings = SimSettings()
    rng = np.random.default_rng(123)
    n_days = 500
    dates = pd.bdate_range("2023-01-02", periods=n_days)

    # Create 10 mutually orthogonal base alphas (A01..A10) so all 10 enter rank 1..10
    Q, _ = np.linalg.qr(rng.normal(0, 1, size=(n_days, 12)))
    pnl_cols: dict[str, np.ndarray] = {}
    candidates: list[SimResult] = []

    for i in range(10):
        aid = f"A{i+1:02d}"
        pnl_cols[aid] = Q[:, i]
        candidates.append(
            SimResult(
                alpha_id=aid,
                expression=f"rank(f{i+1})",
                settings=settings,
                sharpe=3.0 - i * 0.1,
                fitness=2.0 - i * 0.05,
                margin_bps=30.0 - i * 1.0,
            )
        )

    # Candidate EARLY_PASS: high sharpe (ranked #2), corr=0.82 with A01 (< 0.85 threshold for rank <= 5) -> PASS
    pnl_cols["EARLY_PASS"] = _correlated_series(Q[:, 0], 0.82, rng)
    candidates.append(
        SimResult(
            alpha_id="EARLY_PASS",
            expression="rank(f_early_pass)",
            settings=settings,
            sharpe=2.95,
            fitness=0.5,
            margin_bps=5.0,
        )
    )

    # Candidate LATE_REJECT: low across all 3 channels (evaluated at rank > 10 where threshold=0.75),
    # corr=0.78 with A01 (>= 0.75) -> REJECTED across all 3 channels!
    pnl_cols["LATE_REJECT"] = _correlated_series(Q[:, 0], 0.78, rng)
    candidates.append(
        SimResult(
            alpha_id="LATE_REJECT",
            expression="rank(f_late_reject)",
            settings=settings,
            sharpe=0.5,
            fitness=0.3,
            margin_bps=4.0,
        )
    )

    # Candidate MARGIN_HERO: low sharpe & fitness (evaluated late in those channels -> rejected by 0.75),
    # BUT #1 in margin channel -> enters via margin channel and survives in 3-channel union!
    pnl_cols["MARGIN_HERO"] = _correlated_series(Q[:, 0], 0.78, rng)
    candidates.append(
        SimResult(
            alpha_id="MARGIN_HERO",
            expression="rank(f_margin_hero)",
            settings=settings,
            sharpe=0.4,
            fitness=0.2,
            margin_bps=99.0,
        )
    )

    pnl_matrix = pd.DataFrame(pnl_cols, index=dates)
    pruned = multichannel_decay_prune(candidates, pnl_matrix, cfg, pnl_is_cumulative=False)
    pruned_ids = {c.alpha_id for c in pruned}

    assert "EARLY_PASS" in pruned_ids   # Rank <= 5 uses 0.85 threshold (0.82 < 0.85)
    assert "LATE_REJECT" not in pruned_ids  # Rank > 10 uses 0.75 threshold (0.78 >= 0.75)
    assert "MARGIN_HERO" in pruned_ids  # Saved by margin channel in 3-channel union


def test_multichannel_decay_prune_blocks_negative_mirror_while_self_corr_stays_signed() -> None:
    cfg = load_settings()
    settings = SimSettings()
    rng = np.random.default_rng(99)
    n_days = 400
    dates = pd.bdate_range("2023-01-02", periods=n_days)

    base = rng.normal(0.001, 0.01, size=n_days)
    mirror = -base  # exact -1.0 mirror alpha

    c1 = SimResult(alpha_id="POS_ORIG", expression="rank(a)", settings=settings, sharpe=2.5, fitness=1.8, margin_bps=20.0)
    c2 = SimResult(alpha_id="NEG_MIRROR", expression="-rank(a)", settings=settings, sharpe=2.4, fitness=1.7, margin_bps=19.0)

    pnl_matrix = pd.DataFrame({"POS_ORIG": base, "NEG_MIRROR": mirror}, index=dates)
    pruned = multichannel_decay_prune([c1, c2], pnl_matrix, cfg, pnl_is_cumulative=False)
    assert [c.alpha_id for c in pruned] == ["POS_ORIG"]

    # Meanwhile compute_local_self_corr preserves signed max(corr)
    corr, aid = compute_local_self_corr(
        _make_cum_pnl(mirror),
        {"OS_ORIG": _make_cum_pnl(base)},
        rolling_years=4,
        pnl_is_cumulative=True,
    )
    assert aid == "OS_ORIG"
    assert corr == pytest.approx(-1.0, abs=1e-6)

