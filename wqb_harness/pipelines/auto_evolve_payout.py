"""Symptom-driven Payout Evolution Generator (0-LLM) with unified expression_gate.

Implements Rules A, B, and C with:
  - YAML weapon mapping (`config/evolve_weapons.yaml`)
  - Per-family mother quota (`max_parents_per_family`)
  - Zero stacked weapons (`expression_gate` enforced on every emitted child)
  - Full lineage (`parent_alpha_ids` / `source_alpha_ids`) & real rule labels
  - AI review summary emitted for human/AI oversight
"""
from __future__ import annotations

import itertools
import json
import logging
from pathlib import Path
from typing import Any, Sequence

import yaml

from wqb_harness.core.config import PACKAGE_ROOT, load_settings
from wqb_harness.core.expression_gate import (
    GateConfig,
    _count_weapon_layers,
    check_expression,
    gate_config_from_cfg,
)
from wqb_harness.core.local_corr import compute_local_self_corr_stats
from wqb_harness.core.op_compressor import compress_expression
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.pipelines.payout_common import (
    EXACT_BATCH_SIZE,
    extract_fields,
    load_rule_usage,
    make_batch,
    record_rule_usage,
    settings_from_dict,
    settings_signature,
)

logger = logging.getLogger("wqb_harness.auto_evolve_payout")

WEAPONS_YAML_PATH = PACKAGE_ROOT / "config" / "evolve_weapons.yaml"


def load_weapons_config(path: Path | None = None, profile: str = "default") -> dict[str, Any]:
    target = path or WEAPONS_YAML_PATH
    raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    return dict(raw.get(profile) or raw.get("default") or {})


def _diagnose_symptoms(row: dict[str, Any]) -> list[str]:
    """Deterministic symptom diagnosis from RA checks & metrics."""
    symptoms: list[str] = []
    checks_raw = row.get("checks_json")
    if checks_raw:
        try:
            for chk in json.loads(checks_raw) or []:
                if isinstance(chk, dict) and str(chk.get("result", "")).upper() in {"FAIL", "WARNING"}:
                    name = str(chk.get("name", "")).upper()
                    if name and name not in symptoms:
                        symptoms.append(name)
        except Exception:
            pass
    pc = row.get("prod_corr")
    if pc is None or float(pc) >= 0.58:
        if "SELF_CORRELATION" not in symptoms:
            symptoms.append("SELF_CORRELATION")
    tvr = float(row.get("turnover") or 0.0)
    if tvr > 0.15 and "HIGH_TURNOVER" not in symptoms:
        symptoms.append("HIGH_TURNOVER")
    sh = float(row.get("sharpe") or 0.0)
    if 1.40 <= sh < 1.80 and "WEAK_SHARPE_WITH_POTENTIAL" not in symptoms:
        symptoms.append("WEAK_SHARPE_WITH_POTENTIAL")
    return symptoms


def _gate_ok(
    expr: str,
    storage: StorageManager,
    region: str,
    delay: int,
    cfg: dict[str, Any],
    wcfg: dict[str, Any],
) -> bool:
    gc = gate_config_from_cfg(cfg)
    gc.max_group_backfill = int(wcfg.get("max_group_backfill", gc.max_group_backfill))
    gc.max_expression_chars = int(wcfg.get("max_expression_chars", gc.max_expression_chars))
    gc.forbid_stacked_weapons = True
    gc.validate_ast = True
    gc.validate_fields = True
    return check_expression(expr, storage=storage, region=region, delay=delay, cfg=cfg, gate_cfg=gc).ok


def _resolve_sim_mode(cfg: dict[str, Any], sim_mode: str | None = None) -> str:
    mode = str(sim_mode or (cfg.get("simulation") or {}).get("default_mode", "QUICK")).strip().upper()
    return mode if mode in {"QUICK", "FULL"} else "QUICK"


