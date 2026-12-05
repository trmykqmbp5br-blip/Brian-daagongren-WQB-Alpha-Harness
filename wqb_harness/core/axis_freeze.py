"""L2 axis freeze: stop spending legs on an axis that produced nothing.

Three consecutive batches with no NEXT_ROUND_REPAIR or better on the SAME axis
mean the axis is exhausted - not the dataset (that is L3) and not one formula
(that is L1). The gate is a FROZEN ledger inside the campaign, written when the
stall counter fires and read by precheck, so "stop tuning this axis" is a code
rule rather than an instruction the agent may forget.

Design notes that matter:
  * A freeze is REVOCABLE by changing the axis (field family / topology /
    neutralisation), which is the whole point - it forbids tuning, not work.
  * It never blocks DIAGNOSE or UPGRADE. Diagnosing a near-line seed and
    measuring it fully are different activities from "try another window".
  * A near-gate repair in progress is exempt: if the parent produced
    NEXT_ROUND_REPAIR and still has rounds left, the axis is NOT stalled.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from wqb_harness.core.axis import axis_key, axis_label, axis_signature
from wqb_harness.core.task_exchange import atomic_write_text

# Modes that spend SEARCH legs on an axis. diagnose/upgrade_full/robust are
# excluded on purpose: they consume their own accounts and are how a frozen axis
# gets its last honest reading.
AXIS_GATED_MODES = frozenset({"explore", "probe"})

FROZEN_FILE = "frozen_axes.json"


def _path(campaign_dir: str | Path) -> Path:
    return Path(campaign_dir) / FROZEN_FILE


def read_frozen(campaign_dir: str | Path) -> list[dict[str, Any]]:
    """All frozen axes; an unreadable ledger is treated as empty, never as fatal."""
    path = _path(campaign_dir)
    if not path.is_file():
        return []
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []
    axes = doc.get("frozen") if isinstance(doc, dict) else None
    return [a for a in (axes or []) if isinstance(a, dict)]


def freeze_axis(
    campaign_dir: str | Path,
    signature: dict[str, str],
    *,
    reason: str = "",
    batch_range: str = "",
    stall_batches: int = 0,
) -> dict[str, Any]:
    """Record an axis as FROZEN (idempotent, never rewrites an existing entry)."""
    key = axis_key(signature)
    camp = Path(campaign_dir)
    existing = read_frozen(camp)
    for axis in existing:
        if str(axis.get("key")) == key:
            return {"ok": True, "already": True, "key": key}
    existing.append({
        "key": key,
        "label": axis_label(signature),
        "field_family": str(signature.get("field_family") or "unparsed"),
        "neutralization": str(signature.get("neutralization") or "SUBINDUSTRY"),
        "reason": reason,
        "batch_range": batch_range,
        "stall_batches": int(stall_batches or 0),
        "level": "L2_AXIS_FROZEN",
    })
    camp.mkdir(parents=True, exist_ok=True)
    atomic_write_text(
        _path(camp),
        json.dumps({"frozen": existing, "count": len(existing)},
                   ensure_ascii=False, indent=2, sort_keys=True),
    )
    return {"ok": True, "already": False, "key": key, "count": len(existing)}


def unfreeze_axis(campaign_dir: str | Path, key: str) -> dict[str, Any]:
    """Remove one freeze. Used when a human deliberately reopens an axis."""
    camp = Path(campaign_dir)
    existing = read_frozen(camp)
    kept = [a for a in existing if str(a.get("key")) != str(key)]
    if len(kept) == len(existing):
        return {"ok": False, "reason": "axis not frozen", "key": key}
    atomic_write_text(
        _path(camp),
        json.dumps({"frozen": kept, "count": len(kept)},
                   ensure_ascii=False, indent=2, sort_keys=True),
    )
    return {"ok": True, "key": key, "count": len(kept)}


def find_frozen(
    campaign_dir: str | Path, signature: dict[str, str],
) -> dict[str, Any] | None:
    """The frozen entry matching this signature, or None."""
    key = axis_key(signature)
    for axis in read_frozen(campaign_dir):
        if str(axis.get("key")) == key:
            return axis
    return None


def check_axis(
    campaign_dir: str | Path,
    expressions: list[str],
    settings: dict[str, Any] | None = None,
    *,
    mode: str = "explore",
) -> dict[str, Any]:
    """Would this batch re-enter a frozen axis? (precheck's hard gate)

    Returns {"ok": bool, "blocked": [labels], "mode_gated": bool}. The caller
    turns `ok=False` into a batch error, so a frozen axis cannot be re-attempted
    by simply not reading the briefing.
    """
    gated = str(mode or "").strip().lower() in AXIS_GATED_MODES
    if not gated or not campaign_dir:
        return {"ok": True, "blocked": [], "mode_gated": gated}
    frozen = read_frozen(campaign_dir)
    if not frozen:
        return {"ok": True, "blocked": [], "mode_gated": gated}
    keys = {str(a.get("key")) for a in frozen}
    hits: list[str] = []
    for expr in expressions:
        sig = axis_signature(str(expr), settings)
        if axis_key(sig) in keys:
            hits.append(axis_label(sig))
    # Deduplicate while keeping order: one message per offending axis.
    uniq = list(dict.fromkeys(hits))
    return {"ok": not uniq, "blocked": uniq, "mode_gated": gated}


__all__ = [
    "AXIS_GATED_MODES", "FROZEN_FILE", "check_axis", "find_frozen",
    "freeze_axis", "read_frozen", "unfreeze_axis",
]