"""Regression: SC/PC live on the alpha detail and must be read from there.

The platform returns resolved correlations as `is.selfCorrelation` /
`is.prodCorrelation` on GET /alphas/{id} for SUBMITTED alphas. Nothing read them,
so `wqb gate evidence` reported UNKNOWN (missing self_correlation) even on an alpha
whose own payload already contained the number - measured on RR5bOZVa (SC 0.4868,
PC 0.6762). Searching /alphas/{id}/correlations/self always returns an empty body;
the detail field is the direct route.
"""
from __future__ import annotations

from wqb_harness import quality_gate
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.wqb_adapter import _as_float_or_none, _parse_alpha_detail_to_sim_result

_YEARS = [{"year": 2015 + i, "pnl": float(i + 1) * 100.0} for i in range(8)]
_CHECKS = [{"name": "LOW_SHARPE", "result": "PASS", "value": 2.4, "limit": 1.58}]


def _detail(sc=0.4868, pc=0.6762):
    isb = {"sharpe": 2.4, "fitness": 1.3, "turnover": 0.05, "margin": 0.002,
           "checks": _CHECKS}
    if sc is not None:
        isb["selfCorrelation"] = sc
    if pc is not None:
        isb["prodCorrelation"] = pc
    return {"id": "A1", "is": isb, "regular": {"code": "rank(x)"},
            "settings": {"region": "GLB", "universe": "MINVOL1M", "delay": 1}}


def test_parser_reads_correlations_from_detail():
    sim = _parse_alpha_detail_to_sim_result(_detail(), "", SimSettings(region="GLB"))
    assert sim.self_corr == 0.4868
    assert sim.prod_corr == 0.6762


def test_parser_leaves_them_none_when_absent():
    """Unsubmitted alphas legitimately have no correlation yet."""
    sim = _parse_alpha_detail_to_sim_result(_detail(sc=None, pc=None), "",
                                            SimSettings(region="GLB"))
    assert sim.self_corr is None and sim.prod_corr is None


def test_evidence_passes_with_embedded_correlations():
    sim = _parse_alpha_detail_to_sim_result(_detail(), "", SimSettings(region="GLB"),
                                            yearly_stats=_YEARS)
    out = quality_gate.evidence(sim)
    assert out["verdict"] == "PASS", out
    assert out["missing"] == []


def test_evidence_still_unknown_without_correlation():
    """Fail-closed must survive: absent SC is never silently a PASS."""
    sim = _parse_alpha_detail_to_sim_result(_detail(sc=None, pc=None), "",
                                            SimSettings(region="GLB"),
                                            yearly_stats=_YEARS)
    out = quality_gate.evidence(sim)
    assert out["verdict"] == "UNKNOWN"
    assert any("self_correlation" in str(m) for m in out["missing"])


def test_explicit_flag_beats_embedded_value():
    sim = _parse_alpha_detail_to_sim_result(_detail(sc=None), "", SimSettings(region="GLB"),
                                            yearly_stats=_YEARS)
    out = quality_gate.evidence(sim, self_corr=0.30, prod_corr=0.40)
    assert out["verdict"] == "PASS", out


def test_float_helper_handles_junk():
    assert _as_float_or_none(None) is None
    assert _as_float_or_none(True) is None
    assert _as_float_or_none("abc") is None
    assert _as_float_or_none(0.0) == 0.0