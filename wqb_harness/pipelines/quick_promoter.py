"""Promote Quick-Mode candidates into FULL verification batches (0 WQB quota).

Supports two promotion tiers (thresholds from `quick_mode` in settings.yaml):
  - RA strict (`allow_ppa=False`): fail_ra_count == 0, Sharpe/Fitness above the
    configured `promote_ra_*` thresholds, and Margin >= region margin_min_bps.
  - PPA relaxed (`allow_ppa=True`): ignores Quick RA FAIL (since Quick does not recognize
    PowerPool themes), using the configured `promote_ppa_*` thresholds. When the
    caller omits `allow_ppa`, `quick_mode.promote_allow_ppa_default` decides.

Applies local daily-increment SelfCorr dedup against existing FULL/OS alphas and greedy
clustering within the candidate pool before packing FULL batches.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from wqb_harness.core.config import get_region_config, load_settings
from wqb_harness.core.batch_policy import batch_bounds, chunk_expressions, resolve_batch_size
from wqb_harness.core.expression_gate import check_expression, gate_config_from_cfg
from wqb_harness.core.gates import is_dead_or_invalid_alpha
from wqb_harness.core.local_corr import (
    build_pnl_matrix,
    compute_local_self_corr_stats,
    multichannel_decay_prune,
)
from wqb_harness.core.models import SimResult
from wqb_harness.core.op_compressor import measure_expression_complexity
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.pipelines.payout_common import (
    load_carry_expressions,
    make_batch,
    normalize_margin_bps,
    save_carry_expressions,
    settings_from_dict,
    settings_signature,
)

logger = logging.getLogger("wqb_harness.quick_promoter")

_HARD_STRUCTURAL_FAIL_CHECKS: frozenset[str] = frozenset({
    # Only truly unrecoverable structural faults stay as hard vetoes at promotion time.
    "CONCENTRATED_WEIGHT",
    "UNITS",
    "LOW_TURNOVER",
})

# These are fixable by Station 2 symptom surgery (decay / neutralization / etc.).
# Let them through into FULL with a translatable symptom instead of losing the
# very mothers that need the surgery most.
_RECOVERABLE_STRUCTURAL_CHECKS: frozenset[str] = frozenset({
    "HIGH_TURNOVER",
    "LOW_SUB_UNIVERSE_SHARPE",
    "LOW_ROBUST_UNIVERSE_SHARPE",
})


def _parse_checks(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, list):
        return [c for c in raw if isinstance(c, dict)]
    if isinstance(raw, str) and raw.strip():
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [c for c in data if isinstance(c, dict)]
        except Exception:
            return []
    return []


def translate_quick_to_full_readiness(
    *,
    expr: str,
    cand_delay: int,
    sharpe: float,
    fitness: float,
    margin_bps: float,
    fail_cnt: int,
    checks_raw: Any,
    allow_ppa: bool,
    is_single_dataset: bool,
    min_margin: float,
    qcfg: dict[str, Any],
) -> tuple[bool, str]:
    """Translate QUICK-mode metrics & checks into FULL-verification readiness.

    - Hard structural FAILs (CONCENTRATED_WEIGHT, UNITS, LOW_TURNOVER) are vetoed
      for BOTH RA and PPA. HIGH_TURNOVER / LOW_SUB / LOW_ROBUST_UNIVERSE_SHARPE are
      recoverable via Station 2 surgery and are allowed into FULL.
    - ``allow_ppa=True`` only grants relaxed thresholds for D1 PPA-eligible expressions
      (``unique_ops <= 8 and non_group_fields <= 3``, KB 42973293006231).
    - Otherwise applies delay-aware RA translation across Quick's PPA-inflated thresholds.
    """
    checks = _parse_checks(checks_raw)
    fail_checks = [
        c for c in checks if str(c.get("result") or "").strip().upper() == "FAIL"
    ]
    for c in fail_checks:
        cname = str(c.get("name") or "").strip().upper()
        if cname in _HARD_STRUCTURAL_FAIL_CHECKS:
            return False, "hard_structural_fail"

    if allow_ppa and int(cand_delay) == 1:
        try:
            cm = measure_expression_complexity(expr, delay=1)
            # PPA admission is the UNIQUE-operator cap, not the call count.
            if cm.genius_distinct_ops <= 8 and cm.field_count <= 3:
                min_ppa_sh = float(qcfg.get("promote_ppa_min_sharpe", 1.15))
                min_ppa_fit = float(qcfg.get("promote_ppa_min_fitness", 0.60))
                min_ppa_mgn = max(5.0, float(min_margin) * 0.5)
                if sharpe >= min_ppa_sh and fitness >= min_ppa_fit and margin_bps >= min_ppa_mgn:
                    return True, "ppa_eligible"
                return False, "ra_or_margin"
        except Exception:
            pass

    base_sh = float(
        qcfg.get("promote_d0_ra_min_sharpe", 1.55)
        if int(cand_delay) == 0
        else qcfg.get("promote_ra_min_sharpe", 1.25)
    )
    base_fit = float(
        qcfg.get("promote_d0_ra_min_fitness", 1.00)
        if int(cand_delay) == 0
        else qcfg.get("promote_ra_min_fitness", 0.75)
    )
    if margin_bps < float(min_margin) or sharpe < base_sh or fitness < base_fit:
        return False, "ra_or_margin"

    if not checks or int(fail_cnt or 0) == 0:
        return True, "ra_strict"

    translatable = {"LOW_SHARPE", "LOW_FITNESS", "LOW_2Y_SHARPE", "IS_LADDER_SHARPE"}
    min_2y = float(qcfg.get("promote_min_2y_sharpe", 0.50))
    disc = float(
        qcfg.get("promote_ra_atom_limit_discount", 0.68)
        if is_single_dataset
        else qcfg.get("promote_ra_multi_limit_discount", 0.85)
    )

    has_numeric_translation = False
    has_recoverable_only = False
    for c in fail_checks:
        cname = str(c.get("name") or "").strip().upper()
        if cname in _RECOVERABLE_STRUCTURAL_CHECKS:
            # Recoverable by Station 2 surgery (decay / neutralization / etc.).
            # Do not let the fallback below veto a candidate whose ONLY failures
            # are of this kind.
            has_recoverable_only = True
            continue
        if cname not in translatable:
            return False, "ra_or_margin"
        lim = c.get("limit")
        val = c.get("value")
        if cname == "LOW_SHARPE":
            if lim is not None:
                has_numeric_translation = True
                if sharpe < max(base_sh, float(lim) * disc):
                    return False, "ra_or_margin"
        elif cname == "LOW_FITNESS":
            if lim is not None:
                has_numeric_translation = True
                if fitness < max(base_fit, float(lim) * 0.85):
                    return False, "ra_or_margin"
            else:
                return False, "ra_or_margin"
        elif cname in {"LOW_2Y_SHARPE", "IS_LADDER_SHARPE"}:
            if val is not None:
                has_numeric_translation = True
                if float(val) < min_2y:
                    return False, "ra_or_margin"

    if fail_checks and not (has_numeric_translation or has_recoverable_only):
        return False, "ra_or_margin"

    return True, (
        "ra_recoverable" if has_recoverable_only and not has_numeric_translation
        else "ra_translated"
    )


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


def _slot_type_for(expr: str, delay: int) -> str:
    """Route label for a promoted batch.

    ``make_batch`` without an explicit ``slot_type`` falls back to "RA", and the
    execution gate then skipped the Lesson 61 check entirely for those batches. A
    PPA-forced expression must be labelled PPA so the submitter validates it against
    the right lane instead of walking into a 403.
    """
    try:
        cm = measure_expression_complexity(str(expr), delay=int(delay))
    except Exception:
        return "RA"
    return "PPA" if cm.ppa_forced_route else "PURE_ATOM"


def promote_quick_candidates(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int | None = 1,
    allow_ppa: bool | None = None,
    max_batches: int = 20,
    carry_path: str | Path | None = None,
    coalesce_settings: bool | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Select, dead-filter, multichannel-prune, deduplicate, gate-check, and pack Quick candidates."""
    full_cfg = cfg if cfg is not None else load_settings()
    min_batch_size = batch_bounds(full_cfg, region)[0]
    reg = region.upper()
    dly_filter = None if (delay is None or int(delay) < 0) else int(delay)
    qcfg = full_cfg.get("quick_mode") or {}
    # Caller may not pass allow_ppa explicitly; fall back to the config default.
    # PPA / PURE_ATOM batches are bucketed by slot_type, so no mixed-batch 403.
    if allow_ppa is None:
        allow_ppa = bool(qcfg.get("promote_allow_ppa_default", False))
    reg_cfg = get_region_config(full_cfg, reg)

    query_min_sh = min(
        float(qcfg.get("promote_ppa_min_sharpe", 1.15)),
        float(qcfg.get("promote_ra_min_sharpe", 1.25)),
    )
    query_min_fit = min(
        float(qcfg.get("promote_ppa_min_fitness", 0.60)),
        float(qcfg.get("promote_ra_min_fitness", 0.75)),
    )
    min_margin = float(reg_cfg.get("margin_min_bps", 15.0))
    dedup_corr = float(qcfg.get("dedup_vs_existing_corr", 0.80))
    seen_field_corr = float((full_cfg.get("correlation") or {}).get("self_corr_strict_seen_field", 0.40))
    std_os_corr = float((full_cfg.get("correlation") or {}).get("self_corr_max", 0.60))
    coalesce = bool(qcfg.get("coalesce_soft_settings", True)) if coalesce_settings is None else bool(coalesce_settings)
    gate_cfg = gate_config_from_cfg(full_cfg)

    with storage._connect() as conn:
        sql = """
            SELECT alpha_id, expression, dataset_id, universe, delay,
                   neutralization, decay, truncation, max_trade,
                   sharpe, fitness, margin, fail_ra_count, pnl_json,
                   long_count, short_count, checks_json
            FROM alphas_record
            WHERE region = ?
        """
        params: list[Any] = [reg]
        if dly_filter is not None:
            sql += " AND delay = ?"
            params.append(dly_filter)
        sql += """
              AND status IN ('QUICK_CANDIDATE', 'QUICK_SIMULATED')
              AND alpha_id IS NOT NULL
              AND COALESCE(sharpe, 0) >= ?
              AND COALESCE(fitness, 0) >= ?
            ORDER BY sharpe DESC, fitness DESC
        """
        params.extend([query_min_sh, query_min_fit])
        rows = conn.execute(sql, params).fetchall()

        trial_rows = conn.execute(
            """
            SELECT alpha_id, delay, pnl_json
            FROM alphas_record
            WHERE region = ? AND fail_ra_count = 0
              AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE', 'QUICK_PROMOTED', 'APPROVED')
              AND alpha_id IS NOT NULL AND pnl_json IS NOT NULL
            """,
            (reg,),
        ).fetchall()
        approved_rows = conn.execute(
            """
            SELECT alpha_id, pnl_json
            FROM alphas_record
            WHERE region = ? AND status = 'APPROVED'
              AND alpha_id IS NOT NULL AND pnl_json IS NOT NULL
            """,
            (reg,),
        ).fetchall()
        os_rows = conn.execute("SELECT alpha_id, pnl_json FROM os_alphas_pnl WHERE region = ?", (reg,)).fetchall()
        existing_full_md5s = {
            str(r[0])
            for r in conn.execute(
                "SELECT md5_hash FROM alphas_record WHERE region = ? AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')",
                (reg,),
            ).fetchall()
        }

    same_delay_trial_pnls: dict[int, dict[str, dict[str, float]]] = {}
    for aid, r_dly_val, pnl_raw in trial_rows:
        p = _parse_pnl(pnl_raw)
        if p:
            d_key = int(r_dly_val if r_dly_val is not None else 1)
            same_delay_trial_pnls.setdefault(d_key, {})[str(aid)] = p

    submitted_os_pnls: dict[str, dict[str, float]] = {}
    for aid, pnl_raw in list(approved_rows) + list(os_rows):
        p = _parse_pnl(pnl_raw)
        if p:
            submitted_os_pnls[str(aid)] = p

    filtered_out = {
        "ra_or_margin": 0,
        "hard_structural_fail": 0,
        "dead_alpha": 0,
        "existing_corr": 0,
        "multichannel_pruned": 0,
        "gate": 0,
    }
    pre_prune: list[tuple[dict[str, Any], SimResult]] = []

    for row in rows:
        (
            aid, expr, ds, univ, r_dly, neut, decay, trunc, max_tr,
            sh, fit, mgn, fail_cnt, pnl_raw, l_cnt, s_cnt, checks_raw,
        ) = row
        cand_delay = int(r_dly if r_dly is not None else (dly_filter if dly_filter is not None else 1))
        mgn_bps = normalize_margin_bps(mgn)
        ds_str = str(ds or "quick_promoted")
        is_single_ds = not any(tok in ds_str.lower() for tok in ("+", "ortho", "fusion"))

        ready_ok, ready_reason = translate_quick_to_full_readiness(
            expr=str(expr),
            cand_delay=cand_delay,
            sharpe=float(sh or 0.0),
            fitness=float(fit or 0.0),
            margin_bps=mgn_bps,
            fail_cnt=int(fail_cnt or 0),
            checks_raw=checks_raw,
            allow_ppa=allow_ppa,
            is_single_dataset=is_single_ds,
            min_margin=min_margin,
            qcfg=qcfg,
        )
        if not ready_ok:
            filtered_out[ready_reason] = filtered_out.get(ready_reason, 0) + 1
            continue

        pnl = _parse_pnl(pnl_raw)
        s = settings_from_dict(
            {
                "region": reg,
                "universe": str(univ or "TOP500"),
                "delay": cand_delay,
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

        gr = check_expression(
            str(expr), storage=storage, region=reg, delay=cand_delay,
            universe=str(univ or "TOP500"), cfg=full_cfg, gate_cfg=gate_cfg,
            # Promotion is the last cheap checkpoint before FULL: a PPA-forced alpha is
            # allowed here (it becomes a PPA candidate) but the slot label is now set.
            enforce_lesson61="warn",
        )
        if not gr.ok:
            filtered_out["gate"] += 1
            continue

        f_allow = storage.check_fields_allowed(gr.used_fields, region=reg, delay=cand_delay) if gr.used_fields else {}
        if pnl:
            trial_pool = same_delay_trial_pnls.get(cand_delay, {})
            if trial_pool:
                t_stats = compute_local_self_corr_stats(pnl, trial_pool, pnl_is_cumulative=True)
                if max(abs(float(t_stats["max_corr"])), abs(float(t_stats["min_corr"]))) > dedup_corr:
                    filtered_out["existing_corr"] += 1
                    continue
            if submitted_os_pnls:
                os_limit = seen_field_corr if f_allow.get("uses_same_delay_seen_field") else std_os_corr
                o_stats = compute_local_self_corr_stats(pnl, submitted_os_pnls, pnl_is_cumulative=True)
                if max(abs(float(o_stats["max_corr"])), abs(float(o_stats["min_corr"]))) > os_limit:
                    filtered_out["existing_corr"] += 1
                    continue

        item = {
            "alpha_id": str(aid),
            "expression": gr.repaired_expression or str(expr),
            "dataset_id": ds_str,
            "settings": s,
            "sharpe": float(sh or 0.0),
            "fitness": float(fit or 0.0),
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

    # Merge any prior carry-forward leftovers
    if carry_path:
        seen_expr_sigs = {(it["expression"], settings_signature(it["settings"])) for it in kept}
        for c_item in load_carry_expressions(carry_path):
            c_expr = str(c_item.get("expression") or "").strip()
            c_raw_set = c_item.get("settings") or {}
            if not c_expr or not isinstance(c_raw_set, dict):
                continue
            c_set = settings_from_dict({**c_raw_set, "simulation_mode": "FULL", "visualization": True})
            if str(c_set.region).upper() != reg:
                continue
            if dly_filter is not None and int(c_set.delay) != dly_filter:
                continue
            if compute_alpha_md5(c_expr, c_set) in existing_full_md5s:
                continue
            gr_c = check_expression(
                c_expr, storage=storage, region=reg, delay=int(c_set.delay),
                universe=c_set.universe, cfg=full_cfg, gate_cfg=gate_cfg,
            )
            if not gr_c.ok:
                continue
            rep_c = gr_c.repaired_expression or c_expr
            sig_key = (rep_c, settings_signature(c_set))
            if sig_key in seen_expr_sigs:
                continue
            seen_expr_sigs.add(sig_key)
            kept.append(
                {
                    "alpha_id": str(c_item.get("alpha_id") or ""),
                    "expression": rep_c,
                    "dataset_id": str(c_item.get("dataset_id") or "quick_promoted"),
                    "settings": c_set,
                    "sharpe": float(c_item.get("sharpe") or 0.0),
                    "fitness": float(c_item.get("fitness") or 0.0),
                }
            )

    # Lesson 61 is decided per EXPRESSION, not per batch, and wave_executor validates
    # every expression at FULL with enforce_lesson61="hard". If a PPA candidate and a
    # PURE_ATOM candidate land in the same batch, one of them always fails and the
    # whole batch is dropped. So the route label is part of the grouping key.
    for item in kept:
        item["slot_type"] = _slot_type_for(
            str(item["expression"]), int(item["settings"].delay),
        )

    by_sig: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in kept:
        by_sig.setdefault(
            (settings_signature(item["settings"]), str(item["slot_type"])), []
        ).append(item)

    batches: list[dict[str, Any]] = []
    pass1_leftovers: list[dict[str, Any]] = []
    rule_base = "promote_quick_ppa" if allow_ppa else "promote_quick_ra"
    for _group_key, items in by_sig.items():
        batch_size = resolve_batch_size(full_cfg, items[0]["settings"].region)
        groups, remainder = chunk_expressions(
            list(range(len(items))), batch_size, min_size=min_batch_size
        )
        for idx_group in groups:
            if len(batches) >= int(max_batches):
                break
            chunk = [items[j] for j in idx_group]
            batches.append(
                make_batch(
                    [c["expression"] for c in chunk],
                    chunk[0]["settings"],
                    chunk[0]["dataset_id"],
                    rule=rule_base,
                    slot_type=str(chunk[0]["slot_type"]),
                    source_alpha_ids=[c["alpha_id"] for c in chunk if c.get("alpha_id")],
                    parent_alpha_ids_per_item=[[c["alpha_id"]] if c.get("alpha_id") else [] for c in chunk],
                )
            )
        pass1_leftovers.extend(items[j] for j in remainder)
        if len(batches) >= int(max_batches):
            break

    coalesced_batches = 0
    final_leftovers: list[dict[str, Any]] = []
    if coalesce and len(pass1_leftovers) >= min_batch_size and len(batches) < int(max_batches):
        # slot_type belongs in the coalescing key for exactly the same reason as above:
        # soft-setting coalescing must never merge a PPA route with a non-PPA route.
        by_hard: dict[tuple[str, int, str, str, str, str], list[dict[str, Any]]] = {}
        for item in pass1_leftovers:
            s = item["settings"]
            hkey = (s.region, int(s.delay), s.universe, s.neutralization, s.max_trade,
                    str(item["slot_type"]))
            by_hard.setdefault(hkey, []).append(item)

        for _hkey, group in by_hard.items():
            if len(group) < min_batch_size or len(batches) >= int(max_batches):
                final_leftovers.extend(group)
                continue
            group_sorted = sorted(
                group,
                key=lambda c: (-float(c.get("sharpe") or 0.0), -float(c.get("fitness") or 0.0)),
            )
            leader_s = group_sorted[0]["settings"]
            aligned_s = leader_s.model_copy(update={"simulation_mode": "FULL", "visualization": True})
            deduped_group: list[dict[str, Any]] = []
            seen_aligned_md5: set[str] = set()
            for item in group_sorted:
                md5 = compute_alpha_md5(item["expression"], aligned_s)
                if md5 in existing_full_md5s or md5 in seen_aligned_md5:
                    continue
                seen_aligned_md5.add(md5)
                deduped_group.append({**item, "settings": aligned_s})

            coal_size = resolve_batch_size(full_cfg, aligned_s.region)
            coal_groups, coal_tail = chunk_expressions(
                list(range(len(deduped_group))), coal_size, min_size=min_batch_size
            )
            for idx_group in coal_groups:
                if len(batches) >= int(max_batches):
                    final_leftovers.extend(deduped_group[j] for j in idx_group)
                    continue
                chunk = [deduped_group[j] for j in idx_group]
                batches.append(
                    make_batch(
                        [c["expression"] for c in chunk],
                        aligned_s,
                        chunk[0]["dataset_id"],
                        rule="promote_quick_ppa" if allow_ppa else "promote_quick_coalesced",
                        slot_type=str(chunk[0]["slot_type"]),
                        source_alpha_ids=[c["alpha_id"] for c in chunk if c.get("alpha_id")],
                        parent_alpha_ids_per_item=[[c["alpha_id"]] if c.get("alpha_id") else [] for c in chunk],
                    )
                )
                coalesced_batches += 1
            final_leftovers.extend(deduped_group[j] for j in coal_tail)
    else:
        final_leftovers = pass1_leftovers

    remainder_items: list[dict[str, Any]] = [
        {
            "alpha_id": c.get("alpha_id", ""),
            "expression": c["expression"],
            "dataset_id": c["dataset_id"],
            "settings": c["settings"].model_dump(),
            "sharpe": float(c.get("sharpe") or 0.0),
            "fitness": float(c.get("fitness") or 0.0),
            "rule": rule_base,
        }
        for c in final_leftovers
    ]

    if carry_path:
        save_carry_expressions(carry_path, remainder_items)

    return {
        "batches": batches,
        "summary": {
            "region": reg,
            "delay": dly_filter if dly_filter is not None else "ALL",
            "tier": "PPA_RELAXED" if allow_ppa else "RA_STRICT",
            "scanned": len(rows),
            "kept_candidates": len(kept),
            "batches": len(batches),
            "coalesced_batches": coalesced_batches,
            "total_sims": sum(len(b.get("expressions") or []) for b in batches),
            "carry_saved": len(remainder_items) if carry_path else 0,
            "remainder_dropped": 0 if carry_path else len(remainder_items),
            "filtered_out": filtered_out,
        },
    }


def promote_quick_to_file(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int | None = 1,
    out_path: str | Path,
    allow_ppa: bool | None = None,
    max_batches: int = 20,
    carry_path: str | Path | None = None,
    coalesce_settings: bool | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Promote Quick candidates and write a FULL verification wave JSON."""
    res = promote_quick_candidates(
        storage,
        region=region,
        delay=delay,
        allow_ppa=allow_ppa,
        max_batches=max_batches,
        carry_path=carry_path,
        coalesce_settings=coalesce_settings,
        cfg=cfg,
    )
    op = Path(out_path)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(res["batches"], indent=2, ensure_ascii=False), encoding="utf-8")
    res["summary"]["output_path"] = str(op)
    return res
