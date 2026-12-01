"""Promote Quick-Mode candidates into Exact-4 FULL verification batches (0 WQB quota).

Supports two promotion tiers:
  - Default RA strict (`allow_ppa=False`): fail_ra_count == 0, Sharpe >= 1.50, Fitness >= 1.00,
    and Margin >= region margin_min_bps.
  - PPA relaxed (`allow_ppa=True`): ignores Quick RA FAIL (since Quick does not recognize
    PowerPool themes), requiring Sharpe >= 1.25 and Fitness >= 0.70.

Applies local daily-increment SelfCorr dedup against existing FULL/OS alphas and greedy
clustering within the candidate pool before packing Exact-4 FULL batches.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from wqb_harness.core.config import get_region_config, load_settings
from wqb_harness.core.expression_gate import check_expression, gate_config_from_cfg
from wqb_harness.core.gates import is_dead_or_invalid_alpha
from wqb_harness.core.local_corr import (
    build_pnl_matrix,
    compute_local_self_corr_stats,
    multichannel_decay_prune,
)
from wqb_harness.core.models import SimResult
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.payout_common import (
    EXACT_BATCH_SIZE,
    make_batch,
    normalize_margin_bps,
    save_carry_expressions,
    settings_from_dict,
    settings_signature,
)

logger = logging.getLogger("wqb_harness.quick_promoter")


def _parse_pnl(raw: str | None) -> dict[str, float]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return {str(k): float(v) for k, v in data.items() if v is not None}
    except Exception:
        return {}
    return {}


def promote_quick_candidates(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    allow_ppa: bool = False,
    max_batches: int = 20,
    carry_path: str | Path | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Select, dead-filter, multichannel-prune, deduplicate, gate-check, and pack Quick candidates."""
    full_cfg = cfg if cfg is not None else load_settings()
    reg = region.upper()
    dly = int(delay)
    qcfg = full_cfg.get("quick_mode") or {}
    reg_cfg = get_region_config(full_cfg, reg)

    min_sh = float(qcfg.get("promote_ppa_min_sharpe", 1.25) if allow_ppa else qcfg.get("promote_ra_min_sharpe", 1.50))
    min_fit = float(qcfg.get("promote_ppa_min_fitness", 0.70) if allow_ppa else qcfg.get("promote_ra_min_fitness", 1.00))
    min_margin = float(reg_cfg.get("margin_min_bps", 15.0))
    dedup_corr = float(qcfg.get("dedup_vs_existing_corr", 0.80))
    gate_cfg = gate_config_from_cfg(full_cfg)

    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT alpha_id, expression, dataset_id, universe, delay,
                   neutralization, decay, truncation, max_trade,
                   sharpe, fitness, margin, fail_ra_count, pnl_json,
                   long_count, short_count
            FROM alphas_record
            WHERE region = ? AND delay = ?
              AND status IN ('QUICK_CANDIDATE', 'QUICK_SIMULATED')
              AND alpha_id IS NOT NULL
              AND COALESCE(sharpe, 0) >= ?
              AND COALESCE(fitness, 0) >= ?
            ORDER BY sharpe DESC, fitness DESC
            """,
            (reg, dly, min_sh, min_fit),
        ).fetchall()

        existing_rows = conn.execute(
            """
            SELECT alpha_id, pnl_json
            FROM alphas_record
            WHERE region = ? AND fail_ra_count = 0
              AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')
              AND alpha_id IS NOT NULL AND pnl_json IS NOT NULL
            """,
            (reg,),
        ).fetchall()
        os_rows = conn.execute("SELECT alpha_id, pnl_json FROM os_alphas_pnl WHERE region = ?", (reg,)).fetchall()

    existing_pnls: dict[str, dict[str, float]] = {}
    for aid, pnl_raw in list(existing_rows) + list(os_rows):
        p = _parse_pnl(pnl_raw)
        if p:
            existing_pnls[str(aid)] = p

    filtered_out = {"ra_or_margin": 0, "dead_alpha": 0, "existing_corr": 0, "multichannel_pruned": 0, "gate": 0}
    pre_prune: list[tuple[dict[str, Any], SimResult]] = []

    for row in rows:
        (
            aid, expr, ds, univ, r_dly, neut, decay, trunc, max_tr,
            sh, fit, mgn, fail_cnt, pnl_raw, l_cnt, s_cnt,
        ) = row
        mgn_bps = normalize_margin_bps(mgn)
        if not allow_ppa:
            if int(fail_cnt or 0) > 0 or mgn_bps < min_margin:
                filtered_out["ra_or_margin"] += 1
                continue

        pnl = _parse_pnl(pnl_raw)
        s = settings_from_dict(
            {
                "region": reg,
                "universe": str(univ or "TOP500"),
                "delay": int(r_dly or dly),
                "neutralization": str(neut or "INDUSTRY"),
                "decay": int(decay if decay is not None else 6),
                "truncation": float(trunc if trunc is not None else 0.03),
                "max_trade": str(max_tr or "OFF"),
                "simulation_mode": "FULL",
                "visualization": True,
            }
        )
        sim_obj = SimResult(
            alpha_id=str(aid),
            expression=str(expr),
            settings=s,
            sharpe=float(sh or 0.0),
            fitness=float(fit or 0.0),
            margin_bps=mgn_bps,
            long_count=int(l_cnt) if l_cnt is not None else None,
            short_count=int(s_cnt) if s_cnt is not None else None,
            pnl_series=pnl or None,
        )
        is_dead, _ = is_dead_or_invalid_alpha(sim_obj, full_cfg)
        if is_dead:
            filtered_out["dead_alpha"] += 1
            continue

        if pnl and existing_pnls:
            stats = compute_local_self_corr_stats(pnl, existing_pnls, pnl_is_cumulative=True)
            if float(stats["max_corr"]) > dedup_corr:
                filtered_out["existing_corr"] += 1
                continue

        gr = check_expression(
            str(expr), storage=storage, region=reg, delay=int(r_dly or dly),
            universe=str(univ or "TOP500"), cfg=full_cfg, gate_cfg=gate_cfg,
        )
        if not gr.ok:
            filtered_out["gate"] += 1
            continue

        item = {
            "alpha_id": str(aid),
            "expression": gr.repaired_expression or str(expr),
            "dataset_id": str(ds or "quick_promoted"),
            "settings": s,
        }
        pre_prune.append((item, sim_obj))

    # GM 3-channel (Sharpe/Fitness/Margin) decay pruning when >1 candidate has PnL
    with_pnl = [sim for _, sim in pre_prune if sim.pnl_series]
    if len(with_pnl) > 1:
        pnl_mat = build_pnl_matrix(with_pnl, pnl_is_cumulative=True)
        survivors = multichannel_decay_prune(with_pnl, pnl_mat, full_cfg, pnl_is_cumulative=False)
        surv_ids = {s.alpha_id for s in survivors}
        kept = [it for it, sim in pre_prune if (not sim.pnl_series or sim.alpha_id in surv_ids)]
        filtered_out["multichannel_pruned"] = len(pre_prune) - len(kept)
    else:
        kept = [it for it, _ in pre_prune]

    by_sig: dict[str, list[dict[str, Any]]] = {}
    for item in kept:
        by_sig.setdefault(settings_signature(item["settings"]), []).append(item)

    batches: list[dict[str, Any]] = []
    remainder_items: list[dict[str, Any]] = []
    for _ssig, items in by_sig.items():
        n_full = (len(items) // EXACT_BATCH_SIZE) * EXACT_BATCH_SIZE
        for i in range(0, n_full, EXACT_BATCH_SIZE):
            if len(batches) >= int(max_batches):
                break
            chunk = items[i : i + EXACT_BATCH_SIZE]
            batches.append(
                make_batch(
                    [c["expression"] for c in chunk],
                    chunk[0]["settings"],
                    chunk[0]["dataset_id"],
                    rule="promote_quick_ppa" if allow_ppa else "promote_quick_ra",
                    source_alpha_ids=[c["alpha_id"] for c in chunk],
                    parent_alpha_ids_per_item=[[c["alpha_id"]] for c in chunk],
                )
            )
        if n_full < len(items):
            for c in items[n_full:]:
                remainder_items.append(
                    {
                        "expression": c["expression"],
                        "dataset_id": c["dataset_id"],
                        "settings": c["settings"].model_dump(),
                        "rule": "promote_quick_ppa" if allow_ppa else "promote_quick_ra",
                    }
                )
        if len(batches) >= int(max_batches):
            break

    if carry_path and remainder_items:
        save_carry_expressions(carry_path, remainder_items)

    return {
        "batches": batches,
        "summary": {
            "region": reg,
            "delay": dly,
            "tier": "PPA_RELAXED" if allow_ppa else "RA_STRICT",
            "scanned": len(rows),
            "kept_candidates": len(kept),
            "batches": len(batches),
            "total_sims": len(batches) * EXACT_BATCH_SIZE,
            "remainder_dropped": len(remainder_items),
            "filtered_out": filtered_out,
        },
    }


def promote_quick_to_file(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    out_path: str | Path,
    allow_ppa: bool = False,
    max_batches: int = 20,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Promote Quick candidates and write an Exact-4 FULL verification wave JSON."""
    res = promote_quick_candidates(
        storage, region=region, delay=delay, allow_ppa=allow_ppa, max_batches=max_batches, cfg=cfg
    )
    op = Path(out_path)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(res["batches"], indent=2, ensure_ascii=False), encoding="utf-8")
    res["summary"]["output_path"] = str(op)
    return res
