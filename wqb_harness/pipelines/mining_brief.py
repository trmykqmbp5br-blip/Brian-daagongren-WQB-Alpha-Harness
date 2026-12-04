"""Zero-Exploration Alpha Mining Brief (read-only single-command context).

Provides everything a fresh AI session needs to start mining (writing specs,
running waves, evolving, checking ProdCorr, or ranking) in ONE command —
without exploring repo directories or reading source code.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.corr_policy import pc_hard_max
from wqb_harness.core.quota import QuotaGuard
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.batch_policy import batch_bounds, describe_batch_policy
from wqb_harness.pipelines.payout_common import normalize_margin_bps


def build_mining_brief(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    dataset: str | None = None,
    field_limit: int = 80,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Collect a compact read-only mining snapshot from DB and settings."""
    full_cfg = cfg if cfg is not None else load_settings()
    reg = region.upper()
    dly = int(delay)

    quota = QuotaGuard(storage, full_cfg)
    remaining_quota = quota.remaining_today()

    gate_cfg = full_cfg.get("expression_gate") or {}
    # P1-3: Tier A / Tier B counts follow family_strategy.pc_hard_max instead of a
    # duplicated 0.70 literal (which drifted from the submission gate).
    pc_ceiling = pc_hard_max(full_cfg)
    batch_min, batch_default, batch_max = batch_bounds(full_cfg, reg)
    guardrails = {
        "batch_min_size": batch_min,
        "batch_size": batch_default,
        "batch_max_size": batch_max,
        "batch_policy": describe_batch_policy(full_cfg, reg),
        "max_total_operators": int(gate_cfg.get("max_total_operators", 20)),
        "max_distinct_operators": int(gate_cfg.get("max_distinct_operators", 12)),
        "max_group_backfill": int(gate_cfg.get("max_group_backfill", 2)),
        "max_expression_chars": int(gate_cfg.get("max_expression_chars", 400)),
        "forbid_stacked_weapons": bool(gate_cfg.get("forbid_stacked_weapons", True)),
        "forbid_bare_vector": bool(gate_cfg.get("forbid_bare_vector", True)),
        "submitted_field_ban_days": int((full_cfg.get("anti_overfit_and_dedup") or {}).get("submitted_field_ban_days", 90)),
        "pc_ceiling": pc_ceiling,
    }

    ban_days = guardrails["submitted_field_ban_days"]
    cutoff_iso = (datetime.now(timezone.utc) - timedelta(days=ban_days)).isoformat()

    with storage._connect() as conn:
        total_sims, zero_fail_cnt, tier_a_cnt, tier_b_cnt, quick_cand_cnt, quick_sim_cnt = conn.execute(
            """
            SELECT
                COUNT(*),
                SUM(CASE WHEN fail_ra_count = 0 AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE') THEN 1 ELSE 0 END),
                SUM(CASE WHEN fail_ra_count = 0 AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE') AND prod_corr IS NOT NULL AND prod_corr < ? THEN 1 ELSE 0 END),
                SUM(CASE WHEN fail_ra_count = 0 AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE') AND prod_corr IS NULL AND COALESCE(sharpe, 0) >= 1.60 THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'QUICK_CANDIDATE' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'QUICK_SIMULATED' THEN 1 ELSE 0 END)
            FROM alphas_record
            WHERE region = ? AND delay = ?
            """,
            (pc_ceiling, reg, dly),
        ).fetchone()

        tier_a_rows = conn.execute(
            """
            SELECT alpha_id, dataset_id, sharpe, fitness, margin, prod_corr
            FROM alphas_record
            WHERE region = ? AND delay = ? AND fail_ra_count = 0
              AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')
              AND alpha_id IS NOT NULL AND prod_corr IS NOT NULL AND prod_corr < ?
            ORDER BY sharpe DESC
            LIMIT 5
            """,
            (reg, dly, pc_ceiling),
        ).fetchall()

        tier_b_rows = conn.execute(
            """
            SELECT alpha_id, dataset_id, sharpe, fitness, margin
            FROM alphas_record
            WHERE region = ? AND delay = ? AND fail_ra_count = 0
              AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')
              AND alpha_id IS NOT NULL AND prod_corr IS NULL AND COALESCE(sharpe, 0) >= 1.60
            ORDER BY sharpe DESC
            LIMIT 5
            """,
            (reg, dly),
        ).fetchall()

        ds_rows = conn.execute(
            """
            SELECT dataset_id, COUNT(*) AS cnt
            FROM datafields_cache
            WHERE region = ? AND delay = ?
            GROUP BY dataset_id
            ORDER BY cnt DESC
            LIMIT 15
            """,
            (reg, dly),
        ).fetchall()

        banned_cnt = conn.execute(
            """
            SELECT COUNT(DISTINCT field_id)
            FROM submitted_field_usage
            WHERE region = ? AND submitted_at >= ?
            """,
            (reg, cutoff_iso),
        ).fetchone()[0]

        cov_rows = conn.execute(
            """
            SELECT region, delay, COUNT(DISTINCT dataset_id) AS ds_cnt, COUNT(*) AS f_cnt
            FROM datafields_cache
            GROUP BY region, delay
            ORDER BY f_cnt DESC
            """
        ).fetchall()

        dataset_fields: list[dict[str, Any]] = []
        if dataset:
            f_rows = conn.execute(
                """
                SELECT field_id, field_type, coverage, description
                FROM datafields_cache
                WHERE region = ? AND delay = ? AND dataset_id = ?
                ORDER BY COALESCE(coverage, 0) DESC, field_id ASC
                LIMIT ?
                """,
                (reg, dly, str(dataset), int(field_limit)),
            ).fetchall()
            dataset_fields = [
                {
                    "field_id": str(r[0]),
                    "field_type": str(r[1] or "MATRIX"),
                    "coverage": round(float(r[2]), 3) if r[2] is not None else None,
                    "description": str(r[3] or "")[:80],
                }
                for r in f_rows
            ]

    import sys
    py_exe = f'"{sys.executable}"'  # FIX: use the active interpreter, never a hardcoded path
    commands = {
        "sync_fields": f"& {py_exe} -m wqb_harness.pipelines.harness_cli sync-fields --targets DEU/1/TOP500,DEU/0/TOP500",
        "inspect_dataset_fields": f"& {py_exe} -m wqb_harness.pipelines.harness_cli mining-brief --region {reg} --delay {dly} --dataset <dataset_id>",
        "compile_spec": f"& {py_exe} -m wqb_harness.pipelines.harness_cli compile-spec --spec <spec.json> --out <wave.json> --sim-mode QUICK",
        "run_wave_quick": f"& {py_exe} -m wqb_harness.pipelines.harness_cli run-wave --wave <wave.json> --slots 4 --sim-mode QUICK",
        "promote_quick": f"& {py_exe} -m wqb_harness.pipelines.harness_cli promote-quick --region {reg} --delay {dly} --out <wave_full.json>",
        "run_wave_full": f"& {py_exe} -m wqb_harness.pipelines.harness_cli run-wave --wave <wave_full.json> --slots 4 --sim-mode FULL --max-sims 16",
        "prodcorr_daemon": f"& {py_exe} -m wqb_harness.pipelines.harness_cli prodcorr-daemon --region {reg} --max-checks 40",
        "evolve_payout": f"& {py_exe} -m wqb_harness.pipelines.harness_cli evolve-payout --region {reg} --out <wave_next.json> --max-batches 40 --sim-mode QUICK",
        "rank_payout": f"& {py_exe} -m wqb_harness.pipelines.harness_cli rank-payout --region {reg} --top-n 8",
        "submit_alpha_authorized": f"& {py_exe} -m wqb_harness.pipelines.harness_cli submit-alpha --alpha-ids <ID> --i-authorize-submit",
    }

    return {
        "region": reg,
        "delay": dly,
        "default_sim_mode": str((full_cfg.get("simulation") or {}).get("default_mode", "QUICK")),
        "quota": {
            "daily_sim_limit": quota.limit,
            "remaining_today": remaining_quota,
        },
        "counts": {
            "total_sims": int(total_sims or 0),
            "zero_fail": int(zero_fail_cnt or 0),
            "tier_a": int(tier_a_cnt or 0),
            "tier_b_pending_pc": int(tier_b_cnt or 0),
            "quick_candidates": int(quick_cand_cnt or 0),
            "quick_simulated": int(quick_sim_cnt or 0),
            "banned_fields_90d": int(banned_cnt or 0),
        },
        "top_tier_a": [
            {
                "alpha_id": str(r[0]),
                "dataset_id": str(r[1] or ""),
                "sharpe": round(float(r[2] or 0.0), 2),
                "fitness": round(float(r[3] or 0.0), 2),
                "margin_bps": round(normalize_margin_bps(r[4]), 1),
                "prod_corr": round(float(r[5]), 4),
            }
            for r in tier_a_rows
        ],
        "top_tier_b": [
            {
                "alpha_id": str(r[0]),
                "dataset_id": str(r[1] or ""),
                "sharpe": round(float(r[2] or 0.0), 2),
                "fitness": round(float(r[3] or 0.0), 2),
                "margin_bps": round(normalize_margin_bps(r[4]), 1),
            }
            for r in tier_b_rows
        ],
        "cached_datasets": [{"dataset_id": str(r[0]), "field_count": int(r[1])} for r in ds_rows],
        "cache_coverage": [
            {"region": str(r[0]), "delay": int(r[1]), "datasets": int(r[2]), "fields": int(r[3])}
            for r in cov_rows
        ],
        "dataset": dataset,
        "dataset_fields": dataset_fields,
        "guardrails": guardrails,
        "commands": commands,
    }


