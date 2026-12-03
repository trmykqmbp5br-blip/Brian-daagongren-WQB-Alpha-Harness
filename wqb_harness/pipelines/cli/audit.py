"""T21: CLI handlers - audit."""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from wqb_harness.core.ast_corrector import extract_identifiers, repair_expression
from wqb_harness.core.config import (DEFAULT_DATA_DIR, DEFAULT_REPORTS_DIR, PACKAGE_ROOT, get_region_config, load_settings, load_enhancement_templates)
from wqb_harness.core.gates import (build_rank_sign_pair_batch, build_rank_sign_single_batch, check_dataset_health, check_prod_corr_eligibility, check_step1_funnel, evaluate_ra_checks)
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.kb_sync import KBSyncManager
from wqb_harness.core.llm_client import create_llm_client
from wqb_harness.core.local_corr import compute_local_self_corr
from wqb_harness.core.models import AlphaCandidate, SimResult, SimSettings
from wqb_harness.core.prompts import BareSignalBatchResponse, FinalAuditBatchResponse, FinalReviewResponse
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.core.task_exchange import TaskExchange, TaskResultValidationError
from wqb_harness.core.wqb_adapter import WQBAdapter, _basic_extract_fields
from wqb_harness.pipelines.enhancer import SimBudgetTracker, TieredEnhancerPipeline
from wqb_harness.pipelines.final_auditor import FinalAuditorPipeline
from wqb_harness.pipelines.seed_generator import SeedGeneratorPipeline

logger = logging.getLogger(__name__)
from wqb_harness.pipelines.final_auditor import AuditedCandidate, AuditReport, _row_to_sim_result
from wqb_harness.pipelines.enhancer import _settings_signature
from wqb_harness.core.llm_client import MockLLMClient
from wqb_harness.core.local_corr import compute_local_self_corr_stats, compute_portfolio_marginal_sharpe
from wqb_harness.core.gates import evaluate_complexity_and_recent_decay, evaluate_rank_sign_test, is_dead_or_invalid_alpha
from .common import _safe_extract_fields, _resolve_db_path, _init_adapter_and_storage, _resolve_operator_whitelist

