"""Stage-0 Zero-LLM Bare-Field Signal Radar (forum_43150465931287 & forum_43722949853207).

Builds clean 1st-order bare-field radar drafts directly from a dataset's Field
Evidence Pack JSON (or SQLite cache) so 8-way concurrency filters out weak fields
BEFORE spending LLM creativity on multi-field combinations:
  * MATRIX -> ts_backfill(<field>, <lookback>)
  * VECTOR -> ts_backfill(vec_avg(<field>), <lookback>)  (never bare VECTOR!)
  * Excludes 90-day banned fields and `sparse_both` fields.
  * Sorts by dataset-relative `crowding_pct` ascending (blue-ocean first).
  * Auto-selects simulation_mode="FULL" for GLB/PPA and "QUICK" for non-GLB RA.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from wqb_harness.core.task_exchange import atomic_write_text


def build_radar_draft(
    profile_path: str | Path,
    *,
    max_fields: int = 32,
    lookback: int = 66,
    channel: str = "RA",
    neutralization: str = "SUBINDUSTRY",
    crowding_filter: str | None = None,
    out_path: str | Path | None = None,
) -> dict[str, Any]:
    """Generate a Stage-0 bare-field radar draft JSON from a dataset profile JSON."""
    pp = Path(profile_path)
    if not pp.is_file():
        raise FileNotFoundError(f"Field profile JSON not found: {pp}")
    profile = json.loads(pp.read_text(encoding="utf-8-sig"))
    scope = profile.get("scope") or {}
    region = str(scope.get("region") or "USA").strip().upper()
    delay = int(scope.get("delay", 1))
    universe = str(scope.get("universe") or "TOP3000").strip().upper()
    dataset_id = str(scope.get("dataset_id") or pp.stem).strip()
    ch = str(channel or "RA").strip().upper()

    fields_map: dict[str, dict[str, Any]] = profile.get("fields") or {}
    candidates: list[tuple[float, str, dict[str, Any]]] = []
    for fid, info in fields_map.items():
        if not isinstance(info, dict):
            continue
        if info.get("banned"):
            continue
        if str(info.get("coverage_regime") or "") == "sparse_both":
            continue
        if crowding_filter and str(info.get("crowding_tier") or "").lower() != crowding_filter.strip().lower():
            continue
        pct = info.get("crowding_pct")
        rank_key = float(pct) if pct is not None else 101.0
        candidates.append((rank_key, fid, info))

    candidates.sort(key=lambda t: (t[0], t[1]))
    selected = candidates[: max(1, int(max_fields))]

    lb = max(1, int(lookback))
    batch_items: list[dict[str, Any]] = []
    for _pct, fid, info in selected:
        ftype = str(info.get("type") or "MATRIX").strip().upper()
        desc = str(info.get("description") or fid).strip()
        if ftype == "VECTOR":
            expr = f"ts_backfill(vec_avg({fid}), {lb})"
        else:
            expr = f"ts_backfill({fid}, {lb})"
        batch_items.append({
            "expression": expr,
            "field_id": fid,
            "field_type": ftype,
            "crowding_tier": info.get("crowding_tier", "unknown"),
            "hypothesis": f"Stage-0 bare-field radar on {dataset_id}.{fid}: {desc[:72]}",
        })

    # GLB and PPA lack critical checks in QUICK mode -> default directly to FULL
    sim_mode = "FULL" if (region == "GLB" or ch == "PPA") else "QUICK"
    neut = "COUNTRY" if region == "GLB" and neutralization == "SUBINDUSTRY" else neutralization

    draft = {
        "radar": True,
        "dataset_id": dataset_id,
        "settings": {
            "region": region,
            "universe": universe,
            "delay": delay,
            "neutralization": neut,
            "decay": 0,
            "truncation": 0.08,
            "simulation_mode": sim_mode,
            "dataset_id": dataset_id,
        },
        "batch": batch_items,
    }

    target = Path(out_path) if out_path else (pp.parent / f"{dataset_id}_radar_draft.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(target, json.dumps(draft, ensure_ascii=False, indent=2))
    return {
        "ok": True,
        "draft_path": str(target),
        "dataset_id": dataset_id,
        "count": len(batch_items),
        "simulation_mode": sim_mode,
        "fields": [it["field_id"] for it in batch_items],
    }


__all__ = ["build_radar_draft"]
