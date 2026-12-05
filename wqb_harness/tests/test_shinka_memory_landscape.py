"""Tests for compute_memory_landscape (Shinka-style reuse-decay view).

The function is a stateless function of index rows: weight = score / (1 + N(P_i))
where N is the number of rows sharing the structural bucket in the recent window.
"""
from __future__ import annotations

from wqb_harness.core.expr_shape import compute_memory_landscape, expression_shape


def _row(alpha_id: str, expression: str, score: float, *, status: str = "PASS") -> dict:
    """Build a dict resembling one alpha-index.tsv row."""
    return {
        "alpha_id": alpha_id,
        "expression": expression,
        "rank_score": str(score),
        "sharpe": "1.0",
        "fitness": "1.0",
        "gate_status": status,
    }


EXPECTED_BUCKETS = (
    "1f/flat/raw",
    "1f/ts/xsec",  # the shape bucket of rank(ts_delta(close, 20))
    "2-3f/ts/xsec",
    "2-3f/ts/grp+xsec",
    "4-5f/flat/grp",
    "4-5f/ts/grp+xsec",
)


def _landscape(rows: list[dict], **kwargs) -> dict:
    return compute_memory_landscape(rows, expected_buckets=EXPECTED_BUCKETS, **kwargs)


def test_ten_same_bucket_rows_are_capped_at_max_per_bucket() -> None:
    """10 high-score rows in one shape bucket yield at most 2 memory_top entries."""
    expr = "rank(ts_delta(close, 20))"
    bucket = expression_shape(expr)["bucket"]
    assert bucket == "1f/ts/xsec"  # the shared bucket, deterministic

    rows = [_row(f"a{i}", expr, 100.0 - i) for i in range(10)]
    result = _landscape(rows, max_per_bucket=2)

    from wqb_harness.core.optimization_guard import expression_topology_skeleton
    assert result["bucket_counts"] == {bucket: 10}
    # BUG-2: hot_skeletons is keyed by the AST skeleton, not the shape bucket.
    assert result["hot_skeletons"] == {expression_topology_skeleton(expr): 10}

    top = result["memory_top"]
    assert len(top) <= 2
    assert all(item["bucket"] == bucket for item in top)

    # entries are the two highest raw scores, ordered by decayed weight
    assert [item["alpha_id"] for item in top] == ["a0", "a1"]
    assert [item["score"] for item in top] == [100.0, 99.0]
    assert [item["reuse"] for item in top] == [10, 10]


def test_hot_skeleton_is_discounted_by_reuse_and_ranks_after_less_reused() -> None:
    """A high-score but heavily reused skeleton gets w = s / (1 + N) and ranks below
    a lower-score, less-reused skeleton."""
    hot_expr = "hump(close, 0.01)"
    low_expr = "rank(close)"
    from wqb_harness.core.optimization_guard import expression_topology_skeleton
    hot_bucket = expression_shape(hot_expr)["bucket"]
    low_bucket = expression_shape(low_expr)["bucket"]
    assert hot_bucket == "1f/flat/raw"
    assert low_bucket == "1f/flat/xsec"
    hot_sk = expression_topology_skeleton(hot_expr)
    low_sk = expression_topology_skeleton(low_expr)

    # Hot skeleton has the highest raw score (1.5) but N = 5 in its bucket.
    # Less-reused skeleton has a lower raw score (0.9) but N = 1.
    rows = [_row(f"h{i}", hot_expr, 1.5) for i in range(5)]
    rows.append(_row("low", low_expr, 0.9))
    result = _landscape(rows, max_per_bucket=2)

    by_id = {item["alpha_id"]: item for item in result["memory_top"]}
    hot_item = by_id["h0"]
    low_item = by_id["low"]

    assert result["hot_skeletons"][hot_sk] == 5
    assert result["hot_skeletons"][low_sk] == 1

    # weight formula: s / (1 + N)
    assert abs(hot_item["weight"] - 1.5 / (1 + 5)) < 1e-9
    assert abs(low_item["weight"] - 0.9 / (1 + 1)) < 1e-9

    # Lower absolute score wins after the reuse discount.
    assert low_item["score"] < hot_item["score"]
    assert low_item["weight"] > hot_item["weight"]
    assert result["memory_top"][0]["alpha_id"] == "low"


def test_cooldown_after_zero_pass_chunks_and_rows_outside_window_forgotten() -> None:
    """Buckets with no PASS row across cooldown_zero_batches consecutive chunks enter
    cooldown_buckets; rows older than window_rows are excluded entirely."""
    # A PASS row for '1f/flat/raw' that will fall outside the window.
    stale = [_row(f"old{i}", "close", 3.0, status="PASS") for i in range(3)]

    # Recent window: only 1f/ts/xsec rows, and every one is FAIL (no PASS).
    recent = [
        _row(f"c{i}", "rank(ts_delta(close, 20))", 2.0, status="FAIL")
        for i in range(6)
    ]

    result = _landscape(
        stale + recent,
        window_rows=6,
        cooldown_zero_batches=3,
    )

    # rows outside the window are forgotten: no '1f/flat/raw' in counts/hot/memory.
    assert "1f/flat/raw" not in result["bucket_counts"]
    assert "1f/flat/raw" not in result["hot_skeletons"]
    assert result["bucket_counts"] == {"1f/ts/xsec": 6}
    assert {item["bucket"] for item in result["memory_top"]} == {"1f/ts/xsec"}

    # FIX(#6): 6 adjudicated FAIL rows is below the 12-sample floor, so no cooldown.
    assert result["cooldown_buckets"] == []
    # Never-attempted empty buckets must stay available for exploration.
    for b in ("1f/flat/raw", "2-3f/ts/xsec", "2-3f/ts/grp+xsec",
              "4-5f/flat/grp", "4-5f/ts/grp+xsec"):
        assert b not in result["cooldown_buckets"]
    # The forgotten bucket is still reported as empty (it has zero in-window rows).
    assert "1f/flat/raw" in result["empty_buckets"]

    # Contrast: an in-window PASS row for the same bucket clears its cooldown and
    # makes it absent from empty_buckets.
    with_pass = _landscape(
        stale + recent + [_row("winner", "close", 1.0, status="PASS")],
        window_rows=6,
        cooldown_zero_batches=3,
    )
    assert "1f/flat/raw" not in with_pass["cooldown_buckets"]
    assert "1f/flat/raw" not in with_pass["empty_buckets"]
    assert with_pass["bucket_counts"]["1f/flat/raw"] == 1


def test_output_schema() -> None:
    """The returned dict exposes exactly the documented keys with sane types."""
    result = _landscape([_row("a", "rank(close)", 1.0)])
    # L3/L7 added: flip_candidates (negative leads), expected_buckets (the channel
    # targets actually used) and the channel/dataset scope of the view.
    assert set(result) == {
        "memory_top",
        "flip_candidates",
        "bucket_counts",
        "empty_buckets",
        "expected_buckets",
        "channel",
        "dataset_id",
        "cooldown_buckets",
        "hot_skeletons",
    }
    assert isinstance(result["memory_top"], list)
    assert all(
        set(item) == {"bucket", "alpha_id", "score", "reuse", "weight"}
        for item in result["memory_top"]
    )
