"""Tests for evaluate_explore_batch_diversity (explore-only AST diversity gate).

This is a pure function: no AI source-field trust, no simulator. Template skeletons
come from expression_topology_skeleton (numeric constants masked), and novelty
rejection uses bucket cooldowns plus hot-skeleton reuse counts.
"""
from __future__ import annotations

from wqb_harness.core.optimization_guard import (
    evaluate_explore_batch_diversity,
    expression_topology_skeleton,
)
from wqb_harness.core.expr_shape import compute_memory_landscape





def test_landscape_hot_skeletons_reject_overused_skeleton() -> None:
    """BUG-2: hot_skeletons is keyed by AST skeleton, so an over-reused skeleton
    flowing out of compute_memory_landscape must be rejected by the diversity gate.
    """
    expr = "rank(close)"
    sk = expression_topology_skeleton(expr)
    rows = [
        {
            "alpha_id": f"a{i}",
            "expression": expr,
            "rank_score": "1.0",
            "gate_status": "FAIL",
        }
        for i in range(5)
    ]
    land = compute_memory_landscape(rows)
    assert land["hot_skeletons"][sk] == 5

    result = evaluate_explore_batch_diversity(
        [expr],
        hot_skeleton_counts=land["hot_skeletons"],
        min_distinct_themes=0,
        max_bucket_share=1.0,
        min_non_frequent_expr_ratio=0.0,
    )
    assert result["ok"] is False
    assert any("skeleton reused 5 times" in e for e in result["errors"])




def test_all_frequent_operator_batch_is_rejected() -> None:
    """Every expression uses only operators from FREQUENT_OPERATORS; the batch fails
    the min_non_frequent_expr_ratio=0.30 gate."""



    expressions = [
        "rank(ts_sum(close, 20))",
        "zscore(volume)",
        "winsorize(close, 0.01)",
        "ts_mean(high, 20)",
        "ts_std_dev(low, 20)",
        "scale(vwap)",
        "round(close, 2)",
        "trade_when(close > 0, close, -1)",
    ]
    result = evaluate_explore_batch_diversity(
        expressions,
        min_distinct_themes=0,
    )
    assert result["ok"] is False
    assert result["non_frequent_ratio"] == 0.0
    assert any("non-frequent operator ratio" in e for e in result["errors"])


    mixed = expressions[:5] + [
        "group_neutralize(rank(close), sector)",
        "hump(close, 0.01)",
        "hump(volume, 0.02)",
    ]

    ok = evaluate_explore_batch_diversity(
        mixed,
        min_non_frequent_expr_ratio=0.30,
        min_distinct_themes=0,
        max_bucket_share=1.0,
    )
    assert ok["non_frequent_ratio"] == 0.375
    assert ok["ok"] is True




def test_single_bucket_share_above_half_is_rejected() -> None:
    """Four expressions all in the same expression_shape bucket -> share 1.0 > 0.5."""
    expressions = [
        "rank(ts_delta(close, 20))",
        "rank(ts_delta(volume, 30))",
        "rank(ts_delta(open, 40))",
        "rank(ts_delta(high, 50))",
    ]
    result = evaluate_explore_batch_diversity(
        expressions,
        min_non_frequent_expr_ratio=0.0,
        min_distinct_themes=0,
    )
    assert result["ok"] is False
    assert result["bucket_counts"] == {"1f/ts/xsec": 4}
    assert any("1f/ts/xsec share 1.0 > 0.5" in e for e in result["errors"])




def test_template_skeleton_ratio_above_half_is_rejected() -> None:
    """Templates are matched purely by numeric-masked AST skeleton (never by any
    AI-authored template id / source field). Three of four expressions match."""
    template_expr = "rank(ts_delta(close, 20))"
    skeleton = expression_topology_skeleton(template_expr)

    expressions = [
        template_expr,

        "rank(ts_delta(close, 60))",
        "rank(ts_delta(close, 5))",

        "group_neutralize(rank(high), sector)",
    ]

    assert expression_topology_skeleton(expressions[1]) == skeleton
    assert expression_topology_skeleton(expressions[2]) == skeleton
    assert expression_topology_skeleton(expressions[3]) != skeleton

    result = evaluate_explore_batch_diversity(
        expressions,
        known_template_skeletons={skeleton},
        min_non_frequent_expr_ratio=0.0,
        min_distinct_themes=0,
        max_bucket_share=1.0,
    )
    assert result["ok"] is False
    assert result["template_ratio"] == 0.75
    assert any("template skeleton ratio 0.75 > 0.5" in e for e in result["errors"])


    half = evaluate_explore_batch_diversity(
        expressions[:2] + ["hump(close, 0.01)", "hump(volume, 0.02)"],
        known_template_skeletons={skeleton},
        min_non_frequent_expr_ratio=0.0,
        min_distinct_themes=0,
        max_bucket_share=1.0,
    )
    assert half["template_ratio"] == 0.5
    assert not any("template skeleton ratio" in e for e in half["errors"])




