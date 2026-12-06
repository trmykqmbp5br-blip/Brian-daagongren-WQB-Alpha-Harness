"""Unit tests for Task 3: AST Syntax Corrector, Vector Field Expander, and Double-Neutralization Guard."""
from __future__ import annotations

import json
from pathlib import Path

from wqb_harness.core.ast_corrector import (
    check_same_axis_neutralization,
    expand_vector_fields,
    extract_identifiers,
    repair_and_validate,
    repair_expression,
)


def test_alias_and_ts_window_keyword_repair() -> None:
    expr = "ts_decay_exponential(ts_delta(a - b, d=5), d=10)"
    repaired, repairs = repair_expression(expr)
    # The registry is the single source of truth for operator availability.
    # This account's live registry lacks ts_decay_exp_window, so the alias
    # self-heals onto the ts_decay_linear fallback instead.
    assert repaired in {
        "ts_decay_exp_window(ts_delta(a - b, 5), 10)",
        "ts_decay_linear(ts_delta(a - b, 5), 10)",
    }, repaired
    assert any("ts_decay_exponential->" in r for r in repairs)

    repaired2, _ = repair_expression("ts_moving_average(std(close, window=20), lookback=5)")
    assert repaired2 == "ts_mean(ts_std_dev(close, 20), 5)"


def test_mandatory_keyword_operators_repair() -> None:
    assert repair_expression("winsorize(a, 4)")[0] == "winsorize(a, std=4)"
    assert repair_expression("hump(a, 0.01)")[0] == "hump(a, hump=0.01)"
    assert (
        repair_expression('quantile(a, "cauchy", 1.0)')[0]
        == "quantile(a, driver='cauchy', sigma=1.0)"
    )
    assert repair_expression("kth_element(a, 20, 2)")[0] == "kth_element(a, 20, k=2)"
    repaired_jd, _ = repair_expression("jump_decay(a, 10)")
    assert repaired_jd == "jump_decay(a, 10, sensitivity=0.5, force=0.1)"


def test_group_quote_stripping_and_same_axis_neutralization() -> None:
    repaired, _ = repair_expression('group_neutralize(a, "subindustry")')
    assert repaired == "group_neutralize(a, subindustry)"

    assert check_same_axis_neutralization(repaired, "SUBINDUSTRY") is True
    assert check_same_axis_neutralization('group_neutralize(a, "subindustry")', "SUBINDUSTRY") is True
    assert check_same_axis_neutralization(repaired, "SECTOR") is False
    assert check_same_axis_neutralization("rank(group_rank(a, industry))", "INDUSTRY") is False


def test_vector_field_expansion_skips_already_wrapped() -> None:
    expanded = expand_vector_fields(
        "rank(ts_mean(v_sentiment, 5) - close)",
        vector_fields={"v_sentiment"},
        vec_ops=["vec_avg", "vec_sum", "vec_max"],
    )
    assert expanded == [
        "rank(ts_mean(vec_avg(v_sentiment), 5) - close)",
        "rank(ts_mean(vec_sum(v_sentiment), 5) - close)",
        "rank(ts_mean(vec_max(v_sentiment), 5) - close)",
    ]

    # Already wrapped vector field should NOT be double-wrapped
    already = expand_vector_fields(
        "rank(vec_avg(v_sentiment))",
        vector_fields={"v_sentiment"},
        vec_ops=["vec_avg", "vec_sum"],
    )
    assert already == ["rank(vec_avg(v_sentiment))"]


def test_whitelist_validation_catches_hallucinations(tmp_path: Path) -> None:
    reg_path = tmp_path / "operators_registry.json"
    reg_path.write_text(
        json.dumps([{"name": "rank"}, {"name": "ts_mean"}, {"name": "group_neutralize"}]),
        encoding="utf-8",
    )

    ok = repair_and_validate(
        'group_neutralize(ts_avg(close, window=5), "industry")',
        allowed_fields={"close", "volume"},
        operators_registry_path=reg_path,
    )
    assert ok.valid is True
    assert ok.repaired_expression == "group_neutralize(ts_mean(close, 5), industry)"
    assert ok.used_operators == {"group_neutralize", "ts_mean"}
    assert ok.used_fields == {"close"}

    bad = repair_and_validate(
        "magic_hallucinated_op(fake_field, 5)",
        allowed_fields={"close"},
        operators_registry_path=reg_path,
    )
    assert bad.valid is False
    assert len(bad.errors) == 2


def test_fastexpr_ternary_logic_and_multistatement_local_vars() -> None:
    expr = "x = rank(close); y = (x > 0.5 && volume > 0) ? ts_avg(x, window=5) : -x; y"
    repaired, _ = repair_expression(expr)
    assert "ts_mean(x, 5)" in repaired
    assert "?" in repaired and "&&" in repaired

    ops, fields = extract_identifiers(repaired)
    # P1-5: comparison / boolean operators are counted too (they were previously
    # invisible, which under-reported operator diversity for ternary expressions).
    # BUG: the comparison must map onto a REAL registry name ("greater"), not the
    # synthetic token "compare" that made every trade_when gate look hallucinated.
    assert ops == {"rank", "ts_mean", "greater", "and"}
    # Local variables x and y must NOT be flagged as fields
    assert fields == {"close", "volume"}
