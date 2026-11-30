"""T21: CLI handlers - enhance."""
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

from .common import _safe_extract_fields, _resolve_db_path, _init_adapter_and_storage, _resolve_operator_whitelist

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

