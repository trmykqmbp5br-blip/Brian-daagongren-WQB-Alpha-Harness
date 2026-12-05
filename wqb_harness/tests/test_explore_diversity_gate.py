"""Tests for evaluate_explore_batch_diversity (explore-only AST diversity gate).

This is a pure function: no AI source-field trust, no simulator. Template skeletons
come from expression_structural_skeleton (numeric constants masked), and novelty
rejection uses bucket cooldowns plus hot-skeleton reuse counts.
"""
from __future__ import annotations

from wqb_harness.core.optimization_guard import (
    evaluate_explore_batch_diversity,
    expression_structural_skeleton,
)
from wqb_harness.core.expr_shape import compute_memory_landscape



# --- BUG-2: end-to-end landscape -> diversity hot-skeleton rejection -----------

def test_landscape_hot_skeletons_reject_overused_skeleton() -> None:
    """BUG-2: hot_skeletons is keyed by AST skeleton, so an over-reused skeleton
    flowing out of compute_memory_landscape must be rejected by the diversity gate.
    """
    expr = "rank(close)"
    sk = expression_structural_skeleton(expr)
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
    # Over-reuse threshold defaults to 4; 5 >= 4 -> rejected.
    result = evaluate_explore_batch_diversity(
        [expr],
        hot_skeleton_counts=land["hot_skeletons"],
        min_distinct_themes=0,
        max_bucket_share=1.0,  # isolate skeleton reuse
        min_non_frequent_expr_ratio=0.0,
    )
    assert result["ok"] is False
    assert any("skeleton reused 5 times" in e for e in result["errors"])


# --- Scenario 1: all-frequent operators are rejected -------------------------------

def test_all_frequent_operator_batch_is_rejected() -> None:
    """Every expression uses only operators from FREQUENT_OPERATORS; the batch fails
    the min_non_frequent_expr_ratio=0.30 gate."""
    # P1-5: ts_backfill / add / subtract / multiply / divide were added to
    # FREQUENT_OPERATORS, and infix comparison now counts as an operator too, so the
    # batch below must STILL evaluate to zero non-frequent expressions.
    expressions = [
        "rank(ts_sum(close, 20))",             # rank, ts_sum: both frequent
        "zscore(volume)",                      # frequent
        "winsorize(close, 0.01)",              # frequent
        "ts_mean(high, 20)",                   # frequent
        "ts_std_dev(low, 20)",                 # frequent
        "scale(vwap)",                         # frequent
        "round(close, 2)",                     # frequent
        "trade_when(close > 0, close, -1)",    # trade_when/compare: frequent
    ]
    result = evaluate_explore_batch_diversity(
        expressions,
        min_distinct_themes=0,  # isolate the non-frequent-ratio check
    )
    assert result["ok"] is False
    assert result["non_frequent_ratio"] == 0.0
    assert any("non-frequent operator ratio" in e for e in result["errors"])

    # A non-frequent op (group_neutralize / hump) lifts the ratio above the floor.
    mixed = expressions[:5] + [
        "group_neutralize(rank(close), sector)",
        "hump(close, 0.01)",
        "hump(volume, 0.02)",
    ]
    # 3 non-frequent out of 8 = 0.375 >= 0.30
    ok = evaluate_explore_batch_diversity(
        mixed,
        min_non_frequent_expr_ratio=0.30,
        min_distinct_themes=0,
        max_bucket_share=1.0,  # isolate: bucket share not under test here
    )
    assert ok["non_frequent_ratio"] == 0.375
    assert ok["ok"] is True


# --- Scenario 2: single shape bucket share > 50% is rejected ----------------------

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


# --- Scenario 3: template skeleton ratio > 50% is rejected (AST-based) ------------

def test_template_skeleton_ratio_above_half_is_rejected() -> None:
    """Templates are matched purely by numeric-masked AST skeleton (never by any
    AI-authored template id / source field). Three of four expressions match."""
    template_expr = "rank(ts_delta(close, 20))"
    skeleton = expression_structural_skeleton(template_expr)

    expressions = [
        template_expr,
        # same field, different numeric constants -> same masked skeleton
        "rank(ts_delta(close, 60))",
        "rank(ts_delta(close, 5))",
        # structurally different expression (extra group operator / nesting)
        "group_neutralize(rank(high), sector)",
    ]
    # The skeleton masks numeric constants (window 20/60/5 collapse to __NUM__).
    assert expression_structural_skeleton(expressions[1]) == skeleton
    assert expression_structural_skeleton(expressions[2]) == skeleton
    assert expression_structural_skeleton(expressions[3]) != skeleton

    result = evaluate_explore_batch_diversity(
        expressions,
        known_template_skeletons={skeleton},
        min_non_frequent_expr_ratio=0.0,
        min_distinct_themes=0,
        max_bucket_share=1.0,  # isolate the template-ratio check
    )
    assert result["ok"] is False
    assert result["template_ratio"] == 0.75
    assert any("template skeleton ratio 0.75 > 0.5" in e for e in result["errors"])

    # Exactly 2/4 at the threshold is allowed (strictly greater than is rejected).
    half = evaluate_explore_batch_diversity(
        expressions[:2] + ["hump(close, 0.01)", "hump(volume, 0.02)"],
        known_template_skeletons={skeleton},
        min_non_frequent_expr_ratio=0.0,
        min_distinct_themes=0,
        max_bucket_share=1.0,
    )
    assert half["template_ratio"] == 0.5
    assert not any("template skeleton ratio" in e for e in half["errors"])


# --- Scenario 4: cooldown buckets and over-reused skeletons are rejected ----------

def test_cooldown_bucket_expressions_are_rejected() -> None:
    """An expression whose shape bucket is in cooldown_buckets is rejected outright."""
    expressions = [
        "rank(ts_delta(close, 20))",  # bucket 1f/ts/xsec (the cooled bucket)
        "hump(close, 0.01)",          # bucket 1f/flat/raw, also covers theme B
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

    # With no cooldown the same batch passes all other isolated checks.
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
    sk = expression_structural_skeleton("rank(ts_delta(close, 20))")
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


# --- Scenario 5: explore-only gate -------------------------------------------------

def test_gate_is_called_only_in_explore_mode_by_ast_sandbox() -> None:
    """The ast_sandbox caller short-circuits to [] for any mode other than explore.
    We exercise the caller pure decision here (no simulator involved)."""
    from wqb_harness.ast_sandbox import _batch_quota_errors

    known = {expression_structural_skeleton("rank(ts_delta(close, 20))")}
    # A deliberately BAD batch: template skeleton + cooldown bucket + hot skeleton.
    bad = [{"expression": "rank(ts_delta(close, 20))"}]
    kwargs = dict(
        known_template_skeletons=known,
        cooldown_buckets={"1f/ts/xsec"},
        hot_skeleton_counts={next(iter(known)): 9},
    )
    # explore mode runs the gate and produces errors.
    explore_errors = _batch_quota_errors(bad, {}, mode="explore", **kwargs)
    assert explore_errors  # gate fired

    # Every non-explore mode returns [] without evaluating the gate.
    for mode in ("seed", "early", "optimize", "tier0", "RA", "ATOM", "PPA", ""):
        assert _batch_quota_errors(bad, {}, mode=mode, **kwargs) == []

    # The pure function is not itself mode-aware (it has no mode argument at all) --
    # explore-only-ness is entirely the caller responsibility.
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