def rule_a_reverse(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    cfg: dict[str, Any] | None = None,
    weapons_cfg: dict[str, Any] | None = None,
    sim_mode: str | None = None,
) -> list[dict[str, Any]]:
    """Rule A: Flip strong negative signals (sharpe <= -0.80) via reverse(expr)."""
    full_cfg = cfg if cfg is not None else load_settings()
    wcfg = weapons_cfg if weapons_cfg is not None else load_weapons_config()
    mode = _resolve_sim_mode(full_cfg, sim_mode)
    reg = region.upper()
    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT alpha_id, expression, dataset_id, universe, delay,
                   neutralization, decay, truncation
            FROM alphas_record
            WHERE region = ? AND delay = ? AND sharpe <= -0.80
              AND alpha_id IS NOT NULL
              AND expression NOT LIKE 'reverse(%'
            ORDER BY sharpe ASC
            LIMIT 40
            """,
            (reg, int(delay)),
        ).fetchall()

    out: list[dict[str, Any]] = []
    for aid, expr, ds, univ, dly, neut, decay, trunc in rows:
        cand_expr = f"reverse({expr})"
        if _count_weapon_layers(cand_expr) >= 2:
            continue
        if not _gate_ok(cand_expr, storage, reg, int(dly or delay), full_cfg, wcfg):
            continue
        s = settings_from_dict(
            {
                "region": reg,
                "universe": str(univ or "TOP500"),
                "delay": int(dly or delay),
                "neutralization": str(neut or "INDUSTRY"),
                "decay": int(decay if decay is not None else 6),
                "truncation": float(trunc if trunc is not None else 0.03),
                "simulation_mode": mode,
            }
        )
        out.append(
            {
                "rule": "A_reverse",
                "dataset_id": str(ds or "evolve"),
                "settings": s,
                "expressions": [cand_expr],
                "parent_alpha_ids": [str(aid)],
            }
        )
    return out


def _parse_pnl_json(raw: Any) -> dict[str, float]:
    if not raw:
        return {}
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(data, dict):
            return {str(k): float(v) for k, v in data.items() if v is not None}
    except Exception:
        return {}
    return {}


def rule_b_ortho_pairs(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    exclude_datasets: Sequence[str] | None = None,
    cfg: dict[str, Any] | None = None,
    weapons_cfg: dict[str, Any] | None = None,
    max_pair_corr: float = 0.50,
    allow_cross_dataset: bool | None = None,
    sim_mode: str | None = None,
) -> list[dict[str, Any]]:
    """Rule B: Pair orthogonal low-corr signals (`|corr| <= 0.50`).

    Respects `atom_single_dataset_lock` (default True): when locked, pairs only
    distinct signals within the SAME dataset to preserve ATOM purity and prevent
    ZX39697's cross-dataset weak-signal mixing trap.
    """
    full_cfg = cfg if cfg is not None else load_settings()
    wcfg = weapons_cfg if weapons_cfg is not None else load_weapons_config()
    mode = _resolve_sim_mode(full_cfg, sim_mode)
    reg = region.upper()
    excl = {d.strip() for d in (exclude_datasets or []) if d.strip()}
    atom_lock = bool((full_cfg.get("anti_overfit_and_dedup") or {}).get("atom_single_dataset_lock", True))
    cross_ok = (not atom_lock) if allow_cross_dataset is None else bool(allow_cross_dataset)
    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT alpha_id, expression, dataset_id, universe, sharpe, pnl_json
            FROM alphas_record
            WHERE region = ? AND delay = ? AND sharpe >= 0.90
              AND alpha_id IS NOT NULL
              AND LENGTH(expression) <= 140
            ORDER BY sharpe DESC
            LIMIT 60
            """,
            (reg, int(delay)),
        ).fetchall()

    by_ds: dict[str, list[tuple[str, str, str, float, dict[str, float]]]] = {}
    for aid, expr, ds, univ, sh, pnl_raw in rows:
        ds_name = str(ds or "unknown")
        if ds_name in excl:
            continue
        if _count_weapon_layers(expr) >= 1:
            continue
        bucket = by_ds.setdefault(ds_name, [])
        if all(e != expr for _, e, _, _, _ in bucket) and len(bucket) < 4:
            bucket.append((str(aid), str(expr), str(univ or "TOP500"), float(sh or 0.0), _parse_pnl_json(pnl_raw)))

    candidate_pairs: list[tuple[str, str, tuple[str, str, str, float, dict[str, float]], tuple[str, str, str, float, dict[str, float]]]] = []
    if cross_ok:
        for d1, d2 in itertools.combinations(list(by_ds.keys()), 2):
            for it1 in by_ds[d1][:2]:
                for it2 in by_ds[d2][:2]:
                    candidate_pairs.append((d1, d2, it1, it2))
    else:
        for ds_name, items in by_ds.items():
            for it1, it2 in itertools.combinations(items, 2):
                candidate_pairs.append((ds_name, ds_name, it1, it2))

    scored_pairs: list[tuple[float, dict[str, Any]]] = []
    for d1, d2, (aid1, e1, univ1, sh1, pnl1), (aid2, e2, _, sh2, pnl2) in candidate_pairs:
        corr = 0.0
        if pnl1 and pnl2:
            stats = compute_local_self_corr_stats(pnl1, {"b": pnl2}, pnl_is_cumulative=True)
            corr = max(abs(float(stats["max_corr"])), abs(float(stats["min_corr"])))
            if corr > float(max_pair_corr):
                continue
        raw_expr = f"quantile(add({e1}, {e2}), driver='gaussian')"
        cand_expr = compress_expression(raw_expr, delay=int(delay)).compressed
        if not _gate_ok(cand_expr, storage, reg, int(delay), full_cfg, wcfg):
            continue
        s = settings_from_dict(
            {
                "region": reg,
                "universe": univ1,
                "delay": int(delay),
                "neutralization": "INDUSTRY",
                "decay": 6,
                "truncation": 0.03,
                "simulation_mode": mode,
            }
        )
        pair_score = (1.0 - min(abs(corr), 1.0)) * (sh1 + sh2)
        ds_label = d1 if d1 == d2 else f"{d1}+{d2}"
        slot_lbl = "PURE_ATOM" if d1 == d2 else "PYRAMID_RA"
        scored_pairs.append(
            (
                pair_score,
                {
                    "rule": "B_ortho_pair",
                    "dataset_id": ds_label,
                    "slot_type": slot_lbl,
                    "settings": s,
                    "expressions": [cand_expr],
                    "parent_alpha_ids": [aid1, aid2],
                },
            )
        )
    scored_pairs.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored_pairs]


