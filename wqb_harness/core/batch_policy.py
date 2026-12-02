"""Elastic multi-simulation batch policy (post Exact-4).

The platform accepts several expressions per ``POST /simulations`` task. A fixed
``exact-4`` rule was an early safety harness: it guaranteed no single-sim runs and
made the per-batch accounting trivial. It also wasted slots (a remainder of 1-3 was
dropped) and, on GLB, stuffed 4 heavy multi-region children into one task.

This module is the single reader for the batch window:

    settings.yaml -> simulation.min_batch_size / default_batch_size / max_batch_size
    settings.yaml -> simulation.glb_max_batch_size      (GLB is heavier)
    settings.yaml -> regions.<REGION>.batch_size        (optional per-region override)

Rules:
  * ``2 <= len(expressions) <= max_size`` is ALWAYS enforced (never a single sim).
  * any length inside the window is legal, so a leftover of 3 is a real batch
    instead of being dropped.
  * GLB defaults to 4-5 expressions per task because one GLB multi-sim occupies two
    concurrency slots (KB forum_insights_09 / 12).
"""
from __future__ import annotations

from typing import Any

MIN_BATCH_SIZE = 2
DEFAULT_BATCH_SIZE = 10
MAX_BATCH_SIZE = 10
GLB_MAX_BATCH_SIZE = 5
GLB_REGION = "GLB"


def _as_int(raw: Any, fallback: int) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return fallback


def _sim_cfg(cfg: dict[str, Any] | None) -> dict[str, Any]:
    return (cfg or {}).get("simulation") or {}


def _region_cfg(cfg: dict[str, Any] | None, region: str) -> dict[str, Any]:
    regions = (cfg or {}).get("regions") or {}
    return regions.get(str(region or "").strip().upper()) or {}


def batch_bounds(cfg: dict[str, Any] | None, region: str = "") -> tuple[int, int, int]:
    """Return ``(min_size, default_size, max_size)`` for one region."""
    sim = _sim_cfg(cfg)
    reg_u = str(region or "").strip().upper()

    min_size = _as_int(sim.get("min_batch_size", MIN_BATCH_SIZE), MIN_BATCH_SIZE)
    if min_size < 1:
        min_size = 1
    max_size = _as_int(sim.get("max_batch_size", MAX_BATCH_SIZE), MAX_BATCH_SIZE)
    if max_size < min_size:
        max_size = min_size
    default_size = _as_int(sim.get("default_batch_size", DEFAULT_BATCH_SIZE), DEFAULT_BATCH_SIZE)

    if reg_u == GLB_REGION:
        glb_cap = _as_int(sim.get("glb_max_batch_size", GLB_MAX_BATCH_SIZE), GLB_MAX_BATCH_SIZE)
        glb_cap = max(min_size, glb_cap)
        max_size = min(max_size, glb_cap)
        default_size = min(default_size, max_size)

    region_batch = _as_int(_region_cfg(cfg, reg_u).get("batch_size"), 0)
    if region_batch > 0:
        default_size = region_batch

    default_size = max(min_size, min(default_size, max_size))
    return min_size, default_size, max_size


def resolve_batch_size(cfg: dict[str, Any] | None, region: str = "") -> int:
    """Expressions packed into one multi-simulation task for ``region``."""
    return batch_bounds(cfg, region)[1]


def clamp_batch_size(cfg: dict[str, Any] | None, region: str, n: int) -> int:
    """Force ``n`` into the legal window (used for explicit --batch-size overrides)."""
    min_size, default_size, max_size = batch_bounds(cfg, region)
    try:
        val = int(n)
    except (TypeError, ValueError):
        return default_size
    return max(min_size, min(val, max_size))


def batch_size_ok(cfg: dict[str, Any] | None, region: str, n: int) -> bool:
    """True when ``n`` expressions may be sent as one multi-simulation task."""
    min_size, _default, max_size = batch_bounds(cfg, region)
    try:
        val = int(n)
    except (TypeError, ValueError):
        return False
    return min_size <= val <= max_size


def describe_batch_policy(cfg: dict[str, Any] | None, region: str = "") -> str:
    """Human-readable one-liner for CLI banners / mining briefs."""
    min_size, default_size, max_size = batch_bounds(cfg, region)
    where = str(region or "").strip().upper() or "DEFAULT"
    return f"{where}: batch {min_size}..{max_size} (default {default_size})"


def chunk_expressions(
    expressions: list[str],
    size: int,
    *,
    min_size: int = MIN_BATCH_SIZE,
) -> tuple[list[list[str]], list[str]]:
    """Split expressions into legal batches plus a sub-minimum remainder.

    Invariants (both are hard redlines - a single-simulation batch is refused by the
    adapter and by ``load_wave_batches``):

      * every returned batch has ``len >= min_size``
      * nothing is dropped except a genuine tail shorter than ``min_size``, which is
        returned as the remainder so the caller can carry it forward
    """
    exprs = list(expressions)
    if not exprs:
        return [], []
    floor = max(1, int(min_size))
    # ``size`` below the floor cannot produce legal batches on its own: clamp it up.
    # (Without this, size=1/floor=2 emitted length-1 batches - the exact case Bug 5
    # flagged - even though the infinite-loop half of that bug was already fixed.)
    step = max(floor, int(size))
    batches: list[list[str]] = []
    idx = 0
    while idx < len(exprs):
        left = len(exprs) - idx
        if left < floor:
            return batches, exprs[idx:]
        take = min(step, left)
        tail = left - take
        if 0 < tail < floor:
            # Never emit a sub-minimum batch: hand expressions from THIS batch to the
            # tail so the leftover grows into a legal batch (11 -> 9 + 2, not 10 + 1).
            # The borrow is only taken when the donor batch still clears ``floor``
            # afterwards; otherwise (size < 2*floor) borrowing would itself create a
            # single-expression batch - or, with take reaching 0, spin forever.
            borrow = floor - tail
            if take - borrow >= floor:
                take -= borrow
        batches.append(exprs[idx : idx + take])
        idx += take
    return batches, []
