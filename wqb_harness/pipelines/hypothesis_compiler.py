"""Lightweight AI Hypothesis Spec Compiler -> Validated Exact-4 Wave JSON.

Supports built-in templates (from config/hypothesis_templates.yaml) AND
AI-authored `custom_templates` with `{field:name}` / `{field}` / `{crowd}`
placeholders. Every output expression is validated via `core.expression_gate`.
"""
from __future__ import annotations

import itertools
import json
import logging
import re
from pathlib import Path
from typing import Any

import yaml

from wqb_harness.core.config import PACKAGE_ROOT, load_settings
from wqb_harness.core.expression_gate import (
    GateConfig,
    check_expression,
    count_group_backfill,
    gate_config_from_cfg,
)
from wqb_harness.core.op_compressor import compress_expression, measure_expression_complexity
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.pipelines.payout_common import (
    make_batch,
    pack_exact_batches,
    resolve_db_path,
    settings_from_dict,
)

logger = logging.getLogger("wqb_harness.hypothesis_compiler")


TEMPLATES_YAML_PATH = PACKAGE_ROOT / "config" / "hypothesis_templates.yaml"


def load_builtin_templates_meta(path: Path | None = None) -> dict[str, dict[str, Any]]:
    """Load built-in template metadata from config/hypothesis_templates.yaml."""
    target = path or TEMPLATES_YAML_PATH
    if not target.is_file():
        return {}
    raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    return {
        str(item["name"]): dict(item)
        for item in (raw.get("builtin_templates") or [])
        if isinstance(item, dict) and item.get("name")
    }


class SpecValidationError(ValueError):
    """Raised when a hypothesis spec violates field, 90-day ban, or gate rules."""


def enforce_group_backfill_limit(expr: str, max_group_backfill: int = 2) -> None:
    cnt = count_group_backfill(expr)
    if cnt > int(max_group_backfill):
        raise SpecValidationError(
            f"Expression exceeds max group_backfill limit ({cnt} > {max_group_backfill}): {expr[:80]}"
        )


def _wrap_field(fid: str, ftype: str, backfill_window: int) -> str:
    base = f"vec_avg({fid})" if str(ftype).upper() == "VECTOR" else fid
    return f"ts_backfill({base}, {backfill_window})" if backfill_window > 0 else base