def handle_prepare_audit(
    args: argparse.Namespace,
    cfg: dict[str, Any],
    exchange: TaskExchange,
) -> Path | None:
    budget = SimBudgetTracker(int(args.max_sims))
    adapter, storage = _init_adapter_and_storage(args, cfg, require_auth=True, sync_region=args.region)

    region_upper = args.region.upper()
    dataset_id = args.dataset
    region_cfg = get_region_config(cfg, region_upper)
    corr_cfg = cfg.get("correlation", {})
    anti_cfg = cfg.get("anti_overfit_and_dedup", {})
    funnel_cfg = cfg.get("funnel_gates", {})

    min_sharpe = float(funnel_cfg.get("step1_min_abs_sharpe", 1.0))
    margin_min_bps = float(region_cfg["margin_min_bps"])
    rolling_years = int(corr_cfg.get("pnl_rolling_years", 4))
    prod_corr_blue_flag = float(corr_cfg.get("prod_corr_blue_flag", 0.75))
    rs_min_ratio = float(anti_cfg.get("rank_sign_min_sharpe_ratio", 0.50))
    strict_names = set(cfg.get("ra_strict_check_names", []))

    rows = storage.fetch_alphas_by_tier(
        region=region_upper,
        dataset_id=dataset_id,
        exclude_tiers=[9],
        min_sharpe=min_sharpe,
        min_margin_bps=margin_min_bps,
        max_fail_ra=0,
        unaudited_only=True,
    )
    rows = [r for r in rows if r.get("alpha_id")]

    os_pnls = storage.get_os_pnls(region_upper)
    ppa_pnls = storage.get_ppa_pnls(region_upper) if hasattr(storage, "get_ppa_pnls") else {}
    min_dsr = float(cfg.get("overfit", {}).get("min_dsr", 0.90))
    enforce_dsr = bool(cfg.get("overfit", {}).get("enforce_dsr_gate", False))
    tiers = storage.get_submitted_field_tiers(region_upper)
    seen_or_heavy = set(tiers["seen_fields"].keys()) | set(tiers["heavy_fields"].keys())

    pnl_cache: dict[str, dict[str, float]] = {}
    stage4_1: list[tuple[AuditedCandidate, SimResult]] = []
    rejected_items: list[AuditedCandidate] = []

    # Stage 4.1: Local SelfCorr + Strict RA + seen-field 0.40/0.60 gate
    for row in rows:
        sim = _row_to_sim_result(row, pnl_cache)
        aid = str(row["alpha_id"])
        used_fields = _safe_extract_fields(sim.expression)
        uses_seen = bool(used_fields & seen_or_heavy)

        if sim.pnl_series is None:
            try:
                fetched = adapter.get_alpha_pnl(aid)
                if fetched:
                    sim.pnl_series = fetched
                    pnl_cache[aid] = fetched
            except Exception as exc:
                logger.warning("[prepare-audit] Failed to fetch PnL for %s: %s", aid, exc)

        sc_stats = compute_local_self_corr_stats(
            sim.pnl_series or {},
            os_pnls,
            rolling_years=rolling_years,
            pnl_is_cumulative=True,
        )
        local_sc = float(sc_stats["max_corr"])
        min_sc = float(sc_stats["min_corr"])
        mirror_warn = min_sc <= -0.75

        port_cmp = compute_portfolio_marginal_sharpe(
            sim.pnl_series or {},
            os_pnls,
            rolling_years=rolling_years,
            pnl_is_cumulative=True,
        )
        port_delta = port_cmp.get("delta_portfolio_sharpe")
        comp_diag = evaluate_complexity_and_recent_decay(
            sim.expression,
            yearly_stats=sim.yearly_stats,
            turnover=sim.turnover,
            overall_sharpe=sim.sharpe,
            cfg=cfg,
        )

        eligible, reasons = check_prod_corr_eligibility(
            sim,
            local_sc,
            region_upper,
            cfg,
            uses_seen_field=uses_seen,
        )
        if comp_diag["blocking_issues"]:
            eligible = False
            reasons = list(reasons) + list(comp_diag["blocking_issues"])
        is_dead, dead_reason = is_dead_or_invalid_alpha(sim, cfg)
        if is_dead:
            eligible = False
            reasons = list(reasons) + [dead_reason]
        if str(row.get("slot_type") or "").upper() == "PPA" and ppa_pnls and sim.pnl_series:
            ppac_stats = compute_local_self_corr_stats(
                sim.pnl_series, ppa_pnls, rolling_years=rolling_years, pnl_is_cumulative=True
            )
            if float(ppac_stats["max_corr"]) > 0.50:
                eligible = False
                reasons = list(reasons) + [f"Local PPAC {ppac_stats['max_corr']:.4f} > 0.50"]
        dsr_val = row.get("dsr")
        if dsr_val is not None and len(rows) >= 12 and float(dsr_val) < min_dsr:
            msg_dsr = f"LOW_DSR ({float(dsr_val):.3f} < {min_dsr:.2f})"
            if enforce_dsr:
                eligible = False
                reasons = list(reasons) + [msg_dsr]
            else:
                comp_diag["warnings"] = list(comp_diag["warnings"]) + [msg_dsr]
        item = AuditedCandidate(
            alpha_id=aid,
            expression=sim.expression,
            tier=int(row.get("tier", 0)),
            sharpe=sim.sharpe,
            fitness=sim.fitness,
            turnover=sim.turnover,
            margin_bps=sim.margin_bps,
            self_corr=local_sc,
            min_self_corr=min_sc,
            mirror_warning=mirror_warn,
            uses_seen_field=uses_seen,
            portfolio_delta_sharpe=float(port_delta) if port_delta is not None else None,
            recent_2y_decay=bool(comp_diag["recent_2y_decay"]),
            diagnostic_warnings=list(comp_diag["warnings"]),
            status=str(row.get("status", "SIMULATED")),
            yearly_stats=list(sim.yearly_stats or []),
        )
        if not eligible:
            item.status = "REJECTED"
            item.rejection_reasons.extend(reasons)
            storage.update_alpha_audit_result(alpha_id=aid, status="REJECTED", self_corr=local_sc)
            rejected_items.append(item)
        else:
            storage.update_alpha_audit_result(alpha_id=aid, self_corr=local_sc)
            stage4_1.append((item, sim))

    # Stage 4.2: Paired & single Rank/Sign (tier=9, never re-running original)
    grouped: dict[tuple[Any, ...], list[tuple[AuditedCandidate, SimResult]]] = defaultdict(list)
    for entry in stage4_1:
        grouped[_settings_signature(entry[1].settings)].append(entry)

    stage4_2: list[tuple[AuditedCandidate, SimResult]] = []

    def _save_tier9(sim_obj: SimResult, parent_id: str) -> None:
        fail_cnt, _, _ = evaluate_ra_checks(sim_obj.checks, strict_names)
        storage.record_sim_result(
            sim_obj,
            dataset_id=dataset_id,
            parent_alpha_id=parent_id,
            fail_ra_count=fail_cnt,
            status="ERROR" if sim_obj.raw_error else "SIMULATED",
            tier=9,
        )

    def _eval_rs(entry: tuple[AuditedCandidate, SimResult], r_res: SimResult, s_res: SimResult) -> None:
        item, sim = entry
        orig_sh = float(sim.sharpe or 0.0)
        item.rank_sharpe = r_res.sharpe
        item.sign_sharpe = s_res.sharpe
        if r_res.sharpe is None or s_res.sharpe is None or orig_sh <= 0:
            ratio, ok = 0.0, False
        else:
            ratio = min(float(r_res.sharpe), float(s_res.sharpe)) / orig_sh
            ok = evaluate_rank_sign_test(orig_sh, float(r_res.sharpe), float(s_res.sharpe), min_ratio=rs_min_ratio)
        item.rank_sign_ratio = round(ratio, 4)
        if ok:
            storage.update_alpha_audit_result(alpha_id=item.alpha_id, rank_sign_ratio=item.rank_sign_ratio)
            stage4_2.append(entry)
        else:
            item.status = "REJECTED"
            item.rejection_reasons.append(f"Rank/Sign failed (ratio={ratio:.2f} < {rs_min_ratio:.2f})")
            storage.update_alpha_audit_result(
                alpha_id=item.alpha_id, status="REJECTED", rank_sign_ratio=item.rank_sign_ratio
            )
            rejected_items.append(item)

    for entries in grouped.values():
        idx = 0
        while idx + 2 <= len(entries):
            if not budget.can_spend(4):
                break
            e_a, e_b = entries[idx], entries[idx + 1]
            idx += 2
            batch = build_rank_sign_pair_batch(e_a[0].expression, e_b[0].expression)
            budget.spend(4)
            res4 = adapter.submit_multi_simulation(batch, e_a[1].settings, fetch_pnl=False, fetch_yearly_stats=False)
            _save_tier9(res4[0], e_a[0].alpha_id)
            _save_tier9(res4[1], e_a[0].alpha_id)
            _save_tier9(res4[2], e_b[0].alpha_id)
            _save_tier9(res4[3], e_b[0].alpha_id)
            _eval_rs(e_a, res4[0], res4[1])
            _eval_rs(e_b, res4[2], res4[3])
        if idx < len(entries) and budget.can_spend(4):
            e_c = entries[idx]
            batch = build_rank_sign_single_batch(e_c[0].expression)
            budget.spend(4)
            res4 = adapter.submit_multi_simulation(batch, e_c[1].settings, fetch_pnl=False, fetch_yearly_stats=False)
            for v in res4:
                _save_tier9(v, e_c[0].alpha_id)
            _eval_rs(e_c, res4[0], res4[1])

    # Stage 4.3: ProdCorr (protected by 300s cross-process lock)
    stage4_3: list[tuple[AuditedCandidate, SimResult]] = []
    for entry in stage4_2:
        item, _sim = entry
        if not args.skip_prod_corr and not args.dry_run:
            pc = float(adapter.check_prod_correlation(item.alpha_id))
            item.prod_corr = pc
            if pc > prod_corr_blue_flag:
                item.status = "REJECTED"
                item.rejection_reasons.append(f"ProdCorr {pc:.4f} > {prod_corr_blue_flag:.2f}")
                storage.update_alpha_audit_result(alpha_id=item.alpha_id, status="REJECTED", prod_corr=pc)
                rejected_items.append(item)
                continue
            storage.update_alpha_audit_result(alpha_id=item.alpha_id, prod_corr=pc)
        stage4_3.append(entry)

    if not stage4_3:
        logger.info("[prepare-audit] 0 candidates passed Stages 4.1-4.3 (loaded=%d).", len(rows))
        return None

    # Resolve field descriptions once
    field_desc_map: dict[str, str] = {}
    sample_sim = stage4_3[0][1]
    try:
        for f in adapter.get_datafields(
            region_upper, sample_sim.settings.delay, sample_sim.settings.universe, dataset_id
        ):
            fid = str(f.get("id", "")).strip()
            desc = str(f.get("description", "") or "").strip()
            if fid and desc:
                field_desc_map[fid] = desc
    except Exception:
        pass

    candidates_payload: list[dict[str, Any]] = []
    for item, _sim in stage4_3:
        used_fields = sorted(_safe_extract_fields(item.expression))
        # Pre-compute the lossless compression ablation so Station 3 can flag redundant
        # operators / non-load-bearing fields without spending extra simulations.
        ablation_hint: dict[str, Any] = {}
        try:
            from wqb_harness.core.op_compressor import compress_expression

            cr = compress_expression(item.expression, delay=int(_sim.settings.delay))
            ablation_hint = {
                "unique_ops": int(cr.before.genius_distinct_ops),
                "total_calls": int(cr.before.total_calls),
                "non_group_fields": int(cr.before.field_count),
                "ppa_forced_route": bool(cr.before.ppa_forced_route),
                "lossless_compressed": cr.compressed if cr.changed else None,
                "applied_rules": list(cr.applied_rules),
            }
        except Exception:
            ablation_hint = {}
        candidates_payload.append(
            {
                "alpha_id": item.alpha_id,
                "expression": item.expression,
                "tier": item.tier,
                "fields": [{"id": fid, "description": field_desc_map.get(fid, fid)} for fid in used_fields],
                "metrics": {
                    "sharpe": item.sharpe,
                    "fitness": item.fitness,
                    "turnover": item.turnover,
                    "margin_bps": item.margin_bps,
                    "self_corr": item.self_corr,
                    "min_self_corr": item.min_self_corr,
                    "mirror_warning": item.mirror_warning,
                    "uses_seen_field": item.uses_seen_field,
                    "rank_sharpe": item.rank_sharpe,
                    "sign_sharpe": item.sign_sharpe,
                    "rank_sign_ratio": item.rank_sign_ratio,
                    "prod_corr": item.prod_corr,
                },
                "yearly_stats": item.yearly_stats,
                "ablation_hint": ablation_hint,
            }
        )

    env = exchange.create_envelope(
        task_type="final_audit",
        context={
            "region": region_upper,
            "dataset_id": dataset_id,
            "candidates_loaded": len(rows),
            "passed_stage4_1_local": len(stage4_1),
            "passed_stage4_2_rank_sign": len(stage4_2),
            "passed_stage4_3_prod_corr": len(stage4_3),
            "sims_spent": budget.spent,
            "rejected_items": [it.model_dump() for it in rejected_items],
            # Station 3 must run the pre-submit redundancy ablation against the rule
            # layer (expression hygiene, Genius counting, AQP description rules).
            "kb_pyramid": KBStore(config=cfg).build_pyramid_context(
                region=region_upper,
                delay=int(getattr(args, "delay", 1) or 1),
                category=dataset_id,
                slot_type="RA",
                query_hint="final_audit",
            ),
        },
        instructions=[
            "Conduct a skeptical two-sided economic audit for EVERY candidate in payload.candidates.",
            "Guard against post-hoc rationalization: provide >= 2 concrete counter_arguments_and_risks per alpha.",
            "Set verdict to RECOMMEND, CAUTION, or REJECT. Keep platform_description concise English <= 300 chars.",
            "Review payload.candidates[*].ablation_hint before signing off: flag any redundant "
            "operators or non-load-bearing fields in counter_arguments_and_risks, and set "
            "verdict=CAUTION if lossless_compressed simplifies the expression.",
            "Return strict JSON matching output_schema.",
        ],
        payload={"candidates": candidates_payload},
        response_model=FinalAuditBatchResponse,
    )
    dry_flag = "--dry-run" if args.dry_run else ""
    task_path = exchange.write_task(env, extra_ingest_flags=dry_flag)
    logger.info(
        "[prepare-audit] Exported %d hard-gate survivor(s) to %s (sims_spent=%d)",
        len(stage4_3),
        task_path,
        budget.spent,
    )
    return task_path


