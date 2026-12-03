"""Structural fingerprint of an alpha expression, for the RELAY L2 digest.

The knowledge base (45182799569559) asks L2 to aggregate hit-rates by
"field category x operator combination" so the reader can see which DIRECTION is
worth continuing. This harness cannot do that literally:

  * it has no field-category taxonomy, and
  * its expressions are freely authored by the AI, so there is no stable template
    identity to aggregate over. `alphas_record.template_id` actually stores the
    RULE name (seed_signals / promote_quick_xx / verify), and 99% of rows carry
    nothing at all - an L2 built on it reads "unspecified: N=191".

What IS stable and available is the SHAPE of the expression, computed from the AST:
how wide it is, how deep its time-series chain is, and which family of operators it
leans on. That is the honest analogue of "operator combination", so L2 aggregates on
this fingerprint instead of on a template id that means nothing.
"""
from __future__ import annotations

import ast
from typing import Any

# Time-series operators: consecutive nesting of these is what dilutes a raw signal.
_TS_OPS = frozenset({
    "ts_mean", "ts_rank", "ts_delta", "ts_std_dev", "ts_zscore", "ts_decay_linear",
    "ts_sum", "ts_corr", "ts_min", "ts_max", "ts_arg_max", "ts_arg_min",
    "ts_quantile", "ts_returns", "ts_skewness", "ts_kurtosis", "ts_delay",
    "ts_product", "ts_av_diff", "ts_scale", "ts_median", "ts_count",
})

_CROSS_SECTIONAL_OPS = frozenset({
    "rank", "zscore", "scale", "normalize", "quantile", "winsorize",
})

_GROUP_OPS_PREFIX = "group_"


def _walk_calls(tree: ast.AST) -> tuple[set[str], int]:
    """Return (distinct operator names, max consecutive ts_* nesting depth)."""
    ops: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            ops.add(node.func.id)

    best = 0

    def _depth(node: ast.AST, depth: int) -> None:
        nonlocal best
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            nxt = depth + 1 if node.func.id in _TS_OPS else depth
            if node.func.id in _TS_OPS and nxt > best:
                best = nxt
            for arg in node.args:
                _depth(arg, nxt)
            for kw in node.keywords:
                _depth(kw.value, nxt)
            return
        for child in ast.iter_child_nodes(node):
            _depth(child, depth)

    _depth(tree, 0)
    return ops, best


def expression_shape(expr: str, *, delay: int = 1) -> dict[str, Any]:
    """Structural fingerprint: width, depth, operator families, and a stable key.

    The returned ``bucket`` string is the L2 aggregation key. It is deliberately
    coarse - a handful of buckets, each with real economic meaning - so the digest
    stays readable and does not fragment into hundreds of one-row groups.
    """
    from wqb_harness.core.ast_corrector import _parse_fastexpr, extract_identifiers
    from wqb_harness.core.op_compressor import measure_expression_complexity

    text = str(expr or "")
    width = 0
    tdepth = 0
    ops: set[str] = set()
    ops_count = 0
    try:
        repaired, _ = _parse_fastexpr(text)
        ops, tdepth = _walk_calls(repaired)
        _op_names, fields = extract_identifiers(text)
        width = len(fields)
        cm = measure_expression_complexity(text, delay=int(delay))
        ops_count = int(cm.genius_distinct_ops)
    except Exception:
        # A malformed/unparseable expression still gets a bucket: "unparsed".
        return {"bucket": "unparsed", "width": 0, "ts_depth": 0, "ops": 0,
                "has_group": False, "has_ts": False}

    has_group = any(o.startswith(_GROUP_OPS_PREFIX) for o in ops)
    has_ts = any(o in _TS_OPS for o in ops)
    has_xsec = any(o in _CROSS_SECTIONAL_OPS for o in ops)

    # Coarse, interpretable width bands.
    if width <= 1:
        wlabel = "1f"
    elif width <= 3:
        wlabel = "2-3f"
    elif width <= 5:
        wlabel = "4-5f"
    else:
        wlabel = "6f+"

    # Over-smoothing is the failure mode measured in this harness: a single field
    # wrapped in stacked ts_* chains. Name it explicitly so it is visible in L2.
    if tdepth >= 2 and width <= 3:
        dlabel = "deep-ts"
    elif tdepth >= 1:
        dlabel = "ts"
    else:
        dlabel = "flat"

    families = []
    if has_group:
        families.append("grp")
    if has_xsec:
        families.append("xsec")
    fam = "+".join(families) if families else "raw"

    return {
        "bucket": f"{wlabel}/{dlabel}/{fam}",
        "width": width,
        "ts_depth": tdepth,
        "ops": ops_count,
        "has_group": has_group,
        "has_ts": has_ts,
    }


__all__ = ["expression_shape"]