"""§5.1: income quality gate regression tests."""
from __future__ import annotations

import pytest

from wqb_harness import quality_gate as qg
from wqb_harness.core.gates import evaluate_income_quality
from wqb_harness.core.models import SimResult, SimSettings


def _sim(**kw):
    base = dict(
        alpha_id="XgVgPpw0", expression="rank(close)",
        settings=SimSettings(),
        pnl_series={"2024-01-01": 0.0, "2024-01-02": 1.0}, checks=[],
    )
    base.update(kw)
    return SimResult(**base)


def test_zombie_sample_is_rejected_with_prescription():
    """L5: a real ZOMBIE is <1% turnover with no risk-adjusted return.

    The old sample (returns 3.7% / turnover 3.6%) was killed for being "low return",
    but 3.7% return at 3.6% turnover with a positive Calmar is a legitimate slow
    ballast factor - exactly the false positive this refactor removes. The zombie
    contract is now anchored on the two genuine death conditions.
    """
    zombie = _sim(returns=0.01, turnover=0.005, drawdown=0.02, margin_bps=20.7)
    r = evaluate_income_quality(zombie)
    assert not r["passed"]
    assert "LOW_TVR_ZOMBIE" in r["hard_reasons"]
    assert r["prescription"] == (
        "SWITCH_NEUTRALIZATION_OR_REMOVE_TRADE_WHEN_NEG1_DO_NOT_INCREASE_DECAY"
    )
    screen = qg.screen([zombie])
    assert screen["verdict"] == "REJECT"
    reasons = " ".join(screen["rejected"][0]["reasons"])
    assert "LOW_TVR_ZOMBIE" in reasons

    # The slow-but-healthy ballast factor now PASSES (Calmar based).
    ballast = _sim(returns=0.0373, turnover=0.036, drawdown=0.015, margin_bps=20.7)
    rb = evaluate_income_quality(ballast)
    assert rb["passed"] is True, rb["hard_reasons"]
    assert rb["calmar"] > 1.0


def test_sweet_spot_alpha_passes():
    s = _sim(returns=0.096, drawdown=0.06, turnover=0.16, margin_bps=12.0)
    r = evaluate_income_quality(s)
    assert r["passed"]
    assert qg.screen([s])["verdict"] == "PASS"


def test_stale_trade_when_warns():
    s = _sim(
        returns=0.10, drawdown=0.05, turnover=0.06, margin_bps=12.0,
        expression="trade_when(cond, signal, -1)",
    )
    r = evaluate_income_quality(s)
    assert "STALE_HOLDING_RISK" in r["warnings"]
