"""Regression: `wqb gate evidence` must report a verdict, not None.

Bug: quality_gate.evidence() returned the completeness dict keyed `status`, while
the CLI (and every sibling gate) read `verdict`. The command therefore printed
"gate evidence verdict=None" and exited 1 for BOTH complete and incomplete
evidence, so an operator could not distinguish a real UNKNOWN from a broken CLI.
"""
from __future__ import annotations

from wqb_harness import quality_gate
from wqb_harness.core.models import SimResult, SimSettings

_OK_CHECKS = [
    {"name": "LOW_SHARPE", "result": "PASS", "value": 1.4, "limit": 1.0},
    {"name": "LOW_FITNESS", "result": "PASS", "value": 0.9, "limit": 0.5},
]
_YEARS = [{"year": 2015 + i, "pnl": float(i + 1) * 100.0} for i in range(8)]


def _sim(checks):
    return SimResult(alpha_id="A1", expression="rank(x)",
                     settings=SimSettings(region="GLB", delay=1),
                     checks=checks, yearly_stats=_YEARS, margin_bps=20.0)


def test_complete_evidence_is_pass():
    out = quality_gate.evidence(_sim(_OK_CHECKS), self_corr=0.3, prod_corr=0.4)
    assert out["verdict"] == "PASS"
    assert out["missing_count"] == 0


def test_missing_yearly_stats_is_unknown_not_none():
    sim = _sim(_OK_CHECKS)
    sim.yearly_stats = None
    out = quality_gate.evidence(sim, self_corr=0.3, prod_corr=0.4)
    assert out["verdict"] == "UNKNOWN"
    assert out["missing_count"] >= 1
    assert out["verdict"] is not None


def test_pending_checks_keep_evidence_unknown():
    checks = _OK_CHECKS + [{"name": "SELF_CORRELATION", "result": "PENDING"}]
    out = quality_gate.evidence(_sim(checks), self_corr=0.3, prod_corr=0.4)
    assert out["verdict"] == "UNKNOWN"
    assert any(str(m).startswith("pending_checks") for m in out["missing"])


def test_evidence_verdict_always_present():
    """Whatever the inputs, the CLI contract (`verdict=` in stdout) must hold."""
    for sim in (_sim(_OK_CHECKS), _sim([]), _sim(_OK_CHECKS)):
        out = quality_gate.evidence(sim, self_corr=None, prod_corr=None)
        assert "verdict" in out and out["verdict"] is not None