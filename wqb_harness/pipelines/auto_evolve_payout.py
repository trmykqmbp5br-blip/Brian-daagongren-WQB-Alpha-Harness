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
from wqb_harness.core.gates import is_dead_or_invalid_alpha
from wqb_harness.core.kb_store import normalize_symptom_code
from wqb_harness.core.local_corr import compute_local_self_corr_stats
from wqb_harness.core.batch_policy import batch_bounds, chunk_expressions, resolve_batch_size
from wqb_harness.core.models import SimResult
from wqb_harness.core.op_compressor import compress_expression
from wqb_harness.core.optimization_guard import check_candidate_optimization_guard
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.pipelines.payout_common import (
    extract_fields,
    load_rule_usage,
    make_batch,
    record_rule_usage,
    settings_from_dict,
    settings_signature,
)
from wqb_harness.pipelines.symptom_optimizer import resolve_slot_split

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
                    name = normalize_symptom_code(str(chk.get("name", "")))
                    if name and name not in symptoms:
                        symptoms.append(name)
        except Exception:
            pass
    pc = row.get("prod_corr")
    if pc is not None and float(pc) >= 0.58:
        if "PROD_CORRELATION" not in symptoms:
            symptoms.append("PROD_CORRELATION")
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
    """Rule A: Flip strong negative signals via reverse(expr); windows from quick_mode.amplify_*."""
    full_cfg = cfg if cfg is not None else load_settings()
    wcfg = weapons_cfg if weapons_cfg is not None else load_weapons_config()
    mode = _resolve_sim_mode(full_cfg, sim_mode)
    reg = region.upper()
    qcfg = full_cfg.get("quick_mode") or {}
    amp_neg_max_sh = float(qcfg.get("amplify_neg_max_sharpe", -0.90))
    amp_neg_max_fit = float(qcfg.get("amplify_neg_max_fitness", -0.40))
    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT alpha_id, expression, dataset_id, universe, delay,
                   neutralization, decay, truncation
            FROM alphas_record
            WHERE region = ? AND delay = ?
              AND sharpe <= ? AND fitness <= ?
              AND alpha_id IS NOT NULL
              AND status NOT IN ('REJECTED', 'ERROR', 'QUICK_PROMOTED')
              AND (long_count IS NULL OR COALESCE(long_count, 0) + COALESCE(short_count, 0) >= 50)
              AND expression NOT LIKE 'reverse(%'
            ORDER BY sharpe ASC
            LIMIT 40
            """,
            (reg, int(delay), amp_neg_max_sh, amp_neg_max_fit),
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
    qcfg = full_cfg.get("quick_mode") or {}
    amp_pos_min_sh = float(qcfg.get("amplify_pos_min_sharpe", 0.70))
    excl = {d.strip() for d in (exclude_datasets or []) if d.strip()}
    atom_lock = bool((full_cfg.get("anti_overfit_and_dedup") or {}).get("atom_single_dataset_lock", True))
    cross_ok = (not atom_lock) if allow_cross_dataset is None else bool(allow_cross_dataset)
    try:
        from wqb_harness.core.kb_store import KBStore
        blocked_sigs = {
            b.tactic_signature.strip().lower()
            for b in KBStore(config=full_cfg).load_blockers(reg)
            if b.tactic_signature.strip()
        }
    except Exception:
        blocked_sigs = set()
    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT alpha_id, expression, dataset_id, universe, sharpe, pnl_json
            FROM alphas_record
            WHERE region = ? AND delay = ? AND sharpe >= ?
              AND alpha_id IS NOT NULL
              AND status NOT IN ('REJECTED', 'ERROR', 'QUICK_PROMOTED')
              AND (long_count IS NULL OR COALESCE(long_count, 0) + COALESCE(short_count, 0) >= 50)
              AND LENGTH(expression) <= 140
            ORDER BY sharpe DESC
            LIMIT 60
            """,
            (reg, int(delay), amp_pos_min_sh),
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
    try:
        from wqb_harness.core.kb_store import KBStore
        blocked_sigs = {
            b.tactic_signature.strip().lower()
            for b in KBStore(config=full_cfg).load_blockers(reg)
            if b.tactic_signature.strip()
        }
    except Exception:
        blocked_sigs = set()

    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT alpha_id, expression, dataset_id, family_id, universe, delay,
                   neutralization, decay, truncation, sharpe, turnover, prod_corr,
                   fail_ra_count, checks_json
            FROM alphas_record
            WHERE region = ? AND delay = ?
              AND alpha_id IS NOT NULL
              AND status NOT IN ('REJECTED', 'ERROR', 'QUICK_PROMOTED')
              AND (long_count IS NULL OR COALESCE(long_count, 0) + COALESCE(short_count, 0) >= 50)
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
            tsig = str(w.get("tactic_signature") or wid).strip().lower()
            if wid.lower() in blocked_sigs or tsig in blocked_sigs:
                continue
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
    """Run enabled evolution rules, MD5-dedup, and pack sealed batches with lineage."""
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

    # Pack region-sized chunks per (rule, dataset, settings) first, then round-robin
    # across rules (ordered by historical win-rate from rule_usage telemetry).
    min_batch_size = batch_bounds(full_cfg, region)[0]
    candidate_batches_by_rule: dict[str, list[dict[str, Any]]] = {}
    leftover_by_rule_settings: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for (rule, ds, ssig), items in buckets.items():
        batch_size = resolve_batch_size(full_cfg, items[0]["settings"].region)
        groups, remainder = chunk_expressions(
            list(range(len(items))), batch_size, min_size=min_batch_size
        )
        for idx_group in groups:
            chunk = [items[j] for j in idx_group]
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
        leftover_by_rule_settings.setdefault((rule, ssig), []).extend(
            items[j] for j in remainder
        )

    for (rule, _ssig), items in leftover_by_rule_settings.items():
        # Merge the sub-minimum leftovers of the same rule across datasets/settings into
        # legal batches instead of discarding them (only shapes that share settings).
        by_settings: dict[str, list[dict[str, Any]]] = {}
        for it in items:
            by_settings.setdefault(settings_signature(it["settings"]), []).append(it)
        for _sig, group in by_settings.items():
            batch_size = resolve_batch_size(full_cfg, group[0]["settings"].region)
            groups, _tail = chunk_expressions(
                list(range(len(group))), batch_size, min_size=min_batch_size
            )
            for idx_group in groups:
                chunk = [group[j] for j in idx_group]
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
            fallback_size = resolve_batch_size(full_cfg, items[0]["settings"].region)
            fallback_groups, _fb_tail = chunk_expressions(
                list(range(len(items))), fallback_size, min_size=min_batch_size
            )
            for idx_group in fallback_groups:
                if len(batches) >= int(max_batches):
                    break
                chunk = [items[j] for j in idx_group]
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
            "total_sims": sum(len(b.get("expressions") or []) for b in batches),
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


