"""Task 5: Phase 2 CLI Controller with Hard Budget Lock, Resume Support, and Offline Dry-Run.

Usage:
  python -m wqb_harness.pipelines.run_phase2 generate-seeds --region USA --delay 1 --universe TOP3000 --dataset fundamental6 [--max-field-batches 2] [--dry-run]
  python -m wqb_harness.pipelines.run_phase2 enhance --region USA --delay 1 --universe TOP3000 --dataset fundamental6 --max-sims 16 [--dry-run]
  python -m wqb_harness.pipelines.run_phase2 final-audit --region USA --dataset fundamental6 --max-sims 8 [--skip-prod-corr] [--dry-run]
  python -m wqb_harness.pipelines.run_phase2 run-all --region USA --delay 1 --universe TOP3000 --dataset fundamental6 --max-sims 16 [--max-field-batches 1] [--skip-prod-corr] [--dry-run]
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd

from wqb_harness.core.ast_corrector import extract_identifiers
from wqb_harness.core.config import DEFAULT_DATA_DIR, DEFAULT_REPORTS_DIR, load_settings
from wqb_harness.core.llm_client import BaseLLMClient, MockLLMClient, create_llm_client
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.prompts import BareSignalBatchResponse, FinalReviewResponse
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import WQBAdapter, _basic_extract_fields
from wqb_harness.pipelines.enhancer import SimBudgetTracker, TieredEnhancerPipeline
from wqb_harness.pipelines.final_auditor import FinalAuditorPipeline
from wqb_harness.pipelines.seed_generator import SeedGeneratorPipeline

logger = logging.getLogger("wqb_harness.phase2")


def _safe_extract_fields(expr: str) -> set[str]:
    try:
        _, fields = extract_identifiers(expr)
        return fields
    except Exception:
        return _basic_extract_fields(expr)


class DryRunWQBAdapter(WQBAdapter):
    """Offline synthetic WQB adapter for ``--dry-run`` end-to-end verification (0 API / 0 quota)."""

    def __init__(self, *, data_dir: Path, config: dict[str, Any]) -> None:
        super().__init__(data_dir=data_dir, config=config, session=object(), legacy_root=data_dir)
        self._dates = pd.bdate_range("2023-01-02", periods=260)
        rng = np.random.default_rng(20261130)
        self._ortho_q, _ = np.linalg.qr(rng.normal(0, 1, size=(260, 100)))
        self._sim_counter = 0
        self._pnl_store: dict[str, dict[str, float]] = {}

    def authenticate(self, allow_interactive_persona: bool = False, **_kwargs: Any) -> bool:
        return True

    def get_datafields(
        self, region: str, delay: int, universe: str, dataset_id: str, **_kwargs: Any
    ) -> list[dict[str, Any]]:
        prefix = dataset_id[:4]
        return [
            {"id": f"{prefix}_ebitda", "description": "EBITDA Operating Profit", "type": "MATRIX", "coverage": 0.94},
            {"id": f"{prefix}_assets", "description": "Total Assets", "type": "MATRIX", "coverage": 0.98},
            {"id": f"{prefix}_sales", "description": "Total Revenue / Sales", "type": "MATRIX", "coverage": 0.96},
            {"id": f"{prefix}_debt", "description": "Total Debt", "type": "MATRIX", "coverage": 0.91},
            {"id": f"{prefix}_cash", "description": "Cash and Short-Term Investments", "type": "MATRIX", "coverage": 0.93},
            {"id": f"{prefix}_capex", "description": "Capital Expenditures", "type": "MATRIX", "coverage": 0.89},
            {"id": f"{prefix}_vec_rev", "description": "Segment Revenue Vector", "type": "VECTOR", "coverage": 0.85},
            {"id": f"{prefix}_sparse", "description": "Low coverage field", "type": "MATRIX", "coverage": 0.12},
        ]

    def submit_multi_simulation(
        self, expressions: list[str], shared_settings: SimSettings, **_kwargs: Any
    ) -> list[SimResult]:
        from wqb_harness.core.batch_policy import batch_bounds

        region = getattr(shared_settings, "region", "") or "DEU"
        # Validate against the same (min, max) window the live adapter enforces - the
        # default batch size is a packing target, not the ceiling, so a dry run must
        # accept 3 expressions on a 10-wide region exactly like the real adapter.
        min_size, _default_size, max_size = batch_bounds(self.cfg, region)
        if not (min_size <= len(expressions) <= max_size):
            raise ValueError(
                f"DryRunWQBAdapter requires {min_size}..{max_size} expressions "
                f"for {region}, got {len(expressions)}"
            )
        results: list[SimResult] = []
        for expr in expressions:
            self._sim_counter += 1
            # Deterministic unique 8-char dry-run alpha ID (collision-free across CLI invocations)
            sig_hex = hashlib.md5(
                f"{expr}|{shared_settings.region}|{shared_settings.universe}|{shared_settings.delay}|"
                f"{shared_settings.neutralization}|{shared_settings.decay}|{shared_settings.truncation}".encode("utf-8")
            ).hexdigest()
            aid = f"DRY{sig_hex[:5].upper()}"
            digest = int(sig_hex[:8], 16)
            col_idx = digest % self._ortho_q.shape[1]
            daily = self._ortho_q[:, col_idx] * 0.01 + 0.0005
            cum = np.cumsum(daily)
            pnl = {d.strftime("%Y-%m-%d"): float(v) for d, v in zip(self._dates, cum)}
            self._pnl_store[aid] = pnl

            base_sharpe = 1.08 + (digest % 16) / 100.0
            margin_bps = 16.5
            if "winsorize(" in expr or "group_rank(" in expr:
                base_sharpe = max(base_sharpe + 0.35, 1.52)
                margin_bps = 19.5
            elif expr.startswith(("rank(", "ts_")):
                base_sharpe = max(base_sharpe + 0.22, 1.38)
            elif expr.startswith("sign("):
                base_sharpe = max(base_sharpe * 0.78, 1.05)

            results.append(
                SimResult(
                    alpha_id=aid,
                    expression=expr,
                    settings=shared_settings,
                    sharpe=round(base_sharpe, 3),
                    fitness=round(base_sharpe * 0.72, 3),
                    turnover=0.14,
                    margin_bps=margin_bps,
                    long_count=250,
                    short_count=250,
                    # §2.1: a dry run must carry the same SHAPE of facts a real FULL
                    # report does, or gate screen can only say UNKNOWN. Emitting the
                    # eligibility classification here is what lets the offline
                    # end-to-end test exercise the real decision path instead of a
                    # permanent "unproven" stub.
                    checks=[{"name": "LOW_SHARPE", "result": "PASS"}]
                    + (
                        [
                            {"name": "MATCHES_THEMES", "result": "PASS"},
                            {"name": "MATCHES_PYRAMID", "result": "PASS"},
                        ]
                        if str(shared_settings.simulation_mode).upper() == "FULL"
                        else []
                    ),
                    classifications=(
                        [{"group": "POWER_POOL", "value": "POWER_POOL_ELIGIBLE"}]
                        if str(shared_settings.simulation_mode).upper() == "FULL"
                        else []
                    ),
                    pnl_series=pnl,
                    yearly_stats=[
                        {"year": 2023, "sharpe": round(base_sharpe * 0.95, 2)},
                        {"year": 2024, "sharpe": round(base_sharpe * 1.05, 2)},
                    ],
                )
            )
        return results

    def get_alpha_pnl(self, alpha_id: str) -> dict[str, float]:
        return dict(self._pnl_store.get(alpha_id, {}))

    def check_prod_correlation(self, alpha_id: str) -> float:
        return 0.32

    def mark_alpha_blue(
        self,
        alpha_id: str,
        description: str,
        *,
        i_authorize_color_write: bool = False,
    ) -> bool:
        # Mirror the live signature: a test written against WQBAdapter must not blow up
        # with TypeError just because it ran against the offline adapter.
        return True


def _build_dry_run_llm(cfg: dict[str, Any], dataset_id: str) -> MockLLMClient:
    prefix = dataset_id[:4]

    def _handler(
        profile_name: str,
        _sys_prompt: str,
        _usr_prompt: str,
        response_model: type[Any],
    ) -> dict[str, Any]:
        if response_model is BareSignalBatchResponse:
            return {
                "signals": [
                    {
                        "expression": f"{prefix}_ebitda / {prefix}_assets",
                        "hypothesis": "Higher operating profitability per unit of assets predicts outperformance",
                        "economic_mechanism": "Capital efficiency & earnings quality",
                        "fields": [f"{prefix}_ebitda", f"{prefix}_assets"],
                    },
                    {
                        "expression": f"({prefix}_cash - {prefix}_debt) / {prefix}_assets",
                        "hypothesis": "Stronger net cash balance sheet cushions drawdowns and funds growth",
                        "economic_mechanism": "Balance-sheet conservatism premium",
                        "fields": [f"{prefix}_cash", f"{prefix}_debt", f"{prefix}_assets"],
                    },
                    {
                        "expression": f"{prefix}_sales / {prefix}_assets",
                        "hypothesis": "Higher asset turnover reflects superior operational velocity",
                        "economic_mechanism": "Operating efficiency factor",
                        "fields": [f"{prefix}_sales", f"{prefix}_assets"],
                    },
                    {
                        "expression": f"{prefix}_vec_rev / {prefix}_assets",
                        "hypothesis": "Segment revenue intensity normalized by firm size",
                        "economic_mechanism": "Cross-segment revenue productivity (tests VECTOR auto-expansion)",
                        "fields": [f"{prefix}_vec_rev", f"{prefix}_assets"],
                    },
                ]
            }
        if response_model is FinalReviewResponse:
            return {
                "economic_explanation": "基于基本面资本效率与现金流质量刻画公司盈利能力差异。",
                "high_value_meaning": "因子值越高表示单位资产创造的经营收益或净现金水平越强。",
                "long_short_rationale": "做多高盈利质量、资产效率高的标的，做空资本回报偏弱、杠杆偏高的标的。",
                "counter_arguments_and_risks": [
                    "可能存在轻资产科技行业与重资产周期行业的系统性风格偏置。",
                    "财报季会计口径调整或一次性非经常性损益可能导致阶段性信号失真。",
                ],
                "verdict": "RECOMMEND",
                "platform_description": "Fundamental operating efficiency and balance-sheet quality signal normalized by total assets.",
            }
        raise ValueError(f"Unexpected dry-run response_model: {response_model}")

    return MockLLMClient(handler=_handler, config=cfg)


def _configure_logging(reports_dir: Path) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    log_path = reports_dir / f"run_{ts}.log"

    root_logger = logging.getLogger("wqb_harness")
    root_logger.setLevel(logging.INFO)
    # Remove stale handlers from previous invocations in the same process
    for h in list(root_logger.handlers):
        root_logger.removeHandler(h)
        try:
            h.close()
        except Exception:
            pass

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s - %(message)s")
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(fmt)
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(fmt)

    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)
    return log_path


def _build_parser(default_max_sims: int) -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", type=str, default=None, help="Path to settings.yaml")
    common.add_argument("--db-path", type=str, default=None, help="Override SQLite DB path")
    common.add_argument("--reports-dir", type=str, default=None, help="Directory for reports & logs")
    common.add_argument("--llm-provider", type=str, default=None, help="Override LLM provider")
    common.add_argument("--dry-run", action="store_true", help="Run offline with Mock LLM & Mock WQB (0 quota)")
    common.add_argument(
        "--allow-interactive-persona",
        action="store_true",
        help="Bridge Persona biometric auth if required during live authenticate()",
    )

    parser = argparse.ArgumentParser(
        prog="python -m wqb_harness.pipelines.run_phase2",
        description="WQB Alpha Harness Workflow — Phase 2 CLI Orchestrator",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. generate-seeds
    p_gen = sub.add_parser("generate-seeds", parents=[common], help="Generate & clean bare-signal seeds")
    p_gen.add_argument("--region", required=True)
    p_gen.add_argument("--delay", type=int, default=1)
    p_gen.add_argument("--universe", required=True)
    p_gen.add_argument("--dataset", required=True)
    p_gen.add_argument("--category", default="")
    p_gen.add_argument("--max-field-batches", type=int, default=None)

    # 2. enhance
    p_enh = sub.add_parser("enhance", parents=[common], help="Run Tier 0 -> 1 -> 2 -> 3 enhancement funnel")
    p_enh.add_argument("--region", required=True)
    p_enh.add_argument("--delay", type=int, default=1)
    p_enh.add_argument("--universe", required=True)
    p_enh.add_argument("--dataset", required=True)
    p_enh.add_argument("--max-sims", type=int, default=default_max_sims)
    p_enh.add_argument("--neutralization", type=str, default=None)

    # 3. final-audit
    p_aud = sub.add_parser("final-audit", parents=[common], help="Run Local SC, Rank/Sign, ProdCorr, AI Debate & Report")
    p_aud.add_argument("--region", required=True)
    p_aud.add_argument("--dataset", required=True)
    p_aud.add_argument("--max-sims", type=int, default=default_max_sims)
    p_aud.add_argument("--skip-prod-corr", action="store_true")

    # 4. run-all
    p_all = sub.add_parser("run-all", parents=[common], help="Run full Phase 2 end-to-end pipeline")
    p_all.add_argument("--region", required=True)
    p_all.add_argument("--delay", type=int, default=1)
    p_all.add_argument("--universe", required=True)
    p_all.add_argument("--dataset", required=True)
    p_all.add_argument("--category", default="")
    p_all.add_argument("--max-field-batches", type=int, default=None)
    p_all.add_argument("--max-sims", type=int, default=default_max_sims)
    p_all.add_argument("--neutralization", type=str, default=None)
    p_all.add_argument("--skip-prod-corr", action="store_true")

    return parser


def _init_runtime(
    args: argparse.Namespace,
    cfg: dict[str, Any],
) -> tuple[WQBAdapter, StorageManager, BaseLLMClient]:
    if args.db_path:
        db_path = Path(args.db_path)
    elif args.dry_run:
        # Isolate default dry-run DB so production wqb_state.db (with live OS PnLs) is never polluted
        db_path = DEFAULT_DATA_DIR / "wqb_dry_run_state.db"
    else:
        db_path = DEFAULT_DATA_DIR / "wqb_state.db"

    storage = StorageManager(db_path=db_path, config=cfg)

    if args.dry_run:
        adapter: WQBAdapter = DryRunWQBAdapter(data_dir=db_path.parent, config=cfg)
        llm_client: BaseLLMClient = _build_dry_run_llm(cfg, args.dataset)
    else:
        adapter = WQBAdapter(config=cfg)
        adapter.authenticate(allow_interactive_persona=bool(args.allow_interactive_persona))
        stale_days = int(cfg.get("phase2", {}).get("os_pnl_stale_days", 7))
        refreshed = adapter.sync_os_alphas(
            args.region,
            storage,
            stale_days=stale_days,
            field_extractor=_safe_extract_fields,
        )
        logger.info("[Bootstrap] Authenticated & synced OS alphas for %s (refreshed=%d)", args.region.upper(), refreshed)
        llm_client = create_llm_client(cfg, provider_override=args.llm_provider)

    return adapter, storage, llm_client


def main(argv: Sequence[str] | None = None) -> int:
    cfg = load_settings()
    default_max_sims = int(cfg.get("phase2", {}).get("default_max_sims", 16))
    parser = _build_parser(default_max_sims)
    args = parser.parse_args(argv)

    if args.config:
        cfg = load_settings(args.config)

    reports_dir = Path(args.reports_dir) if args.reports_dir else DEFAULT_REPORTS_DIR
    log_path = _configure_logging(reports_dir)
    logger.info("=== Phase 2 CLI start: command=%s dry_run=%s log=%s ===", args.command, args.dry_run, log_path)

    # Validate --max-sims upfront whenever applicable
    if hasattr(args, "max_sims"):
        try:
            SimBudgetTracker(int(args.max_sims))
        except ValueError as exc:
            logger.error("Invalid --max-sims: %s", exc)
            return 2

    adapter, storage, llm_client = _init_runtime(args, cfg)

    if args.command == "generate-seeds":
        gen = SeedGeneratorPipeline(adapter, storage, llm_client, config=cfg)
        summary = gen.run(
            region=args.region,
            delay=args.delay,
            universe=args.universe,
            dataset_id=args.dataset,
            category=args.category,
            max_field_batches=args.max_field_batches,
            dry_run=args.dry_run,
        )
        logger.info("[generate-seeds] Summary: %s", summary.model_dump_json())
        return 0

    if args.command == "enhance":
        budget = SimBudgetTracker(int(args.max_sims))
        enhancer = TieredEnhancerPipeline(adapter, storage, config=cfg)
        summary = enhancer.run(
            region=args.region,
            delay=args.delay,
            universe=args.universe,
            dataset_id=args.dataset,
            budget=budget,
            neutralization=args.neutralization,
            dry_run=args.dry_run,
        )
        logger.info(
            "[enhance] Summary: spent=%d/%d remaining=%d promising=%d tiers=%s early_stopped=%s",
            summary.sims_spent,
            budget.max_sims,
            summary.sims_remaining,
            summary.promising_count,
            summary.tiers_executed,
            summary.early_stopped,
        )
        return 0

    if args.command == "final-audit":
        budget = SimBudgetTracker(int(args.max_sims))
        auditor = FinalAuditorPipeline(adapter, storage, llm_client, config=cfg, reports_dir=reports_dir)
        report = auditor.run(
            region=args.region,
            dataset_id=args.dataset,
            budget=budget,
            skip_prod_corr=bool(args.skip_prod_corr),
            dry_run=args.dry_run,
        )
        logger.info(
            "[final-audit] Loaded=%d LocalPass=%d RSPass=%d ProdPass=%d Reviewed=%d Blue=%d Rejected=%d Spent=%d",
            report.candidates_loaded,
            report.passed_stage4_1_local,
            report.passed_stage4_2_rank_sign,
            report.passed_stage4_3_prod_corr,
            report.reviewed_by_ai,
            report.marked_blue_count,
            report.rejected_count,
            report.sims_spent,
        )
        logger.info("[final-audit] Reports: MD=%s | CSV=%s", report.markdown_report_path, report.csv_report_path)
        return 0

    if args.command == "run-all":
        total_max = int(args.max_sims)
        # Reserve 4 sims for Rank/Sign when total_max >= 8; unspent enhance sims roll over to audit
        enhance_cap = total_max - 4 if total_max >= 8 else total_max
        enhance_budget = SimBudgetTracker(enhance_cap)

        # Stage 1: Seed generation
        gen = SeedGeneratorPipeline(adapter, storage, llm_client, config=cfg)
        gen_summary = gen.run(
            region=args.region,
            delay=args.delay,
            universe=args.universe,
            dataset_id=args.dataset,
            category=args.category,
            max_field_batches=args.max_field_batches,
            dry_run=args.dry_run,
        )
        logger.info(
            "[run-all][1/3 generate-seeds] fields=%d->%d raw=%d vec_expanded=%d inserted=%d",
            gen_summary.total_fields_fetched,
            gen_summary.fields_after_filter,
            gen_summary.raw_signals_generated,
            gen_summary.vec_expanded_count,
            gen_summary.inserted_seed_count,
        )

        # Stage 2: Tiered enhancement
        enhancer = TieredEnhancerPipeline(adapter, storage, config=cfg)
        enh_summary = enhancer.run(
            region=args.region,
            delay=args.delay,
            universe=args.universe,
            dataset_id=args.dataset,
            budget=enhance_budget,
            neutralization=args.neutralization,
            dry_run=args.dry_run,
        )
        logger.info(
            "[run-all][2/3 enhance] spent=%d/%d tiers=%s promising=%d same_axis_filtered=%d early_stopped=%s",
            enh_summary.sims_spent,
            total_max,
            enh_summary.tiers_executed,
            enh_summary.promising_count,
            enh_summary.same_axis_filtered_count,
            enh_summary.early_stopped,
        )

        # Stage 3: Final audit using remaining total budget (strictly <= total_max)
        remaining_total = total_max - enh_summary.sims_spent
        if remaining_total >= 4:
            audit_budget = SimBudgetTracker(remaining_total)
        else:
            audit_budget = SimBudgetTracker(4)
            audit_budget.spent = 4
            audit_budget.budget_exhausted = True

        auditor = FinalAuditorPipeline(adapter, storage, llm_client, config=cfg, reports_dir=reports_dir)
        audit_report = auditor.run(
            region=args.region,
            dataset_id=args.dataset,
            budget=audit_budget,
            skip_prod_corr=bool(args.skip_prod_corr),
            dry_run=args.dry_run,
        )
        total_spent = enh_summary.sims_spent + audit_report.sims_spent
        logger.info(
            "[run-all][3/3 final-audit] loaded=%d local_pass=%d rs_pass=%d ai_reviewed=%d blue=%d rejected=%d "
            "total_sims_spent=%d/%d",
            audit_report.candidates_loaded,
            audit_report.passed_stage4_1_local,
            audit_report.passed_stage4_2_rank_sign,
            audit_report.reviewed_by_ai,
            audit_report.marked_blue_count,
            audit_report.rejected_count,
            total_spent,
            total_max,
        )
        logger.info(
            "[run-all] Exported Reports: MD=%s | CSV=%s | LOG=%s",
            audit_report.markdown_report_path,
            audit_report.csv_report_path,
            log_path,
        )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
