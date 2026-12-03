"""T21: CLI handlers - seeds."""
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
from wqb_harness.pipelines.seed_generator import SeedGenSummary, _bucket_fields, expand_vector_fields
from wqb_harness.core.ast_corrector import repair_and_validate
from wqb_harness.core.prompts import sanitize_fields_for_prompt
from .common import _safe_extract_fields, _resolve_db_path, _init_adapter_and_storage, _resolve_operator_whitelist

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
        "GM/AEGIS bare-signal mode: each signal uses ONLY 1-2 fields and 2-4 basic ops, "
        "at most ONE nested ts_* layer; NEVER pad operators to satisfy Lesson 61 during exploration.",
        "NO constant weights (e.g. 0.5*a + 0.5*b) and NO constant offsets (e.g. +0.001); "
        "VECTOR fields must be wrapped in a vec_* operator.",
        "Every signal MUST carry a clear, falsifiable economic hypothesis and a negative_control.",
        "Use ONLY the provided allowed_basic_operators and provided field IDs.",
        "Return strict JSON matching output_schema.",
    ]
    dry_flag = "--dry-run" if args.dry_run else ""

    probe_freqs = {
        str(p["field_id"]): str(p.get("update_frequency") or "")
        for p in storage.get_field_probe_profiles(region=region_upper, dataset_id=dataset_id)
        if p.get("field_id") and p.get("update_frequency")
    }

    from wqb_harness.pipelines.handoff import build_handoff_summary
    handoff_summary = build_handoff_summary(storage, region=region_upper, delay=int(args.delay), cfg=cfg)
    active_slot = "PURE_ATOM" if handoff_summary.get("atom_recovery_priority") else "RA"
    # GM/AEGIS cold start deliberately keeps the envelope minimal: field names +
    # descriptions only (the established sanitize_fields_for_prompt contract).
    # NO kb/rules full text, NO dataset_landscape - forum experience shows extra
    # input degrades signal purity.

    for idx, raw_batch in enumerate(batches, start=1):
        clean_fields = sanitize_fields_for_prompt(raw_batch)
        if not clean_fields:
            continue
        if probe_freqs:
            for item_f in clean_fields:
                freq = probe_freqs.get(item_f["id"])
                if freq:
                    item_f["description"] = f"{item_f['description']} [FREQ:{freq}]"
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
                "slot_type": active_slot,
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
                negative_control=(item.negative_control or None),
                fields=sorted(used_fields),
                status="PENDING",
            )
            summary.inserted_seed_ids.append(sid)
            summary.inserted_seed_count += 1

    exchange.archive_task_pair(task_path, result_path)
    logger.info("[ingest-seeds] Summary: %s", summary.model_dump_json())
    return summary

