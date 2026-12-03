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

from wqb_harness.core.batch_policy import chunk_expressions, resolve_batch_size
from wqb_harness.core.config import get_region_config, load_settings
from wqb_harness.core.expression_gate import check_expression, gate_config_from_cfg
from wqb_harness.core.gates import is_dead_or_invalid_alpha
from wqb_harness.core.local_corr import compute_local_self_corr_stats
from wqb_harness.core.models import SimResult
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.pipelines.payout_common import (
    make_batch,
    normalize_margin_bps,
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
        base_select = """
            SELECT alpha_id, COALESCE(canonical_expression, expression), dataset_id,
                   universe, delay, neutralization, decay, truncation, max_trade,
                   sharpe, fitness, margin, pnl_json, long_count, short_count, checks_json, tier
            FROM alphas_record
            WHERE region = ? AND delay = ?
        """
        params: list[Any] = [reg, int(delay)]
        if dataset_id:
            base_select += " AND dataset_id = ?"
            params.append(dataset_id)
        base_select += " AND alpha_id IS NOT NULL AND ABS(COALESCE(sharpe, 0)) >= ? AND COALESCE(tier, 0) != 9"
        params.append(float(min_abs_sharpe))

        rows_early = conn.execute(
            base_select + " AND COALESCE(tier, 0) <= 1 ORDER BY ABS(COALESCE(sharpe, 0)) DESC LIMIT 200",
            params,
        ).fetchall()
        rows = rows_early if rows_early else conn.execute(
            base_select + " ORDER BY ABS(COALESCE(sharpe, 0)) DESC LIMIT 200",
            params,
        ).fetchall()

    kept: list[dict[str, Any]] = []
    kept_pnls: dict[str, dict[str, float]] = {}

    for row in rows:
        if len(kept) >= int(limit):
            break
        aid, expr, ds, univ, dly, neut, decay, trunc, mtrade, sh, fit, mgn, pnl_raw, l_cnt, s_cnt, checks_raw, _tier = row
        aid_s = str(aid)
        pnl = _parse_pnl(pnl_raw)
        sim_obj = SimResult(
            alpha_id=aid_s,
            expression=str(expr),
            settings=settings_from_dict(
                {
                    "region": reg,
                    "universe": str(univ or "TOP500"),
                    "delay": int(dly if dly is not None else delay),
                    "neutralization": str(neut or "INDUSTRY"),
                    "decay": int(decay if decay is not None else 0),
                    "truncation": float(trunc if trunc is not None else 0.03),
                }
            ),
            sharpe=float(sh or 0.0),
            fitness=float(fit or 0.0),
            margin_bps=normalize_margin_bps(mgn),
            long_count=int(l_cnt) if l_cnt is not None else None,
            short_count=int(s_cnt) if s_cnt is not None else None,
            pnl_series=pnl or None,
        )
        is_dead, _ = is_dead_or_invalid_alpha(sim_obj)
        if is_dead:
            continue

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


def resolve_best_prior_settings(
    storage: StorageManager,
    rep: dict[str, Any],
    *,
    axis: str,
) -> dict[str, Any]:
    """Lock the winning prior-axis setting from DB history for controlled stepwise sweeps."""
    base = {
        "universe": str(rep.get("universe") or "TOP500"),
        "neutralization": str(rep.get("neutralization") or "INDUSTRY"),
        "decay": int(rep.get("decay") if rep.get("decay") is not None else 0),
    }
    if axis == "universe":
        return base

    expr = str(rep["expression"])
    rev_expr = f"reverse({expr})" if not expr.startswith("reverse(") else expr
    with storage._connect() as conn:
        row = conn.execute(
            """
            SELECT universe, neutralization, decay
            FROM alphas_record
            WHERE region = ? AND delay = ?
              AND COALESCE(canonical_expression, expression) IN (?, ?)
              AND sharpe IS NOT NULL
            ORDER BY (fail_ra_count = 0) DESC, ABS(sharpe) DESC
            LIMIT 1
            """,
            (str(rep["region"]).upper(), int(rep["delay"]), expr, rev_expr),
        ).fetchone()
    if row is not None:
        if axis in {"neutralization", "decay"} and row[0]:
            base["universe"] = str(row[0]).upper()
        if axis == "decay" and row[1]:
            base["neutralization"] = str(row[1]).upper()
    return base


def _pack_candidates_to_batches(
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
        batches.extend(_pack_group(group, ds, cfg=cfg, rule_label=rule_label))
    return batches


# Backward-compatible alias for external callers using the old Exact-4 name.
_pack_candidates_to_exact4 = _pack_candidates_to_batches


def _pack_group(
    group: list[dict[str, Any]],
    dataset_id: str,
    *,
    cfg: dict[str, Any],
    rule_label: str,
) -> list[dict[str, Any]]:
    """Pack one settings-identical group at the region batch size (min 2, no drop)."""
    region = group[0]["settings"].region
    size = resolve_batch_size(cfg, region)
    groups, _tail = chunk_expressions(list(range(len(group))), size, min_size=2)
    out: list[dict[str, Any]] = []
    for idx_group in groups:
        chunk = [group[j] for j in idx_group]
        out.append(
            make_batch(
                [c["expression"] for c in chunk],
                chunk[0]["settings"],
                dataset_id,
                rule=rule_label,
                source_alpha_ids=[c["parent_alpha_id"] for c in chunk],
            )
        )
    return out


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
    state_path: str | Path | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate batches sweeping strictly ONE setting axis per call.

    Supported axes: `universe`, `neutralization`, `decay`.
    """
    full_cfg = cfg if cfg is not None else load_settings()
    reg = region.upper()
    axis_l = axis.strip().lower()
    if axis_l not in {"universe", "neutralization", "decay"}:
        raise ValueError(f"axis must be 'universe', 'neutralization', or 'decay', got {axis!r}")

    if prototypes is not None:
        reps = list(prototypes)
    elif state_path and Path(state_path).is_file():
        try:
            saved_state = json.loads(Path(state_path).read_text(encoding="utf-8"))
            reps = list(saved_state.get("prototypes") or [])
        except Exception:
            reps = []
        if not reps:
            reps = select_stage1_representatives(storage, region=reg, delay=delay, dataset_id=dataset_id)
    else:
        reps = select_stage1_representatives(storage, region=reg, delay=delay, dataset_id=dataset_id)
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
    locked_reps: list[dict[str, Any]] = []
    for rep in reps:
        locked = resolve_best_prior_settings(storage, rep, axis=axis_l)
        rep_locked = {**rep, **locked}
        locked_reps.append(rep_locked)
        expr = f"reverse({rep['expression']})" if rep.get("needs_reverse") and not str(rep["expression"]).startswith("reverse(") else str(rep["expression"])
        for val in sweep_vals:
            s_dict = {
                "region": reg,
                "universe": str(val).upper() if axis_l == "universe" else rep_locked["universe"],
                "delay": int(rep["delay"]),
                "neutralization": str(val).upper() if axis_l == "neutralization" else rep_locked["neutralization"],
                "decay": int(val) if axis_l == "decay" else int(rep_locked["decay"]),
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

    if state_path:
        sp = Path(state_path)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(
            json.dumps({"region": reg, "delay": int(delay), "axis": axis_l, "prototypes": locked_reps}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    batches = _pack_candidates_to_batches(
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
            "total_sims": sum(len(b.get("expressions") or []) for b in batches),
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
    state_path: str | Path | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    res = build_stepwise_sweep_wave(
        storage,
        region=region,
        delay=delay,
        dataset_id=dataset_id,
        axis=axis,
        sim_mode=sim_mode,
        state_path=state_path,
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
    "resolve_best_prior_settings",
    "select_stage1_representatives",
]
