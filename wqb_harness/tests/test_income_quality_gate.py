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
    s = _sim(returns=0.0373, turnover=0.036, margin_bps=20.7)
    r = evaluate_income_quality(s)
    assert not r["passed"]
    assert "LOW_RETURNS" in r["hard_reasons"]
    assert "LOW_TVR_ZOMBIE" in r["hard_reasons"]
    assert r["prescription"] == (
        "SWITCH_NEUTRALIZATION_OR_REMOVE_TRADE_WHEN_NEG1_DO_NOT_INCREASE_DECAY"
    )
    screen = qg.screen([s])
    assert screen["verdict"] == "REJECT"
    reasons = " ".join(screen["rejected"][0]["reasons"])
    assert "LOW_RETURNS" in reasons and "LOW_TVR_ZOMBIE" in reasons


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
