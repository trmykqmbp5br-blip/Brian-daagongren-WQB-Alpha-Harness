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




# L7: the exploration target set is CHANNEL-SPECIFIC. Telling a PPA campaign to
# fill "4-5f/*" buckets directly contradicts the PPA lane hard limit
# (fields <= 3), so `wqb brief` used to advertise buckets that precheck rejects.
EXPECTED_BUCKETS_BY_CHANNEL: dict[str, tuple[str, ...]] = {
    "PPA": (
        "1f/flat/raw",
        "1f/ts/xsec",
        "2-3f/flat/grp",
        "2-3f/ts/xsec",
        "2-3f/ts/grp+xsec",
    ),
    "RA": (
        "1f/flat/raw",
        "2-3f/ts/xsec",
        "2-3f/ts/grp+xsec",
        "4-5f/flat/grp",
        "4-5f/ts/grp+xsec",
    ),
}
EXPECTED_BUCKETS_BY_CHANNEL["ATOM"] = EXPECTED_BUCKETS_BY_CHANNEL["RA"]


def expected_buckets_for_channel(channel: str | None) -> tuple[str, ...]:
    """Exploration bucket targets legal for ``channel`` (PPA never 4-5 fields)."""
    return EXPECTED_BUCKETS_BY_CHANNEL.get(
        str(channel or "RA").strip().upper(), EXPECTED_BUCKETS_BY_CHANNEL["RA"]
    )


def _sharpe_of(row: dict[str, str]) -> float | None:
    try:
        val = float(row.get("sharpe") or "")
    except (TypeError, ValueError):
        return None
    return val if val == val else None