def _resolve_dataset_crowd_expr(
    storage: StorageManager,
    region: str,
    delay: int,
    dataset_id: str | None,
    *,
    allow_cross_dataset: bool = False,
    explicit_crowd_expr: str | None = None,
) -> str | None:
    """Find a legal crowding field within ``dataset_id`` (or cross-dataset if unlocked)."""
    reg = region.upper()
    dly = int(delay)
    tiers = storage.get_submitted_field_tiers(reg)
    banned = set(tiers.get("banned_90d") or set())

    with storage._connect() as conn:
        rows = conn.execute(
            "SELECT field_id, dataset_id, description FROM datafields_cache WHERE region = ? AND delay = ?",
            (reg, dly),
        ).fetchall()
    field_ds = {str(r[0]): str(r[1] or "") for r in rows}

    if explicit_crowd_expr:
        flds = extract_fields(explicit_crowd_expr)
        if not flds or not flds.issubset(set(field_ds.keys())) or (flds & banned):
            return None
        if not allow_cross_dataset and dataset_id:
            if any(field_ds.get(f) != dataset_id for f in flds):
                return None
        return explicit_crowd_expr

    if not dataset_id and not allow_cross_dataset:
        return None

    for fid, f_ds, desc in rows:
        fid_s = str(fid)
        if fid_s in banned:
            continue
        if not allow_cross_dataset and dataset_id and str(f_ds) != str(dataset_id):
            continue
        blob = f"{fid_s} {desc or ''}".lower()
        if any(k in blob for k in ("crowd", "inst", "pref", "hold", "vol", "adv", "analyst_cnt", "count")):
            return f"rank(ts_backfill({fid_s}, 63))"
    return None


