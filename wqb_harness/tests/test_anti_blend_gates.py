"""Regression: anti-blend / cross-frequency AST gates (增量修改单 §四).

Negative cases must hit the named error codes; positive cases must not be
false-rejected. All checks are deterministic and AST-only.
"""
from __future__ import annotations

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.expression_gate import check_expression, gate_config_from_cfg

CFG = load_settings()


def _audit(expr: str) -> list[str]:
    gc = gate_config_from_cfg(CFG)
    gc.validate_ast = False      # isolate the three new AST gates
    gc.validate_fields = False
    gc.use_fastplus = False
    return check_expression(expr, cfg=CFG, gate_cfg=gc).errors


NEGATIVE_EXPR = (
    "add(zscore(add(subtract(rank(ts_backfill(est_12m_gps_raisednum_4wks, 60)), "
    "rank(ts_backfill(est_12m_gps_lowerednum_4wks, 60))), "
    "subtract(rank(ts_backfill(est_12m_ebi_raisednum_4wks, 60)), "
    "rank(ts_backfill(est_12m_ebi_lowerednum_4wks, 60))))), "
    "add(rank(ts_backfill(fnd6_piy, 120)), "
    "rank(ts_corr(ts_backfill(one_day_total_return_dlr1, 20), "
    "ts_backfill(fnd6_piy, 120), 63))))"
)


def test_real_world_blend_hits_three_gates():
    errors = _audit(NEGATIVE_EXPR)
    assert any("ADD_BLEND_OVERFLOW" in e for e in errors), errors
    assert any("SCALE_MISMATCH_IN_ADD" in e for e in errors), errors
    assert any("CROSS_FREQ_SHORT_CORR" in e for e in errors), errors


def test_scale_mismatch_alone():
    errors = _audit("add(zscore(a), rank(b))")
    assert any("SCALE_MISMATCH_IN_ADD" in e for e in errors), errors


def test_cross_dataset_all_rank_blend_is_hard_blocked():
    """Uniform rank scales must not hide a four-dataset casserole."""
    errors = _audit("add(add(rank(est_a), rank(fnd_b)), add(rank(mdl_c), rank(nws_d)))")
    assert any("ADD_BLEND_OVERFLOW" in e for e in errors), errors


def test_same_dataset_all_rank_basket_is_allowed():
    """The cross-dataset fix must not reject a same-dataset rank basket."""
    assert _audit("add(add(rank(est_a), rank(est_b)), add(rank(est_c), rank(est_d)))") == []


def test_cross_freq_short_corr_alone():
    errors = _audit("ts_corr(returns, fnd6_piy, 63)")
    assert any("CROSS_FREQ_SHORT_CORR" in e for e in errors), errors


def test_noop_wrapper_warn_and_repair_reject():
    """winsorize/signed_power over rank families are bitwise no-ops."""
    gc = gate_config_from_cfg(CFG)
    gc.validate_ast = False
    gc.validate_fields = False
    gc.use_fastplus = False
    for expr in ("winsorize(rank(x), std=2)", "signed_power(rank(x), 0.5)"):
        warn = check_expression(expr, cfg=CFG, gate_cfg=gc)
        assert any("NOOP_WRAPPER_WARN" in w for w in warn.warnings), (expr, warn.warnings)
        assert warn.ok
        rejected = check_expression(expr, cfg=CFG, gate_cfg=gc, mode="repair")
        assert not rejected.ok and any("NOOP_WRAPPER_WARN" in e for e in rejected.errors)
    # A real (non-ranked) core is NOT a no-op and must stay legal.
    ok = check_expression(
        "winsorize(group_neutralize(x, industry), std=2)",
        cfg=CFG, gate_cfg=gc, mode="repair",
    )
    assert ok.ok and not any("NOOP_WRAPPER_WARN" in w for w in ok.warnings)


@pytest.mark.parametrize("expr", [
    "subtract(est_up, est_dn)",
    "add(subtract(est_up, est_dn), subtract(est2_up, est2_dn))",
    "add(rank(a), rank(b))",
    "add(zscore(a), zscore(b))",
    "ts_corr(returns, volume, 20)",
    "ts_corr(fnd6_piy, fnd6_rev, 252)",
])
def test_positive_cases_are_not_false_rejected(expr):
    assert _audit(expr) == [], (expr, _audit(expr))
