"""Gap 4 regression tests: ProdCorr funnel + submit readback/ordering."""
from __future__ import annotations

import numpy as np

from wqb_harness.core.corr_policy import lower_bound_prod_corr, should_skip_platform_pc
from wqb_harness.core.local_corr import cluster_same_batch
from wqb_harness.pipelines.alpha_submitter import order_ppa_submissions, pure_ppa_cap_blocked
from wqb_harness.pipelines.verify_active import VerifyResult, parse_alpha_detail, verify_alpha


def test_triangle_lower_bound():
    # y=1, pc=0.5 -> bound = 0.5; y=0.9, pc=0.7 -> ~0.34
    assert abs(lower_bound_prod_corr(1.0, 0.5) - 0.5) < 1e-9
    assert lower_bound_prod_corr(0.9, 0.7) < 0.5
    assert lower_bound_prod_corr(2.0, 0.5) is None
    assert should_skip_platform_pc([0.8, 0.75], 0.70) is True
    assert should_skip_platform_pc([0.8, 0.6], 0.70) is True  # any() semantics
    assert should_skip_platform_pc([], 0.70) is False


def test_cluster_same_batch():
    dates = [f"2024-01-{d+1:02d}" for d in range(28)]
    x = {}
    for i in range(4):
        x[str(i)] = {d: float(k) + float(i % 3) for k, d in enumerate(dates)}


def test_stage_os_readback_fail_closed():
    class _Http:
        def request(self, *a, **kw):
            class R:
                status_code = 200
                def json(self):
                    return {"status": "ACTIVE", "stage": "OS"}
            return R()
    class _A:
        http = _Http()
        def _ensure_session(self):
            pass
    r = verify_alpha(_A(), "A1")
    assert r.verified is True and r.stage == "OS"


def test_stage_mismatch_not_verified():
    r = VerifyResult(alpha_id="A", platform_status="ACTIVE", stage="IS", is_active=False)
    assert r.verified is False


def test_ppa_order_and_cap():
    classes = {
        "PURE": {"POWER_POOL:POWER_POOL_ELIGIBLE"},
        "DUAL": {"POWER_POOL:POWER_POOL_ELIGIBLE", "DATA_USAGE:SINGLE_DATA_SET"},
    }
    assert order_ppa_submissions(["PURE", "DUAL"], classes) == ["DUAL", "PURE"]
    # P2-3: 10 pure-PPA alphas fill the cap exactly; only 11 is over the line.
    assert pure_ppa_cap_blocked({f"P{i}": {"POWER_POOL:POWER_POOL_ELIGIBLE"} for i in range(10)}) is False
    assert pure_ppa_cap_blocked({f"P{i}": {"POWER_POOL:POWER_POOL_ELIGIBLE"} for i in range(11)}) is True
    assert pure_ppa_cap_blocked(classes) is False


def test_end_segment_health_gate():
    from wqb_harness.core.models import SimResult
    from wqb_harness.quality_gate import end_gate
    sim = SimResult(
        alpha_id="A1", expression="rank(close)",
        settings=SimResult.model_fields["settings"].annotation(),
        yearly_stats=[{"year": 2023, "sharpe": 0.5}, {"year": 2024, "sharpe": 0.6}, {"year": 2025, "sharpe": 0.7}],
    )
    out = end_gate(sim)
    assert out["verdict"] == "CLOSE"

