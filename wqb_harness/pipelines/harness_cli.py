"""Task 2: Zero-Key Unified Harness CLI (Inversion of Control Entrypoint).

Drives the full Phase 2.5 & Phase 3 workflow without any external LLM API keys:
  - status
  - prepare-seeds / ingest-seeds
  - enhance
  - prepare-optimize / ingest-optimize
  - prepare-distill / ingest-distill
  - prepare-audit / ingest-audit
  - kb-sync / kb-query / kb-prepare-clean / kb-ingest-clean
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Sequence

from wqb_harness.core.ast_corrector import (
    expand_vector_fields,
    extract_identifiers,
    load_operator_whitelist,
    repair_and_validate,
)
from wqb_harness.core.config import (
    DEFAULT_DATA_DIR,
    DEFAULT_REPORTS_DIR,
    PACKAGE_ROOT,
    get_region_config,
    load_settings,
)
from wqb_harness.core.gates import (
    build_rank_sign_pair_batch,
    build_rank_sign_single_batch,
    check_prod_corr_eligibility,
    evaluate_complexity_and_recent_decay,
    evaluate_ra_checks,
    evaluate_rank_sign_test,
)
from wqb_harness.core.llm_client import MockLLMClient
from wqb_harness.core.local_corr import (
    compute_local_self_corr_stats,
    compute_portfolio_marginal_sharpe,
)
from wqb_harness.core.models import SimResult
from wqb_harness.core.prompts import (
    BareSignalBatchResponse,
    FinalAuditBatchResponse,
    sanitize_fields_for_prompt,
)
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange, TaskResultValidationError
from wqb_harness.core.wqb_adapter import WQBAdapter, _basic_extract_fields
from wqb_harness.pipelines.enhancer import (
    SimBudgetTracker,
    TieredEnhancerPipeline,
    _row_to_sim_result,
    _settings_signature,
)
from wqb_harness.pipelines.final_auditor import AuditedCandidate, AuditReport, FinalAuditorPipeline
from wqb_harness.pipelines.run_phase2 import DryRunWQBAdapter, _configure_logging
from wqb_harness.pipelines.seed_generator import SeedGenSummary, _bucket_fields

logger = logging.getLogger("wqb_harness.harness_cli")


def _safe_extract_fields(expr: str) -> set[str]:
    try:
        _, fields = extract_identifiers(expr)
        return fields
    except Exception:
        return _basic_extract_fields(expr)


def _resolve_db_path(args: argparse.Namespace) -> Path:
    if getattr(args, "db_path", None):
        return Path(args.db_path)
    if getattr(args, "dry_run", False):
        return DEFAULT_DATA_DIR / "wqb_dry_run_state.db"
    return DEFAULT_DATA_DIR / "wqb_state.db"


def _init_adapter_and_storage(
    args: argparse.Namespace,
    cfg: dict[str, Any],
    *,
    require_auth: bool = False,
    sync_region: str | None = None,
) -> tuple[WQBAdapter, StorageManager]:
    db_path = _resolve_db_path(args)
    storage = StorageManager(db_path=db_path, config=cfg)

    if getattr(args, "dry_run", False):
        adapter: WQBAdapter = DryRunWQBAdapter(data_dir=db_path.parent, config=cfg)
        adapter.attach_storage(storage)
        return adapter, storage

    adapter = WQBAdapter(config=cfg, storage=storage)
    if require_auth:
        adapter.authenticate(allow_interactive_persona=bool(getattr(args, "allow_interactive_persona", False)))
        if sync_region:
            stale_days = int(cfg.get("phase2", {}).get("os_pnl_stale_days", 7))
            refreshed = adapter.sync_os_alphas(
                sync_region,
                storage,
                stale_days=stale_days,
                field_extractor=_safe_extract_fields,
            )
            logger.info("[Bootstrap] Synced OS alphas for %s (refreshed=%d)", sync_region.upper(), refreshed)
    return adapter, storage


def _resolve_operator_whitelist(cfg: dict[str, Any], adapter: WQBAdapter) -> set[str]:
    ast_cfg = cfg.get("ast_and_vector", {})
    basic_ops = set(ast_cfg.get("bare_signal_basic_ops", []))
    vec_ops = set(ast_cfg.get("default_vec_ops", []))
    registry_path = getattr(adapter, "operators_cache_path", DEFAULT_DATA_DIR / "operators_registry.json")
    registry_ops = load_operator_whitelist(registry_path)
    if registry_ops:
        return registry_ops | vec_ops
    return basic_ops | vec_ops


# ----------------------------------------------------------------------
# Subcommand Handlers
# ----------------------------------------------------------------------


def handle_status(
    args: argparse.Namespace,
    cfg: dict[str, Any],
    exchange: TaskExchange,
) -> dict[str, Any]:
    storage = StorageManager(db_path=_resolve_db_path(args), config=cfg)
    region = args.region.upper()
    dataset_id = getattr(args, "dataset", None)

    os_count = len(storage.get_os_alpha_ids(region))
    pending_seeds = storage.fetch_pending_seeds(region=region, dataset_id=dataset_id)

    with storage._connect() as conn:
        if dataset_id:
            tier_rows = conn.execute(
                "SELECT tier, status, COUNT(*) AS cnt FROM alphas_record "
                "WHERE region = ? AND dataset_id = ? GROUP BY tier, status ORDER BY tier, status",
                (region, dataset_id),
            ).fetchall()
        else:
            tier_rows = conn.execute(
                "SELECT tier, status, COUNT(*) AS cnt FROM alphas_record "
                "WHERE region = ? GROUP BY tier, status ORDER BY tier, status",
                (region,),
            ).fetchall()

    tier_summary: dict[str, dict[str, int]] = defaultdict(dict)
    for row in tier_rows:
        tier_summary[f"tier{row['tier']}"][str(row["status"])] = int(row["cnt"])

    # Symptom breakdown for stuck high-potential parents (optional Phase 3 module)
    symptom_counts: dict[str, int] = {}
    try:
        from wqb_harness.pipelines.symptom_optimizer import diagnose_alpha_symptoms

        min_parent_sharpe = float(cfg.get("symptom_optimizer", {}).get("min_parent_sharpe", 0.80))
        region_cfg = get_region_config(cfg, region)
        stuck_rows = storage.fetch_alphas_by_tier(
            region=region,
            dataset_id=dataset_id,
            exclude_tiers=[9],
            min_sharpe=min_parent_sharpe,
            unaudited_only=True,
        )
        counter: Counter[str] = Counter()
        for row in stuck_rows:
            syms = diagnose_alpha_symptoms(row, region_cfg, cfg)
            if syms:
                counter[syms[0]] += 1
        symptom_counts = dict(counter)
    except ImportError:
        pass

    # KB Layer 1 counts (optional Task 3 module)
    kb_summary: dict[str, int] = {"layer1_prescriptions": 0, "layer1_blockers": 0}
    try:
        from wqb_harness.core.kb_store import KBStore

        kb = KBStore(config=cfg, kb_dir=getattr(args, "kb_dir", None))
        kb_summary = kb.get_stats(region=region)
    except ImportError:
        pass

    pending_tasks = [str(p) for p in exchange.list_pending_tasks()]
    result = {
        "region": region,
        "dataset": dataset_id or "ALL",
        "dry_run": bool(args.dry_run),
        "os_alphas_cached": os_count,
        "pending_seeds": len(pending_seeds),
        "alphas_by_tier": dict(tier_summary),
        "stuck_parents_by_symptom": symptom_counts,
        "kb_stats": kb_summary,
        "pending_tasks": pending_tasks,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def handle_prepare_seeds(
    args: argparse.Namespace,
    cfg: dict[str, Any],
    exchange: TaskExchange,
) -> list[Path]:
    adapter, storage = _init_adapter_and_storage(args, cfg, require_auth=True, sync_region=args.region)
    region_upper = args.region.upper()
    universe_upper = args.universe.upper()
    dataset_id = args.dataset
    category = args.category or dataset_id

    phase2_cfg = cfg.get("phase2", {})
    ast_cfg = cfg.get("ast_and_vector", {})
    min_coverage = float(phase2_cfg.get("field_min_coverage", 0.50))
    field_batch_size = int(phase2_cfg.get("field_batch_size", 50))
    max_heavy_ratio = float(phase2_cfg.get("max_heavy_fields_ratio", 0.20))
    target_signals = int(phase2_cfg.get("signals_per_field_batch", 30))
    basic_ops = list(ast_cfg.get("bare_signal_basic_ops", []))

    all_fields = adapter.get_datafields(region_upper, int(args.delay), universe_upper, dataset_id)
    tiers = storage.get_submitted_field_tiers(region_upper)
    banned_90d: set[str] = set(tiers["banned_90d"])
    heavy_ids: set[str] = set(tiers["heavy_fields"].keys())

    eligible: list[dict[str, Any]] = []
    for f in all_fields:
        fid = str(f.get("id", "")).strip()
        if not fid or fid in banned_90d:
            continue
        desc = str(f.get("description", "") or "").strip()
        if not desc:
            continue
        cov = f.get("coverage")
        if cov is not None:
            try:
                if float(cov) < min_coverage:
                    continue
            except (TypeError, ValueError):
                pass
        eligible.append(f)

    batches = _bucket_fields(
        eligible,
        heavy_ids,
        batch_size=field_batch_size,
        max_heavy_ratio=max_heavy_ratio,
    )
    if args.max_field_batches is not None:
        batches = batches[: int(args.max_field_batches)]

    written_paths: list[Path] = []
    instructions = [
        "Design simple, pure bare-signal FastExpr hypotheses (prefer 1-2 core fields + basic arithmetic/ts ops).",
        "Cover diverse economic mechanisms (profitability, efficiency, leverage, growth, quality, accruals).",
        "Use ONLY the provided allowed_basic_operators and provided field IDs.",
        "Return strict JSON matching output_schema.",
    ]
    dry_flag = "--dry-run" if args.dry_run else ""

    for idx, raw_batch in enumerate(batches, start=1):
        clean_fields = sanitize_fields_for_prompt(raw_batch)
        if not clean_fields:
            continue
        env = exchange.create_envelope(
            task_type="seed_generation",
            context={
                "region": region_upper,
                "delay": int(args.delay),
                "universe": universe_upper,
                "dataset_id": dataset_id,
                "category": category,
                "batch_index": idx,
                "total_batches": len(batches),
            },
            instructions=instructions,
            payload={
                "dataset_id": dataset_id,
                "target_signal_count": target_signals,
                "allowed_basic_operators": basic_ops,
                "fields": clean_fields,
            },
            response_model=BareSignalBatchResponse,
        )
        task_path = exchange.write_task(env, extra_ingest_flags=dry_flag)
        written_paths.append(task_path)

    logger.info(
        "[prepare-seeds] Fetched %d fields -> %d eligible -> wrote %d task file(s)",
        len(all_fields),
        len(eligible),
        len(written_paths),
    )
    return written_paths


def handle_ingest_seeds(
    args: argparse.Namespace,
    cfg: dict[str, Any],
    exchange: TaskExchange,
) -> SeedGenSummary:
    result_path = Path(args.result)
    task_path = Path(args.task) if getattr(args, "task", None) else exchange.find_matching_task_path(result_path)
    if task_path is None or not task_path.is_file():
        raise TaskResultValidationError(
            f"Could not locate matching seed_task_*.json for result {result_path}. Pass --task explicitly."
        )

    envelope = exchange.load_envelope(task_path)
    parsed = exchange.load_and_validate_result(result_path, BareSignalBatchResponse)

    ctx = envelope.context
    region_upper = str(ctx["region"]).upper()
    delay = int(ctx["delay"])
    universe_upper = str(ctx["universe"]).upper()
    dataset_id = str(ctx["dataset_id"])
    category = str(ctx.get("category") or dataset_id)

    adapter, storage = _init_adapter_and_storage(args, cfg, require_auth=not args.dry_run)
    all_fields = adapter.get_datafields(region_upper, delay, universe_upper, dataset_id)
    all_field_ids = {str(f.get("id", "")).strip() for f in all_fields if f.get("id")}
    vector_fields = {
        str(f.get("id", "")).strip()
        for f in all_fields
        if str(f.get("type", "")).upper() == "VECTOR"
    }

    tiers = storage.get_submitted_field_tiers(region_upper)
    heavy_ids = set(tiers["heavy_fields"].keys())
    ast_cfg = cfg.get("ast_and_vector", {})
    default_vec_ops = list(ast_cfg.get("default_vec_ops", ["vec_avg", "vec_sum", "vec_stddev"]))
    max_vec = int(ast_cfg.get("max_vec_expansions_per_seed", 3))
    vec_ops_capped = default_vec_ops[:max_vec]
    op_whitelist = _resolve_operator_whitelist(cfg, adapter)

    seen_expressions = storage.get_existing_seed_expressions(
        region=region_upper,
        delay=delay,
        universe=universe_upper,
        dataset_id=dataset_id,
    )

    summary = SeedGenSummary(
        region=region_upper,
        delay=delay,
        universe=universe_upper,
        dataset_id=dataset_id,
        total_fields_fetched=len(all_fields),
        field_batches_processed=1,
        raw_signals_generated=len(parsed.signals),
    )

    def _bump(reason: str) -> None:
        summary.drop_reasons[reason] = summary.drop_reasons.get(reason, 0) + 1

    for item in parsed.signals:
        check = repair_and_validate(
            item.expression,
            allowed_operators=op_whitelist,
            allowed_fields=all_field_ids,
        )
        if check.repairs:
            summary.syntax_repaired_count += 1
        if not check.valid:
            summary.syntax_rejected_count += 1
            _bump("syntax_or_hallucination")
            continue

        repaired = check.repaired_expression
        expanded = expand_vector_fields(repaired, vector_fields=vector_fields, vec_ops=vec_ops_capped)
        if len(expanded) > 1 or (expanded and expanded[0] != repaired):
            summary.vec_expanded_count += len(expanded)

        for scalar_expr in expanded:
            try:
                _, used_fields = extract_identifiers(scalar_expr)
            except SyntaxError:
                summary.syntax_rejected_count += 1
                _bump("post_expand_syntax_error")
                continue

            if not used_fields:
                summary.syntax_rejected_count += 1
                _bump("no_fields_used")
                continue

            field_check = storage.check_fields_allowed(used_fields, region_upper)
            if not field_check["allowed"]:
                summary.banned_90d_rejected_count += 1
                _bump("banned_90d")
                continue

            if used_fields.issubset(heavy_ids):
                summary.all_heavy_rejected_count += 1
                _bump("all_heavy_fields")
                continue

            norm_key = re.sub(r"\s+", "", scalar_expr)
            if norm_key in seen_expressions:
                summary.duplicate_skipped_count += 1
                _bump("duplicate_seed")
                continue

            seen_expressions.add(norm_key)
            sid = storage.insert_seed_signal(
                region=region_upper,
                delay=delay,
                universe=universe_upper,
                category=category,
                dataset_id=dataset_id,
                expression=scalar_expr,
                hypothesis=item.hypothesis,
                economic_mechanism=item.economic_mechanism,
                fields=sorted(used_fields),
                status="PENDING",
            )
            summary.inserted_seed_ids.append(sid)
            summary.inserted_seed_count += 1

    exchange.archive_task_pair(task_path, result_path)
    logger.info("[ingest-seeds] Summary: %s", summary.model_dump_json())
    return summary


def handle_enhance(args: argparse.Namespace, cfg: dict[str, Any]) -> Any:
    budget = SimBudgetTracker(int(args.max_sims))
    adapter, storage = _init_adapter_and_storage(args, cfg, require_auth=True, sync_region=args.region)
    enhancer = TieredEnhancerPipeline(adapter, storage, config=cfg)
    summary = enhancer.run(
        region=args.region,
        delay=int(args.delay),
        universe=args.universe,
        dataset_id=args.dataset,
        budget=budget,
        neutralization=args.neutralization,
        dry_run=bool(args.dry_run),
    )
    logger.info(
        "[enhance] spent=%d/%d remaining=%d tiers=%s promising=%d early_stopped=%s",
        summary.sims_spent,
        budget.max_sims,
        summary.sims_remaining,
        summary.tiers_executed,
        summary.promising_count,
        summary.early_stopped,
    )
    return summary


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

    # Stage 4.2: Paired & single exact-4 Rank/Sign (tier=9, never re-running original)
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
        },
        instructions=[
            "Conduct a skeptical two-sided economic audit for EVERY candidate in payload.candidates.",
            "Guard against post-hoc rationalization: provide >= 2 concrete counter_arguments_and_risks per alpha.",
            "Set verdict to RECOMMEND, CAUTION, or REJECT. Keep platform_description concise English <= 300 chars.",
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
                can_blue = (not args.dry_run) and (
                    item.prod_corr is None or float(item.prod_corr) <= prod_corr_blue_flag
                )
                if can_blue:
                    adapter.mark_alpha_blue(aid, review.platform_description)
                    item.marked_blue = True
                    item.status = "BLUE"
                    marked_blue_count += 1
                    storage.update_alpha_audit_result(
                        alpha_id=aid, status="BLUE", review_json=review_json_str
                    )
                else:
                    item.status = "PROMISING"
                    storage.update_alpha_audit_result(alpha_id=aid, review_json=review_json_str)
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


# ----------------------------------------------------------------------
# Argument Parser & Main Dispatch
# ----------------------------------------------------------------------


def _build_parser(default_max_sims: int) -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", type=str, default=None, help="Path to settings.yaml")
    common.add_argument("--db-path", type=str, default=None, help="Override SQLite DB path")
    common.add_argument("--tasks-dir", type=str, default=None, help="Override workspace/tasks dir")
    common.add_argument("--reports-dir", type=str, default=None, help="Override reports dir")
    common.add_argument("--kb-dir", type=str, default=None, help="Override Layer 1 kb dir")
    common.add_argument("--dry-run", action="store_true", help="Offline dry-run (0 WQB quota, isolated DB)")
    common.add_argument("--replay", action="store_true", help="T19: replay mode from a copied production DB (implies --dry-run)")
    common.add_argument("--allow-interactive-persona", action="store_true")

    parser = argparse.ArgumentParser(
        prog="python -m wqb_harness.pipelines.harness_cli",
        description="WQB Alpha Harness — Zero-Key Unified File-Mailbox CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. status
    p_st = sub.add_parser("status", parents=[common], help="Inspect DB, KB, symptoms, and pending tasks")
    p_st.add_argument("--region", default="USA")
    p_st.add_argument("--dataset", default=None)

    # T06: rescore all alphas after OS portfolio changes
    p_rs = sub.add_parser("rescore", parents=[common], help="Recompute portfolio_score for existing alphas")
    p_rs.add_argument("--region", default="USA")
    p_rs.add_argument("--all", action="store_true", help="Rescore all regions")

    # T17: KB history
    p_kh = sub.add_parser("kb-history", parents=[common], help="List KB versions")
    p_kh.add_argument("--path", default=None)
    p_kr = sub.add_parser("kb-rollback", parents=[common], help="Rollback a KB file")
    p_kr.add_argument("--path", required=True)
    p_kr.add_argument("--rev", required=True)

    # T14: metrics
    p_mt = sub.add_parser("metrics", parents=[common], help="Funnel and ROI dashboard data")
    p_mt.add_argument("--days", type=int, default=30)
    p_mt.add_argument("--json", action="store_true")

    # T08: daemon / queue
    p_dm = sub.add_parser("daemon", parents=[common], help="Run the durable job daemon")
    p_dm.add_argument("--once", action="store_true", help="Run one planner tick + jobs then exit (tests)")
    sub.add_parser("daemon-stop", parents=[common], help="Create the daemon stop file")
    p_q = sub.add_parser("queue", parents=[common], help="List job queue")
    p_q.add_argument("--status", default=None)
    # 2. prepare-seeds / ingest-seeds
    p_ps = sub.add_parser("prepare-seeds", parents=[common], help="Export clean field batches for bare signals")
    p_ps.add_argument("--region", required=True)
    p_ps.add_argument("--delay", type=int, default=1)
    p_ps.add_argument("--universe", required=True)
    p_ps.add_argument("--dataset", required=True)
    p_ps.add_argument("--category", default="")
    p_ps.add_argument("--max-field-batches", type=int, default=None)

    p_is = sub.add_parser("ingest-seeds", parents=[common], help="Validate, clean, expand & store bare signals")
    p_is.add_argument("--result", required=True)
    p_is.add_argument("--task", default=None)

    # 3. enhance
    p_en = sub.add_parser("enhance", parents=[common], help="Run 0-LLM deterministic Tier 0/1/2/3 enhancement")
    p_en.add_argument("--region", required=True)
    p_en.add_argument("--delay", type=int, default=1)
    p_en.add_argument("--universe", required=True)
    p_en.add_argument("--dataset", required=True)
    p_en.add_argument("--max-sims", type=int, default=default_max_sims)
    p_en.add_argument("--neutralization", default=None)

    # 4. prepare-audit / ingest-audit
    p_pa = sub.add_parser("prepare-audit", parents=[common], help="Run hard gates & export audit task package")
    p_pa.add_argument("--region", required=True)
    p_pa.add_argument("--dataset", required=True)
    p_pa.add_argument("--max-sims", type=int, default=8)
    p_pa.add_argument("--skip-prod-corr", action="store_true")

    p_ia = sub.add_parser("ingest-audit", parents=[common], help="Validate AI debate, set PENDING_REVIEW & export reports")
    p_ia.add_argument("--result", required=True)
    p_ia.add_argument("--task", default=None)

    # 5. KB commands (wired in Task 3 + Phase C)
    p_ks = sub.add_parser("kb-sync", parents=[common], help="Sync wqb_cli or import local corpus into Layer 2 FTS5")
    p_ks.add_argument("--source-dir", default=None, help="Local directory of .sqlite/.json/.md corpus files")
    p_ks.add_argument("--auto-clean", action="store_true", help="Run deterministic HTML/water cleaner after sync")

    p_kac = sub.add_parser("kb-auto-clean", parents=[common], help="Strip HTML/water posts & compile memory notes (0 LLM)")
    p_kac.add_argument("--min-votes", type=int, default=3)

    p_kq = sub.add_parser("kb-query", parents=[common], help="Query dual-layer KB for a symptom")
    p_kq.add_argument("--region", default="USA")
    p_kq.add_argument("--category", default="general")
    p_kq.add_argument("--symptom", required=True)
    p_kq.add_argument("--hint", default="")

    p_kpc = sub.add_parser("kb-prepare-clean", parents=[common], help="Export raw community posts for zero-Key cleaning")
    p_kpc.add_argument("--limit", type=int, default=20)

    p_kic = sub.add_parser("kb-ingest-clean", parents=[common], help="Ingest cleaned community QA back into FTS5")
    p_kic.add_argument("--result", required=True)
    p_kic.add_argument("--task", default=None)

    # 6. Symptom optimization commands (wired in Task 4)
    p_po = sub.add_parser("prepare-optimize", parents=[common], help="Diagnose parent & export 3+1 optimization task")
    p_po.add_argument("--region", required=True)
    p_po.add_argument("--dataset", required=True)
    p_po.add_argument("--category", default="")
    p_po.add_argument("--alpha-id", default=None)
    p_po.add_argument("--slots", type=int, choices=[4, 8], default=4, help="4 (3+1) or 8 (6+2) candidate slots")
    p_po.add_argument("--unlock-cross-dataset", action="store_true", help="Unlock ATOM single-dataset lock for deep fusion")

    p_io = sub.add_parser("ingest-optimize", parents=[common], help="Validate 3+1 slots, simulate & run Delta Gate")
    p_io.add_argument("--result", required=True)
    p_io.add_argument("--task", default=None)
    p_io.add_argument("--max-sims", type=int, default=4)

    # 7. Knowledge distillation commands (wired in Task 5)
    p_pd = sub.add_parser("prepare-distill", parents=[common], help="Export Delta-Gate breakthroughs for distillation")
    p_pd.add_argument("--region", default="USA")
    p_pd.add_argument("--dataset", default=None)

    p_id = sub.add_parser("ingest-distill", parents=[common], help="Write distilled playbooks to Layer 1 Markdown")
    p_id.add_argument("--result", required=True)
    p_id.add_argument("--task", default=None)

    # 8. Account Pyramid Radar & Zero-AI 6-Step Field Prober (Phase B)
    p_rad = sub.add_parser("radar", parents=[common], help="Scan Pyramid multiplier gaps & active competitions")

    p_prb = sub.add_parser("probe-fields", parents=[common], help="Run zero-AI 6-step Exact-4 datafield probes")
    p_prb.add_argument("--region", required=True)
    p_prb.add_argument("--delay", type=int, default=1)
    p_prb.add_argument("--universe", required=True)
    p_prb.add_argument("--dataset", required=True)
    p_prb.add_argument("--fields", default="", help="Comma-separated field IDs (optional)")
    p_prb.add_argument("--limit-fields", type=int, default=2)
    p_prb.add_argument("--max-sims", type=int, default=8)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    cfg = load_settings()
    default_max_sims = int(cfg.get("phase2", {}).get("default_max_sims", 16))
    parser = _build_parser(default_max_sims)
    args = parser.parse_args(argv)
    if args.replay:
        args.dry_run = True

    if args.config:
        cfg = load_settings(args.config)

    reports_dir = Path(args.reports_dir) if args.reports_dir else DEFAULT_REPORTS_DIR
    from wqb_harness.core.logging_setup import configure as _configure_rotating
    _configure_rotating(PACKAGE_ROOT / "logs")
    exchange = TaskExchange(tasks_dir=args.tasks_dir, config=cfg)

    if hasattr(args, "max_sims"):
        try:
            SimBudgetTracker(int(args.max_sims))
        except ValueError as exc:
            logger.error("Invalid --max-sims: %s", exc)
            return 2

    try:
        if args.command == "status":
            handle_status(args, cfg, exchange)
            return 0
        if args.command in {"kb-history", "kb-rollback"}:
            from wqb_harness.core.kb_history import list_versions, rollback
            kb_root = Path(args.kb_dir) if args.kb_dir else PACKAGE_ROOT / "kb"
            if args.command == "kb-history":
                for row in list_versions(args.path or "", kb_root=kb_root):
                    print(row)
            else:
                print(rollback(args.path, args.rev, kb_root=kb_root))
            return 0
        if args.command == "metrics":
            from wqb_harness.pipelines.metrics import (
                by_dataset, by_tactic, by_template, by_tier, daily_funnel, roi_per_100_sims,
            )
            db = Path(args.db_path) if args.db_path else (
                DEFAULT_DATA_DIR / ("wqb_dry_run_state.db" if args.dry_run else "wqb_state.db")
            )
            st = StorageManager(db_path=db, config=cfg)
            data = {
                "daily_funnel": daily_funnel(st, args.days),
                "roi_per_100_sims": roi_per_100_sims(st, args.days),
                "by_dataset": by_dataset(st, args.days),
                "by_tier": by_tier(st, args.days),
                "by_tactic": by_tactic(st, args.days),
                "by_template": by_template(st, args.days),
            }
            if args.json:
                print(json.dumps(data, ensure_ascii=False, default=str))
            else:
                for key, rows in data.items():
                    print("==", key, "==")
                    for row in rows:
                        print(row)
            return 0
        if args.command in {"daemon", "daemon-stop", "queue"}:
            from wqb_harness.pipelines.jobs import build_handlers
            from wqb_harness.pipelines.planner import Planner
            from wqb_harness.pipelines.scheduler import Scheduler
            db = Path(args.db_path) if args.db_path else (
                DEFAULT_DATA_DIR / ("wqb_dry_run_state.db" if args.dry_run else "wqb_state.db")
            )
            st = StorageManager(db_path=db, config=cfg)
            stop_file = db.parent / "STOP"
            if args.command == "daemon-stop":
                stop_file.write_text("stop", encoding="utf-8")
                print("daemon stop requested")
                return 0
            if args.command == "queue":
                with st._connect() as conn:
                    sql = "SELECT id, job_type, pool, status, attempts, priority FROM job_queue"
                    params: list[Any] = []
                    if args.status:
                        sql += " WHERE status = ?"
                        params.append(args.status)
                    sql += " ORDER BY priority DESC, id"
                    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
                for r in rows:
                    print(r)
                return 0
            # daemon (real) requires explicit daily quota limit
            if not args.dry_run and int(cfg.get("quota", {}).get("daily_sim_limit", 0)) <= 0:
                logger.error("quota.daily_sim_limit must be > 0 for live daemon")
                return 2
            sched = Scheduler(
                st, cfg, adapter_factory=lambda: WQBAdapter(config=cfg, data_dir=db.parent),
                llm_factory=lambda: None, stop_file=stop_file,
            )
            for jt, handler in build_handlers(
                adapter_factory=lambda: None, llm_factory=lambda: None, cfg=cfg
            ).items():
                sched.register(jt, handler)
            planner = Planner(sched, cfg)
            sched.tick = planner.tick
            if args.once:
                planner.tick()
                for pool in ("misc", "llm", "sim"):
                    while True:
                        job = sched.claim(pool, "once")
                        if job is None:
                            break
                        handler = sched._handlers.get(str(job["job_type"]))
                        if handler is None:
                            sched.fail(int(job["id"]), "no handler")
                            continue
                        import json as _json
                        try:
                            sched.complete(int(job["id"]), handler(_json.loads(job["payload_json"])))
                        except Exception as exc:
                            sched.fail(int(job["id"]), str(exc))
                print("daemon once: queue=" + str(sched.queue_stats()))
                return 0
            sched.run_forever()
            return 0
        if args.command == "rescore":
            import json as _json
            from wqb_harness.core.portfolio_score import PortfolioBaseline, score_and_store
            db = Path(args.db_path) if args.db_path else (
                DEFAULT_DATA_DIR / ("wqb_dry_run_state.db" if args.dry_run else "wqb_state.db")
            )
            st = StorageManager(db_path=db, config=cfg)
            baseline = PortfolioBaseline.from_storage(st, cfg, region=args.region)
            with st._connect() as conn:
                rows = conn.execute(
                    "SELECT alpha_id, region, canonical_expression, checks_json, yearly_stats_json, sharpe, turnover, pnl_json "
                    "FROM alphas_record WHERE pnl_json IS NOT NULL"
                ).fetchall()
            rescored = 0
            for row in rows:
                if not args.all and str(row["region"]).upper() != args.region.upper():
                    continue
                pnl = _json.loads(row["pnl_json"] or "{}")
                if not pnl:
                    continue
                yearly = _json.loads(row["yearly_stats_json"] or "[]")
                expr = row["canonical_expression"] or ""
                result = baseline.score(
                    pnl, yearly_stats=yearly, sharpe=row["sharpe"],
                    turnover=row["turnover"], expr=expr,
                )
                st.update_alpha_score(str(row["alpha_id"]), result)
                rescored += 1
            logger.info("[rescore] rescored=%d baseline_os=%d", rescored, baseline._n)
            print(f"rescore: rescored={rescored} baseline_os={baseline._n}")
            return 0
        if args.command == "prepare-seeds":
            handle_prepare_seeds(args, cfg, exchange)
            return 0
        if args.command == "ingest-seeds":
            handle_ingest_seeds(args, cfg, exchange)
            return 0
        if args.command == "enhance":
            handle_enhance(args, cfg)
            return 0
        if args.command == "prepare-audit":
            handle_prepare_audit(args, cfg, exchange)
            return 0
        if args.command == "ingest-audit":
            handle_ingest_audit(args, cfg, exchange, reports_dir)
            return 0

        # Task 3 + Phase C KB subcommands
        if args.command in {"kb-sync", "kb-auto-clean", "kb-query", "kb-prepare-clean", "kb-ingest-clean"}:
            from wqb_harness.core.kb_store import KBStore
            from wqb_harness.core.kb_sync import KBSyncManager

            kb = KBStore(config=cfg, kb_dir=args.kb_dir)
            syncer = KBSyncManager(kb, config=cfg)
            if args.command == "kb-sync":
                res = syncer.sync(source_dir=args.source_dir, auto_clean=bool(getattr(args, "auto_clean", False)))
                print(json.dumps(res, ensure_ascii=False, indent=2))
                return 0
            if args.command == "kb-auto-clean":
                res = syncer.auto_clean_community_corpus(min_votes_without_code=int(args.min_votes))
                print(json.dumps(res, ensure_ascii=False, indent=2))
                return 0
            if args.command == "kb-query":
                qres = kb.retrieve_for_symptom(
                    region=args.region,
                    category=args.category,
                    symptom=args.symptom,
                    query_hint=args.hint,
                )
                print(qres.model_dump_json(indent=2))
                return 0
            if args.command == "kb-prepare-clean":
                syncer.prepare_clean_task(exchange, limit=int(args.limit))
                return 0
            if args.command == "kb-ingest-clean":
                res = syncer.ingest_clean_result(exchange, Path(args.result), task_path=args.task)
                print(json.dumps(res, ensure_ascii=False, indent=2))
                return 0

        # Task 4 Symptom optimization subcommands
        if args.command in {"prepare-optimize", "ingest-optimize"}:
            from wqb_harness.core.kb_store import KBStore
            from wqb_harness.pipelines.symptom_optimizer import SymptomOptimizerPipeline

            adapter, storage = _init_adapter_and_storage(
                args, cfg, require_auth=(args.command == "ingest-optimize" and not args.dry_run)
            )
            kb = KBStore(config=cfg, kb_dir=args.kb_dir)
            optimizer = SymptomOptimizerPipeline(adapter, storage, kb, exchange, config=cfg)
            if args.command == "prepare-optimize":
                optimizer.prepare_optimize(
                    region=args.region,
                    dataset_id=args.dataset,
                    category=args.category,
                    alpha_id=args.alpha_id,
                    atom_single_dataset_lock=(False if getattr(args, "unlock_cross_dataset", False) else None),
                    batch_slots=int(getattr(args, "slots", 4)),
                    dry_run=bool(args.dry_run),
                )
                return 0
            if args.command == "ingest-optimize":
                budget = SimBudgetTracker(int(args.max_sims))
                summary = optimizer.ingest_optimize(
                    result_path=Path(args.result),
                    budget=budget,
                    task_path=Path(args.task) if args.task else None,
                    dry_run=bool(args.dry_run),
                )
                print(summary.model_dump_json(indent=2))
                return 0

        # Task 5 Knowledge distillation subcommands
        if args.command in {"prepare-distill", "ingest-distill"}:
            from wqb_harness.core.kb_store import KBStore
            from wqb_harness.pipelines.delta_distiller import DeltaDistillerPipeline

            storage = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            kb = KBStore(config=cfg, kb_dir=args.kb_dir)
            distiller = DeltaDistillerPipeline(storage, kb, exchange, config=cfg)
            if args.command == "prepare-distill":
                distiller.prepare_distill(
                    region=args.region,
                    dataset_id=args.dataset,
                    dry_run=bool(args.dry_run),
                )
                return 0
            if args.command == "ingest-distill":
                summary = distiller.ingest_distill(
                    result_path=Path(args.result),
                    task_path=Path(args.task) if args.task else None,
                )
                print(summary.model_dump_json(indent=2))
                return 0

        # Phase B: radar & probe-fields
        if args.command == "radar":
            from wqb_harness.pipelines.account_radar import AccountRadarPipeline

            adapter, storage = _init_adapter_and_storage(args, cfg, require_auth=not args.dry_run)
            radar = AccountRadarPipeline(adapter, storage, config=cfg, reports_dir=reports_dir)
            rep = radar.run(dry_run=bool(args.dry_run))
            print(rep.model_dump_json(indent=2))
            return 0

        if args.command == "probe-fields":
            from wqb_harness.pipelines.field_prober import FieldProberPipeline

            budget = SimBudgetTracker(int(args.max_sims))
            adapter, storage = _init_adapter_and_storage(args, cfg, require_auth=not args.dry_run)
            prober = FieldProberPipeline(adapter, storage, config=cfg)
            f_list = [x.strip() for x in str(args.fields or "").split(",") if x.strip()] or None
            psummary = prober.run(
                region=args.region,
                delay=int(args.delay),
                universe=args.universe,
                dataset_id=args.dataset,
                field_ids=f_list,
                budget=budget,
                limit_fields=int(args.limit_fields),
            )
            print(psummary.model_dump_json(indent=2))
            return 0

    except TaskResultValidationError as exc:
        logger.error("Task validation failed:\n%s", exc)
        return 3

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