def validate_fields(
    spec: dict[str, Any],
    storage: StorageManager,
    *,
    cfg: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Validate all pillar & crowding fields exist in datafields_cache, obey ATOM lock, and pass 90d ban."""
    full_cfg = cfg if cfg is not None else load_settings()
    region = str(spec.get("region") or "DEU").upper()
    delay = int(spec.get("delay", 1))
    pillars = spec.get("pillars") or {}
    if not isinstance(pillars, dict) or not pillars:
        raise SpecValidationError("Spec must define non-empty 'pillars'.")

    all_fields: list[str] = []
    for flist in pillars.values():
        all_fields.extend(str(f) for f in flist)
    if spec.get("crowding_field"):
        all_fields.append(str(spec["crowding_field"]))

    # 90-day ban check via StorageManager (returns dict with allowed/banned_fields)
    ban_res = storage.check_fields_allowed(all_fields, region)
    if not ban_res.get("allowed", True) or ban_res.get("banned_fields"):
        raise SpecValidationError(
            f"Field(s) blocked by 90-day submitted_field_usage ban: {sorted(ban_res.get('banned_fields') or [])}"
        )

    with storage._connect() as conn:
        rows = conn.execute(
            "SELECT field_id, field_type, dataset_id FROM datafields_cache WHERE region = ? AND delay = ?",
            (region, delay),
        ).fetchall()
    catalog = {str(r[0]): str(r[1] or "MATRIX").upper() for r in rows}
    ds_map = {str(r[0]): str(r[2] or "") for r in rows if r[2]}

    missing = [f for f in all_fields if f not in catalog]
    if missing:
        raise SpecValidationError(
            f"Field(s) not found in datafields_cache (region={region}, delay={delay}): {missing}"
        )

    # Enforce ATOM single-dataset lock unless spec explicitly unlocks cross-dataset fusion
    atom_lock = bool((full_cfg.get("anti_overfit_and_dedup") or {}).get("atom_single_dataset_lock", True))
    allow_cross = bool(spec.get("allow_cross_dataset", False))
    if atom_lock and not allow_cross:
        used_datasets = {ds_map[f] for f in all_fields if ds_map.get(f)}
        if len(used_datasets) > 1:
            raise SpecValidationError(
                f"ATOM single-dataset lock active: spec mixes multiple datasets {sorted(used_datasets)}. "
                "Keep single dataset or set allow_cross_dataset=true explicitly."
            )

    return {f: catalog[f] for f in all_fields}


def _expand_template(
    template_name: str,
    spec: dict[str, Any],
    field_types: dict[str, str],
) -> list[str]:
    """Expand one built-in or custom template into raw expressions."""
    window = int(spec.get("backfill_window", 63))
    pillars: dict[str, list[str]] = spec.get("pillars") or {}
    pillar_names = list(pillars.keys())
    flat_fields = [f for flist in pillars.values() for f in flist]
    crowd_fid = spec.get("crowding_field")
    crowd_expr = f"rank({_wrap_field(str(crowd_fid), field_types[str(crowd_fid)], window)})" if crowd_fid else None

    if template_name.startswith("custom:"):
        cname = template_name.split(":", 1)[1]
        ctemps = spec.get("custom_templates") or {}
        if cname not in ctemps:
            raise SpecValidationError(f"Unknown custom template '{cname}'")
        cdef = ctemps[cname]
        tmpl = str(cdef["template"])
        # Replace explicit {field:xyz} placeholders
        def _rep_named(m: re.Match[str]) -> str:
            fid = m.group(1).strip()
            ft = field_types.get(fid, "MATRIX")
            return _wrap_field(fid, ft, window)

        expanded = re.sub(r"\{field:([^}]+)\}", _rep_named, tmpl)
        if crowd_expr is not None:
            expanded = expanded.replace("{crowd}", crowd_expr)

        if "{field}" in expanded:
            target_fields = list(cdef.get("fields") or flat_fields)
            return [
                expanded.replace("{field}", _wrap_field(f, field_types.get(f, "MATRIX"), window))
                for f in target_fields
            ]
        return [expanded]

    meta = load_builtin_templates_meta().get(template_name)
    if meta is not None:
        if meta.get("needs_crowding") and crowd_expr is None:
            raise SpecValidationError(f"Template '{template_name}' requires crowding_field.")
        min_p = int(meta.get("min_pillars", 1))
        if len(pillar_names) < min_p:
            raise SpecValidationError(
                f"Template '{template_name}' requires at least {min_p} pillar(s), got {len(pillar_names)}."
            )

    exprs: list[str] = []
    if template_name == "standalone_rank":
        for fid in flat_fields:
            exprs.append(f"rank({_wrap_field(fid, field_types[fid], window)})")
    elif template_name == "pair_sum_gaussian":
        pairs: list[tuple[str, str]] = []
        if len(pillar_names) >= 2:
            for p1, p2 in itertools.combinations(pillar_names, 2):
                for f1 in pillars[p1]:
                    for f2 in pillars[p2]:
                        pairs.append((f1, f2))
        else:
            pairs = list(itertools.combinations(flat_fields, 2))
        for f1, f2 in pairs:
            r1 = f"rank({_wrap_field(f1, field_types[f1], window)})"
            r2 = f"rank({_wrap_field(f2, field_types[f2], window)})"
            exprs.append(f"quantile(add({r1}, {r2}), driver='gaussian')")
    elif template_name == "mult_decrowd_gaussian":
        if crowd_expr is None:
            raise SpecValidationError("Template 'mult_decrowd_gaussian' requires crowding_field.")
        for fid in flat_fields:
            r = f"rank({_wrap_field(fid, field_types[fid], window)})"
            exprs.append(
                f"quantile(multiply({r}, subtract(1.0, multiply(0.8, {crowd_expr}))), driver='gaussian')"
            )
    elif template_name == "core_satellite_fast":
        if len(pillar_names) >= 2:
            for f1 in pillars[pillar_names[0]]:
                for f2 in pillars[pillar_names[1]]:
                    r1 = f"rank({_wrap_field(f1, field_types[f1], window)})"
                    r2 = f"rank({_wrap_field(f2, field_types[f2], window)})"
                    exprs.append(
                        f"add(zscore(group_neutralize(winsorize({r1}, std=4), bucket(rank(cap), range='0.1,1,0.1'))), "
                        f"multiply(0.5, zscore(group_rank({r2}, subindustry))))"
                    )
    else:
        raise SpecValidationError(f"Unsupported template '{template_name}'")

    return exprs


def compile_spec(
    spec: dict[str, Any],
    *,
    storage: StorageManager,
    cfg: dict[str, Any] | None = None,
    sim_mode: str | None = None,
) -> dict[str, Any]:
    """Compile a Spec dict into Exact-4 batches with field/ban/gate validation and MD5 dedup."""
    full_cfg = cfg if cfg is not None else load_settings()
    resolved_mode = str(
        sim_mode or spec.get("simulation_mode") or (full_cfg.get("simulation") or {}).get("default_mode", "QUICK")
    ).strip().upper()
    field_types = validate_fields(spec, storage, cfg=full_cfg)
    max_gb = int(spec.get("max_group_backfill", 2))
    region = str(spec.get("region") or "DEU").upper()
    universe = str(spec.get("universe") or "TOP500").upper()
    delay = int(spec.get("delay", 1))
    dataset_id = str(spec.get("dataset_id") or spec.get("spec_name") or "spec_wave")
    templates = list(spec.get("templates") or ["standalone_rank", "pair_sum_gaussian"])
    do_compress = bool(spec.get("op_compress", True))

    raw_exprs: list[str] = []
    for tname in templates:
        raw_exprs.extend(_expand_template(tname, spec, field_types))
    for extra in spec.get("extra_expressions") or []:
        raw_exprs.append(str(extra))

    # Enforce group_backfill cap, optional lossless OP compression, & unified expression_gate
    gate_cfg = gate_config_from_cfg(full_cfg)
    gate_cfg.max_group_backfill = max_gb
    gate_cfg.validate_ast = True
    gate_cfg.validate_fields = True
    unique_exprs: list[str] = []
    seen: set[str] = set()
    ppa_forced_cnt = 0
    max_distinct_ops = 0
    max_ppa_calls = 0
    for raw_expr in raw_exprs:
        expr = compress_expression(raw_expr, delay=delay).compressed if do_compress else raw_expr
        enforce_group_backfill_limit(expr, max_gb)
        gr = check_expression(
            expr, storage=storage, region=region, delay=delay, cfg=full_cfg, gate_cfg=gate_cfg
        )
        if not gr.ok:
            raise SpecValidationError(f"Gate rejected expression: {'; '.join(gr.errors)}")
        if expr not in seen:
            seen.add(expr)
            unique_exprs.append(expr)
            cm = measure_expression_complexity(expr, delay=delay)
            max_distinct_ops = max(max_distinct_ops, cm.genius_distinct_ops)
            max_ppa_calls = max(max_ppa_calls, cm.ppa_calls)
            if cm.ppa_forced_route:
                ppa_forced_cnt += 1

    with storage._connect() as conn:
        if resolved_mode == "FULL":
            existing_md5s = {
                str(r[0])
                for r in conn.execute(
                    "SELECT md5_hash FROM alphas_record WHERE status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')"
                ).fetchall()
            }
        else:
            existing_md5s = {str(r[0]) for r in conn.execute("SELECT md5_hash FROM alphas_record").fetchall()}

    grid = spec.get("grid") or {}
    decays = [int(d) for d in (grid.get("decay") or [6])]
    neuts = [str(n) for n in (grid.get("neutralization") or ["INDUSTRY"])]
    truncs = [float(t) for t in (grid.get("truncation") or [0.03])]

    batches: list[dict[str, Any]] = []
    per_grid: list[dict[str, Any]] = []
    total_remainder = 0

    for neut in neuts:
        for decay in decays:
            for trunc in truncs:
                settings = settings_from_dict(
                    {
                        "region": region,
                        "universe": universe,
                        "delay": delay,
                        "neutralization": neut,
                        "decay": decay,
                        "truncation": trunc,
                        "max_trade": "OFF",
                        "simulation_mode": resolved_mode,
                        "visualization": False if resolved_mode == "QUICK" else True,
                    }
                )
                pending: list[str] = []
                already_in_db = 0
                for expr in unique_exprs:
                    md5 = compute_alpha_md5(expr, settings)
                    if md5 in existing_md5s:
                        already_in_db += 1
                        continue
                    existing_md5s.add(md5)
                    pending.append(expr)

                g_batches, rem = pack_exact_batches(pending, settings, dataset_id)
                total_remainder += rem
                batches.extend(g_batches)
                per_grid.append(
                    {
                        "neutralization": neut,
                        "decay": decay,
                        "truncation": trunc,
                        "already_in_db": already_in_db,
                        "batches": len(g_batches),
                        "remainder": rem,
                    }
                )

    return {
        "batches": batches,
        "summary": {
            "spec_name": str(spec.get("spec_name") or dataset_id),
            "region": region,
            "dataset_id": dataset_id,
            "total_batches": len(batches),
            "total_sims": len(batches) * 4,
            "total_remainder": total_remainder,
            "complexity": {
                "unique_expressions": len(unique_exprs),
                "max_distinct_ops": max_distinct_ops,
                "max_ppa_calls": max_ppa_calls,
                "ppa_forced_route_expressions": ppa_forced_cnt,
            },
            "per_grid": per_grid,
        },
    }


def compile_spec_file(
    spec_path: str | Path,
    out_path: str | Path,
    *,
    db_path: str | Path | None = None,
    dry_run: bool = False,
    config_path: str | Path | None = None,
    sim_mode: str | None = None,
) -> dict[str, Any]:
    """Load a Spec JSON/YAML file, compile to Exact-4 batches, and write wave JSON."""
    cfg = load_settings(config_path)
    resolved_db = resolve_db_path(dry_run=dry_run, db_path=db_path)
    storage = StorageManager(db_path=resolved_db, config=cfg)

    sp = Path(spec_path)
    raw = sp.read_text(encoding="utf-8")
    spec = yaml.safe_load(raw) if sp.suffix.lower() in {".yaml", ".yml"} else json.loads(raw)
    result = compile_spec(spec, storage=storage, cfg=cfg, sim_mode=sim_mode)

    op = Path(out_path)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(result["batches"], indent=2, ensure_ascii=False), encoding="utf-8")
    result["summary"]["output_path"] = str(op)
    return result
