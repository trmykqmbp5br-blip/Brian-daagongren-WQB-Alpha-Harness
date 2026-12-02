"""Regressions for the PPA admission-rule correction (audit findings #1 and #2).

The platform's Power Pool entry rule is *unique operator count <= 8 and <= 3
non-group fields* (KB 42973293006231 official docs, 44529018842775, 45243923553815).
The pre-audit code judged by the **call** count instead, so an expression that reused
two operators nine times was rejected although the platform accepts it.

Separately, the platform's own ``operatorCount`` field is the *call* count including
``ts_backfill``/``group_backfill`` (KB 44865497657367), while the admission rule counts
distinct operators with those two exempt. Both numbers must stay distinguishable.
"""
from __future__ import annotations

from typing import Any

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.expression_gate import check_expression, gate_config_from_cfg
from wqb_harness.core.op_compressor import measure_expression_complexity

CFG = load_settings()


def _gate_cfg() -> Any:
    gc = gate_config_from_cfg(CFG)
    gc.validate_fields = False
    gc.validate_ast = False
    gc.use_fastplus = False
    return gc


def _ppa_ok(expr: str) -> tuple[bool, list[str], Any]:
    gc = _gate_cfg()
    gr = check_expression(
        expr, storage=None, region="USA", delay=1, universe="TOP3000",
        slot_type="PPA", cfg=CFG, gate_cfg=gc,
    )
    return gr.ok, list(gr.errors), measure_expression_complexity(expr, delay=1)


def test_repeated_operator_calls_are_not_a_ppa_violation() -> None:
    """9 calls but only 2 UNIQUE operators -> legal Power Pool alpha."""
    expr = "add(add(add(add(rank(close), rank(open)), rank(high)), rank(close)), rank(open))"
    cm = measure_expression_complexity(expr, delay=1)
    assert cm.total_calls == 9, cm
    assert cm.ppa_calls == 9, cm          # call count really is 9
    assert cm.genius_distinct_ops == 2    # ...but only two operators are used

    ok, errors, _ = _ppa_ok(expr)
    assert ok is True, errors
    assert cm.ppa_eligible is True


def test_nine_unique_operators_still_rejected_for_ppa() -> None:
    expr = (
        "winsorize(clamp(add(multiply(rank(ts_mean(f1, 5)), rank(ts_std_dev(f2, 10))),"
        " sign(ts_delta(f3, 3))), -3, 3), std=3)"
    )
    cm = measure_expression_complexity(expr, delay=1)
    assert cm.genius_distinct_ops > 8, cm
    ok, errors, _ = _ppa_ok(expr)
    assert ok is False
    assert any("unique_ops" in e for e in errors), errors


def test_grouping_fields_do_not_count_toward_the_ppa_field_cap() -> None:
    """KB 42973293006231: '唯一数据字段数量 <= 3（不含分组字段）'."""
    expr = "group_neutralize(rank(add(add(close, open), high)), subindustry)"
    cm = measure_expression_complexity(expr, delay=1)
    assert cm.field_count == 3, cm   # close/open/high only; subindustry exempt
    ok, errors, _ = _ppa_ok(expr)
    assert ok is True, errors


def test_four_real_fields_exceed_the_ppa_cap() -> None:
    expr = "rank(add(add(close, open), add(high, low)))"
    cm = measure_expression_complexity(expr, delay=1)
    assert cm.field_count == 4
    ok, errors, _ = _ppa_ok(expr)
    assert ok is False
    assert any("fields" in e for e in errors), errors


def test_operatorcount_semantics_stay_separate() -> None:
    """The platform's operatorCount == total_calls (backfill INCLUDED).

    KB 44865497657367: an expression whose exempted count was 8 reported a native
    operatorCount of 9 because one ts_backfill was present.
    """
    expr = "ts_arg_min(ts_backfill(volume, 120), 66)"
    cm = measure_expression_complexity(expr, delay=1)
    assert cm.total_calls == 2            # ts_arg_min + ts_backfill  -> platform operatorCount
    assert cm.genius_distinct_ops == 1    # ts_backfill exempt -> admission figure
    assert cm.distinct_ops == 2


def test_lesson61_forced_route_uses_unique_ops() -> None:
    """Lesson 61 (KB 45027857179415): unique_ops <= 8 AND fields <= 3 -> PPA forced route."""
    forced = measure_expression_complexity("rank(ts_delta(f1, 5))", delay=1)
    assert forced.ppa_forced_route is True

    # 9 unique operators escapes the trap even with only 3 fields ("ops > 8 OR fields > 3").
    escaped = measure_expression_complexity(
        "winsorize(clamp(add(multiply(rank(ts_mean(f1, 5)), rank(ts_std_dev(f2, 10))),"
        " sign(ts_delta(f3, 3))), -3, 3), std=3)", delay=1,
    )
    assert escaped.genius_distinct_ops > 8, escaped
    assert escaped.ppa_forced_route is False