# ---------------------------------------------------------------------------
# Station 2 Embedded AI Contract: prepare-evolve / ingest-evolve
# ---------------------------------------------------------------------------
from pydantic import BaseModel, Field, model_validator
from wqb_harness.pipelines.symptom_optimizer import OptimizationSlot, build_failure_attribution, diagnose_alpha_symptoms


class EvolvePairDecision(BaseModel):
    """AI economic vetting decision on a low-PnL-correlation Rule B pair."""

    pair_id: str = Field(..., min_length=1)
    approved: bool = True
    custom_expression: str | None = None
    rationale: str = Field(..., min_length=5)


class EvolveParentPrescription(BaseModel):
    """Config-driven convergent/exploration slots for one mother.

    Only per-slot semantics are validated here; the exact N_conv + N_exp split
    comes from the mother's expected_*_slots in the envelope and is checked by
    ingest_evolve_task (so historical 3+1 envelopes remain valid).
    """

    parent_alpha_id: str = Field(..., min_length=1)
    shared_settings_override: dict[str, Any] = Field(default_factory=dict)
    slots: list[OptimizationSlot] = Field(..., min_length=4, max_length=4)

    @model_validator(mode="after")
    def _validate_slot_semantics(self) -> "EvolveParentPrescription":
        ordered = sorted(self.slots, key=lambda s: s.slot_index)
        if [s.slot_index for s in ordered] != [1, 2, 3, 4]:
            raise ValueError("slots must have slot_index [1, 2, 3, 4] exactly")
        for s in ordered:
            if s.slot_type == "convergent":
                if not (s.prescription_id and s.prescription_id.strip()):
                    raise ValueError(f"Slot {s.slot_index} must be convergent with a non-empty prescription_id")
            elif s.slot_type == "exploration":
                if s.prescription_id is not None and s.prescription_id.strip():
                    raise ValueError(f"Slot {s.slot_index} must be exploration with prescription_id=null")
        self.slots = ordered
        return self


class EvolvePlanResponse(BaseModel):
    """Schema-validated Station 2 regional evolution plan authored by embedded AI."""

    envelope_sha256: str = ""
    pair_decisions: list[EvolvePairDecision] = Field(default_factory=list)
    parent_prescriptions: list[EvolveParentPrescription] = Field(default_factory=list)