def test_cooldown_bucket_expressions_are_rejected() -> None:
    """An expression whose shape bucket is in cooldown_buckets is rejected outright."""
    expressions = [
        "rank(ts_delta(close, 20))",
        "hump(close, 0.01)",
    ]
    result = evaluate_explore_batch_diversity(
        expressions,
        cooldown_buckets={"1f/ts/xsec"},
        min_non_frequent_expr_ratio=0.0,
        min_distinct_themes=0,
        max_bucket_share=1.0,
    )
    assert result["ok"] is False
    assert result["rejected_buckets"] == ["1f/ts/xsec"]
    assert any("in cooldown" in e for e in result["errors"])


    clean = evaluate_explore_batch_diversity(
        expressions,
        min_non_frequent_expr_ratio=0.0,
        min_distinct_themes=0,
        max_bucket_share=1.0,
    )
    assert clean["ok"] is True
    assert clean["rejected_buckets"] == []


def test_skeleton_reuse_at_or_above_threshold_is_rejected() -> None:
    """A skeleton with reuse count >= max_skeleton_recent_reuse is rejected."""
    sk = expression_topology_skeleton("rank(ts_delta(close, 20))")
    expressions = ["rank(ts_delta(close, 20))", "hump(close, 0.01)"]

    at_limit = evaluate_explore_batch_diversity(
        expressions,
        hot_skeleton_counts={sk: 4},
        min_non_frequent_expr_ratio=0.0,
        min_distinct_themes=0,
        max_bucket_share=1.0,
    )
    assert at_limit["ok"] is False
    assert any("reused 4 times recently" in e for e in at_limit["errors"])

    below_limit = evaluate_explore_batch_diversity(
        expressions,
        hot_skeleton_counts={sk: 3},
        min_non_frequent_expr_ratio=0.0,
        min_distinct_themes=0,
        max_bucket_share=1.0,
    )
    assert below_limit["ok"] is True
    assert below_limit["errors"] == []




def test_gate_is_called_only_in_explore_mode_by_ast_sandbox() -> None:
    """The ast_sandbox caller short-circuits to [] for any mode other than explore.
    We exercise the caller pure decision here (no simulator involved)."""
    from wqb_harness.ast_sandbox import _batch_quota_errors

    known = {expression_topology_skeleton("rank(ts_delta(close, 20))")}

    bad = [{"expression": "rank(ts_delta(close, 20))"}]
    kwargs = dict(
        known_template_skeletons=known,
        cooldown_buckets={"1f/ts/xsec"},
        hot_skeleton_counts={next(iter(known)): 9},
    )

    explore_errors = _batch_quota_errors(bad, {}, mode="explore", **kwargs)
    assert explore_errors


    for mode in ("seed", "early", "optimize", "tier0", "RA", "ATOM", "PPA", ""):
        assert _batch_quota_errors(bad, {}, mode=mode, **kwargs) == []



    assert "mode" not in evaluate_explore_batch_diversity.__code__.co_varnames


def test_output_schema() -> None:
    """Documented keys are always present even for an empty batch."""
    result = evaluate_explore_batch_diversity([])
    assert set(result) >= {
        "ok", "errors", "template_ratio", "bucket_counts", "themes", "non_frequent_ratio",
    }
    assert result["ok"] is True
    assert result["errors"] == []
    assert result["template_ratio"] == 0.0
    assert result["non_frequent_ratio"] == 0.0
    assert isinstance(result["themes"], list)
    assert isinstance(result["bucket_counts"], dict)
