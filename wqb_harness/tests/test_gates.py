"""Unit tests for Task 5: Risk Gates, WebDataScope Strict RA Checks, and Rank/Sign Builders."""
from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.gates import (
    build_rank_sign_batch,
    build_rank_sign_pair_batch,
    build_rank_sign_single_batch,
    build_rank_sign_variants,
    check_dataset_health,
    check_prod_corr_eligibility,
    check_step1_funnel,
    evaluate_ra_checks,
    evaluate_rank_sign_test,
    is_dead_or_invalid_alpha,
)
from wqb_harness.core.models import SimResult, SimSettings


def _sim(**overrides) -> SimResult:
    base = dict(
        alpha_id="A1234567",
        expression="rank(close)",
        settings=SimSettings(region="USA"),
        sharpe=1.8,
        fitness=1.2,
        turnover=0.15,
        margin_bps=14.0,
        long_count=200,
        short_count=200,
        checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
    )
    base.update(overrides)
    return SimResult(**base)


def test_ra_strict_warning_vs_diagnostic_warning() -> None:
    cfg = load_settings()
    strict_names = set(cfg["ra_strict_check_names"])

    # WARNING on LOW_SUB_UNIVERSE_SHARPE -> escalated to FAIL (fail_ra_count == 1)
    fail_cnt, failed, diag = evaluate_ra_checks(
        [{"name": "LOW_SUB_UNIVERSE_SHARPE", "result": "WARNING"}],
        strict_names,
    )
    assert fail_cnt == 1
    assert failed == ["LOW_SUB_UNIVERSE_SHARPE"]
    assert diag == []

    # WARNING on MATCHES_THEMES -> diagnostic only (fail_ra_count == 0)
    fail_cnt2, failed2, diag2 = evaluate_ra_checks(
        [{"name": "MATCHES_THEMES", "result": "WARNING"}],
        strict_names,
    )
    assert fail_cnt2 == 0
    assert failed2 == []
    assert diag2 == ["MATCHES_THEMES"]


def test_dead_alpha_detection_for_20_trailing_zero_pnl_days_and_low_coverage() -> None:
    cfg = load_settings()
    dates = pd.bdate_range("2025-01-02", periods=30)

    # First 10 days change, last 20 days flat (0 incremental change -> dead/flatline)
    cum_vals = [float(i * 10) for i in range(10)] + [90.0] * 20
    flat_pnl = {d.strftime("%Y-%m-%d"): v for d, v in zip(dates, cum_vals)}

    is_dead, reason = is_dead_or_invalid_alpha(_sim(pnl_series=flat_pnl), cfg)
    assert is_dead is True
    assert "20" in reason

    # Active PnL (non-zero tail) -> alive
    active_pnl = {d.strftime("%Y-%m-%d"): float(i * 10) for i, d in enumerate(dates)}
    assert is_dead_or_invalid_alpha(_sim(pnl_series=active_pnl), cfg)[0] is False

    # Coverage < 50 -> invalid
    low_cov, cov_reason = is_dead_or_invalid_alpha(_sim(long_count=20, short_count=25), cfg)
    assert low_cov is True
    assert "coverage" in cov_reason.lower()


def test_step1_funnel_and_prod_corr_eligibility_with_seen_field_threshold() -> None:
    cfg = load_settings()
    assert check_step1_funnel([_sim(sharpe=0.5), _sim(sharpe=-1.1)], cfg) is True
    assert check_step1_funnel([_sim(sharpe=0.5), _sim(sharpe=-0.9)], cfg) is False

    # Standard USA candidate passes with local_sc=0.45 (<= 0.50 single-source
    # limit) and margin=14bps (>= 10bps)
    ok, reasons = check_prod_corr_eligibility(_sim(margin_bps=14.0), 0.45, "USA", cfg)
    assert ok is True
    assert reasons == []

    # Same candidate fails when uses_seen_field=True because strict limit is 0.40
    ok_seen, reasons_seen = check_prod_corr_eligibility(
        _sim(margin_bps=14.0), 0.55, "USA", cfg, uses_seen_field=True
    )
    assert ok_seen is False
    assert any("0.40" in r for r in reasons_seen)

    # IND region requires margin >= 20 bps -> 14 bps rejected
    ok_ind, reasons_ind = check_prod_corr_eligibility(_sim(margin_bps=14.0), 0.20, "IND", cfg)
    assert ok_ind is False
    assert any("20.0 bps" in r for r in reasons_ind)


def test_dataset_health_circuit_breakers() -> None:
    cfg = load_settings()
    ref = date(2026, 11, 30)

    assert check_dataset_health("2026-11-15", "2020-01-01", 0.20, cfg, now=ref)[0] is True

    # Stale > 60 days
    ok_stale, msg_stale = check_dataset_health("2026-09-01", "2020-01-01", 0.20, cfg, now=ref)
    assert ok_stale is False
    assert "stale" in msg_stale.lower()

    # History < 5 years
    ok_hist, msg_hist = check_dataset_health("2026-11-15", "2023-01-01", 0.20, cfg, now=ref)
    assert ok_hist is False
    assert "history" in msg_hist.lower()

    # Zero-sharpe ratio > 50%
    ok_zero, msg_zero = check_dataset_health("2026-11-15", "2020-01-01", 0.65, cfg, now=ref)
    assert ok_zero is False
    assert "zero-sharpe" in msg_zero.lower()


def test_rank_sign_builders_and_evaluator() -> None:
    assert build_rank_sign_variants("close / vwap") == ["rank(close / vwap)", "sign(close / vwap)"]
    assert build_rank_sign_pair_batch("a", "b") == ["rank(a)", "sign(a)", "rank(b)", "sign(b)"]
    assert build_rank_sign_single_batch("a") == ["rank(a)", "sign(a)", "zscore(a)", "ts_decay_linear(a, 5)"]
    batch = build_rank_sign_batch("close / vwap")
    assert len(batch) == 4
    assert batch[:2] == ["rank(close / vwap)", "sign(close / vwap)"]

    assert evaluate_rank_sign_test(2.0, 1.2, 1.0, min_ratio=0.50) is True
    assert evaluate_rank_sign_test(2.0, 1.2, 0.99, min_ratio=0.50) is False
    assert evaluate_rank_sign_test(-1.5, -1.0, -1.0, min_ratio=0.50) is False