def prepare_evolve_task(
    storage: StorageManager,
    kb_store: Any,
    exchange: Any,
    *,
    region: str = "DEU",
    delay: int = 1,
    max_parents: int = 4,
    exclude_datasets: Sequence[str] | None = None,
    sim_mode: str | None = None,
    cfg: dict[str, Any] | None = None,
    dry_run: bool = False,
) -> Path | None:
    """Export a sealed Station-2 ``evolve_plan`` TaskEnvelope combining Rule A/B + KB-prescribed Rule C."""
    from wqb_harness.core.config import get_region_config
    from wqb_harness.pipelines.payout_common import normalize_margin_bps

    full_cfg = cfg if cfg is not None else load_settings()
    wcfg = load_weapons_config()
    reg_u = region.upper()
    dly = int(delay)
    mode = _resolve_sim_mode(full_cfg, sim_mode)
    region_cfg = get_region_config(full_cfg, reg_u)

    # 1. Deterministic Rule A
    rule_a = rule_a_reverse(storage, region=reg_u, delay=dly, cfg=full_cfg, weapons_cfg=wcfg, sim_mode=mode)
    rule_a_payload = [
        {
            "dataset_id": c["dataset_id"],
            "expression": c["expressions"][0],
            "settings": c["settings"].model_dump() if hasattr(c["settings"], "model_dump") else dict(c["settings"]),
            "parent_alpha_ids": list(c.get("parent_alpha_ids") or []),
            "rule": c["rule"],
        }
        for c in rule_a
    ]

    # 2. Low-corr Rule B pairs (plus ATOM escape cross-dataset pairs if triggered)
    escaped_datasets = detect_atom_escape_datasets(storage, region=reg_u, delay=dly)
    rule_b = rule_b_ortho_pairs(
        storage, region=reg_u, delay=dly, exclude_datasets=exclude_datasets,
        cfg=full_cfg, weapons_cfg=wcfg, sim_mode=mode,
    )
    if escaped_datasets:
        esc_pairs = rule_b_ortho_pairs(
            storage, region=reg_u, delay=dly, exclude_datasets=exclude_datasets,
            cfg=full_cfg, weapons_cfg=wcfg, allow_cross_dataset=True, sim_mode=mode,
        )
        esc_set = set(escaped_datasets)
        seen_b = {c["expressions"][0] for c in rule_b}
        for p in esc_pairs:
            if set(str(p.get("dataset_id", "")).split("+")) & esc_set and p["expressions"][0] not in seen_b:
                seen_b.add(p["expressions"][0])
                rule_b.append(p)

    rule_b_payload = [
        {
            "pair_id": f"pair_{idx}",
            "dataset_id": c["dataset_id"],
            "proposed_expression": c["expressions"][0],
            "settings": c["settings"].model_dump() if hasattr(c["settings"], "model_dump") else dict(c["settings"]),
            "parent_alpha_ids": list(c.get("parent_alpha_ids") or []),
            "rule": c["rule"],
        }
        for idx, c in enumerate(rule_b[:12], 1)
    ]

    # 3. High-Sharpe mothers + KB prescriptions & blockers (attribution-first, dead-filtered, 1-round cap)
    opt_cfg = full_cfg.get("symptom_optimizer") or {}
    min_parent_sharpe = float(opt_cfg.get("min_parent_sharpe", 1.20))
    max_evolve_rounds = int(opt_cfg.get("evolve_max_rounds_per_parent", 1))
    max_hard_rounds = int(opt_cfg.get("max_rounds_per_parent", 2))
    allow_quick_parents = bool(opt_cfg.get("allow_quick_parents", True))
    quick_parent_min_sh = float(opt_cfg.get("quick_parent_min_sharpe", 0.90))
    quick_parent_max_rounds = int(opt_cfg.get("quick_parent_max_rounds", 1))
    with storage._connect() as conn:
        mother_rows = conn.execute(
            """
            SELECT alpha_id, expression, canonical_expression, dataset_id, family_id,
                   universe, delay, neutralization, decay, truncation, sharpe, fitness,
                   turnover, margin, prod_corr, self_corr, fail_ra_count, checks_json,
                   yearly_stats_json, long_count, short_count, pnl_json
            FROM alphas_record
            WHERE region = ? AND delay = ? AND alpha_id IS NOT NULL
              AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE', 'QUICK_PROMOTED',
                                  'REJECTED', 'ERROR', 'REJECTED_BY_USER', 'APPROVED', 'PENDING_REVIEW')
              AND (long_count IS NULL OR COALESCE(long_count, 0) + COALESCE(short_count, 0) >= 50)
              AND COALESCE(sharpe, 0) >= ?
              AND (fail_ra_count > 0 OR prod_corr IS NULL OR prod_corr >= 0.58)
            ORDER BY sharpe DESC
            LIMIT 40
            """,
            (reg_u, dly, min_parent_sharpe),
        ).fetchall()

    mothers_payload: list[dict[str, Any]] = []
    fam_counts: dict[str, int] = {}
    probe_cache_by_ds: dict[str, dict[str, dict[str, Any]]] = {}
    for row in mother_rows:
        if len(mothers_payload) >= int(max_parents):
            break
        r_dict = dict(row)
        aid_s = str(r_dict["alpha_id"])
        ds_s = str(r_dict.get("dataset_id") or "deu")

        sim_chk = SimResult(
            alpha_id=aid_s,
            expression=str(r_dict.get("canonical_expression") or r_dict.get("expression") or ""),
            settings=settings_from_dict({
                "region": reg_u,
                "universe": str(r_dict.get("universe") or "TOP500"),
                "delay": int(r_dict.get("delay") or dly),
                "neutralization": str(r_dict.get("neutralization") or "INDUSTRY"),
                "decay": int(r_dict.get("decay") or 6),
                "truncation": float(r_dict.get("truncation") if r_dict.get("truncation") is not None else 0.03),
            }),
            sharpe=float(r_dict.get("sharpe") or 0.0),
            fitness=float(r_dict.get("fitness") or 0.0),
            margin_bps=normalize_margin_bps(r_dict.get("margin")),
            long_count=int(r_dict["long_count"]) if r_dict.get("long_count") is not None else None,
            short_count=int(r_dict["short_count"]) if r_dict.get("short_count") is not None else None,
            pnl_series=_parse_pnl_json(r_dict.get("pnl_json")) or None,
        )
        is_dead, _ = is_dead_or_invalid_alpha(sim_chk, full_cfg)
        if is_dead:
            continue

        rounds_done = storage.count_optimization_rounds(aid_s)
        if rounds_done >= max_hard_rounds:
            continue
        if rounds_done >= max_evolve_rounds:
            with storage._connect() as conn:
                dg_cnt = int(
                    conn.execute(
                        "SELECT COUNT(*) FROM optimization_runs WHERE parent_alpha_id = ? AND delta_gate_passed = 1",
                        (aid_s,),
                    ).fetchone()[0]
                    or 0
                )
            if dg_cnt == 0:
                continue

        fam_key = str(r_dict.get("family_id") or ds_s or "default_family")
        if fam_counts.get(fam_key, 0) >= 2:
            continue
        fam_counts[fam_key] = fam_counts.get(fam_key, 0) + 1

        symptoms = diagnose_alpha_symptoms(r_dict, region_cfg, full_cfg)
        primary_sym = symptoms[0] if symptoms else "WEAK_SHARPE_WITH_POTENTIAL"
        kb_res = kb_store.retrieve_for_symptom(
            region=reg_u,
            category=ds_s,
            symptom=primary_sym,
            query_hint=str(r_dict.get("canonical_expression") or r_dict.get("expression") or ""),
        )
        prescriptions = list(kb_res.prescriptions)
        if ds_s not in probe_cache_by_ds:
            probe_cache_by_ds[ds_s] = {
                str(p["field_id"]): dict(p)
                for p in storage.get_field_probe_profiles(region=reg_u, dataset_id=ds_s)
                if p.get("field_id")
            }
        attribution = build_failure_attribution(r_dict, region_cfg, probe_cache_by_ds[ds_s])

        mothers_payload.append(
            {
                "parent_source": "FULL",
                "alpha_id": aid_s,
                "dataset_id": ds_s,
                "family_id": fam_key,
                "expression": str(r_dict.get("canonical_expression") or r_dict.get("expression") or ""),
                "settings": {
                    "region": reg_u,
                    "universe": str(r_dict.get("universe") or "TOP500"),
                    "delay": int(r_dict.get("delay") or dly),
                    "neutralization": str(r_dict.get("neutralization") or "INDUSTRY"),
                    "decay": int(r_dict.get("decay") or 6),
                    "truncation": float(r_dict.get("truncation") if r_dict.get("truncation") is not None else 0.03),
                    "simulation_mode": mode,
                },
                "metrics": {
                    "sharpe": r_dict.get("sharpe"),
                    "fitness": r_dict.get("fitness"),
                    "margin_bps": normalize_margin_bps(r_dict.get("margin")),
                    "turnover": r_dict.get("turnover"),
                    "prod_corr": r_dict.get("prod_corr"),
                    "self_corr": r_dict.get("self_corr"),
                    "fail_ra_count": int(r_dict.get("fail_ra_count") or 0),
                },
                "diagnosed_symptoms": symptoms or [primary_sym],
                "primary_symptom": primary_sym,
                "failure_attribution": attribution,
                "round_number": rounds_done + 1,
                "allowed_prescription_ids": [p.prescription_id for p in prescriptions],
                "blocked_tactic_signatures": [b.tactic_signature for b in kb_res.blockers],
                "prescriptions": [p.model_dump() for p in prescriptions],
                "blockers": [b.model_dump() for b in kb_res.blockers],
                "expected_convergent_slots": resolve_slot_split(
                    full_cfg, total_slots=4, available_prescriptions=len(prescriptions),
                )[0],
                "expected_exploration_slots": resolve_slot_split(
                    full_cfg, total_slots=4, available_prescriptions=len(prescriptions),
                )[1],
            }
        )

    # 3b. QUICK light-surgery mothers: when FULL mothers are insufficient, let
    # Station 2 repair promising QUICK bare signals directly (1 cheap QUICK round)
    # before promotion. Hard structural faults stay excluded.
    if allow_quick_parents and len(mothers_payload) < int(max_parents):
        with storage._connect() as conn:
            qrows = conn.execute(
                """
                SELECT alpha_id, expression, canonical_expression, dataset_id, family_id,
                       universe, delay, neutralization, decay, truncation, sharpe, fitness,
                       turnover, margin, prod_corr, self_corr, fail_ra_count, checks_json,
                       yearly_stats_json, long_count, short_count, pnl_json
                FROM alphas_record
                WHERE region = ? AND delay = ? AND alpha_id IS NOT NULL
                  AND status IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')
                  AND COALESCE(sharpe, 0) >= ?
                  AND (long_count IS NULL OR COALESCE(long_count, 0) + COALESCE(short_count, 0) >= 50)
                ORDER BY sharpe DESC
                LIMIT 40
                """,
                (reg_u, dly, quick_parent_min_sh),
            ).fetchall()

        _HARD_QUICK_FAULTS = {"CONCENTRATED_WEIGHT", "UNITS", "LOW_TURNOVER"}
        _REPAIRABLE_QUICK_SYMPTOMS = {
            "HIGH_TURNOVER", "LOW_SUB_UNIVERSE_SHARPE",
            "LOW_ROBUST_UNIVERSE_SHARPE", "LOW_FITNESS",
        }
        for qrow in qrows:
            if len(mothers_payload) >= int(max_parents):
                break
            row = dict(qrow)
            aid_s = str(row["alpha_id"])
            ds_s = str(row.get("dataset_id") or "deu")
            rounds_done = storage.count_optimization_rounds(aid_s)
            if rounds_done >= quick_parent_max_rounds:
                continue

            sim_chk = SimResult(
                alpha_id=aid_s,
                expression=str(row.get("canonical_expression") or row.get("expression") or ""),
                settings=settings_from_dict({
                    "region": reg_u,
                    "universe": str(row.get("universe") or "TOP500"),
                    "delay": int(row.get("delay") or dly),
                    "neutralization": str(row.get("neutralization") or "INDUSTRY"),
                    "decay": int(row.get("decay") or 6),
                    "truncation": float(row.get("truncation") if row.get("truncation") is not None else 0.03),
                }),
                sharpe=float(row.get("sharpe") or 0.0),
                fitness=float(row.get("fitness") or 0.0),
                margin_bps=normalize_margin_bps(row.get("margin")),
                long_count=int(row["long_count"]) if row.get("long_count") is not None else None,
                short_count=int(row["short_count"]) if row.get("short_count") is not None else None,
                pnl_series=_parse_pnl_json(row.get("pnl_json")) or None,
            )
            if is_dead_or_invalid_alpha(sim_chk, full_cfg)[0]:
                continue
            try:
                q_checks = json.loads(row.get("checks_json") or "[]") or []
            except Exception:
                q_checks = []
            if any(
                isinstance(c, dict)
                and str(c.get("name") or "").strip().upper() in _HARD_QUICK_FAULTS
                and str(c.get("result") or "").strip().upper() == "FAIL"
                for c in q_checks
            ):
                continue

            symptoms = diagnose_alpha_symptoms(row, region_cfg, full_cfg)
            if not any(s in _REPAIRABLE_QUICK_SYMPTOMS for s in symptoms):
                if float(row.get("sharpe") or 0.0) >= float(
                    (full_cfg.get("quick_mode") or {}).get("promote_ra_min_sharpe", 1.25)
                ):
                    continue
            primary_sym = symptoms[0] if symptoms else "WEAK_SHARPE_WITH_POTENTIAL"
            kb_res = kb_store.retrieve_for_symptom(
                region=reg_u, category=ds_s, symptom=primary_sym,
                query_hint=str(row.get("canonical_expression") or row.get("expression") or ""),
            )
            prescriptions = list(kb_res.prescriptions)
            if ds_s not in probe_cache_by_ds:
                probe_cache_by_ds[ds_s] = {
                    str(p["field_id"]): dict(p)
                    for p in storage.get_field_probe_profiles(region=reg_u, dataset_id=ds_s)
                    if p.get("field_id")
                }
            fam_key = str(row.get("family_id") or ds_s or "default_family")
            if fam_counts.get(fam_key, 0) >= 2:
                continue
            fam_counts[fam_key] = fam_counts.get(fam_key, 0) + 1
            attribution = build_failure_attribution(row, region_cfg, probe_cache_by_ds[ds_s])

            mothers_payload.append({
                "parent_source": "QUICK",
                "alpha_id": aid_s,
                "dataset_id": ds_s,
                "family_id": fam_key,
                "expression": str(row.get("canonical_expression") or row.get("expression") or ""),
                "settings": {
                    "region": reg_u,
                    "universe": str(row.get("universe") or "TOP500"),
                    "delay": int(row.get("delay") or dly),
                    "neutralization": str(row.get("neutralization") or "INDUSTRY"),
                    "decay": int(row.get("decay") or 6),
                    "truncation": float(row.get("truncation") if row.get("truncation") is not None else 0.03),
                    "simulation_mode": "QUICK",
                },
                "metrics": {
                    "sharpe": row.get("sharpe"),
                    "fitness": row.get("fitness"),
                    "margin_bps": normalize_margin_bps(row.get("margin")),
                    "turnover": row.get("turnover"),
                    "prod_corr": row.get("prod_corr"),
                    "self_corr": row.get("self_corr"),
                    "fail_ra_count": int(row.get("fail_ra_count") or 0),
                },
                "diagnosed_symptoms": symptoms or [primary_sym],
                "primary_symptom": primary_sym,
                "failure_attribution": attribution,
                "round_number": rounds_done + 1,
                "allowed_prescription_ids": [p.prescription_id for p in prescriptions],
                "blocked_tactic_signatures": [b.tactic_signature for b in kb_res.blockers],
                "prescriptions": [p.model_dump() for p in prescriptions],
                "blockers": [b.model_dump() for b in kb_res.blockers],
                "expected_convergent_slots": resolve_slot_split(
                    full_cfg, total_slots=4, available_prescriptions=len(prescriptions),
                )[0],
                "expected_exploration_slots": resolve_slot_split(
                    full_cfg, total_slots=4, available_prescriptions=len(prescriptions),
                )[1],
            })
            logger.info("[prepare-evolve] Added QUICK light-surgery mother %s (sharpe=%s)", aid_s, row.get("sharpe"))

    if not rule_a_payload and not rule_b_payload and not mothers_payload:
        logger.info("[prepare-evolve] No Rule A, Rule B, or Rule C candidates for %s/D%d.", reg_u, dly)
        return None

    evo_sample = storage.sample_evolution_context(reg_u, top_k=5, random_k=20)
    evolution_benchmarks = {
        "top_benchmarks": [
            {
                "alpha_id": r.get("alpha_id"),
                "expression": r.get("expression"),
                "sharpe": r.get("sharpe"),
                "prod_corr": r.get("prod_corr"),
            }
            for r in evo_sample.get("top_benchmarks", [])
        ],
        "random_history": [
            {
                "alpha_id": r.get("alpha_id"),
                "expression": r.get("expression"),
                "sharpe": r.get("sharpe"),
                "prod_corr": r.get("prod_corr"),
            }
            for r in evo_sample.get("random_history", [])
        ],
    }

    env = exchange.create_envelope(
        task_type="evolve_plan",
        context={
            "region": reg_u,
            "delay": dly,
            "sim_mode": mode,
            "atom_escape_datasets": escaped_datasets,
            # kb/rules handbooks (PPA/ATOM, expression hygiene, discipline, region
            # specifics) so the evolve stage works from the same detail layer as the
            # hypothesis stage instead of a truncated AGENTS.md.
            "kb_pyramid": kb_store.build_pyramid_context(
                region=reg_u,
                delay=dly,
                category=str(escaped_datasets[0] if escaped_datasets else "general"),
                slot_type="PYRAMID_RA",
                query_hint="evolve",
            ),
        },
        instructions=[
            "Review payload.rule_b_candidates: approve economically sound pairs or provide custom_expression.",
            "Attribution first: inspect each mother's failure_attribution (failed checks, yearly_summary, field_diagnostics) before designing repairs.",
            "For EVERY mother in payload.mothers, design EXACTLY 4 slots following mother.expected_convergent_slots + mother.expected_exploration_slots (default 2+2, may be 1+3 or 0+4 when KB prescriptions are scarce); convergent slots must cite an allowed prescription_id and exploration slots must set prescription_id=null.",
            "Stage A anti-overfit rule: do NOT perform pure numeric parameter fine-tuning unless parent Sharpe > 1.40 & Fitness > 0.90; apply structural upgrades.",
            "NEVER use any tactic_signature listed in a mother's blocked_tactic_signatures.",
            "For PROD_CORRELATION symptoms, strip crowded fields and apply orthogonalization / sparse gating + CROWDING or STATISTICAL neutralization.",
            "Echo envelope_sha256 and return strict JSON matching output_schema.",
        ],
        payload={
            "rule_a_candidates": rule_a_payload,
            "rule_b_candidates": rule_b_payload,
            "mothers": mothers_payload,
            "evolution_benchmarks": evolution_benchmarks,
        },
        response_model=EvolvePlanResponse,
    )
    dry_flag = "--dry-run" if dry_run else ""
    return exchange.write_task(env, extra_ingest_flags=dry_flag)


