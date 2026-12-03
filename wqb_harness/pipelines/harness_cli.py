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
from wqb_harness.pipelines.cli import (
    handle_enhance, handle_ingest_audit, handle_ingest_seeds,
    handle_prepare_audit, handle_prepare_seeds,
)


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
    p_ks.add_argument("--force-reclean", action="store_true", help="Reimport all history with reset_cleaned and re-clean every item (0/1/-1), refresh notes")
    p_ks.add_argument("--rebuild-digest", action="store_true", help="Rebuild kb_drive_export digest volumes after cleaning (default on with --force-reclean)")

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
    p_pd.add_argument("--max-items", type=int, default=None,
                      help="Batch size for this distillation round (default from settings)")

    p_id = sub.add_parser("ingest-distill", parents=[common], help="Write distilled playbooks to Layer 1 Markdown")
    p_id.add_argument("--result", required=True)
    p_id.add_argument("--task", default=None)

    # 8. Account Pyramid Radar & Zero-AI 6-Step Field Prober (Phase B)
    p_rad = sub.add_parser("radar", parents=[common], help="Scan Pyramid multiplier gaps & active competitions")

    p_prb = sub.add_parser("probe-fields", parents=[common], help="Run zero-AI 6-step datafield probes")
    p_prb.add_argument("--region", required=True)
    p_prb.add_argument("--delay", type=int, default=1)
    p_prb.add_argument("--universe", required=True)
    p_prb.add_argument("--dataset", required=True)
    p_prb.add_argument("--fields", default="", help="Comma-separated field IDs (optional)")
    p_prb.add_argument("--limit-fields", type=int, default=2)
    p_prb.add_argument("--max-sims", type=int, default=8)

    # 9. Payout workflow modules (process reengineering handover)
    p_rw = sub.add_parser("run-wave", parents=[common], help="Run wave JSON with multi-slot workers")
    p_rw.add_argument("--wave", action="append", required=True, help="Wave JSON path (repeatable)")
    # Default 8 matches the KB-measured account ceiling (KB 44506972640535);
    # the dynamic controller can still lower it on 429 / low remaining quota.
    p_rw.add_argument("--slots", type=int, default=8)
    p_rw.add_argument("--max-sims", type=int, default=None, help="Hard simulation budget in sims, any positive int (optional in QUICK mode)")
    p_rw.add_argument("--global-slots", type=int, default=None, help="Cross-process sim slot cap")
    p_rw.add_argument("--carry-path", default=None, help="Carry-forward file for sub-minimum leftovers")
    p_rw.add_argument("--sim-mode", choices=["QUICK", "FULL"], default=None, help="Override simulationMode (QUICK|FULL)")
    p_rw.add_argument("--require-seal", action="store_true", help="Reject unsealed/hand-written wave JSON")
    p_rw.add_argument("--allow-unsealed-wave", action="store_true", help="Explicitly allow unsealed wave JSON in live mode")

    p_dt = sub.add_parser("dataset-triage", parents=[common],
                          help="Per-dataset yield: which datasets to stop pouring simulations into")
    p_dt.add_argument("--region", default="DEU")
    p_dt.add_argument("--delay", type=int, default=1)
    p_dt.add_argument("--min-sims", type=int, default=None, help="Ignore datasets below this many sims")
    p_dt.add_argument("--hit-sharpe", type=float, default=None, help="Sharpe counted as a hit")
    p_dt.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    p_dt.add_argument("--write-report", default=None, help="Write the markdown report to this path")

    p_sd = sub.add_parser("sem-doctor", parents=[common],
                          help="Inspect / reap the cross-process sim-slot tokens")
    p_sd.add_argument("--reap", action="store_true", help="Delete stale (dead pid or expired heartbeat) tokens")
    p_sd.add_argument("--stale-after", type=float, default=None,
                      help="Heartbeat age in seconds after which a token is stale (default from settings)")
    p_sd.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    p_pcd = sub.add_parser("prodcorr-daemon", parents=[common], help="300s-locked ProdCorr audit daemon")
    p_pcd.add_argument("--region", default="DEU")
    p_pcd.add_argument("--min-sharpe", type=float, default=1.50)
    p_pcd.add_argument("--min-fitness", type=float, default=1.15)
    p_pcd.add_argument("--max-checks", type=int, default=40)
    p_pcd.add_argument("--poll-interval", type=float, default=60.0)
    p_pcd.add_argument("--prune-corr", type=float, default=0.85, help="Local daily SelfCorr pre-pruning threshold")
    p_pcd.add_argument("--backfill", action="store_true", help="Opt-in one-time PC backfill (default off)")

    p_cs = sub.add_parser("compile-spec", parents=[common], help="Compile a lightweight hypothesis Spec into waves")
    p_cs.add_argument("--spec", required=True)
    p_cs.add_argument("--out", required=True)
    p_cs.add_argument("--sim-mode", choices=["QUICK", "FULL"], default=None, help="Override simulationMode (default from settings.yaml)")
    p_cs.add_argument("--require-envelope", action="store_true", help="Require envelope_sha256 provenance on spec")
    p_cs.add_argument("--allow-unsealed-spec", action="store_true", help="Explicitly allow spec without envelope_sha256 in live mode")

    p_ep = sub.add_parser("evolve-payout", parents=[common], help="Generate next-gen evolution wave from DB")
    p_ep.add_argument("--region", default="DEU")
    p_ep.add_argument("--out", required=True)
    p_ep.add_argument("--max-batches", type=int, default=60)
    p_ep.add_argument("--exclude-datasets", default="")
    p_ep.add_argument("--rules", default="A,B,C")
    p_ep.add_argument("--review-out", default=None, help="AI review summary JSON path")
    p_ep.add_argument("--sim-mode", choices=["QUICK", "FULL"], default=None, help="Override simulationMode (default from settings.yaml)")

    p_pq = sub.add_parser("promote-quick", parents=[common], help="Promote QUICK_CANDIDATE alphas into a FULL verification wave")
    p_pq.add_argument("--region", default="DEU")
    p_pq.add_argument("--delay", type=int, default=1, help="Target delay (0, 1, or -1 for all delays in region)")
    p_pq.add_argument("--out", required=True)
    p_pq.add_argument("--max-batches", type=int, default=20)
    p_pq.add_argument("--carry-path", default=None, help="Optional carry-forward JSON for sub-minimum remainders")
    p_pq.add_argument("--no-coalesce-settings", action="store_true", help="Disable soft (decay/truncation) coalescing")
    p_pq.add_argument("--allow-ppa", dest="allow_ppa", action="store_true", default=None,
                      help="Enable PPA relaxed promotion tier (default: from settings.yaml)")
    p_pq.add_argument("--no-allow-ppa", dest="allow_ppa", action="store_false",
                      help="Force disable PPA relaxed promotion tier")

    p_rp = sub.add_parser("rank-payout", parents=[common], help="Rank VF/PC/OS payout & select orthogonal portfolio")
    p_rp.add_argument("--region", default="DEU")
    p_rp.add_argument("--max-pair-corr", type=float, default=None, help="Override family_strategy.self_corr_hard_max")
    p_rp.add_argument("--top-n", type=int, default=8)
    p_rp.add_argument("--write-report", default=None)
    p_rp.add_argument("--require-audited", action="store_true", help="Only rank FinalAuditor-verified alphas")

    p_sl = sub.add_parser("select-library", parents=[common], help="Rank cached datasets by richness, crowding & health (0 sim)")
    p_sl.add_argument("--region", default="DEU")
    p_sl.add_argument("--delay", type=int, default=1)
    p_sl.add_argument("--universe", default=None)
    p_sl.add_argument("--top-n", type=int, default=15)
    p_sl.add_argument("--json", action="store_true")

    p_ce = sub.add_parser("compress-expr", parents=[common], help="ZX39697 lossless OP compression & PPA routing check")
    p_ce.add_argument("--expr", action="append", required=True, help="Expression to analyze/compress (repeatable)")
    p_ce.add_argument("--delay", type=int, default=1)
    p_ce.add_argument("--no-preserve-ppa", action="store_true", help="Allow add->double-subtract even if PPA calls > 8")
    p_ce.add_argument("--json", action="store_true")

    p_sw = sub.add_parser("settings-sweep", parents=[common], help="ZX39697 Stage-1 PnL dedup & single-axis sweep")
    p_sw.add_argument("--region", default="DEU")
    p_sw.add_argument("--delay", type=int, default=1)
    p_sw.add_argument("--dataset", default=None)
    p_sw.add_argument("--axis", choices=["universe", "neutralization", "decay"], default="decay")
    p_sw.add_argument("--out", required=True)
    p_sw.add_argument("--sim-mode", choices=["QUICK", "FULL"], default="QUICK")
    p_sw.add_argument("--state-file", default=None, help="Optional JSON state file to lock best prior settings across axes")

    p_ph = sub.add_parser("portfolio-health", parents=[common], help="Report ZX39697 rho_bar, Combined Sharpe & VF diversity")
    p_ph.add_argument("--region", default="DEU")
    p_ph.add_argument("--max-pair-corr", type=float, default=None, help="Override family_strategy.self_corr_hard_max")
    p_ph.add_argument("--top-n", type=int, default=8)
    p_ph.add_argument("--json", action="store_true")

    p_rr = sub.add_parser("replace-radar", parents=[common], help="B: re-check live alphas' ProdCorr drift and flag replacements")
    p_rr.add_argument("--region", default="USA")
    p_rr.add_argument("--limit", type=int, default=20)
    p_rr.add_argument("--write-back", action="store_true", help="Persist re-measured ProdCorr values")
    p_rr.add_argument("--json", action="store_true")

    p_os = sub.add_parser("osmosis-plan", parents=[common], help="A6: allocate the 100,000 Osmosis points across live alphas")
    p_os.add_argument("--region", default="USA")
    p_os.add_argument("--total", type=int, default=None, help="Override osmosis.total_points")
    p_os.add_argument("--write-report", default=None, help="Optional Markdown output path")
    p_os.add_argument("--json", action="store_true")

    p_sl = sub.add_parser("submit-ledger", parents=[common], help="A1: show today's submission-slot usage (4 regular + 1 Super)")
    p_sl.add_argument("--region", default=None)
    p_sl.add_argument("--date", default=None, help="Quota date YYYY-MM-DD (default: today)")
    p_sl.add_argument("--json", action="store_true")

    p_va = sub.add_parser("verify-active", parents=[common], help="Verify submitted alphas reached ACTIVE (read-only GET)")
    p_va.add_argument("--alpha-ids", nargs="+", required=True)
    p_va.add_argument("--write-back", action="store_true", help="Mirror ACTIVE status to local DB")

    p_sa = sub.add_parser("submit-alpha", parents=[common], help="Submit alpha(s) ONLY with explicit --i-authorize-submit")
    p_sa.add_argument("--alpha-ids", nargs="+", required=True)
    p_sa.add_argument("--i-authorize-submit", action="store_true", help="Required explicit user authorization to submit live alphas")
    p_sa.add_argument("--skip-local-checks", action="store_true", help="Allow submit even if local fail_ra_count > 0 (e.g. PowerPool)")
    p_sa.add_argument("--skip-pc-check", action="store_true", help="Allow submit without local prod_corr < 0.70")
    p_sa.add_argument("--allow-untracked", action="store_true", help="Allow submit for alpha IDs not present in local DB")
    p_sa.add_argument("--allow-ppa-route", action="store_true", help="Allow PPA-routed expressions on submit")
    p_sa.add_argument("--bypass-genius-gate", action="store_true", help="Explicitly bypass the Genius Net-Impact (fee cushion / turnover / corr) pre-submit veto")
    p_sa.add_argument("--authorize-extra-slot", action="store_true", help="A1: allow submitting beyond the daily 4-regular-slot cap (explicit human override)")
    p_sa.add_argument("--description", default=None, help="Optional regular.description PATCH before POST /submit")

    p_sf = sub.add_parser("sync-fields", parents=[common], help="Bulk-sync BRAIN datafields into SQLite (0 sim quota)")
    p_sf.add_argument("--targets", default="DEU/1/TOP500,DEU/0/TOP500", help="Comma-separated REGION/DELAY/UNIVERSE")
    p_sf.add_argument("--category", default="", help="Optional dataset category filter")
    p_sf.add_argument("--datasets", default="", help="Optional comma-separated dataset IDs")
    p_sf.add_argument("--force", action="store_true", help="Re-fetch even if cached within stale_days")

    p_mb = sub.add_parser("mining-brief", parents=[common], help="Read-only mining brief (quota, pool, datasets, guardrails)")
    p_mb.add_argument("--region", default="DEU")
    p_mb.add_argument("--delay", type=int, default=1)
    p_mb.add_argument("--dataset", default=None, help="List locally cached fields for this dataset (0 network)")
    p_mb.add_argument("--field-limit", type=int, default=80)
    p_mb.add_argument("--json", action="store_true")

    p_cse = sub.add_parser("compile-seeds", parents=[common], help="Compile PENDING seed_signals into Wave JSON")
    p_cse.add_argument("--region", default="DEU")
    p_cse.add_argument("--delay", type=int, default=1)
    p_cse.add_argument("--universe", default="TOP500")
    p_cse.add_argument("--dataset", default=None)
    p_cse.add_argument("--sim-mode", choices=["QUICK", "FULL"], default="QUICK")
    p_cse.add_argument("--max-batches", type=int, default=20)
    p_cse.add_argument("--out", required=True)

    p_ho = sub.add_parser("handoff", parents=[common], help="Read-only 3+1 slot & session continuity handoff summary")
    p_ho.add_argument("--region", default="DEU")
    p_ho.add_argument("--delay", type=int, default=1)
    p_ho.add_argument("--write", default=None, help="Write HANDOFF.md to path (or default if flag passed with path)")
    p_ho.add_argument("--json", action="store_true")

    p_na = sub.add_parser("next-action", parents=[common], help="Deterministic state-machine conductor (WAITING_FOR_AI or next stage)")
    p_na.add_argument("--region", default="DEU")
    p_na.add_argument("--delay", type=int, default=1)
    p_na.add_argument("--universe", default=None)
    p_na.add_argument("--dataset", default=None)
    p_na.add_argument("--json", action="store_true")

    p_stask = sub.add_parser("solve-task", parents=[common], help="Solve pending TaskEnvelope(s) via AutoTaskRunner & optionally ingest")
    p_stask.add_argument("--task", default=None, help="Path to *_task_*.json")
    p_stask.add_argument("--all-pending", action="store_true", help="Solve all pending tasks in workspace/tasks/")
    p_stask.add_argument("--ingest", action="store_true", help="Also run the corresponding ingest handler")
    p_stask.add_argument("--out-wave", default=None, help="Optional output wave path for hypothesis_spec/evolve_plan ingest")
    p_stask.add_argument("--max-sims", type=int, default=4)

    p_phyp = sub.add_parser("prepare-hypothesis", parents=[common], help="Station 1: export sealed hypothesis_spec TaskEnvelope with Pyramid KB")
    p_phyp.add_argument("--region", required=True)
    p_phyp.add_argument("--delay", type=int, default=1)
    p_phyp.add_argument("--universe", default="TOP500")
    p_phyp.add_argument("--dataset", required=True)
    p_phyp.add_argument("--category", default="")
    p_phyp.add_argument("--slot-type", choices=["PPA", "PURE_ATOM", "PYRAMID_RA", "RA"], default=None)
    p_phyp.add_argument("--field-limit", type=int, default=80)

    p_ihyp = sub.add_parser("ingest-hypothesis", parents=[common], help="Station 1: validate AI HypothesisSpecResponse & compile sealed Wave JSON")
    p_ihyp.add_argument("--result", required=True)
    p_ihyp.add_argument("--task", default=None)
    p_ihyp.add_argument("--out", required=True)
    p_ihyp.add_argument("--sim-mode", choices=["QUICK", "FULL"], default=None)

    p_pevo = sub.add_parser("prepare-evolve", parents=[common], help="Station 2: export sealed evolve_plan TaskEnvelope with KB & ProdCorr feedback")
    p_pevo.add_argument("--region", default="DEU")
    p_pevo.add_argument("--delay", type=int, default=1)
    p_pevo.add_argument("--max-parents", type=int, default=4)
    p_pevo.add_argument("--exclude-datasets", default="")
    p_pevo.add_argument("--sim-mode", choices=["QUICK", "FULL"], default=None)

    p_ievo = sub.add_parser("ingest-evolve", parents=[common], help="Station 2: validate AI EvolvePlanResponse & compile sealed Wave JSON")
    p_ievo.add_argument("--result", required=True)
    p_ievo.add_argument("--task", default=None)
    p_ievo.add_argument("--out", required=True)
    p_ievo.add_argument("--max-batches", type=int, default=60)
    p_ievo.add_argument("--sim-mode", choices=["QUICK", "FULL"], default=None)

    p_sq = sub.add_parser("sync-quota", parents=[common], help="Reconcile local daily quota_ledger with WQB platform activity")
    p_sq.add_argument("--lookback-days", type=int, default=3)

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

    if getattr(args, "max_sims", None) is not None:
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
            def _make_daemon_adapter() -> Any:
                if args.dry_run:
                    ad = DryRunWQBAdapter(data_dir=db.parent, config=cfg)
                    ad.attach_storage(st)
                    return ad
                return WQBAdapter(config=cfg, storage=st)

            def _make_daemon_llm() -> Any:
                if args.dry_run:
                    return None
                try:
                    from wqb_harness.core.llm_client import create_llm_client
                    return create_llm_client(cfg)
                except Exception:
                    return None

            sched = Scheduler(
                st, cfg, adapter_factory=_make_daemon_adapter,
                llm_factory=_make_daemon_llm, stop_file=stop_file,
            )
            kb_root = Path(args.kb_dir) if args.kb_dir else PACKAGE_ROOT / "kb"
            for jt, handler in build_handlers(
                adapter_factory=_make_daemon_adapter,
                llm_factory=_make_daemon_llm,
                cfg=cfg,
                kb_dir=kb_root,
                storage=st,
                dry_run=bool(args.dry_run),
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
                force = bool(getattr(args, "force_reclean", False))
                res = syncer.sync(
                    source_dir=args.source_dir,
                    auto_clean=bool(getattr(args, "auto_clean", False)),
                    force_reclean=force,
                    reset_cleaned=force,
                )
                if force and getattr(args, "rebuild_digest", True):
                    from wqb_harness.core.kb_digest import build_volumes
                    res["digest_volumes"] = build_volumes(
                        kb_dir=kb.kb_dir, export_dir=kb.kb_dir.parent.parent / "kb_drive_export"
                    )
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
                    max_items=getattr(args, "max_items", None),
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

        # Payout workflow subcommands (process reengineering handover)
        if args.command == "run-wave":
            from wqb_harness.pipelines.payout_common import load_wave_batches
            from wqb_harness.pipelines.wave_executor import run_waves_parallel
            sim_mode_override = getattr(args, "sim_mode", None)
            enforce_seal = bool(getattr(args, "require_seal", False)) or (
                not bool(args.dry_run)
                and bool((cfg.get("harness") or {}).get("enforce_sealed_waves", True))
                and not bool(getattr(args, "allow_unsealed_wave", False))
            )
            try:
                loaded = load_wave_batches(args.wave, require_seal=enforce_seal)
            except ValueError as exc:
                logger.error("run-wave seal/wave validation error: %s", exc)
                return 2
            is_all_quick = (str(sim_mode_override).upper() == "QUICK")
            if sim_mode_override is None:
                is_all_quick = bool(loaded) and all(
                    str((b.get("settings") or {}).get("simulation_mode", "FULL")).upper() == "QUICK"
                    for b in loaded
                )
            max_sims = getattr(args, "max_sims", None)
            if max_sims is None and not bool(args.dry_run):
                rw_cfg = cfg.get("run_wave") or {}
                if is_all_quick:
                    q_lim = int(rw_cfg.get("default_quick_max_sims", 80))
                    if q_lim > 0:
                        max_sims = q_lim
                elif bool(rw_cfg.get("enforce_max_sims", True)):
                    max_sims = int(rw_cfg.get("default_max_sims", 16))
            try:
                summary = run_waves_parallel(
                    args.wave, slots=int(args.slots), dry_run=bool(args.dry_run),
                    db_path=args.db_path, config=args.config,
                    max_sims=max_sims,
                    global_slots=getattr(args, "global_slots", None),
                    carry_path=getattr(args, "carry_path", None),
                    sim_mode=sim_mode_override,
                    require_seal=enforce_seal,
                )
            except ValueError as exc:
                logger.error("run-wave argument error: %s", exc)
                return 2
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 1 if summary.get("errors") else 0

        if args.command == "prodcorr-daemon":
            from wqb_harness.pipelines.prodcorr_daemon import run_daemon
            summary = run_daemon(
                region=args.region, min_sharpe=args.min_sharpe,
                min_fitness=args.min_fitness, max_checks=args.max_checks,
                poll_interval=args.poll_interval,
                prune_corr_threshold=float(getattr(args, "prune_corr", 0.85)),
                dry_run=bool(args.dry_run),
                db_path=args.db_path, backfill=bool(getattr(args, "backfill", False)),
                config_path=args.config,
            )
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0

        if args.command == "compile-spec":
            import yaml as _yaml
            from wqb_harness.pipelines.hypothesis_compiler import (
                SpecValidationError, compile_spec_file,
            )
            enforce_env = bool(getattr(args, "require_envelope", False)) or (
                not bool(args.dry_run)
                and bool((cfg.get("harness") or {}).get("enforce_envelope_specs", True))
                and not bool(getattr(args, "allow_unsealed_spec", False))
            )
            if enforce_env:
                sp = Path(args.spec)
                raw_s = sp.read_text(encoding="utf-8")
                spec_obj = _yaml.safe_load(raw_s) if sp.suffix.lower() in {".yaml", ".yml"} else json.loads(raw_s)
                env_sha = str((spec_obj or {}).get("envelope_sha256") or "").strip()
                if not env_sha:
                    logger.error(
                        "compile-spec requires envelope_sha256 provenance; use prepare-hypothesis -> ingest-hypothesis instead."
                    )
                    return 2
                matched_env = any(
                    env_sha in p.read_text(encoding="utf-8", errors="ignore")
                    for folder in (exchange.tasks_dir, exchange.archive_dir)
                    if folder.exists()
                    for p in folder.glob("hyp_task_*.json")
                )
                if not matched_env:
                    logger.error("compile-spec envelope_sha256 '%s' not found in TaskExchange.", env_sha)
                    return 2
            try:
                result = compile_spec_file(
                    args.spec, args.out, db_path=args.db_path,
                    dry_run=bool(args.dry_run), config_path=args.config,
                    sim_mode=getattr(args, "sim_mode", None),
                )
            except SpecValidationError as exc:
                logger.error("Spec validation failed: %s", exc)
                return 3
            print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
            return 0

        if args.command == "evolve-payout":
            from wqb_harness.pipelines.auto_evolve_payout import evolve_to_file
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            excl = [x.strip() for x in str(args.exclude_datasets).split(",") if x.strip()]
            rules = [x.strip() for x in str(args.rules).split(",") if x.strip()]
            result = evolve_to_file(
                st, region=args.region, out_path=args.out,
                max_batches=int(args.max_batches), exclude_datasets=excl, enable_rules=rules,
                review_out=getattr(args, "review_out", None), cfg=cfg,
                sim_mode=getattr(args, "sim_mode", None),
            )
            print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
            return 0

        if args.command == "promote-quick":
            from wqb_harness.pipelines.quick_promoter import promote_quick_to_file
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            dly_arg = None if int(args.delay) < 0 else int(args.delay)
            result = promote_quick_to_file(
                st,
                region=args.region,
                delay=dly_arg,
                out_path=args.out,
                allow_ppa=getattr(args, "allow_ppa", None),
                max_batches=int(args.max_batches),
                carry_path=getattr(args, "carry_path", None),
                coalesce_settings=(False if getattr(args, "no_coalesce_settings", False) else None),
                cfg=cfg,
            )
            print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
            return 0

        if args.command == "rank-payout":
            from wqb_harness.pipelines.payout_ranker import rank_payout_to_file
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            rank_payout_to_file(
                st, region=args.region, cfg=cfg,
                max_pair_corr=(
                    float(args.max_pair_corr) if args.max_pair_corr is not None else None
                ),
                top_n=int(args.top_n),
                write_report=args.write_report,
                require_audited=bool(getattr(args, "require_audited", False)),
            )
            return 0

        if args.command == "select-library":
            from wqb_harness.pipelines.library_selector import format_library_ranking_md, score_datasets
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            rows = score_datasets(
                st,
                region=args.region,
                delay=int(args.delay),
                universe=getattr(args, "universe", None),
                cfg=cfg,
            )
            if args.json:
                print(json.dumps(rows[: int(args.top_n)], ensure_ascii=False, indent=2))
            else:
                print(format_library_ranking_md(rows, region=args.region, delay=int(args.delay), top_n=int(args.top_n)))
            return 0

        if args.command == "dataset-triage":
            from wqb_harness.pipelines.dataset_triage import dataset_report, format_report_md

            tri_cfg = cfg.get("dataset_report") or {}
            res = dataset_report(
                StorageManager(db_path=_resolve_db_path(args), config=cfg),
                region=args.region,
                delay=int(args.delay),
                min_sims=int(args.min_sims if args.min_sims is not None
                             else tri_cfg.get("min_sims", 20)),
                hit_sharpe=float(args.hit_sharpe if args.hit_sharpe is not None
                                 else tri_cfg.get("hit_sharpe", 1.25)),
                cfg=cfg,
            )
            if getattr(args, "write_report", None):
                target = Path(args.write_report)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(format_report_md(res), encoding="utf-8")
            if bool(getattr(args, "json", False)):
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(format_report_md(res))
            return 0

        if args.command == "sem-doctor":
            from wqb_harness.core.sim_slot_semaphore import SimSlotSemaphore

            eg = cfg.get("expression_gate") or {}
            stale_after = getattr(args, "stale_after", None)
            if stale_after is None:
                stale_after = float(eg.get("sim_slot_stale_after_s", 900.0))
            sem = SimSlotSemaphore(
                max_slots=int(eg.get("max_global_sim_slots", 4)),
                stale_after_s=float(stale_after),
            )
            before = sem.describe()
            reaped = sem.reap_stale() if bool(getattr(args, "reap", False)) else 0
            after = sem.describe() if reaped else before
            payload = {
                "token_dir": str(sem.token_dir),
                "max_slots": sem.max_slots,
                "stale_after_s": sem.stale_after_s,
                "tokens_before": len(before),
                "reaped": reaped,
                "tokens_after": len(after),
                "tokens": after,
            }
            if bool(getattr(args, "json", False)):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"token_dir = {payload['token_dir']}")
                print(f"max_slots = {payload['max_slots']}  stale_after = {payload['stale_after_s']:.0f}s")
                print(f"tokens    = {payload['tokens_after']} live (reaped {reaped})")
                for row in after:
                    mark = "STALE" if row.get("stale") else "held "
                    print(
                        f"  [{mark}] {row['token']}  pid={row['pid']}  "
                        f"alive={row['alive']}  age={row['age_s']}s"
                    )
                if reaped:
                    print(f"reaped {reaped} stale token(s); slots are free again.")
                elif any(r.get("stale") for r in after):
                    print("stale tokens detected; re-run with --reap to clear them.")
            return 0

        if args.command == "compress-expr":
            from dataclasses import asdict
            from wqb_harness.core.op_compressor import compress_expression
            items = [
                compress_expression(
                    e,
                    delay=int(args.delay),
                    preserve_ppa_cap=not bool(getattr(args, "no_preserve_ppa", False)),
                )
                for e in args.expr
            ]
            if args.json:
                print(json.dumps([asdict(it) for it in items], ensure_ascii=False, indent=2))
            else:
                for it in items:
                    b, a = it.before, it.after
                    print(
                        f"ORIGINAL  : {it.original}\n"
                        f"COMPRESSED: {it.compressed}\n"
                        f"RULES     : {it.applied_rules or ['none']}\n"
                        f"COMPLEXITY: distinct_ops {b.genius_distinct_ops}->{a.genius_distinct_ops}, "
                        f"ppa_calls {b.ppa_calls}->{a.ppa_calls}, fields={a.field_count}, "
                        f"ppa_forced_route={a.ppa_forced_route}\n"
                    )
            return 0

        if args.command == "settings-sweep":
            from wqb_harness.pipelines.settings_sweep import build_sweep_wave_to_file
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            res = build_sweep_wave_to_file(
                st,
                out_path=args.out,
                region=args.region,
                delay=int(args.delay),
                dataset_id=getattr(args, "dataset", None),
                axis=args.axis,
                sim_mode=args.sim_mode,
                state_path=getattr(args, "state_file", None),
                cfg=cfg,
            )
            print(json.dumps(res["summary"], ensure_ascii=False, indent=2))
            return 0

        if args.command == "portfolio-health":
            from wqb_harness.pipelines.payout_ranker import rank_payout
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            res = rank_payout(
                st,
                region=args.region,
                cfg=cfg,
                top_n=int(args.top_n),
                max_pair_corr=(
                    float(args.max_pair_corr) if args.max_pair_corr is not None else None
                ),
            )
            payload = {
                "region": res["region"],
                "tier_a_count": res["tier_a_count"],
                "tier_b_count": res["tier_b_count"],
                "portfolio_health": res["portfolio_health"],
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0

        if args.command == "verify-active":
            from dataclasses import asdict
            from wqb_harness.pipelines.verify_active import verify_and_sync
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            if getattr(args, "dry_run", False):
                print(json.dumps(
                    [{"alpha_id": a, "platform_status": "DRY_RUN", "verified": False,
                      "notes": ["dry-run: no platform GET"]} for a in args.alpha_ids],
                    ensure_ascii=False, indent=2,
                ))
                return 0
            adapter = WQBAdapter(config=cfg, storage=st)
            results = verify_and_sync(
                adapter, st, args.alpha_ids, write_back=bool(getattr(args, "write_back", False)),
            )
            print(json.dumps(
                [asdict(r) | {"verified": r.verified} for r in results], ensure_ascii=False, indent=2,
            ))
            return 0 if all(r.verified for r in results) else 1

        if args.command == "replace-radar":
            from wqb_harness.pipelines.replacement_radar import (
                format_replacement_md,
                scan_pc_drift,
            )
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            adapter = WQBAdapter(config=cfg, storage=st)
            res = scan_pc_drift(
                st,
                region=args.region,
                fetch_prod_corr=adapter.check_prod_correlation,
                cfg=cfg,
                limit=args.limit,
                dry_run=not bool(getattr(args, "write_back", False)),
            )
            if bool(getattr(args, "json", False)):
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(format_replacement_md(res))
            return 0

        if args.command == "osmosis-plan":
            from wqb_harness.pipelines.osmosis_allocator import plan_osmosis_to_file
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            res = plan_osmosis_to_file(
                st,
                region=args.region,
                cfg=cfg,
                total=args.total,
                write_report=args.write_report,
            )
            if bool(getattr(args, "json", False)):
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(res["report"])
            return 0

        if args.command == "submit-ledger":
            from wqb_harness.core.quota import QuotaGuard
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            day = args.date or QuotaGuard(st, cfg).today()
            rows = st.submit_ledger_rows(
                region=args.region, quota_date=day, limit=200
            )
            # P0-1: the 4+1 allowance is ACCOUNT-WIDE per US-Eastern day, so the count
            # is never filtered by region unless the operator asks for a breakdown.
            used_regular = st.submission_slots_used(quota_date=day, slot_kind="REGULAR")
            used_super = st.submission_slots_used(quota_date=day, slot_kind="SUPER")
            payload = {
                "quota_date": day,
                "regular_used": used_regular,
                "regular_cap": int((cfg.get("submit") or {}).get("daily_regular_slots", 4)),
                "super_used": used_super,
                "super_cap": int((cfg.get("submit") or {}).get("daily_super_slots", 1)),
                "region_filter": args.region,
                "rows": rows,
            }
            if bool(getattr(args, "json", False)):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                scope = f" (row filter: {args.region.upper()})" if args.region else ""
                print(
                    f"# Submission Slots {day} — account-wide{scope}\n"
                    f"- regular: {used_regular}/{payload['regular_cap']}"
                    f" | super: {used_super}/{payload['super_cap']}"
                )
                for row in rows:
                    print(
                        f"- {row['slot_kind']:<7} {row['outcome']:<9} "
                        f"`{row['alpha_id']}` {row['region']} {row.get('notes') or ''}"
                    )
            return 0

        if args.command == "submit-alpha":
            from dataclasses import asdict
            from wqb_harness.pipelines.alpha_submitter import submit_authorized_alphas
            if not bool(args.dry_run) and not bool(getattr(args, "i_authorize_submit", False)):
                logger.error("Refusing to submit without --i-authorize-submit")
                return 2
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            adapter = None if bool(args.dry_run) else WQBAdapter(config=cfg, storage=st)
            outcomes = submit_authorized_alphas(
                adapter,
                st,
                args.alpha_ids,
                authorized=bool(getattr(args, "i_authorize_submit", False)),
                dry_run=bool(args.dry_run),
                skip_local_checks=bool(getattr(args, "skip_local_checks", False)),
                skip_pc_check=bool(getattr(args, "skip_pc_check", False)),
                allow_untracked=bool(getattr(args, "allow_untracked", False)),
                allow_ppa_route=bool(getattr(args, "allow_ppa_route", False)),
                bypass_genius_gate=bool(getattr(args, "bypass_genius_gate", False)),
                authorize_extra_slot=bool(getattr(args, "authorize_extra_slot", False)),
                description=getattr(args, "description", None),
                cfg=cfg,
            )
            print(json.dumps([asdict(r) for r in outcomes], ensure_ascii=False, indent=2))
            ok = all((not r.errors) and (bool(args.dry_run) or r.verified_active) for r in outcomes)
            return 0 if ok else 1

        if args.command == "sync-fields":
            from wqb_harness.pipelines.field_syncer import sync_all_targets
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            adapter = None if bool(args.dry_run) else WQBAdapter(config=cfg, storage=st)
            targets = [t.strip() for t in str(args.targets).split(",") if t.strip()]
            ds_ids = [d.strip() for d in str(args.datasets).split(",") if d.strip()] or None
            summary = sync_all_targets(
                adapter,
                st,
                targets,
                category=str(args.category or ""),
                dataset_ids=ds_ids,
                skip_fresh=not bool(getattr(args, "force", False)),
                dry_run=bool(args.dry_run),
                cfg=cfg,
            )
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 1 if summary.get("errors") else 0

        if args.command == "sync-quota":
            from wqb_harness.core.quota import QuotaGuard
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            guard = QuotaGuard(st, cfg)
            if bool(args.dry_run):
                out = {
                    "dry_run": True,
                    "quota_date": guard.today(),
                    "remaining_today": guard.remaining_today(),
                    "exhausted_today": guard.exhausted_today(),
                }
            else:
                adapter, st = _init_adapter_and_storage(args, cfg, require_auth=True)
                guard = QuotaGuard(st, cfg)
                out = adapter.sync_daily_quota(guard, lookback_days=int(getattr(args, "lookback_days", 3)))
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 0

        if args.command == "mining-brief":
            from wqb_harness.pipelines.mining_brief import build_mining_brief, format_mining_brief_md
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            brief = build_mining_brief(
                st,
                region=args.region,
                delay=int(args.delay),
                dataset=getattr(args, "dataset", None),
                field_limit=int(getattr(args, "field_limit", 80)),
                cfg=cfg,
            )
            if args.json:
                print(json.dumps(brief, ensure_ascii=False, indent=2))
            else:
                print(format_mining_brief_md(brief))
            return 0

        if args.command == "compile-seeds":
            from wqb_harness.pipelines.seed_generator import compile_pending_seeds_to_wave
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            res = compile_pending_seeds_to_wave(
                st,
                region=args.region,
                delay=int(args.delay),
                universe=args.universe,
                dataset_id=getattr(args, "dataset", None),
                sim_mode=args.sim_mode,
                max_batches=int(args.max_batches),
                cfg=cfg,
            )
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({
                "out": str(out_p),
                "batches": len(res.get("batches", [])),
                "compiled_count": res.get("compiled_count", 0),
                "rejected_count": res.get("rejected_count", 0),
            }, ensure_ascii=False, indent=2))
            return 0

        if args.command == "handoff":
            from wqb_harness.pipelines.handoff import build_handoff_summary, format_handoff_md, write_handoff
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            if getattr(args, "write", None):
                summary = write_handoff(
                    st, out_path=args.write, region=args.region, delay=int(args.delay), cfg=cfg,
                )
            else:
                summary = build_handoff_summary(st, region=args.region, delay=int(args.delay), cfg=cfg)
            if args.json:
                print(json.dumps(summary, ensure_ascii=False, indent=2))
            else:
                print(format_handoff_md(summary))
            return 0

        if args.command == "next-action":
            from wqb_harness.pipelines.orchestrator import compute_next_action
            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            act = compute_next_action(
                st,
                exchange,
                region=args.region,
                delay=int(args.delay),
                universe=getattr(args, "universe", None),
                dataset_id=getattr(args, "dataset", None),
                cfg=cfg,
            )
            print(json.dumps(act, ensure_ascii=False, indent=2))
            return 0

        if args.command == "solve-task":
            from wqb_harness.core.kb_store import KBStore
            from wqb_harness.core.llm_client import MockLLMClient, create_llm_client
            from wqb_harness.pipelines.auto_task_runner import build_dry_run_mock_handler
            from wqb_harness.pipelines.orchestrator import solve_and_optionally_ingest

            adapter, st = _init_adapter_and_storage(args, cfg, require_auth=False)
            kb = KBStore(config=cfg, kb_dir=getattr(args, "kb_dir", None))
            if bool(args.dry_run):
                llm = MockLLMClient(handler=build_dry_run_mock_handler(exchange), config=cfg)
            else:
                try:
                    llm = create_llm_client(cfg)
                except Exception:
                    llm = MockLLMClient(handler=build_dry_run_mock_handler(exchange), config=cfg)

            task_paths: list[Path] = []
            if getattr(args, "all_pending", False):
                task_paths = exchange.list_pending_tasks()
            elif getattr(args, "task", None):
                task_paths = [Path(args.task)]
            else:
                pending = exchange.list_pending_tasks()
                if pending:
                    task_paths = [pending[0]]

            if not task_paths:
                print(json.dumps({"solved": 0, "reason": "no_pending_tasks"}, ensure_ascii=False, indent=2))
                return 0

            out_wave = Path(args.out_wave) if getattr(args, "out_wave", None) else None
            results = [
                solve_and_optionally_ingest(
                    tp,
                    cfg=cfg,
                    storage=st,
                    adapter=adapter,
                    kb=kb,
                    exchange=exchange,
                    llm=llm,
                    ingest=bool(getattr(args, "ingest", False)),
                    out_wave_path=out_wave,
                    max_sims=int(getattr(args, "max_sims", 4)),
                    dry_run=bool(args.dry_run),
                    reports_dir=reports_dir,
                )
                for tp in task_paths
            ]
            print(json.dumps({"solved": len(results), "results": results}, ensure_ascii=False, indent=2))
            return 0

        if args.command == "prepare-hypothesis":
            from wqb_harness.core.kb_store import KBStore
            from wqb_harness.pipelines.hypothesis_compiler import SpecValidationError, prepare_hypothesis_task

            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            kb = KBStore(config=cfg, kb_dir=getattr(args, "kb_dir", None))
            try:
                tp = prepare_hypothesis_task(
                    st,
                    kb,
                    exchange,
                    region=args.region,
                    delay=int(args.delay),
                    universe=args.universe,
                    dataset_id=args.dataset,
                    category=args.category,
                    slot_type=getattr(args, "slot_type", None),
                    field_limit=int(getattr(args, "field_limit", 80)),
                    cfg=cfg,
                    dry_run=bool(args.dry_run),
                )
            except SpecValidationError as exc:
                logger.error("prepare-hypothesis failed: %s", exc)
                return 3
            print(json.dumps({"task_path": str(tp)}, ensure_ascii=False, indent=2))
            return 0

        if args.command == "ingest-hypothesis":
            from wqb_harness.core.kb_store import KBStore
            from wqb_harness.pipelines.hypothesis_compiler import SpecValidationError, ingest_hypothesis_task

            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            kb = KBStore(config=cfg, kb_dir=getattr(args, "kb_dir", None))
            try:
                res = ingest_hypothesis_task(
                    st,
                    kb,
                    exchange,
                    result_path=args.result,
                    out_wave_path=args.out,
                    task_path=getattr(args, "task", None),
                    sim_mode=getattr(args, "sim_mode", None),
                    cfg=cfg,
                )
            except SpecValidationError as exc:
                logger.error("ingest-hypothesis failed: %s", exc)
                return 3
            print(json.dumps(res["summary"], ensure_ascii=False, indent=2))
            return 0

        if args.command == "prepare-evolve":
            from wqb_harness.core.kb_store import KBStore
            from wqb_harness.pipelines.auto_evolve_payout import prepare_evolve_task

            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            kb = KBStore(config=cfg, kb_dir=getattr(args, "kb_dir", None))
            excl = [x.strip() for x in str(args.exclude_datasets).split(",") if x.strip()]
            tp = prepare_evolve_task(
                st,
                kb,
                exchange,
                region=args.region,
                delay=int(args.delay),
                max_parents=int(args.max_parents),
                exclude_datasets=excl,
                sim_mode=getattr(args, "sim_mode", None),
                cfg=cfg,
                dry_run=bool(args.dry_run),
            )
            print(json.dumps({"task_path": str(tp) if tp else None}, ensure_ascii=False, indent=2))
            return 0

        if args.command == "ingest-evolve":
            from wqb_harness.core.kb_store import KBStore
            from wqb_harness.pipelines.auto_evolve_payout import ingest_evolve_task

            st = StorageManager(db_path=_resolve_db_path(args), config=cfg)
            kb = KBStore(config=cfg, kb_dir=getattr(args, "kb_dir", None))
            res = ingest_evolve_task(
                st,
                kb,
                exchange,
                result_path=args.result,
                out_wave_path=args.out,
                task_path=getattr(args, "task", None),
                max_batches=int(args.max_batches),
                sim_mode=getattr(args, "sim_mode", None),
                cfg=cfg,
            )
            print(json.dumps(res["summary"], ensure_ascii=False, indent=2))
            return 0

    except TaskResultValidationError as exc:
        logger.error("Task validation failed:\n%s", exc)
        return 3

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
