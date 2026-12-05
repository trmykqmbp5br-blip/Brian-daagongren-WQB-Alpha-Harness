"""Step 4: post-PC robustness audit (three-piece torture test).

Builds, from one proven expression, three variant batches using only existing
wheels: numeric neighbor grid (windows +-1), decay cliff (0/3/9/20), and the
rank/sign/winsorize triple. All results land in ``campaigns/<id>/audits/``;
this module only BUILDS variants and EVALUATES supplied sharpe results - it
never simulates or submits by itself.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

from wqb_harness.core.ast_corrector import extract_temporal_windows
from wqb_harness.core.gates import (
    build_rank_sign_variants,
    evaluate_rank_sign_test,
)
from wqb_harness.core.task_exchange import write_signed_audit

# L5: a fixed (0, 3, 9, 20) grid assumes every alpha is a fast factor. Testing
# decay=0 on an event-diffusion alpha (d=66/128) is testing a DIFFERENT strategy,
# so a good slow signal was scored as "collapsing" against a grid it never used.
# The grid is now a LOCAL platform around the currently selected decay.
DECAY_GRID = (0, 3, 9, 20)  # legacy fast-factor grid (still used when decay <= 2)


def decay_grid_for(current_decay: int | None) -> tuple[int, ...]:
    """Relative decay platform for one alpha (L5).

    * ``current_decay <= 2``  -> fast factor: (0, 2, 5, 10)
    * ``current_decay > 2``   -> slow/event factor: a platform AROUND d, never 0.
    """
    try:
        d = int(current_decay or 0)
    except (TypeError, ValueError):
        d = 0
    if d <= 2:
        return (0, 2, 5, 10)
    return tuple(sorted({
        max(1, d // 2), max(1, int(d * 0.75)), d, max(d + 2, int(d * 1.5)), d * 2,
    }))


def _replace_window(expr: str, old: int, new: int) -> str:
    """AST-level window replacement (P1-6).

    The regex version matched ANY standalone integer equal to ``old``, so
    ``winsorize(x, std=3)`` became ``std=4`` and a threshold of ``0.3`` or
    ``hump=0.005`` was silently rewritten. It also produced ``w=0`` when the old
    window was 1. Windows are a structural property of a ts_* call, so this walks
    the AST and only rewrites a positional/kw window argument of a time-series
    operator, with a hard floor of 1.
    """
    old = int(old)
    new = max(1, int(new))
    if not expr or old == new:
        return expr
    try:
        from wqb_harness.core.ast_corrector import (
            _parse_fastexpr,
            _unparse_fastexpr_node,
        )

        tree, _ = _parse_fastexpr(expr)
    except Exception:  # noqa: BLE001 - unparsable expression: leave untouched
        return expr

    class _WindowReplacer(ast.NodeTransformer):
        def visit_Call(self, node: ast.Call):  # noqa: N802 - ast protocol
            self.generic_visit(node)
            fname = node.func.id if isinstance(node.func, ast.Name) else ""
            if not _is_window_operator(fname):
                return node
            args = list(node.args)
            keywords = list(node.keywords)
            for idx, arg in enumerate(args):
                # arg 0 is the SIGNAL; the window is the first int constant after it.
                if idx == 0:
                    continue
                if _is_int_literal(arg, old):
                    args[idx] = ast.Constant(value=new)
                    node.args = args
                    return node
            for kw in keywords:
                if kw.arg in {"d", "window", "days", "n"} and _is_int_literal(kw.value, old):
                    kw.value = ast.Constant(value=new)
                    node.keywords = keywords
                    return node
            return node

    def _is_int_literal(node: ast.AST, value: int) -> bool:
        # STRICTLY int: bool is an int subclass, float must never match (0.3/2.3).
        return (
            isinstance(node, ast.Constant)
            and type(node.value) is int
            and int(node.value) == value
        )

    def _is_window_operator(name: str) -> bool:
        low = str(name or "").lower()
        if not low:
            return False
        return low.startswith("ts_") or low in {
            "days_from_last_change", "kth_element", "last_diff_value",
            "ts_backfill", "group_backfill",
        }

    try:
        new_tree = _WindowReplacer().visit(tree)
        ast.fix_missing_locations(new_tree)
        return _unparse_fastexpr_node(new_tree, restore_c_logic=False)
    except Exception:  # noqa: BLE001
        return expr


def build_neighbor_grid(expr: str, *, per_window: int = 1) -> list[str]:
    """Single-variable window variants (+-1 per detected temporal window)."""
    windows = extract_temporal_windows(expr)
    variants: list[str] = []
    for w in windows:
        for delta in range(-per_window, per_window + 1):
            if delta == 0:
                continue
            variants.append(_replace_window(expr, w, w + delta))
    return sorted(set(variants))


def decay_variant_key(expr: str, decay: int) -> str:
    """Unique Sharpe key for one decay cliff point (avoids expression-key collision)."""
    return f"{expr.strip()} [decay={decay}]"


def build_decay_batch(
    expr: str, *, grid: tuple[int, ...] | None = None,
    current_decay: int | None = None,
) -> list[dict[str, Any]]:
    """Decay sweep around the SELECTED decay; each point gets a unique key.

    L5: passing ``current_decay`` switches to the relative platform so a slow
    event factor is never re-tested at decay=0.
    """
    if grid is not None:
        points = tuple(grid)
    elif current_decay is None:
        # Backward compatible default: no declared decay -> the legacy fast grid.
        points = DECAY_GRID
    else:
        points = decay_grid_for(current_decay)
    return [
        {
            "key": decay_variant_key(expr, d),
            "expression": expr,
            "settings": {"decay": d},
        }
        for d in points
    ]


def build_triple_batch(expr: str) -> list[str]:
    """rank / sign / winsorize(std=4) triple (constant-weight-free)."""
    variants = build_rank_sign_variants(expr)
    return variants + [f"winsorize({expr.strip()}, std=4)"]


def audit(
    alpha_id: str,
    expr: str,
    *,
    campaign_dir: str | Path,
    orig_sharpe: float,
    variant_sharpes: dict[str, float] | None = None,
    current_decay: int | None = None,
) -> dict[str, Any]:
    """Build the full audit payload and persist it to audits/robust_<alpha_id>.json.

    ``variant_sharpes`` maps a variant expression -> measured sharpe. When it is
    incomplete the audit verdict is ``UNKNOWN`` with a ``missing_count``.
    """
    camp = Path(campaign_dir)
    audits = camp / "audits"
    audits.mkdir(parents=True, exist_ok=True)

    neighbors = build_neighbor_grid(expr)
    # L5: the decay cliff is measured on a platform AROUND the selected decay.
    decay_batch = build_decay_batch(expr, current_decay=current_decay)
    triple = build_triple_batch(expr)
    decay_keys = [item["key"] for item in decay_batch]
    all_variants = neighbors + decay_keys + triple

    sharpes = dict(variant_sharpes or {})
    missing_count = sum(1 for v in all_variants if v not in sharpes)

    # Rank/Sign retention (the only leg with a deterministic pass rule here).
    rank_sharpe = sharpes.get(f"rank({expr.strip()})")
    sign_sharpe = sharpes.get(f"sign({expr.strip()})")
    rank_sign_ok = None
    if rank_sharpe is not None and sign_sharpe is not None:
        rank_sign_ok = evaluate_rank_sign_test(orig_sharpe, rank_sharpe, sign_sharpe)

    # FIX(ced11a4-audit): neighbor grid + decay cliff now participate in verdict.
    from wqb_harness.core.config import load_settings
    rob = (load_settings().get("robustness") or {})
    n_floor = float(rob.get("neighbor_sharpe_floor_ratio", 0.50))
    d_floor = float(rob.get("decay_sharpe_floor_ratio", 0.50))
    base = float(orig_sharpe) if orig_sharpe is not None else 0.0
    neighbor_vals = [sharpes[v] for v in neighbors if v in sharpes and sharpes[v] is not None]
    decay_vals = [sharpes[v] for v in decay_keys if v in sharpes and sharpes[v] is not None]
    # FIX: pure cross-sectional factors have no neighbor grid; never reject them.
    neighbor_ok = (not neighbors) or (
        bool(neighbor_vals)
        and sum(1 for s in neighbor_vals if float(s) >= n_floor * base)
        >= min(2, len(neighbors))
    )
    decay_ok = bool(decay_vals) and all(float(s) >= d_floor * base for s in decay_vals)
    verdict = "UNKNOWN" if missing_count else (
        "PASS" if (rank_sign_ok and neighbor_ok and decay_ok) else "REJECT"
    )
    payload = {
        "alpha_id": alpha_id,
        "expression": expr,
        "verdict": verdict,
        "neighbor_grid": neighbors,
        "decay_batch": decay_batch,
        "triple_batch": triple,
        "variant_sharpes": sharpes,
        "rank_sign_ok": rank_sign_ok,
        "neighbor_ok": neighbor_ok,
        "decay_ok": decay_ok,
        "evidence_rows": [
            {"variant": v, "sharpe": sharpes.get(v), "measured": v in sharpes}
            for v in all_variants
        ],
        "missing_count": missing_count,
    }
    # T2.3: robustness verdict is HMAC-signed like the gate audits.
    write_signed_audit(audits / f"robust_{alpha_id}.json", payload)
    return {
        "verdict": verdict,
        "alpha_id": alpha_id,
        "neighbors": len(neighbors),
        "decay_points": len(decay_batch),
        "triple": len(triple),
        "missing_count": missing_count,
        "audit_file": str((audits / f"robust_{alpha_id}.json").relative_to(camp)),
    }


__all__ = [
    "decay_grid_for",
    "build_neighbor_grid", "build_decay_batch", "decay_variant_key",
    "build_triple_batch", "audit", "DECAY_GRID",
]