def handle_ingest_audit(
    args: argparse.Namespace,
    cfg: dict[str, Any],
    exchange: TaskExchange,
    reports_dir: Path,
) -> AuditReport:
    result_path = Path(args.result)
    task_path = Path(args.task) if getattr(args, "task", None) else exchange.find_matching_task_path(result_path)
    if task_path is None or not task_path.is_file():
        raise TaskResultValidationError(
            f"Could not locate matching audit_task_*.json for result {result_path}. Pass --task explicitly."
        )

    envelope = exchange.load_envelope(task_path)
    parsed = exchange.load_and_validate_result(result_path, FinalAuditBatchResponse)
    ctx = envelope.context
    region_upper = str(ctx["region"]).upper()
    dataset_id = str(ctx["dataset_id"])

    adapter, storage = _init_adapter_and_storage(args, cfg, require_auth=not args.dry_run)
    prod_corr_blue_flag = float(cfg.get("correlation", {}).get("prod_corr_blue_flag", 0.75))

    cand_meta_by_id = {c["alpha_id"]: c for c in envelope.payload.get("candidates", [])}
    review_by_id = {entry.alpha_id: entry.review for entry in parsed.reviews}

    all_items: list[AuditedCandidate] = [
        AuditedCandidate.model_validate(raw) for raw in ctx.get("rejected_items", [])
    ]
    marked_blue_count = 0
    reviewed_count = 0

    for aid, meta in cand_meta_by_id.items():
        m = meta.get("metrics", {})
        item = AuditedCandidate(
            alpha_id=aid,
            expression=meta["expression"],
            tier=int(meta.get("tier", 0)),
            sharpe=m.get("sharpe"),
            fitness=m.get("fitness"),
            turnover=m.get("turnover"),
            margin_bps=m.get("margin_bps"),
            self_corr=m.get("self_corr"),
            min_self_corr=m.get("min_self_corr"),
            mirror_warning=bool(m.get("mirror_warning", False)),
            uses_seen_field=bool(m.get("uses_seen_field", False)),
            rank_sharpe=m.get("rank_sharpe"),
            sign_sharpe=m.get("sign_sharpe"),
            rank_sign_ratio=m.get("rank_sign_ratio"),
            prod_corr=m.get("prod_corr"),
            yearly_stats=list(meta.get("yearly_stats") or []),
        )
        review = review_by_id.get(aid)
        if review is not None:
            item.review = review
            reviewed_count += 1
            review_json_str = review.model_dump_json()
            if review.verdict == "REJECT":
                item.status = "REJECTED"
                item.rejection_reasons.append("AI two-sided review verdict: REJECT")
                storage.update_alpha_audit_result(
                    alpha_id=aid, status="REJECTED", review_json=review_json_str
                )
            else:
                # T12 / Redline #7: never auto-mark blue; human approves via review page.
                item.status = "PENDING_REVIEW"
                storage.update_alpha_audit_result(
                    alpha_id=aid, status="PENDING_REVIEW", review_json=review_json_str
                )
        all_items.append(item)

    report = AuditReport(
        region=region_upper,
        dataset_id=dataset_id,
        candidates_loaded=int(ctx.get("candidates_loaded", len(all_items))),
        passed_stage4_1_local=int(ctx.get("passed_stage4_1_local", 0)),
        passed_stage4_2_rank_sign=int(ctx.get("passed_stage4_2_rank_sign", 0)),
        passed_stage4_3_prod_corr=int(ctx.get("passed_stage4_3_prod_corr", 0)),
        reviewed_by_ai=reviewed_count,
        marked_blue_count=marked_blue_count,
        rejected_count=sum(1 for it in all_items if it.status == "REJECTED"),
        sims_spent=int(ctx.get("sims_spent", 0)),
        items=all_items,
    )

    # Reuse FinalAuditorPipeline's report exporter (never calls LLM or submit_alpha)
    exporter = FinalAuditorPipeline(
        adapter, storage, MockLLMClient(config=cfg), config=cfg, reports_dir=reports_dir
    )
    md_path, csv_path = exporter._export_reports(report)
    report.markdown_report_path = str(md_path)
    report.csv_report_path = str(csv_path)

    exchange.archive_task_pair(task_path, result_path)
    logger.info(
        "[ingest-audit] Reviewed=%d Blue=%d Rejected=%d | MD=%s | CSV=%s",
        report.reviewed_by_ai,
        report.marked_blue_count,
        report.rejected_count,
        report.markdown_report_path,
        report.csv_report_path,
    )
    return report