def detect_atom_escape_datasets(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    min_sims: int = 8,
) -> list[str]:
    """AlphaForge 2-batch ATOM escape valve: single datasets with >=8 sims, 0 zero-fail, and 2Y/conc/low-Sharpe stalls."""
    reg = region.upper()
    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT dataset_id, fail_ra_count, sharpe, checks_json
            FROM alphas_record
            WHERE region = ? AND delay = ?
              AND dataset_id IS NOT NULL AND dataset_id NOT LIKE '%+%'
              AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')
            """,
            (reg, int(delay)),
        ).fetchall()

    stats: dict[str, dict[str, Any]] = {}
    for ds_id, fail_cnt, sh, checks_raw in rows:
        ds = str(ds_id)
        ent = stats.setdefault(ds, {"sims": 0, "zf": 0, "max_sh": -999.0, "has_2y_or_conc": False})
        ent["sims"] += 1
        if int(fail_cnt or 0) == 0:
            ent["zf"] += 1
        if sh is not None:
            ent["max_sh"] = max(ent["max_sh"], float(sh))
        if checks_raw and any(k in str(checks_raw).upper() for k in ("LOW_2Y_SHARPE", "CONCENTRATED_WEIGHT")):
            ent["has_2y_or_conc"] = True

    escaped: list[str] = []
    for ds, ent in stats.items():
        if ent["sims"] >= int(min_sims) and ent["zf"] == 0 and (ent["has_2y_or_conc"] or ent["max_sh"] < 1.58):
            escaped.append(ds)
    return sorted(escaped)


def rule_c_kb_matrix(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    review_tasks: list[dict[str, Any]] | None = None,
    weapons_cfg: dict[str, Any] | None = None,
    cfg: dict[str, Any] | None = None,
    crowd_expr: str | None = None,
    allow_cross_dataset: bool | None = None,
    sim_mode: str | None = None,
) -> list[dict[str, Any]]:
    """Rule C: Symptom-mapped KB payout weapons with per-family mother quota."""
    full_cfg = cfg if cfg is not None else load_settings()
    wcfg = weapons_cfg if weapons_cfg is not None else load_weapons_config()
    mode = _resolve_sim_mode(full_cfg, sim_mode)
    reg = region.upper()
    max_parents_per_family = int(wcfg.get("max_parents_per_family", 2))
    max_children_per_parent = int(wcfg.get("max_children_per_parent", 4))
    weapons_list: list[dict[str, Any]] = list(wcfg.get("weapons") or [])
    fallback_ids = set(wcfg.get("fallback_weapons") or [])
    atom_lock = bool((full_cfg.get("anti_overfit_and_dedup") or {}).get("atom_single_dataset_lock", True))
    cross_ok = (not atom_lock) if allow_cross_dataset is None else bool(allow_cross_dataset)

    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT alpha_id, expression, dataset_id, family_id, universe, delay,
                   neutralization, decay, truncation, sharpe, turnover, prod_corr,
                   fail_ra_count, checks_json
            FROM alphas_record
            WHERE region = ? AND delay = ?
              AND alpha_id IS NOT NULL
              AND COALESCE(sharpe, 0) >= 1.50
              AND (fail_ra_count > 0 OR prod_corr IS NULL OR prod_corr >= 0.58)
            ORDER BY sharpe DESC
            LIMIT 40
            """,
            (reg, int(delay)),
        ).fetchall()

    family_counts: dict[str, int] = {}
    out: list[dict[str, Any]] = []

    for row in rows:
        (
            aid, expr, ds, fam, univ, dly, neut, decay, trunc,
            sh, tvr, pc, fail_cnt, checks_json,
        ) = row
        aid_s = str(aid)
        ds_s = str(ds or "deu")
        fam_key = str(fam or ds_s or "default_family")
        if family_counts.get(fam_key, 0) >= max_parents_per_family:
            continue

        resolved_crowd = _resolve_dataset_crowd_expr(
            storage,
            reg,
            int(dly or delay),
            ds_s,
            allow_cross_dataset=cross_ok,
            explicit_crowd_expr=crowd_expr,
        )

        row_dict = {
            "checks_json": checks_json,
            "prod_corr": pc,
            "turnover": tvr,
            "sharpe": sh,
        }
        symptoms = _diagnose_symptoms(row_dict)
        matched_weapons = [
            w for w in weapons_list
            if any(s in (w.get("symptoms") or []) for s in symptoms)
        ]
        if not matched_weapons:
            matched_weapons = [w for w in weapons_list if w.get("id") in fallback_ids]

        parent_children: list[dict[str, Any]] = []
        suggested_tactics: list[str] = []

        for w in matched_weapons:
            wid = str(w["id"])
            tmpl = str(w["template"])
            if "{crowd}" in tmpl and resolved_crowd is None:
                continue
            ks = list(w.get("ks") or [""])
            decays = list(w.get("decays") or [int(decay or 6)])
            for k in ks:
                for d in decays:
                    if len(parent_children) >= max_children_per_parent:
                        break
                    raw_cand = tmpl.format(core=expr, k=k, crowd=(resolved_crowd or ""))
                    cand_expr = compress_expression(raw_cand, delay=int(dly or delay)).compressed
                    if _count_weapon_layers(cand_expr) >= 2:
                        continue
                    if not _gate_ok(cand_expr, storage, reg, int(dly or delay), full_cfg, wcfg):
                        continue
                    s = settings_from_dict(
                        {
                            "region": reg,
                            "universe": str(univ or "TOP500"),
                            "delay": int(dly or delay),
                            "neutralization": str(neut or "INDUSTRY"),
                            "decay": int(d),
                            "truncation": float(trunc if trunc is not None else 0.03),
                            "simulation_mode": mode,
                        }
                    )
                    parent_children.append(
                        {
                            "rule": f"C_{wid}",
                            "dataset_id": ds_s,
                            "settings": s,
                            "expressions": [cand_expr],
                            "parent_alpha_ids": [aid_s],
                        }
                    )
                    sig = str(w.get("tactic_signature") or wid)
                    if sig not in suggested_tactics:
                        suggested_tactics.append(sig)
                if len(parent_children) >= max_children_per_parent:
                    break
            if len(parent_children) >= max_children_per_parent:
                break

        if parent_children:
            family_counts[fam_key] = family_counts.get(fam_key, 0) + 1
            out.extend(parent_children)
            if review_tasks is not None:
                review_tasks.append(
                    {
                        "alpha_id": aid_s,
                        "family": fam_key,
                        "sharpe": round(float(sh or 0.0), 2),
                        "symptoms": symptoms,
                        "suggested_tactics": suggested_tactics,
                        "children_count": len(parent_children),
                    }
                )
    return out