def ingest_evolve_task(
    storage: StorageManager,
    kb_store: Any,
    exchange: Any,
    *,
    result_path: str | Path,
    out_wave_path: str | Path,
    task_path: str | Path | None = None,
    max_batches: int = 60,
    sim_mode: str | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate AI-authored EvolvePlanResponse against KB blockers & expression_gate, then write sealed Wave JSON."""
    from wqb_harness.core.expression_gate import check_expression, gate_config_from_cfg
    from wqb_harness.core.task_exchange import TaskResultValidationError
    from wqb_harness.pipelines.payout_common import settings_signature

    full_cfg = cfg if cfg is not None else load_settings()
    r_path = Path(result_path)
    t_path = Path(task_path) if task_path is not None else exchange.find_matching_task_path(r_path)
    if t_path is None or not t_path.is_file():
        raise TaskResultValidationError(f"Could not locate matching evolve_task_*.json for {r_path}")

    envelope = exchange.load_envelope(t_path)
    parsed = exchange.load_and_validate_result(r_path, EvolvePlanResponse)
    if parsed.envelope_sha256 and envelope.envelope_sha256 and parsed.envelope_sha256 != envelope.envelope_sha256:
        raise TaskResultValidationError("envelope_sha256 mismatch between evolve_task and result JSON")

    ctx = envelope.context
    reg_u = str(ctx["region"]).upper()
    dly = int(ctx.get("delay", 1))
    mode = _resolve_sim_mode(full_cfg, sim_mode or ctx.get("sim_mode"))
    # Caller explicitly forcing FULL overrides QUICK light-surgery routing.
    explicit_full = str(sim_mode or "").strip().upper() == "FULL"
    gc = gate_config_from_cfg(full_cfg)

    with storage._connect() as conn:
        existing_md5s = {str(r[0]) for r in conn.execute("SELECT md5_hash FROM alphas_record").fetchall()}

    batches: list[dict[str, Any]] = []
    rule_counts: dict[str, int] = {}

    # 1. Rule A + approved Rule B packed into region-sized buckets
    ab_items: list[dict[str, Any]] = []
    for item_a in envelope.payload.get("rule_a_candidates", []):
        ab_items.append(
            {
                "rule": str(item_a.get("rule") or "A_reverse"),
                "dataset_id": str(item_a["dataset_id"]),
                "settings": settings_from_dict(item_a["settings"]),
                "expr": str(item_a["expression"]),
                "pids": list(item_a.get("parent_alpha_ids") or []),
            }
        )

    pair_by_id = {str(p["pair_id"]): p for p in envelope.payload.get("rule_b_candidates", [])}
    for dec in parsed.pair_decisions:
        if not dec.approved:
            continue
        pair = pair_by_id.get(dec.pair_id)
        if pair is None:
            raise TaskResultValidationError(f"Unknown pair_id in pair_decisions: {dec.pair_id}")
        expr_use = (dec.custom_expression or pair["proposed_expression"]).strip()
        s_obj = settings_from_dict(pair["settings"])
        gr = check_expression(expr_use, storage=storage, region=reg_u, delay=dly, universe=s_obj.universe, cfg=full_cfg, gate_cfg=gc)
        if not gr.ok:
            raise TaskResultValidationError(f"Rule B pair {dec.pair_id} failed expression_gate: {'; '.join(gr.errors)}")
        ab_items.append(
            {
                "rule": str(pair.get("rule") or "B_ortho_pair"),
                "dataset_id": str(pair["dataset_id"]),
                "settings": s_obj,
                "expr": gr.repaired_expression or expr_use,
                "pids": list(pair.get("parent_alpha_ids") or []),
            }
        )

    # Bug 1 fix: ``min_batch_size`` lived only in build_evolve_wave, so this function
    # raised NameError the moment a single Rule A/B candidate existed. Scope it here.
    min_batch_size = batch_bounds(full_cfg, reg_u)[0]
    ab_buckets: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for it in ab_items:
        md5 = compute_alpha_md5(it["expr"], it["settings"])
        if md5 in existing_md5s:
            continue
        existing_md5s.add(md5)
        ab_buckets.setdefault((it["rule"], settings_signature(it["settings"])), []).append(it)

    for (r_label, _ssig), items in ab_buckets.items():
        ab_size = resolve_batch_size(full_cfg, items[0]["settings"].region)
        ab_groups, ab_tail = chunk_expressions(
            list(range(len(items))), ab_size, min_size=min_batch_size
        )
        if ab_tail:
            logger.warning(
                "[ingest-evolve] %s: %d expression(s) below min_batch_size=%d were not packed",
                r_label, len(ab_tail), min_batch_size,
            )
        for idx_group in ab_groups:
            if len(batches) >= int(max_batches):
                break
            chunk = [items[j] for j in idx_group]
            batches.append(
                make_batch(
                    [c["expr"] for c in chunk],
                    chunk[0]["settings"],
                    chunk[0]["dataset_id"],
                    rule=r_label,
                    producer="ingest_evolve",
                    envelope_id=envelope.task_id,
                    envelope_sha256=envelope.envelope_sha256,
                    source_alpha_ids=sorted({p for c in chunk for p in c["pids"]}),
                    parent_alpha_ids_per_item=[c["pids"] for c in chunk],
                )
            )
            rule_counts[r_label] = rule_counts.get(r_label, 0) + 1

    # 2. Rule C: each mother's slot set (3+1 or 6+2) forms 1 sealed batch with
    # optimization_meta_per_item. Business slots are independent of the transport batch size.
    mothers_by_id = {str(m["alpha_id"]): m for m in envelope.payload.get("mothers", [])}
    for presc in parsed.parent_prescriptions:
        if len(batches) >= int(max_batches):
            break
        mother = mothers_by_id.get(presc.parent_alpha_id)
        if mother is None:
            raise TaskResultValidationError(f"Unknown parent_alpha_id in parent_prescriptions: {presc.parent_alpha_id}")
        allowed_pids = set(mother.get("allowed_prescription_ids") or [])
        blocked_sigs = {str(x).strip().lower() for x in (mother.get("blocked_tactic_signatures") or [])}

        # Validate the mother-declared slot split (fallback to config for historical
        # envelopes, never a hard-coded 3+1).
        if "expected_convergent_slots" in mother and "expected_exploration_slots" in mother:
            exp_conv = int(mother["expected_convergent_slots"])
            exp_exp = int(mother["expected_exploration_slots"])
            got_conv = sum(1 for s in presc.slots if s.slot_type == "convergent")
            got_exp = sum(1 for s in presc.slots if s.slot_type == "exploration")
            if (got_conv, got_exp) != (exp_conv, exp_exp):
                raise TaskResultValidationError(
                    f"Parent {presc.parent_alpha_id} slot split mismatch: expected "
                    f"{exp_conv} convergent + {exp_exp} exploration, got {got_conv} + {got_exp}"
                )

        s_dict = dict(mother["settings"])
        for k, v in (presc.shared_settings_override or {}).items():
            if k in {"neutralization", "decay", "truncation", "max_trade"} and v is not None:
                s_dict[k] = v
        # QUICK light-surgery mothers stay in QUICK (cheap validation) unless the
        # caller explicitly forced FULL.
        eff_mode = mode if (explicit_full or str(mother.get("parent_source") or "FULL").upper() != "QUICK") else "QUICK"
        s_dict["simulation_mode"] = eff_mode
        s_obj = settings_from_dict(s_dict)

        slot_exprs: list[str] = []
        slot_metas: list[dict[str, Any]] = []
        for slot in presc.slots:
            if slot.slot_type == "convergent" and allowed_pids and slot.prescription_id not in allowed_pids:
                raise TaskResultValidationError(
                    f"Parent {presc.parent_alpha_id} slot {slot.slot_index}: prescription_id '{slot.prescription_id}' not in allowed menu {sorted(allowed_pids)}"
                )
            if slot.tactic_signature.strip().lower() in blocked_sigs:
                raise TaskResultValidationError(
                    f"Parent {presc.parent_alpha_id} slot {slot.slot_index}: tactic_signature '{slot.tactic_signature}' is blacklisted"
                )
            gr = check_expression(
                slot.expression,
                storage=storage,
                region=reg_u,
                delay=dly,
                universe=s_obj.universe,
                cfg=full_cfg,
                gate_cfg=gc,
            )
            if not gr.ok:
                raise TaskResultValidationError(
                    f"Parent {presc.parent_alpha_id} slot {slot.slot_index} failed expression_gate: {'; '.join(gr.errors)}"
                )
            rep_expr = gr.repaired_expression or slot.expression

            mother_ds = str(mother["dataset_id"])
            escaped_ds = set(ctx.get("atom_escape_datasets") or [])
            primary_sym = normalize_symptom_code(str(mother.get("primary_symptom") or ""))
            ds_fields: list[str] | None = None
            if mother_ds not in escaped_ds and primary_sym != "PROD_CORRELATION" and "+" not in mother_ds:
                with storage._connect() as conn:
                    f_rows = conn.execute(
                        "SELECT field_id FROM datafields_cache WHERE region = ? AND delay = ? AND dataset_id = ?",
                        (reg_u, dly, mother_ds),
                    ).fetchall()
                if f_rows:
                    ds_fields = [str(r[0]) for r in f_rows if r[0]]
            guard_ok, guard_errs, _ = check_candidate_optimization_guard(
                parent_expr=str(mother["expression"]),
                child_expr=rep_expr,
                stage="optimize",
                parent_sharpe=(mother.get("metrics") or {}).get("sharpe"),
                parent_fitness=(mother.get("metrics") or {}).get("fitness"),
                allowed_dataset_fields=ds_fields,
                atom_single_dataset_lock=(False if mother_ds in escaped_ds else None),
                require_core_field_retention=(primary_sym != "PROD_CORRELATION"),
                cfg=full_cfg,
            )
            if not guard_ok:
                raise TaskResultValidationError(
                    f"Parent {presc.parent_alpha_id} slot {slot.slot_index} failed anti-overfit optimization_guard: {'; '.join(guard_errs)}"
                )

            md5 = compute_alpha_md5(rep_expr, s_obj)
            if md5 in existing_md5s:
                raise TaskResultValidationError(
                    f"Parent {presc.parent_alpha_id} slot {slot.slot_index}: duplicate MD5 already exists"
                )
            existing_md5s.add(md5)
            slot_exprs.append(rep_expr)
            slot_metas.append(
                {
                    "task_id": envelope.task_id,
                    "parent_alpha_id": presc.parent_alpha_id,
                    "symptom_code": str(mother.get("primary_symptom") or "WEAK_SHARPE_WITH_POTENTIAL"),
                    "slot_index": slot.slot_index,
                    "slot_type": slot.slot_type,
                    "prescription_id": slot.prescription_id,
                    "tactic_signature": slot.tactic_signature,
                    "category": str(mother["dataset_id"]),
                }
            )

        r_label = f"C_ai_{mother.get('primary_symptom', 'opt')}"
        # Bug 3 fix: one mother's slot set is a BUSINESS unit (3+1 / 6+2), not a
        # transport unit. GLB caps a task at 5 expressions, so a GLB 6+2 (8 slots)
        # used to emit an 8-expression batch that load_wave_batches and the adapter
        # both reject. Split at the region size and keep the three parallel lists in
        # lock-step.
        c_min, c_default, c_max = batch_bounds(full_cfg, s_obj.region)
        c_size = max(c_min, min(c_default, c_max))
        c_groups, c_tail = chunk_expressions(
            list(range(len(slot_exprs))), c_size, min_size=c_min
        )
        for idx_group in c_groups:
            if len(batches) >= int(max_batches):
                break
            sub_exprs = [slot_exprs[j] for j in idx_group]
            sub_metas = [slot_metas[j] for j in idx_group]
            batches.append(
                make_batch(
                    sub_exprs,
                    s_obj,
                    str(mother["dataset_id"]),
                    rule=r_label,
                    producer="ingest_evolve",
                    envelope_id=envelope.task_id,
                    envelope_sha256=envelope.envelope_sha256,
                    source_alpha_ids=[presc.parent_alpha_id],
                    parent_alpha_ids_per_item=[[presc.parent_alpha_id] for _ in sub_exprs],
                    optimization_meta_per_item=sub_metas,
                )
            )
            rule_counts[r_label] = rule_counts.get(r_label, 0) + 1
        # Account for the QUICK surgery round IMMEDIATELY so the same seed is not
        # re-selected before record_results lands its optimization_runs rows.
        if str(mother.get("parent_source") or "FULL").upper() == "QUICK" and not explicit_full:
            try:
                _qm = mother.get("metrics") or {}
                storage.record_optimization_run(
                    task_id=envelope.task_id,
                    region=reg_u,
                    category=str(mother.get("dataset_id") or "quick_surgery"),
                    dataset_id=str(mother.get("dataset_id") or ""),
                    parent_alpha_id=presc.parent_alpha_id,
                    symptom_code=str(mother.get("primary_symptom") or "WEAK_SHARPE_WITH_POTENTIAL"),
                    slot_index=1,
                    slot_type="quick_surgery",
                    prescription_id=None,
                    tactic_signature="quick_light_surgery",
                    child_expression="",
                    child_alpha_id=None,
                    parent_sharpe=_qm.get("sharpe"),
                    child_sharpe=None,
                    parent_margin_bps=_qm.get("margin_bps"),
                    child_margin_bps=None,
                    parent_fail_ra_count=_qm.get("fail_ra_count"),
                    child_fail_ra_count=None,
                    parent_self_corr=_qm.get("self_corr"),
                    child_self_corr=None,
                    delta_gate_passed=False,
                    distilled=False,
                )
            except Exception as exc:
                logger.debug("[ingest-evolve] QUICK surgery round accounting skipped: %s", exc)
        if c_tail:
            logger.warning(
                "[ingest-evolve] parent %s: %d slot(s) below min_batch_size=%d were not packed",
                presc.parent_alpha_id, len(c_tail), c_min,
            )

    op = Path(out_wave_path)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(batches, indent=2, ensure_ascii=False), encoding="utf-8")

    if rule_counts:
        try:
            record_rule_usage(region=reg_u, rules=rule_counts, cfg=full_cfg)
        except Exception:
            pass

    exchange.archive_task_pair(t_path, r_path)
    return {
        "batches": batches,
        "summary": {
            "region": reg_u,
            "batches": len(batches),
            "total_sims": sum(len(b.get("expressions") or []) for b in batches),
            "rule_counts": rule_counts,
            "envelope_id": envelope.task_id,
            "output_path": str(op),
        },
    }