def format_mining_brief_md(brief: dict[str, Any]) -> str:
    """Format a mining brief dictionary into compact Markdown for AI sessions."""
    q = brief["quota"]
    c = brief["counts"]
    g = brief["guardrails"]
    lines = [
        f"# WQB Mining Brief ({brief['region']} / D{brief['delay']})",
        "",
        f"- **Quota (FULL mode)**: `{q['remaining_today']}` / `{q['daily_sim_limit']}` remaining today | **Default Mode**: `{brief.get('default_sim_mode', 'QUICK')}` (QUICK shares the same daily platform quota; zero-quota only in Labs)",
        f"- **DB Pool**: `{c['total_sims']}` sims | `{c['zero_fail']}` FULL ZERO-FAIL | "
        f"`{c['tier_a']}` Tier A (PC<{g['pc_ceiling']:.2f}) | `{c['tier_b_pending_pc']}` Tier B (pending PC) | "
        f"`{c['quick_candidates']}` Quick Candidates (`{c['quick_simulated']}` Quick Sim) | "
        f"`{c['banned_fields_90d']}` banned fields (90d)",
        "",
        "## Hard Guardrails (Enforced by expression_gate)",
        f"- `batch_size`: `{g['batch_policy']}` | `max_total_operators`: `{g['max_total_operators']}` | "
        f"`max_distinct_operators`: `{g['max_distinct_operators']}`",
        f"- `max_group_backfill`: `{g['max_group_backfill']}` | `max_expression_chars`: `{g['max_expression_chars']}` | "
        f"`forbid_stacked_weapons`: `{g['forbid_stacked_weapons']}` | `forbid_bare_vector`: `{g['forbid_bare_vector']}`",
        "",
    ]

    if brief["top_tier_a"]:
        lines.append(f"## Top Tier A (Verified PC < {g['pc_ceiling']:.2f})")
        lines.append("| Alpha ID | Dataset | Sharpe | Fitness | Margin(bps) | ProdCorr |")
        lines.append("| :--- | :--- | :---: | :---: | :---: | :---: |")
        for r in brief["top_tier_a"]:
            lines.append(
                f"| `{r['alpha_id']}` | `{r['dataset_id']}` | {r['sharpe']:.2f} | "
                f"{r['fitness']:.2f} | {r['margin_bps']:.1f} | {r['prod_corr']:.4f} |"
            )
        lines.append("")

    if brief["top_tier_b"]:
        lines.append("## Top Tier B (Pending PC)")
        lines.append("| Alpha ID | Dataset | Sharpe | Fitness | Margin(bps) |")
        lines.append("| :--- | :--- | :---: | :---: | :---: |")
        for r in brief["top_tier_b"]:
            lines.append(
                f"| `{r['alpha_id']}` | `{r['dataset_id']}` | {r['sharpe']:.2f} | "
                f"{r['fitness']:.2f} | {r['margin_bps']:.1f} |"
            )
        lines.append("")

    if brief.get("cache_coverage"):
        cov_str = ", ".join(
            f"`{x['region']}/D{x['delay']}`({x['datasets']}ds/{x['fields']}f)"
            for x in brief["cache_coverage"]
        )
        lines.extend(["## Local Cache Coverage (All Regions/Delays)", cov_str, ""])

    if brief.get("dataset"):
        ds_name = brief["dataset"]
        df_list = brief.get("dataset_fields") or []
        lines.append(f"## Local Cached Fields: `{ds_name}` ({len(df_list)} shown)")
        if df_list:
            lines.append("| Field ID | Type | Cov | Description |")
            lines.append("| :--- | :---: | :---: | :--- |")
            for f in df_list:
                cov_s = f"{f['coverage']:.2f}" if f["coverage"] is not None else "-"
                lines.append(f"| `{f['field_id']}` | {f['field_type']} | {cov_s} | {f['description']} |")
        else:
            lines.append("_No cached fields found locally; run `sync-fields` first._")
        lines.append("")

    if brief["cached_datasets"]:
        ds_str = ", ".join(f"`{d['dataset_id']}`({d['field_count']})" for d in brief["cached_datasets"])
        lines.extend(["## Cached Datasets", ds_str, ""])

    lines.append("## Standard Commands")
    for name, cmd in brief["commands"].items():
        lines.append(f"- **{name}**: `{cmd}`")
    lines.append("")
    return "\n".join(lines)