def evolve(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    max_batches: int = 60,
    exclude_datasets: Sequence[str] | None = None,
    enable_rules: Sequence[str] | None = None,
    auto_escape_atom: bool = True,
    cfg: dict[str, Any] | None = None,
    sim_mode: str | None = None,
) -> dict[str, Any]:
    """Run enabled evolution rules, MD5-dedup, and pack strict Exact-4 batches with lineage."""
    full_cfg = cfg if cfg is not None else load_settings()
    wcfg = load_weapons_config()
    mode = _resolve_sim_mode(full_cfg, sim_mode)
    enabled = {r.strip().upper() for r in (enable_rules or ["A", "B", "C"]) if r.strip()}
    review_tasks: list[dict[str, Any]] = []

    raw_cands: list[dict[str, Any]] = []
    escaped_datasets: list[str] = []
    if "A" in enabled:
        raw_cands.extend(rule_a_reverse(storage, region=region, delay=delay, cfg=full_cfg, weapons_cfg=wcfg, sim_mode=mode))
    if "B" in enabled:
        raw_cands.extend(
            rule_b_ortho_pairs(
                storage, region=region, delay=delay, exclude_datasets=exclude_datasets,
                cfg=full_cfg, weapons_cfg=wcfg, sim_mode=mode,
            )
        )
        if auto_escape_atom:
            escaped_datasets = detect_atom_escape_datasets(storage, region=region, delay=delay)
            if escaped_datasets:
                esc_pairs = rule_b_ortho_pairs(
                    storage, region=region, delay=delay, exclude_datasets=exclude_datasets,
                    cfg=full_cfg, weapons_cfg=wcfg, allow_cross_dataset=True, sim_mode=mode,
                )
                esc_set = set(escaped_datasets)
                for p in esc_pairs:
                    parts = set(str(p.get("dataset_id", "")).split("+"))
                    if parts & esc_set:
                        raw_cands.append(p)
    if "C" in enabled:
        raw_cands.extend(
            rule_c_kb_matrix(
                storage, region=region, delay=delay, review_tasks=review_tasks,
                weapons_cfg=wcfg, cfg=full_cfg, sim_mode=mode,
            )
        )

    with storage._connect() as conn:
        if mode == "FULL":
            existing_md5s = {
                str(r[0])
                for r in conn.execute(
                    "SELECT md5_hash FROM alphas_record WHERE status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')"
                ).fetchall()
            }
        else:
            existing_md5s = {str(r[0]) for r in conn.execute("SELECT md5_hash FROM alphas_record").fetchall()}

    # Group by (rule, dataset_id, settings_signature) so every batch has a real rule label (no mixed_evolve)
    buckets: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    skipped_existing = 0
    for c in raw_cands:
        expr = c["expressions"][0]
        s = c["settings"]
        md5 = compute_alpha_md5(expr, s)
        if md5 in existing_md5s:
            skipped_existing += 1
            continue
        existing_md5s.add(md5)
        key = (str(c["rule"]), str(c["dataset_id"]), settings_signature(s))
        buckets.setdefault(key, []).append(c)

    batches: list[dict[str, Any]] = []
    rule_counts: dict[str, int] = {}

    # Pack full Exact-4 chunks per (rule, dataset, settings) first, then round-robin across
    # rules (ordered by historical win-rate from rule_usage telemetry).
    candidate_batches_by_rule: dict[str, list[dict[str, Any]]] = {}
    leftover_by_rule_settings: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for (rule, ds, ssig), items in buckets.items():
        n_full = (len(items) // EXACT_BATCH_SIZE) * EXACT_BATCH_SIZE
        for i in range(0, n_full, EXACT_BATCH_SIZE):
            chunk = items[i : i + EXACT_BATCH_SIZE]
            src_ids = sorted({pid for it in chunk for pid in it.get("parent_alpha_ids", [])})
            per_item_pids = [list(it.get("parent_alpha_ids") or []) for it in chunk]
            candidate_batches_by_rule.setdefault(rule, []).append(
                make_batch(
                    [it["expressions"][0] for it in chunk],
                    chunk[0]["settings"],
                    ds,
                    rule=rule,
                    slot_type=str(chunk[0].get("slot_type") or "RA"),
                    source_alpha_ids=src_ids,
                    parent_alpha_ids_per_item=per_item_pids,
                )
            )
        rem = items[n_full:]
        if rem:
            leftover_by_rule_settings.setdefault((rule, ssig), []).extend(rem)

    for (rule, _ssig), items in leftover_by_rule_settings.items():
        n_full = (len(items) // EXACT_BATCH_SIZE) * EXACT_BATCH_SIZE
        for i in range(0, n_full, EXACT_BATCH_SIZE):
            chunk = items[i : i + EXACT_BATCH_SIZE]
            src_ids = sorted({pid for it in chunk for pid in it.get("parent_alpha_ids", [])})
            per_item_pids = [list(it.get("parent_alpha_ids") or []) for it in chunk]
            candidate_batches_by_rule.setdefault(rule, []).append(
                make_batch(
                    [it["expressions"][0] for it in chunk],
                    chunk[0]["settings"],
                    chunk[0]["dataset_id"],
                    rule=rule,
                    slot_type=str(chunk[0].get("slot_type") or "RA"),
                    source_alpha_ids=src_ids,
                    parent_alpha_ids_per_item=per_item_pids,
                )
            )

    usage_stats = load_rule_usage(region, cfg=full_cfg)

    def _rule_win_rate(r_name: str) -> float:
        ent = usage_stats.get(r_name)
        if not ent or ent.get("simulated", 0) <= 0:
            return 0.5
        return (ent.get("zero_fail", 0) + 0.5 * ent.get("quick_candidates", 0)) / float(ent["simulated"])

    ordered_rules = sorted(candidate_batches_by_rule.keys(), key=_rule_win_rate, reverse=True)
    rule_queues = [list(candidate_batches_by_rule[r]) for r in ordered_rules if candidate_batches_by_rule[r]]
    while rule_queues and len(batches) < int(max_batches):
        next_queues: list[list[dict[str, Any]]] = []
        for q in rule_queues:
            if len(batches) >= int(max_batches):
                break
            b = q.pop(0)
            batches.append(b)
            r = str(b.get("rule") or "unknown")
            rule_counts[r] = rule_counts.get(r, 0) + 1
            if q:
                next_queues.append(q)
        rule_queues = next_queues

    # If still zero full batches but >=4 items across same settings (e.g., tiny unit test DB),
    # group by settings keeping the primary rule label (never 'mixed_evolve').
    if not batches:
        by_settings: dict[str, list[dict[str, Any]]] = {}
        for items in leftover_by_rule_settings.values():
            for it in items:
                by_settings.setdefault(settings_signature(it["settings"]), []).append(it)
        for _ssig, items in by_settings.items():
            n_full = (len(items) // EXACT_BATCH_SIZE) * EXACT_BATCH_SIZE
            for i in range(0, n_full, EXACT_BATCH_SIZE):
                if len(batches) >= int(max_batches):
                    break
                chunk = items[i : i + EXACT_BATCH_SIZE]
                src_ids = sorted({pid for it in chunk for pid in it.get("parent_alpha_ids", [])})
                per_item_pids = [list(it.get("parent_alpha_ids") or []) for it in chunk]
                primary_rule = chunk[0]["rule"]
                batches.append(
                    make_batch(
                        [it["expressions"][0] for it in chunk],
                        chunk[0]["settings"],
                        chunk[0]["dataset_id"],
                        rule=primary_rule,
                        slot_type=str(chunk[0].get("slot_type") or "RA"),
                        source_alpha_ids=src_ids,
                        parent_alpha_ids_per_item=per_item_pids,
                    )
                )
                rule_counts[primary_rule] = rule_counts.get(primary_rule, 0) + 1

    if rule_counts:
        try:
            record_rule_usage(region=region, rules=rule_counts, cfg=full_cfg)
        except Exception:
            pass

    return {
        "batches": batches,
        "review_tasks": review_tasks,
        "summary": {
            "region": region.upper(),
            "batches": len(batches),
            "total_sims": len(batches) * EXACT_BATCH_SIZE,
            "skipped_existing": skipped_existing,
            "rule_counts": rule_counts,
            "review_tasks_count": len(review_tasks),
            "atom_escape_datasets": escaped_datasets,
        },
    }


def evolve_to_file(
    storage: StorageManager,
    *,
    region: str = "DEU",
    out_path: str | Path,
    max_batches: int = 60,
    exclude_datasets: Sequence[str] | None = None,
    enable_rules: Sequence[str] | None = None,
    review_out: str | Path | None = None,
    cfg: dict[str, Any] | None = None,
    sim_mode: str | None = None,
) -> dict[str, Any]:
    result = evolve(
        storage,
        region=region,
        max_batches=max_batches,
        exclude_datasets=exclude_datasets,
        enable_rules=enable_rules,
        cfg=cfg,
        sim_mode=sim_mode,
    )
    op = Path(out_path)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(result["batches"], indent=2, ensure_ascii=False), encoding="utf-8")
    result["summary"]["output_path"] = str(op)
    if review_out:
        rp = Path(review_out)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(result["review_tasks"], indent=2, ensure_ascii=False), encoding="utf-8")
    return result