def compute_memory_landscape(
    index_rows: list[dict[str, str]],
    *,
    window_rows: int = 80,
    max_per_bucket: int = 2,
    cooldown_zero_batches: int = 3,
    expected_buckets: tuple[str, ...] | None = None,
    channel: str = "RA",
    dataset_id: str = "",
) -> dict[str, Any]:
    """Derive a Shinka-style reuse-decay view from alpha-index rows.

    Weight w_i = s_i / (1 + N_W(P_i)) - the more a structural bucket has been
    reused in the recent window, the less its historical score counts.
    Everything is a stateless function of the on-disk ledger (no vector DB, no
    LLM judge, no multi-table state machine).

    L3/L7: ``memory_top`` only admits POSITIVE candidates, strongly negative ones
    are surfaced separately as ``flip_candidates`` (a -3 Sharpe is a lead, not a
    recommendation), hot-skeleton reuse is counted on the operator-topology
    skeleton, and cooldown is scoped to ``(dataset_id, bucket)`` so a bucket that
    died in one library never blocks a fresh one.
    """
    recent = list(index_rows[-int(window_rows):]) if window_rows > 0 else list(index_rows)
    targets = tuple(expected_buckets) if expected_buckets is not None \
        else expected_buckets_for_channel(channel)
    bucket_counts: dict[str, int] = {}
    hot: dict[str, int] = {}
    by_bucket: dict[str, list[tuple[float, str, str, dict[str, str]]]] = {}
    flip_candidates: list[dict[str, Any]] = []

    def _score(row: dict[str, str]) -> float:
        raw = row.get("rank_score")
        if raw in (None, ""):
            try:
                sh = float(row.get("sharpe") or 0)
                fit = float(row.get("fitness") or 0)
            except (TypeError, ValueError):
                return 0.0
            # Same signed rule as ledger_digest._rank_score (never +*+ from -*-).
            sign = 1.0 if sh > 0 else (-1.0 if sh < 0 else 0.0)
            return sign * abs(sh * fit)
        try:
            return float(raw)
        except (TypeError, ValueError):
            return 0.0

    def _row_dataset(row: dict[str, str]) -> str:
        return str(row.get("dataset") or row.get("dataset_id") or "").strip().lower()

    for row in recent:
        expr = str(row.get("expression") or "")
        try:
            shape = expression_shape(expr)
            bucket = str(shape.get("bucket") or "unparsed")
        except Exception:
            bucket = "unparsed"
        bucket_counts[bucket] = bucket_counts.get(bucket, 0) + 1
        # BUG-2/L3: hot_skeletons must be keyed by the SAME skeleton
        # evaluate_explore_batch_diversity looks up - the operator TOPOLOGY, so
        # field swaps cannot launder a repeated template.
        try:
            from wqb_harness.core.optimization_guard import expression_topology_skeleton
            sk = expression_topology_skeleton(expr)
        except Exception:
            sk = bucket
        hot[sk] = hot.get(sk, 0) + 1
        score = _score(row)
        by_bucket.setdefault(bucket, []).append(
            (score, str(row.get("alpha_id") or ""), sk, row)
        )
        # L3: a strongly NEGATIVE signal is a research lead (reverse it), never a
        # recommendation. It is tracked separately so it cannot pollute memory_top.
        if _sharpe_of(row) is not None and float(_sharpe_of(row)) <= -1.0:
            flip_candidates.append({
                "alpha_id": str(row.get("alpha_id") or ""),
                "bucket": bucket,
                "sharpe": _sharpe_of(row),
                "expression": expr,
                "hint": "reverse(...) / flip sign, then re-test as a fresh candidate",
            })
    # Strongest negative first: the biggest inversion is the biggest opportunity.
    flip_candidates.sort(key=lambda d: float(d.get("sharpe") or 0.0))

    memory_top: list[dict[str, Any]] = []
    for bucket, items in by_bucket.items():
        n = bucket_counts.get(bucket, 0)
        scored = sorted(
            ({"bucket": bucket, "alpha_id": aid, "score": s, "reuse": n,
              "weight": s / (1.0 + n)}
             for s, aid, _sk, _row in items if s > 0),
            key=lambda d: d["weight"], reverse=True,
        )
        memory_top.extend(scored[:int(max_per_bucket)])
    memory_top.sort(key=lambda d: d["weight"], reverse=True)

    empty = [b for b in targets if bucket_counts.get(b, 0) == 0]
    # Thin buckets first, then completely absent ones.
    empty.sort(key=lambda b: bucket_counts.get(b, 0))
    # Cooldown: buckets with zero PASS rows across the last N batches. Bucket
    # membership "batches" are approximated by slicing the window into N chunks.
    cooldown: list[str] = []
    if cooldown_zero_batches > 0 and recent:
        # L7: cooldown is scoped to (dataset_id, bucket). A bucket that died in one
        # library says nothing about a fresh library - cross-library poisoning was
        # blacklisting the classic 2-3f/ts/grp+xsec structure everywhere.
        if dataset_id:
            _want_ds = str(dataset_id).strip().lower()
            scoped = [r for r in recent if _row_dataset(r) == _want_ds]
        else:
            scoped = list(recent)
        chunk = max(1, len(scoped) // int(cooldown_zero_batches))
        for bucket in targets:
            absent_chunks = 0
            for ci in range(int(cooldown_zero_batches)):
                part = scoped[ci * chunk:(ci + 1) * chunk]
                attempts = 0
                hits = 0
                for row in part:
                    try:
                        b = expression_shape(str(row.get("expression") or "")).get("bucket")
                    except Exception:
                        b = "unparsed"
                    if b != bucket:
                        continue
                    # FIX(#6): only rows that actually went through `wqb gate
                    # screen` (non-empty gate_status) count as adjudicated
                    # attempts; raw QUICK rows with an empty status are ignored.
                    if not str(row.get("gate_status") or "").strip():
                        continue
                    attempts += 1
                    if str(row.get("gate_status") or "").upper() in {
                        "PASS", "PROCEED", "OPEN"
                    }:
                        hits += 1
                # BUG-1: an unexplored bucket (attempts == 0) is NEVER a cooldown
                # candidate — it is exactly what explore mode must fill. Only a
                # bucket actually tried in this chunk and 0-pass qualifies.
                if attempts > 0 and hits == 0:
                    absent_chunks += 1
                else:
                    absent_chunks = 0
            # Minimum adjudicated sample count before a bucket may be blacklisted:
            # 1-2 fresh batches must not nuke the main attack structure.
            adjudicated = 0
            for r in scoped:
                if not str(r.get("gate_status") or "").strip():
                    continue
                try:
                    rb = expression_shape(str(r.get("expression") or "")).get("bucket")
                except Exception:
                    rb = "unparsed"
                if rb == bucket:
                    adjudicated += 1
            if adjudicated >= 12 and absent_chunks >= int(cooldown_zero_batches):
                cooldown.append(bucket)

    return {
        "memory_top": memory_top,
        "flip_candidates": flip_candidates[:10],
        "bucket_counts": bucket_counts,
        "empty_buckets": empty[:3],
        "expected_buckets": list(targets),
        "channel": str(channel or "RA").upper(),
        "dataset_id": str(dataset_id or ""),
        "cooldown_buckets": cooldown,
        "hot_skeletons": hot,
    }


__all__ = [
    "expression_shape", "compute_memory_landscape",
    "expected_buckets_for_channel", "EXPECTED_BUCKETS_BY_CHANNEL",
]