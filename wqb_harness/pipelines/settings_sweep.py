"""ZX39697 Stage-1 PnL Deduplication & Stepwise Controlled Settings Sweep.

Implements ZX39697 Post #4's disciplined 4-step pipeline:
  1. Select Stage-1 bare-signal prototypes (`|sharpe| >= 0.90`, flagging strong negatives
     for `reverse()`) and greedily deduplicate by daily-increment PnL correlation
     (`|corr| <= 0.50`, NOT 0.85!).
  2. Stepwise controlled-variable settings sweep — change ONLY ONE axis per wave
     (`universe` -> freeze winner -> `neutralization` -> freeze winner -> `decay` in [0, 5, 22, 66])
     so every metric gain has clear causal attribution.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Sequence

from wqb_harness.core.config import get_region_config, load_settings
from wqb_harness.core.expression_gate import check_expression, gate_config_from_cfg
from wqb_harness.core.local_corr import compute_local_self_corr_stats
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.pipelines.payout_common import (
    EXACT_BATCH_SIZE,
    make_batch,
    settings_from_dict,
    settings_signature,
)

logger = logging.getLogger("wqb_harness.settings_sweep")

DEFAULT_DECAY_GRID: tuple[int, ...] = (0, 5, 22, 66)
DEFAULT_REGION_UNIVERSES: dict[str, tuple[str, ...]] = {
    "DEU": ("TOP500", "TOP800", "TOP1000"),
    "USA": ("TOP3000", "TOP1000", "TOP500", "TOPSP500"),
    "EUR": ("TOP2500", "TOP1200", "TOP800"),
    "GBR": ("TOP500", "TOP800"),
    "ASI": ("MINVOL1M", "TOP1000"),
    "GLB": ("TOP3000", "MINVOL1M"),
}


def _parse_pnl(raw: Any) -> dict[str, float]:
    if not raw:
        return {}
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(data, dict):
            return {str(k): float(v) for k, v in data.items() if v is not None}
    except Exception:
        return {}
    return {}


def select_stage1_representatives(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    dataset_id: str | None = None,
    min_abs_sharpe: float = 0.90,
    max_pair_corr: float = 0.50,
    rolling_years: int = 4,
    limit: int = 40,
) -> list[dict[str, Any]]:
    """Select non-overlapping Stage-1 prototypes using ZX39697's |corr|<=0.50 greedy dedup."""
    reg = region.upper()
    with storage._connect() as conn:
        if dataset_id:
            rows = conn.execute(
                """
                SELECT alpha_id, COALESCE(canonical_expression, expression), dataset_id,
                       universe, delay, neutralization, decay, truncation, max_trade,
                       sharpe, fitness, margin, pnl_json
                FROM alphas_record
                WHERE region = ? AND delay = ? AND dataset_id = ?
                  AND alpha_id IS NOT NULL
                  AND ABS(COALESCE(sharpe, 0)) >= ?
                ORDER BY ABS(COALESCE(sharpe, 0)) DESC
                LIMIT 200
                """,
                (reg, int(delay), dataset_id, float(min_abs_sharpe)),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT alpha_id, COALESCE(canonical_expression, expression), dataset_id,
                       universe, delay, neutralization, decay, truncation, max_trade,
                       sharpe, fitness, margin, pnl_json
                FROM alphas_record
                WHERE region = ? AND delay = ?
                  AND alpha_id IS NOT NULL
                  AND ABS(COALESCE(sharpe, 0)) >= ?
                ORDER BY ABS(COALESCE(sharpe, 0)) DESC
                LIMIT 200
                """,
                (reg, int(delay), float(min_abs_sharpe)),
            ).fetchall()

    kept: list[dict[str, Any]] = []
    kept_pnls: dict[str, dict[str, float]] = {}

    for row in rows:
        if len(kept) >= int(limit):
            break
        aid, expr, ds, univ, dly, neut, decay, trunc, mtrade, sh, fit, mgn, pnl_raw = row
        aid_s = str(aid)
        pnl = _parse_pnl(pnl_raw)
        if pnl and kept_pnls:
            stats = compute_local_self_corr_stats(
                pnl, kept_pnls, rolling_years=rolling_years, pnl_is_cumulative=True
            )
            # Check both positive and mirrored negative overlap
            max_abs = max(abs(float(stats["max_corr"])), abs(float(stats["min_corr"])))
            if max_abs > float(max_pair_corr):
                continue

        sh_f = float(sh or 0.0)
        kept.append(
            {
                "alpha_id": aid_s,
                "expression": str(expr),
                "dataset_id": str(ds or dataset_id or "sweep"),
                "region": reg,
                "universe": str(univ or "TOP500"),
                "delay": int(dly if dly is not None else delay),
                "neutralization": str(neut or "INDUSTRY"),
                "decay": int(decay if decay is not None else 0),
                "truncation": float(trunc if trunc is not None else 0.03),
                "max_trade": str(mtrade or "OFF"),
                "sharpe": sh_f,
                "fitness": float(fit or 0.0),
                "margin": float(mgn or 0.0),
                "needs_reverse": sh_f < 0.0,
            }
        )
        if pnl:
            kept_pnls[aid_s] = pnl

    return kept


def _pack_candidates_to_exact4(
    items: list[dict[str, Any]],
    storage: StorageManager,
    *,
    cfg: dict[str, Any],
    sim_mode: str,
    rule_label: str,
) -> list[dict[str, Any]]:
    mode_u = sim_mode.strip().upper()
    with storage._connect() as conn:
        if mode_u == "FULL":
            existing_md5s = {
                str(r[0])
                for r in conn.execute(
                    "SELECT md5_hash FROM alphas_record WHERE status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')"
                ).fetchall()
            }
        else:
            existing_md5s = {str(r[0]) for r in conn.execute("SELECT md5_hash FROM alphas_record").fetchall()}

    gc = gate_config_from_cfg(cfg)
    buckets: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for it in items:
        s = it["settings"]
        expr = it["expression"]
        if not check_expression(expr, storage=storage, region=s.region, delay=int(s.delay), cfg=cfg, gate_cfg=gc).ok:
            continue
        md5 = compute_alpha_md5(expr, s)
        if md5 in existing_md5s:
            continue
        existing_md5s.add(md5)
        buckets.setdefault((str(it["dataset_id"]), settings_signature(s)), []).append(it)

    batches: list[dict[str, Any]] = []
    for (ds, _ssig), group in buckets.items():
        n_full = (len(group) // EXACT_BATCH_SIZE) * EXACT_BATCH_SIZE
        for i in range(0, n_full, EXACT_BATCH_SIZE):
            chunk = group[i : i + EXACT_BATCH_SIZE]
            batches.append(
                make_batch(
                    [c["expression"] for c in chunk],
                    chunk[0]["settings"],
                    ds,
                    rule=rule_label,
                    source_alpha_ids=[c["parent_alpha_id"] for c in chunk],
                )
            )
    return batches


def build_stepwise_sweep_wave(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    dataset_id: str | None = None,
    axis: str = "decay",
    prototypes: Sequence[dict[str, Any]] | None = None,
    values: Sequence[Any] | None = None,
    sim_mode: str = "QUICK",
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate Exact-4 batches sweeping strictly ONE setting axis per call.

    Supported axes: `universe`, `neutralization`, `decay`.
    """
    full_cfg = cfg if cfg is not None else load_settings()
    reg = region.upper()
    axis_l = axis.strip().lower()
    if axis_l not in {"universe", "neutralization", "decay"}:
        raise ValueError(f"axis must be 'universe', 'neutralization', or 'decay', got {axis!r}")

    reps = list(prototypes) if prototypes is not None else select_stage1_representatives(
        storage, region=reg, delay=delay, dataset_id=dataset_id
    )
    if not reps:
        return {"batches": [], "summary": {"region": reg, "axis": axis_l, "prototypes": 0, "batches": 0}}

    reg_cfg = get_region_config(full_cfg, reg)
    if values is not None:
        sweep_vals = list(values)
    elif axis_l == "universe":
        sweep_vals = list(DEFAULT_REGION_UNIVERSES.get(reg, ("TOP500", "TOP1000")))
    elif axis_l == "neutralization":
        sweep_vals = list(reg_cfg.get("allowed_neutralizations") or ["INDUSTRY", "SUBINDUSTRY", "STATISTICAL"])
    else:
        sweep_vals = list(DEFAULT_DECAY_GRID)

    items: list[dict[str, Any]] = []
    for rep in reps:
        expr = f"reverse({rep['expression']})" if rep.get("needs_reverse") and not str(rep["expression"]).startswith("reverse(") else str(rep["expression"])
        for val in sweep_vals:
            s_dict = {
                "region": reg,
                "universe": str(val).upper() if axis_l == "universe" else rep["universe"],
                "delay": int(rep["delay"]),
                "neutralization": str(val).upper() if axis_l == "neutralization" else rep["neutralization"],
                "decay": int(val) if axis_l == "decay" else int(rep["decay"]),
                "truncation": float(rep["truncation"]),
                "max_trade": str(rep.get("max_trade") or "OFF"),
                "simulation_mode": sim_mode.upper(),
            }
            items.append(
                {
                    "parent_alpha_id": rep["alpha_id"],
                    "dataset_id": rep["dataset_id"],
                    "expression": expr,
                    "settings": settings_from_dict(s_dict),
                }
            )

    batches = _pack_candidates_to_exact4(
        items, storage, cfg=full_cfg, sim_mode=sim_mode, rule_label=f"sweep_{axis_l}"
    )
    return {
        "batches": batches,
        "summary": {
            "region": reg,
            "axis": axis_l,
            "values": sweep_vals,
            "prototypes": len(reps),
            "batches": len(batches),
            "total_sims": len(batches) * EXACT_BATCH_SIZE,
        },
    }


def build_sweep_wave_to_file(
    storage: StorageManager,
    *,
    out_path: str | Path,
    region: str = "DEU",
    delay: int = 1,
    dataset_id: str | None = None,
    axis: str = "decay",
    sim_mode: str = "QUICK",
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    res = build_stepwise_sweep_wave(
        storage,
        region=region,
        delay=delay,
        dataset_id=dataset_id,
        axis=axis,
        sim_mode=sim_mode,
        cfg=cfg,
    )
    op = Path(out_path)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(res["batches"], indent=2, ensure_ascii=False), encoding="utf-8")
    res["summary"]["output_path"] = str(op)
    return res


__all__ = [
    "DEFAULT_DECAY_GRID",
    "build_stepwise_sweep_wave",
    "build_sweep_wave_to_file",
    "select_stage1_representatives",
]
