"""Lightweight AI Hypothesis Spec Compiler -> Validated Wave JSON.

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
from wqb_harness.core.expr_shape import expression_shape
from wqb_harness.core.op_compressor import compress_expression, measure_expression_complexity
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.pipelines.payout_common import (
    make_batch,
    pack_sim_batches,
    resolve_db_path,
    save_carry_expressions,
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


def _wrap_field(
    fid: str,
    ftype: str,
    backfill_window: int,
    *,
    vec_op: str = "vec_avg",
    probe_freqs: dict[str, str] | None = None,
    explicit_window: bool = False,
) -> str:
    base = f"{vec_op}({fid})" if str(ftype).upper() == "VECTOR" else fid
    win = int(backfill_window)
    if not explicit_window and probe_freqs and fid in probe_freqs:
        freq = str(probe_freqs[fid]).upper()
        if freq == "DAILY_OR_WEEKLY":
            win = 5
        elif freq == "MONTHLY_OR_QUARTERLY":
            win = 63
        elif freq in {"STATIC_OR_SPARSE", "IRREGULAR_EVENT"}:
            win = 120
    return f"ts_backfill({base}, {win})" if win > 0 else base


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
    universe = str(spec.get("universe") or "TOP500").upper()
    pillars = spec.get("pillars") or {}
    if not isinstance(pillars, dict) or not pillars:
        raise SpecValidationError("Spec must define non-empty 'pillars'.")

    all_fields: list[str] = []
    for flist in pillars.values():
        all_fields.extend(str(f) for f in flist)
    if spec.get("crowding_field"):
        all_fields.append(str(spec["crowding_field"]))

    # 90-day ban check via StorageManager (returns dict with allowed/banned_fields)
    ban_res = storage.check_fields_allowed(all_fields, region, delay=delay)
    if not ban_res.get("allowed", True) or ban_res.get("banned_fields"):
        raise SpecValidationError(
            f"Field(s) blocked by 90-day submitted_field_usage ban: {sorted(ban_res.get('banned_fields') or [])}"
        )

    with storage._connect() as conn:
        has_univ = conn.execute(
            "SELECT 1 FROM datafields_cache WHERE region = ? AND delay = ? AND universe = ? LIMIT 1",
            (region, delay, universe),
        ).fetchone()
        if has_univ is not None:
            rows = conn.execute(
                "SELECT field_id, field_type, dataset_id FROM datafields_cache WHERE region = ? AND delay = ? AND universe = ?",
                (region, delay, universe),
            ).fetchall()
        else:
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
    *,
    probe_freqs: dict[str, str] | None = None,
) -> list[str]:
    """Expand one built-in or custom template into raw expressions."""
    explicit_win = "backfill_window" in spec
    window = int(spec.get("backfill_window", 63))
    vec_ops = [str(v) for v in (spec.get("vec_ops") or ["vec_avg"]) if str(v).strip()] or ["vec_avg"]
    pillars: dict[str, list[str]] = spec.get("pillars") or {}
    pillar_names = list(pillars.keys())
    flat_fields = [f for flist in pillars.values() for f in flist]
    crowd_fid = spec.get("crowding_field")
    crowd_expr = (
        f"rank({_wrap_field(str(crowd_fid), field_types[str(crowd_fid)], window, probe_freqs=probe_freqs, explicit_window=explicit_win)})"
        if crowd_fid
        else None
    )

    def _wf(fid: str, vop: str = "vec_avg") -> str:
        return _wrap_field(
            fid,
            field_types.get(fid, "MATRIX"),
            window,
            vec_op=vop,
            probe_freqs=probe_freqs,
            explicit_window=explicit_win,
        )

    if template_name.startswith("custom:"):
        cname = template_name.split(":", 1)[1]
        # {pillar} means "all fields of the named pillar"; with a single pillar the
        # whole flat field list is the natural expansion.
        pillar_names_for_shorthand = (
            list(pillars.get(pillar_names[0]) or []) if len(pillar_names) == 1 else flat_fields
        )
        ctemps = spec.get("custom_templates") or {}
        if cname not in ctemps:
            raise SpecValidationError(f"Unknown custom template '{cname}'")
        cdef = ctemps[cname]
        tmpl = str(cdef["template"])
        # Replace explicit {field:xyz} placeholders
        def _rep_named(m: re.Match[str]) -> str:
            fid = m.group(1).strip()
            return _wf(fid)

        expanded = re.sub(r"\{field:([^}]+)\}", _rep_named, tmpl)
        if crowd_expr is not None:
            expanded = expanded.replace("{crowd}", crowd_expr)
        # {pillar} was documented in config/hypothesis_templates.yaml and in this module's
        # docstring but never implemented, so an AI that followed the docs emitted a
        # literal "{pillar}" into the expression and failed AST parsing. Expand it to a
        # rank() of the pillar's fields so the documented contract actually holds.
        if "{pillar}" in expanded:
            pillar_terms = [
                f"rank({_wf(pf)})" for pf in pillar_names_for_shorthand
            ]
            if not pillar_terms:
                raise SpecValidationError(
                    "custom template uses {pillar} but the spec defines no pillars"
                )
            glue = "add(" * (len(pillar_terms) - 1) + pillar_terms[0]
            for term in pillar_terms[1:]:
                glue += ", " + term + ")"
            expanded = expanded.replace("{pillar}", glue)

        if "{field}" in expanded:
            target_fields = list(cdef.get("fields") or flat_fields)
            out_custom: list[str] = []
            for f in target_fields:
                vlist = vec_ops if str(field_types.get(f, "MATRIX")).upper() == "VECTOR" else ["vec_avg"]
                for vop in vlist:
                    out_custom.append(expanded.replace("{field}", _wf(f, vop)))
            return out_custom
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
            vlist = vec_ops if str(field_types.get(fid, "MATRIX")).upper() == "VECTOR" else ["vec_avg"]
            for vop in vlist:
                exprs.append(f"rank({_wf(fid, vop)})")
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
            r1 = f"rank({_wf(f1)})"
            r2 = f"rank({_wf(f2)})"
            exprs.append(f"quantile(add({r1}, {r2}), driver='gaussian')")
    elif template_name == "mult_decrowd_gaussian":
        if crowd_expr is None:
            raise SpecValidationError("Template 'mult_decrowd_gaussian' requires crowding_field.")
        for fid in flat_fields:
            r = f"rank({_wf(fid)})"
            exprs.append(
                f"quantile(multiply({r}, subtract(1.0, multiply(0.8, {crowd_expr}))), driver='gaussian')"
            )
    elif template_name == "core_satellite_fast":
        if len(pillar_names) >= 2:
            for f1 in pillars[pillar_names[0]]:
                for f2 in pillars[pillar_names[1]]:
                    r1 = f"rank({_wf(f1)})"
                    r2 = f"rank({_wf(f2)})"
                    # P1-1: the framework must not ship a hand-picked 0.5 pillar
                    # weight. Equal-weight rank fusion is the documented legal form.
                    exprs.append(
                        f"add(zscore(group_neutralize(winsorize({r1}, std=4), bucket(rank(cap), range='0.1,1,0.1'))), "
                        f"zscore(group_rank({r2}, subindustry)))"
                    )
    else:
        raise SpecValidationError(f"Unsupported template '{template_name}'")

    return exprs


# BUG-09: failed simulations must never feed the RELAY digest. A row with
# ``status=ERROR`` or a NULL Sharpe used to be coerced to 0.0, dragging down the
# per-template average and polluting the Worst-2 examples the next AI round reads.
_RELAY_FEEDBACK_FILTER = (
    "AND sharpe IS NOT NULL "
    "AND COALESCE(UPPER(status), '') NOT IN ('ERROR', 'FAILED', 'CANCELLED')"
)


def build_relay_session_feedback(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    dataset_id: str | None = None,
    max_lines: int = 60,
) -> dict[str, Any]:
    """RELAY 3-layer constant-size (<=60 lines) session feedback digest (Post 45182799569559)."""
    from collections import Counter

    reg_u = str(region or "DEU").upper()
    dly = int(delay)
    with storage._connect() as conn:
        rows: list[Any] = []
        scope = "region"
        if dataset_id:
            ds_rows = conn.execute(
                f"""
                SELECT alpha_id, expression, template_id, sharpe, fitness, margin, fail_ra_count, checks_json
                FROM alphas_record
                WHERE region = ? AND delay = ? AND dataset_id = ?
                  {_RELAY_FEEDBACK_FILTER}
                ORDER BY id DESC LIMIT 200
                """,
                (reg_u, dly, str(dataset_id)),
            ).fetchall()
            if len(ds_rows) >= 4:
                rows = ds_rows
                scope = "dataset"
        if not rows:
            rows = conn.execute(
                f"""
                SELECT alpha_id, expression, template_id, sharpe, fitness, margin, fail_ra_count, checks_json
                FROM alphas_record
                WHERE region = ? AND delay = ?
                  {_RELAY_FEEDBACK_FILTER}
                ORDER BY id DESC LIMIT 200
                """,
                (reg_u, dly),
            ).fetchall()

    total = len(rows)
    if total == 0:
        return {
            "scope": "empty",
            "total_trials": 0,
            "bottlenecks": [],
            "template_stats": [],
            "top_examples": [],
            "bottom_examples": [],
            "digest_markdown": "No prior trials recorded yet.",
        }

    fail_counter: Counter[str] = Counter()
    tmpl_agg: dict[str, dict[str, Any]] = {}
    parsed_rows: list[dict[str, Any]] = []

    for aid, expr, tmpl_id, sh, fit, mgn, fail_cnt, checks_raw in rows:
        sh_f = float(sh) if sh is not None else 0.0
        fit_f = float(fit) if fit is not None else 0.0
        mgn_f = float(mgn) if mgn is not None else 0.0
        fc_i = int(fail_cnt or 0)
        parsed_rows.append(
            {
                "alpha_id": aid,
                "expression": str(expr or "")[:120],
                "template_id": str(tmpl_id or "unspecified"),
                "sharpe": round(sh_f, 3),
                "fitness": round(fit_f, 3),
                "margin": round(mgn_f, 2),
                "fail_ra_count": fc_i,
            }
        )
        # Aggregate on the expression SHAPE, not on template_id. template_id holds the
        # RULE name (verify / seed_signals / promote_quick_*) and is empty for 99% of
        # rows, so the old L2 read "unspecified: N=191" - no directional information at
        # all. Shape (width x ts-depth x operator family) is stable across freely
        # authored expressions and answers the KB question: which direction to continue.
        shape = expression_shape(str(expr or ""), delay=dly)
        tkey = str(shape["bucket"])
        agg = tmpl_agg.setdefault(
            tkey,
            {
                "bucket": tkey,
                "trials": 0,
                "max_sharpe": None,
                "sum_sharpe": 0.0,
                "zero_fail_count": 0,
                "sample_width": shape["width"],
                "sample_ts_depth": shape["ts_depth"],
            },
        )
        agg["trials"] += 1
        agg["sum_sharpe"] += sh_f
        if agg["max_sharpe"] is None or sh_f > agg["max_sharpe"]:
            agg["max_sharpe"] = sh_f
        if fc_i == 0:
            agg["zero_fail_count"] += 1

        if checks_raw:
            try:
                for chk in json.loads(checks_raw) or []:
                    if isinstance(chk, dict) and str(chk.get("result") or "").upper() == "FAIL":
                        cname = str(chk.get("name") or "").strip().upper()
                        if cname:
                            fail_counter[cname] += 1
            except Exception:
                pass

    bottlenecks = [
        {"check": name, "fail_count": cnt, "fail_rate": round(cnt / float(total), 3)}
        for name, cnt in fail_counter.most_common(5)
    ]

    template_stats = sorted(
        (
            {
                "shape": a["bucket"],
                "width": a["sample_width"],
                "ts_depth": a["sample_ts_depth"],
                "trials": a["trials"],
                "max_sharpe": round(float(a["max_sharpe"] or 0.0), 3),
                "avg_sharpe": round(a["sum_sharpe"] / float(a["trials"]), 3),
                "zero_fail_count": a["zero_fail_count"],
                "zero_fail_rate": round(a["zero_fail_count"] / float(a["trials"]), 3),
            }
            for a in tmpl_agg.values()
        ),
        key=lambda x: x["max_sharpe"],
        reverse=True,
    )[:8]

    by_sharpe = sorted(parsed_rows, key=lambda r: r["sharpe"], reverse=True)
    top_examples = by_sharpe[:2]
    bottom_examples = sorted(
        parsed_rows,
        key=lambda r: (r["fail_ra_count"] > 0, -r["sharpe"]),
        reverse=True,
    )[:2]

    lines: list[str] = [
        f"### RELAY Session Feedback ({reg_u}/D{dly}, scope={scope}, N={total})",
        "#### L1 Bottlenecks",
    ]
    if bottlenecks:
        for b in bottlenecks:
            lines.append(f"- {b['check']}: {b['fail_count']}/{total} ({b['fail_rate']:.0%})")
    else:
        lines.append("- None")
    lines.append("#### L2 Shape Hit-Rates (width / ts-depth / operators)")
    for t in template_stats:
        lines.append(
            f"- {t['shape']}: N={t['trials']}, maxSh={t['max_sharpe']:.2f}, "
            f"avgSh={t['avg_sharpe']:.2f}, 0-fail={t['zero_fail_rate']:.0%}"
        )
    lines.append("#### L3 Best-2 / Worst-2")
    for ex in top_examples:
        lines.append(f"- [TOP] Sh={ex['sharpe']:.2f} fail={ex['fail_ra_count']} | {ex['expression']}")
    for ex in bottom_examples:
        lines.append(f"- [LOW] Sh={ex['sharpe']:.2f} fail={ex['fail_ra_count']} | {ex['expression']}")

    capped = lines[: max(1, int(max_lines))]
    return {
        "scope": scope,
        "total_trials": total,
        "bottlenecks": bottlenecks,
        "template_stats": template_stats,
        "top_examples": top_examples,
        "bottom_examples": bottom_examples,
        "digest_markdown": "\n".join(capped),
    }


def compile_spec(
    spec: dict[str, Any],
    *,
    storage: StorageManager,
    cfg: dict[str, Any] | None = None,
    sim_mode: str | None = None,
    carry_path: str | Path | None = None,
) -> dict[str, Any]:
    """Compile a Spec dict into region-sized batches with field/ban/gate validation and MD5 dedup."""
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
    slot_type = str(spec.get("slot_type") or "RA").upper()
    thesis = str(spec.get("economic_thesis") or "").strip()
    templates = list(
        spec.get("templates")
        or ([] if spec.get("custom_templates") else ["standalone_rank", "pair_sum_gaussian"])
    )
    do_compress = bool(spec.get("op_compress", True))

    probe_freqs = {
        str(p["field_id"]): str(p.get("update_frequency") or "")
        for p in storage.get_field_probe_profiles(region=region, dataset_id=dataset_id)
        if p.get("field_id") and p.get("update_frequency")
    }

    raw_exprs: list[str] = []
    for tname in templates:
        raw_exprs.extend(_expand_template(tname, spec, field_types, probe_freqs=probe_freqs))
    for extra in spec.get("extra_expressions") or []:
        raw_exprs.append(str(extra))
    if bool(spec.get("include_negative_controls", False)):
        raw_exprs.extend(
            f"reverse({e})" for e in list(raw_exprs) if not e.strip().startswith("reverse(")
        )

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
            expr,
            storage=storage,
            region=region,
            delay=delay,
            universe=universe,
            slot_type=spec.get("slot_type"),
            cfg=full_cfg,
            gate_cfg=gate_cfg,
            # A QUICK seed that happens to be PPA-routed is still a valid lead: it is
            # recorded (ppa_forced_route_expressions) and can be widened in Station 2.
            enforce_lesson61="warn" if resolved_mode == "QUICK" else "hard",
        )
        if not gr.ok:
            raise SpecValidationError(f"Gate rejected expression: {'; '.join(gr.errors)}")
        final_expr = gr.repaired_expression or expr
        if final_expr not in seen:
            seen.add(final_expr)
            unique_exprs.append(final_expr)
            cm = measure_expression_complexity(final_expr, delay=delay)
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

                g_batches, rem = pack_sim_batches(pending, settings, dataset_id, cfg=full_cfg)
                for b in g_batches:
                    b["slot_type"] = slot_type
                    if thesis:
                        b["economic_thesis"] = thesis
                if carry_path and rem > 0:
                    carry_items = [
                        {
                            "expression": ex,
                            "dataset_id": dataset_id,
                            "settings": settings.model_dump(),
                            "rule": "spec_remainder",
                            "slot_type": slot_type,
                        }
                        for ex in pending[-rem:]
                    ]
                    save_carry_expressions(carry_path, carry_items)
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
            "total_sims": sum(len(b.get("expressions") or []) for b in batches),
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
    """Load a Spec JSON/YAML file, compile to batches, and write wave JSON."""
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


# ---------------------------------------------------------------------------
# Station 1 Embedded AI Contract: prepare-hypothesis / ingest-hypothesis
# ---------------------------------------------------------------------------
from typing import Literal
from pydantic import BaseModel, Field


class HypothesisSpecResponse(BaseModel):
    """Schema-validated Station 1 hypothesis Spec authored by embedded AI inside TaskExchange."""

    envelope_sha256: str = ""
    spec_name: str = Field(..., min_length=1)
    slot_type: Literal["PPA", "PURE_ATOM", "PYRAMID_RA", "RA"] = "PURE_ATOM"
    economic_thesis: str = Field(..., min_length=10)
    falsification_rule: str = Field(..., min_length=5)
    kb_citations: list[str] = Field(default_factory=list)
    rationale: str = Field(..., min_length=15)
    pillars: dict[str, list[str]] = Field(..., min_length=1)
    crowding_field: str | None = None
    # The AI owns the "is this dataset worth more simulations" call, because that is a
    # question only the global evidence can answer - and only the AI can weigh it
    # against the economic thesis. Everything here is validated server-side, so the
    # decision is auditable rather than an opaque override.
    dataset_verdict: Literal["continue", "triage", "abandon"] = "continue"
    dataset_verdict_reason: str = Field(default="", max_length=600)
    preferred_dataset: str | None = None
    templates: list[str] = Field(default_factory=list)
    # BUG-04: accept BOTH a plain list (auto-named ``ai_1..ai_N``) and an explicit
    # ``{name: template}`` mapping so AI-authored specs can reference
    # ``custom:<name>`` without colliding with the auto-generated names.
    custom_templates: list[str] | dict[str, str] = Field(default_factory=list)
    include_negative_controls: bool = False
    allow_cross_dataset: bool = False
    grid: dict[str, Any] = Field(default_factory=dict)
    backfill_window: int = 63
    max_group_backfill: int = 2




# Station 1 is EXPLORATION. Lesson 61 is a submit-time routing fact enforced by the
# gate (hard in FULL, warn in QUICK) and by alpha_submitter - telling the AI to satisfy
# it here is what pushed generation toward padded, over-smoothed expressions. The AI
# should optimise for signal quality; compliance is Python's job.
EXPLORATION_HYGIENE_RULE = (
    "Signal-first hygiene: keep each template clean (2-5 unique ops, at most ONE nested "
    "ts_* layer, 1-3 fields). NEVER pad nested ts_rank(ts_delta(ts_mean(...))) or "
    "ts_std_dev(abs(...)) just to raise the operator count. Lesson 61 (unique_ops<=8 AND "
    "non_group_fields<=3 on D1 is force-routed to Power Pool) is enforced by the harness "
    "at FULL/submit time - you do NOT need to satisfy it while exploring. To widen an "
    "alpha legitimately, combine 4+ distinct fields instead of adding operators."
)


def build_dataset_landscape(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    cfg: dict[str, Any] | None = None,
    max_lines: int = 20,
) -> dict[str, Any]:
    """Constant-size cross-dataset yield view for the Station-1 AI.

    KB 45182799569559 wants L2 to answer "which direction is worth continuing and which
    should be abandoned" at a FIXED size. The harness only ever showed the AI a single
    dataset, so it structurally could not notice that model25 had produced 0 candidates
    in 284 simulations.

    This reports YIELD and EVIDENCE DEPTH; it deliberately does not hand down a verdict.
    Judging whether zero yield means "bad dataset" or "not shipped yet" is the economic
    question the AI is here to answer, and it is recorded as ``dataset_verdict``.
    """
    from wqb_harness.pipelines.dataset_triage import dataset_yield_view

    return dataset_yield_view(storage, region=region, delay=delay, cfg=cfg, max_lines=max_lines)


def prepare_hypothesis_task(
    storage: StorageManager,
    kb_store: Any,
    exchange: Any,
    *,
    region: str,
    delay: int = 1,
    universe: str = "TOP500",
    dataset_id: str,
    category: str = "",
    slot_type: str | None = None,
    field_limit: int = 80,
    cfg: dict[str, Any] | None = None,
    dry_run: bool = False,
) -> Path:
    """Export a sealed Station-1 ``hypothesis_spec`` TaskEnvelope with 4-level Pyramid KB context."""
    from wqb_harness.core.prompts import sanitize_fields_for_prompt
    from wqb_harness.pipelines.handoff import build_handoff_summary

    full_cfg = cfg if cfg is not None else load_settings()
    reg_u = region.upper()
    dly = int(delay)
    univ_u = universe.upper()
    cat_clean = category or dataset_id

    fields = storage.get_cached_datafields(
        region=reg_u, delay=dly, universe=univ_u, dataset_id=dataset_id, require_complete=True,
    )
    if not fields:
        with storage._connect() as conn:
            rows = conn.execute(
                """
                SELECT field_id, field_type, description
                FROM datafields_cache
                WHERE region = ? AND delay = ? AND dataset_id = ?
                ORDER BY field_id ASC
                """,
                (reg_u, dly, dataset_id),
            ).fetchall()
        fields = [
            {"id": str(r[0]), "type": str(r[1] or "MATRIX"), "description": str(r[2] or "")}
            for r in rows
            if r[0]
        ]

    if not fields:
        raise SpecValidationError(
            f"No complete cached fields for {reg_u}/D{dly}/{univ_u}/{dataset_id}. Run sync-fields first."
        )

    ban_res = storage.check_fields_allowed([str(f["id"]) for f in fields if f.get("id")], reg_u, delay=dly)
    banned_set = set(ban_res.get("banned_fields") or [])
    eligible_fields = [f for f in fields if str(f.get("id") or "") not in banned_set][: int(field_limit)]

    probe_freqs = {
        str(p["field_id"]): str(p.get("update_frequency") or "")
        for p in storage.get_field_probe_profiles(region=reg_u, dataset_id=dataset_id)
        if p.get("field_id") and p.get("update_frequency")
    }
    clean_fields = sanitize_fields_for_prompt(eligible_fields)
    type_by_id = {str(f.get("id")): str(f.get("type") or "MATRIX").upper() for f in eligible_fields}
    for cf in clean_fields:
        cf["type"] = type_by_id.get(cf["id"], "MATRIX")
        freq = probe_freqs.get(cf["id"])
        if freq:
            cf["description"] = f"{cf['description']} [FREQ:{freq}]"

    handoff_summary = build_handoff_summary(storage, region=reg_u, delay=dly, cfg=full_cfg)
    resolved_slot = str(
        slot_type or ("PURE_ATOM" if handoff_summary.get("atom_recovery_priority") else "RA")
    ).upper()
    kb_pyramid = kb_store.build_pyramid_context(
        region=reg_u,
        delay=dly,
        category=cat_clean,
        slot_type=resolved_slot,
        query_hint=dataset_id,
    )
    relay_feedback = build_relay_session_feedback(
        storage,
        region=reg_u,
        delay=dly,
        dataset_id=dataset_id,
    )
    builtin_names = sorted(load_builtin_templates_meta().keys())
    # Give the AI the same global view the conductor has, so its dataset verdict is
    # informed rather than decorative (KB 45182799569559 L2: fixed ~20 lines).
    dataset_landscape = build_dataset_landscape(
        storage, region=reg_u, delay=dly, cfg=full_cfg,
    )

    env = exchange.create_envelope(
        task_type="hypothesis_spec",
        context={
            "region": reg_u,
            "delay": dly,
            "universe": univ_u,
            "dataset_id": dataset_id,
            "category": cat_clean,
            "slot_type": resolved_slot,
            "slot_recommendations": handoff_summary.get("slot_recommendations", []),
            "kb_pyramid": kb_pyramid,
            "relay_feedback": relay_feedback,
            "dataset_landscape": dataset_landscape,
        },
        instructions=[
            "Design a grounded economic hypothesis Spec using ONLY the provided field IDs.",
            "Cite at least one KB prescription or rule in kb_citations and declare a concrete falsification_rule.",
            EXPLORATION_HYGIENE_RULE,
            "In custom_templates you may use {field} (one expression per pillar field), "
            "{field:<exact_field_id>}, and optional {crowd}. To build a WIDE alpha in ONE "
            "expression, write several {field:<id>} placeholders in the same template - "
            "{field} on its own yields single-field expressions by construction.",
            "VERDICT: context.dataset_landscape reports per-dataset yield and how many "
            "days each was explored, marked [EVIDENCE] (enough data to mean something) "
            "or [TOO EARLY] (0 hits but too few sims/days to conclude). Set "
            "dataset_verdict to continue, triage or abandon for the CURRENT dataset and "
            "justify it in dataset_verdict_reason. Treat [TOO EARLY] as unknown, not as "
            "dead. Set preferred_dataset only when you judge another dataset genuinely "
            "better; the harness will refuse one with no evidence at all.",
            "Echo context/envelope_sha256 into envelope_sha256 and return strict JSON matching output_schema.",
        ],
        payload={
            "dataset_id": dataset_id,
            "dataset_landscape_md": dataset_landscape["digest_markdown"],
            "builtin_templates": builtin_names,
            "fields": clean_fields,
        },
        response_model=HypothesisSpecResponse,
    )
    dry_flag = "--dry-run" if dry_run else ""
    return exchange.write_task(env, extra_ingest_flags=dry_flag)


def ingest_hypothesis_task(
    storage: StorageManager,
    kb_store: Any,
    exchange: Any,
    *,
    result_path: str | Path,
    out_wave_path: str | Path,
    task_path: str | Path | None = None,
    sim_mode: str | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate AI-authored HypothesisSpecResponse against envelope & blockers, then compile sealed Wave JSON."""
    from wqb_harness.core.task_exchange import TaskResultValidationError
    from wqb_harness.pipelines.payout_common import compute_batch_seal

    full_cfg = cfg if cfg is not None else load_settings()
    r_path = Path(result_path)
    t_path = Path(task_path) if task_path is not None else exchange.find_matching_task_path(r_path)
    if t_path is None or not t_path.is_file():
        raise TaskResultValidationError(f"Could not locate matching hyp_task_*.json for {r_path}")

    envelope = exchange.load_envelope(t_path)
    parsed = exchange.load_and_validate_result(r_path, HypothesisSpecResponse)
    if parsed.envelope_sha256 and envelope.envelope_sha256 and parsed.envelope_sha256 != envelope.envelope_sha256:
        raise TaskResultValidationError("envelope_sha256 mismatch between hyp_task and result JSON")

    ctx = envelope.context
    reg_u = str(ctx["region"]).upper()

    # --- The AI owns the dataset decision; Python only enforces hard boundaries. ---
    # A verdict of "abandon" is recorded and acted on. A "preferred_dataset" change is
    # accepted only when the requested dataset actually appears in the yield report, so
    # an LLM hallucination cannot redirect a whole wave at a name we never measured.
    landscape = ctx.get("dataset_landscape") or {}
    productive = {str(d) for d in (landscape.get("productive") or [])}
    zero_yield = {str(d) for d in (landscape.get("zero_yield") or [])}
    known = productive | zero_yield
    requested_ds = str(ctx.get("dataset_id") or "")
    verdict_reason = parsed.dataset_verdict_reason or ""

    # A valid preferred_dataset is recorded as a structured verdict for the NEXT round.
    # It cannot be honoured inside this envelope: the payload fields, category and probe
    # profile all belong to the dataset the task was issued for, so silently swapping the
    # target would compile a spec against the wrong field list.
    preferred_ds = None
    if parsed.preferred_dataset:
        want = str(parsed.preferred_dataset).strip()
        if want and want != requested_ds and (not known or want in known):
            preferred_ds = want

    if parsed.dataset_verdict == "abandon":
        # Record it, then COMPLETE the envelope with an empty wave. Raising here left the
        # pending envelope un-ingested, so the next `next-action` returned
        # WAITING_FOR_AI on the same file forever: the run deadlocked on a decision that
        # was, by design, a valid outcome. An abandoned dataset is not an error.
        storage.record_dataset_verdict(
            region=reg_u,
            delay=int(ctx["delay"]),
            dataset_id=requested_ds,
            verdict="abandon",
            reason=verdict_reason or "AI verdict: abandon",
            source="station1_ai",
        )
        if preferred_ds:
            storage.record_dataset_verdict(
                region=reg_u,
                delay=int(ctx["delay"]),
                dataset_id=preferred_ds,
                verdict="preferred",
                reason=f"preferred over {requested_ds}: {verdict_reason}",
                source="station1_ai",
            )
        exchange.archive_task_pair(t_path, r_path)
        logger.warning(
            "[ingest-hypothesis] AI abandoned dataset %s: %s",
            requested_ds, verdict_reason or "no reason given",
        )
        return {
            "abandoned": True,
            "dataset_id": requested_ds,
            "region": reg_u,
            "delay": int(ctx["delay"]),
            "reason": verdict_reason or "AI verdict: abandon",
            "batches": [],
            "total_sims": 0,
            "summary": {
                "dataset_id": requested_ds,
                "abandoned": True,
                "reason": verdict_reason or "AI verdict: abandon",
                "total_batches": 0,
                "total_sims": 0,
                "total_remainder": 0,
            },
        }

    if preferred_ds:
        storage.record_dataset_verdict(
            region=reg_u,
            delay=int(ctx["delay"]),
            dataset_id=preferred_ds,
            verdict="preferred",
            reason=verdict_reason,
            source="station1_ai",
        )
        logger.info(
            "[ingest-hypothesis] AI recommends dataset %s next round (this wave "
            "still compiles for %s)", preferred_ds, requested_ds,
        )
    if parsed.preferred_dataset and not preferred_ds and str(parsed.preferred_dataset).strip() != requested_ds:
        logger.warning(
            "[ingest-hypothesis] AI preferred %s but it has no measured yield; ignoring",
            str(parsed.preferred_dataset).strip(),
        )
    storage.record_dataset_verdict(
        region=reg_u,
        delay=int(ctx["delay"]),
        dataset_id=requested_ds,
        verdict=parsed.dataset_verdict,
        reason=verdict_reason,
        source="station1_ai",
    )
    blockers = kb_store.load_blockers(reg_u, category=str(ctx.get("category") or ctx["dataset_id"]))
    blocked_sigs = [b.tactic_signature.strip().lower() for b in blockers if b.tactic_signature.strip()]
    blocked_templates = (
        list(parsed.custom_templates.values())
        if isinstance(parsed.custom_templates, dict)
        else list(parsed.custom_templates or [])
    )
    for tmpl in blocked_templates:
        low = str(tmpl).lower()
        for bs in blocked_sigs:
            if bs and bs in low:
                raise TaskResultValidationError(
                    f"custom_template references blacklisted tactic_signature '{bs}': {tmpl}"
                )

    # BUG-04: normalize custom_templates into ``{name: {"template": ...}}`` and then
    # de-duplicate ``templates`` order-preservingly. The old code blindly appended
    # ``custom:ai_N`` to a list that may already contain it, double-expanding the same
    # template (burning a simulation slot); an explicit ``custom:my_name`` reference used to
    # raise SpecValidationError because it was never registered.
    if isinstance(parsed.custom_templates, dict):
        custom_dict: dict[str, dict[str, Any]] = {
            str(k): {"template": str(v)} for k, v in parsed.custom_templates.items() if str(v).strip()
        }
    else:
        custom_dict = {
            f"ai_{i}": {"template": str(t)}
            for i, t in enumerate(list(parsed.custom_templates or []), 1)
            if str(t).strip()
        }

    declared_custom = {t for t in parsed.templates if str(t).startswith("custom:")}
    unknown_custom = sorted(
        t for t in declared_custom if str(t).split(":", 1)[1] not in custom_dict
    )
    if unknown_custom:
        raise TaskResultValidationError(
            "templates reference undeclared custom template(s): "
            + ", ".join(unknown_custom)
            + f"; declared names are {sorted(custom_dict)}"
        )

    seen_tpl: set[str] = set()
    eff_templates: list[str] = []
    for tpl in list(parsed.templates) + [f"custom:{k}" for k in custom_dict]:
        if tpl not in seen_tpl:
            seen_tpl.add(tpl)
            eff_templates.append(tpl)

    spec_dict: dict[str, Any] = {
        "spec_name": parsed.spec_name,
        "region": reg_u,
        "delay": int(ctx["delay"]),
        "universe": str(ctx["universe"]).upper(),
        "dataset_id": str(ctx["dataset_id"]),
        "slot_type": parsed.slot_type,
        "economic_thesis": parsed.economic_thesis,
        "falsification_rule": parsed.falsification_rule,
        "pillars": parsed.pillars,
        "crowding_field": parsed.crowding_field,
        "templates": eff_templates,
        "custom_templates": custom_dict,
        "include_negative_controls": parsed.include_negative_controls,
        "allow_cross_dataset": parsed.allow_cross_dataset,
        "grid": parsed.grid or {"decay": [6], "neutralization": ["INDUSTRY"], "truncation": [0.03]},
        "backfill_window": int(parsed.backfill_window),
        "max_group_backfill": int(parsed.max_group_backfill),
    }

    compiled = compile_spec(spec_dict, storage=storage, cfg=full_cfg, sim_mode=sim_mode)
    for b in compiled["batches"]:
        b["producer"] = "ingest_hypothesis"
        b["envelope_id"] = envelope.task_id
        b["envelope_sha256"] = envelope.envelope_sha256
        b["batch_seal"] = compute_batch_seal(b)

    op = Path(out_wave_path)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(compiled["batches"], indent=2, ensure_ascii=False), encoding="utf-8")

    # Persist representative hypothesis lineage into seed_signals
    seen_exprs = storage.get_existing_seed_expressions(
        region=reg_u,
        delay=int(ctx["delay"]),
        universe=str(ctx["universe"]).upper(),
        dataset_id=str(ctx["dataset_id"]),
    )
    persisted = 0
    for b in compiled["batches"]:
        for ex in b.get("expressions", []):
            if persisted >= 20:
                break
            if ex.replace(" ", "") in seen_exprs:
                continue
            seen_exprs.add(ex.replace(" ", ""))
            try:
                storage.insert_seed_signal(
                    region=reg_u,
                    delay=int(ctx["delay"]),
                    universe=str(ctx["universe"]).upper(),
                    category=str(ctx.get("category") or ctx["dataset_id"]),
                    dataset_id=str(ctx["dataset_id"]),
                    expression=ex,
                    hypothesis=parsed.economic_thesis,
                    economic_mechanism=parsed.rationale,
                    negative_control=parsed.falsification_rule,
                    fields=sorted({f for fl in parsed.pillars.values() for f in fl}),
                    status="EXPLORED",
                )
                persisted += 1
            except Exception:
                pass

    exchange.archive_task_pair(t_path, r_path)
    compiled["summary"]["output_path"] = str(op)
    compiled["summary"]["envelope_id"] = envelope.task_id
    compiled["summary"]["seed_signals_recorded"] = persisted
    return compiled
