"""Step 4: post-PC robustness audit (three-piece torture test).

Builds, from one proven expression, three variant batches using only existing
wheels: numeric neighbor grid (windows +-1), decay cliff (0/3/9/20), and the
rank/sign/winsorize triple. All results land in ``campaigns/<id>/audits/``;
this module only BUILDS variants and EVALUATES supplied sharpe results - it
never simulates or submits by itself.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from wqb_harness.core.ast_corrector import extract_temporal_windows
from wqb_harness.core.gates import (
    build_rank_sign_variants,
    evaluate_rank_sign_test,
)
from wqb_harness.core.task_exchange import write_signed_audit

DECAY_GRID = (0, 3, 9, 20)


def _replace_window(expr: str, old: int, new: int) -> str:
    # Replace only standalone integers equal to `old` (windows):
    #   - never inside a field name (model110 -> model120 guard)
    #   - never the `-1` sentinel in trade_when(cond, alpha, -1) (keep-position flag)
    #   - never a keyword argument name containing the number
    return re.sub(
        rf"(?<![A-Za-z0-9_\\-])\b{old}\b(?![A-Za-z0-9_])",
        str(new), expr,
    )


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


def build_decay_batch(expr: str, *, grid: tuple[int, ...] = DECAY_GRID) -> list[dict[str, Any]]:
    """Decay settings sweep (the cliff test); each point gets a unique key."""
    return [
        {
            "key": decay_variant_key(expr, d),
            "expression": expr,
            "settings": {"decay": d},
        }
        for d in grid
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
) -> dict[str, Any]:
    """Build the full audit payload and persist it to audits/robust_<alpha_id>.json.

    ``variant_sharpes`` maps a variant expression -> measured sharpe. When it is
    incomplete the audit verdict is ``UNKNOWN`` with a ``missing_count``.
    """
    camp = Path(campaign_dir)
    audits = camp / "audits"
    audits.mkdir(parents=True, exist_ok=True)

    neighbors = build_neighbor_grid(expr)
    decay_batch = build_decay_batch(expr)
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
    "build_neighbor_grid", "build_decay_batch", "decay_variant_key",
    "build_triple_batch", "audit", "DECAY_GRID",
]
