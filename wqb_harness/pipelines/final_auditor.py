"""Task 4: Final Auditor Pipeline — Local SelfCorr, Paired Rank/Sign, ProdCorr, AI Debate & Reports.

Strictly enforces Phase 2 safety boundaries:
  - Maximum platform privilege is ``mark_alpha_blue``; ``submit_alpha`` is NEVER called or exposed.
  - Local SelfCorr uses signed ``max(corr)`` (with ``MIRROR_WARNING`` if ``min_corr <= -0.75``).
  - Rank/Sign variants are packed in exact-4 pairs (zero wasted slots, never re-running original expr).
"""
from __future__ import annotations

import csv
import json
import logging
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from wqb_harness.core.ast_corrector import extract_identifiers
from wqb_harness.core.config import DEFAULT_REPORTS_DIR, get_region_config, load_settings
from wqb_harness.core.gates import (
    build_rank_sign_pair_batch,
    build_rank_sign_single_batch,
    check_prod_corr_eligibility,
    evaluate_complexity_and_recent_decay,
    evaluate_ra_checks,
    evaluate_rank_sign_test,
    is_dead_or_invalid_alpha,
)
from wqb_harness.core.llm_client import BaseLLMClient
from wqb_harness.core.local_corr import (
    compute_local_self_corr_stats,
    compute_portfolio_marginal_sharpe,
)
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.prompts import FinalReviewResponse, build_final_review_prompts
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import WQBAdapter, _basic_extract_fields
from wqb_harness.pipelines.enhancer import SimBudgetTracker, _row_to_sim_result, _settings_signature

logger = logging.getLogger(__name__)


class AuditedCandidate(BaseModel):
    """Per-candidate audit trail produced by ``FinalAuditorPipeline``."""

    alpha_id: str
    expression: str
    tier: int = 0
    sharpe: float | None = None
    fitness: float | None = None
    turnover: float | None = None
    margin_bps: float | None = None
    self_corr: float | None = None
    min_self_corr: float | None = None
    mirror_warning: bool = False
    uses_seen_field: bool = False
    rank_sharpe: float | None = None
    sign_sharpe: float | None = None
    rank_sign_ratio: float | None = None
    prod_corr: float | None = None
    portfolio_delta_sharpe: float | None = None
    recent_2y_decay: bool = False
    diagnostic_warnings: list[str] = Field(default_factory=list)
    status: str = "SIMULATED"
    rejection_reasons: list[str] = Field(default_factory=list)
    review: FinalReviewResponse | None = None
    marked_blue: bool = False
    yearly_stats: list[dict[str, Any]] = Field(default_factory=list)


class AuditReport(BaseModel):
    """Summary and exported report paths returned by ``FinalAuditorPipeline.run``."""

    region: str
    dataset_id: str
    candidates_loaded: int = 0
    passed_stage4_1_local: int = 0
    passed_stage4_2_rank_sign: int = 0
    passed_stage4_3_prod_corr: int = 0
    reviewed_by_ai: int = 0
    marked_blue_count: int = 0
    rejected_count: int = 0
    sims_spent: int = 0
    markdown_report_path: str = ""
    csv_report_path: str = ""
    items: list[AuditedCandidate] = Field(default_factory=list)


def _safe_extract_fields(expr: str) -> set[str]:
    try:
        _, fields = extract_identifiers(expr)
        return fields
    except Exception:
        return _basic_extract_fields(expr)


class FinalAuditorPipeline:
    """Stage 4 deterministic pre-check, paired Rank/Sign, ProdCorr, AI two-sided debate, and reporting."""

    def __init__(
        self,
        adapter: WQBAdapter,
        storage: StorageManager,
        llm_client: BaseLLMClient,
        *,
        config: dict[str, Any] | None = None,
        reports_dir: str | Path | None = None,
        field_descriptions_map: dict[str, str] | None = None,
    ) -> None:
        self.adapter = adapter
        self.storage = storage
        self.llm_client = llm_client
        self.cfg = config if config is not None else load_settings()
        self.reports_dir = Path(reports_dir) if reports_dir is not None else DEFAULT_REPORTS_DIR
        self._field_desc_map: dict[str, str] = dict(field_descriptions_map or {})
        self._pnl_cache: dict[str, dict[str, float]] = {}

    def _resolve_field_descriptions(
        self,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        used_fields: set[str],
    ) -> list[dict[str, str]]:
        if not self._field_desc_map and used_fields:
            try:
                raw_fields = self.adapter.get_datafields(region, delay, universe, dataset_id)
                for f in raw_fields:
                    fid = str(f.get("id", "")).strip()
                    desc = str(f.get("description", "") or "").strip()
                    if fid and desc:
                        self._field_desc_map[fid] = desc
            except Exception:
                pass
        return [
            {"id": fid, "description": self._field_desc_map.get(fid, fid)}
            for fid in sorted(used_fields)
        ]

    def run(
        self,
        region: str,
        dataset_id: str,
        budget: SimBudgetTracker,
        *,
        skip_prod_corr: bool = False,
        dry_run: bool = False,
    ) -> AuditReport:
        """Execute Stages 4.1 -> 4.5 for all unaudited high-potential candidates in ``dataset_id``."""
        region_upper = region.upper()
        region_cfg = get_region_config(self.cfg, region_upper)
        corr_cfg = self.cfg.get("correlation", {})
        anti_cfg = self.cfg.get("anti_overfit_and_dedup", {})
        funnel_cfg = self.cfg.get("funnel_gates", {})

        min_sharpe = float(funnel_cfg.get("step1_min_abs_sharpe", 1.0))
        margin_min_bps = float(region_cfg["margin_min_bps"])
        rolling_years = int(corr_cfg.get("pnl_rolling_years", 4))
        prod_corr_blue_flag = float(corr_cfg.get("prod_corr_blue_flag", 0.75))
        rs_min_ratio = float(anti_cfg.get("rank_sign_min_sharpe_ratio", 0.50))
        strict_names = set(self.cfg.get("ra_strict_check_names", []))

        report = AuditReport(region=region_upper, dataset_id=dataset_id)
        spent_before = budget.spent

        # ---- Stage 4.1: Local Zero-Cost Pre-Check ----
        rows = self.storage.fetch_alphas_by_tier(
            region=region_upper,
            dataset_id=dataset_id,
            exclude_tiers=[9],
            min_sharpe=min_sharpe,
            min_margin_bps=margin_min_bps,
            max_fail_ra=0,
            unaudited_only=True,
        )
        rows = [r for r in rows if r.get("alpha_id")]
        report.candidates_loaded = len(rows)

        os_pnls = self.storage.get_os_pnls(region_upper)
        ppa_pnls = self.storage.get_ppa_pnls(region_upper) if hasattr(self.storage, "get_ppa_pnls") else {}
        min_dsr = float(self.cfg.get("overfit", {}).get("min_dsr", 0.90))
        enforce_dsr = bool(self.cfg.get("overfit", {}).get("enforce_dsr_gate", False))
        tiers = self.storage.get_submitted_field_tiers(region_upper)
        seen_or_heavy = set(tiers["seen_fields"].keys()) | set(tiers["heavy_fields"].keys())

        stage4_1_survivors: list[tuple[AuditedCandidate, SimResult, dict[str, Any]]] = []
        all_items: list[AuditedCandidate] = []

        for row in rows:
            sim = _row_to_sim_result(row, self._pnl_cache)
            aid = str(row["alpha_id"])
            expr = sim.expression

            used_fields = _safe_extract_fields(expr)
            uses_seen = bool(used_fields & seen_or_heavy)

            if sim.pnl_series is None:
                try:
                    fetched = self.adapter.get_alpha_pnl(aid)
                    if fetched:
                        sim.pnl_series = fetched
                        self._pnl_cache[aid] = fetched
                except Exception as exc:
                    logger.warning("[Auditor] Failed to fetch PnL for %s: %s", aid, exc)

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
                expr,
                yearly_stats=sim.yearly_stats,
                turnover=sim.turnover,
                overall_sharpe=sim.sharpe,
                cfg=self.cfg,
            )

            eligible, reasons = check_prod_corr_eligibility(
                sim,
                local_sc,
                region_upper,
                self.cfg,
                uses_seen_field=uses_seen,
            )
            if comp_diag["blocking_issues"]:
                eligible = False
                reasons = list(reasons) + list(comp_diag["blocking_issues"])

            is_dead, dead_reason = is_dead_or_invalid_alpha(sim, self.cfg)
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

            # T06: portfolio delta gate (replaces legacy Sharpe-tier gating for review).
            min_delta = float(self.cfg.get("portfolio_objective", {}).get("min_delta_for_review", 0.01))
            # T06 gate applies to score-driven PROMISING candidates; legacy SIMULATED
            # records (fixtures/tests) remain governed by the existing hard gates.
            if str(row.get("status", "")) == "PROMISING" and (port_delta is None or float(port_delta) < min_delta):
                eligible = False
                reasons = list(reasons) + ["LOW_PORTFOLIO_DELTA"]

            item = AuditedCandidate(
                alpha_id=aid,
                expression=expr,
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
            all_items.append(item)

            if not eligible:
                item.status = "REJECTED"
                item.rejection_reasons.extend(reasons)
                self.storage.update_alpha_audit_result(
                    alpha_id=aid,
                    status="REJECTED",
                    self_corr=local_sc,
                )
            else:
                self.storage.update_alpha_audit_result(alpha_id=aid, self_corr=local_sc)
                stage4_1_survivors.append((item, sim, row))

        # T06: survivors ordered by portfolio_score (desc), None last.
        def _score_key(entry: tuple[AuditedCandidate, SimResult, dict[str, Any]]) -> float:
            val = entry[2].get("portfolio_score")
            return float(val) if val is not None else float("-inf")

        stage4_1_survivors.sort(key=_score_key, reverse=True)
        report.passed_stage4_1_local = len(stage4_1_survivors)

        # ---- Stage 4.2: Paired Exact-4 Rank/Sign Automation ----
        grouped_rs: dict[tuple[Any, ...], list[tuple[AuditedCandidate, SimResult, dict[str, Any]]]] = defaultdict(list)
        for entry in stage4_1_survivors:
            grouped_rs[_settings_signature(entry[1].settings)].append(entry)

        stage4_2_survivors: list[tuple[AuditedCandidate, SimResult, dict[str, Any]]] = []

        def _record_tier9_variant(variant_sim: SimResult, parent_alpha_id: str) -> None:
            fail_cnt, _, _ = evaluate_ra_checks(variant_sim.checks, strict_names)
            self.storage.record_sim_result(
                variant_sim,
                dataset_id=dataset_id,
                parent_alpha_id=parent_alpha_id,
                fail_ra_count=fail_cnt,
                status="ERROR" if variant_sim.raw_error else "SIMULATED",
                tier=9,
            )

        def _evaluate_candidate_rs(
            entry: tuple[AuditedCandidate, SimResult, dict[str, Any]],
            rank_res: SimResult,
            sign_res: SimResult,
        ) -> None:
            item, sim, _row = entry
            orig_sh = float(sim.sharpe or 0.0)
            r_sh = rank_res.sharpe
            s_sh = sign_res.sharpe
            item.rank_sharpe = r_sh
            item.sign_sharpe = s_sh

            if r_sh is None or s_sh is None or orig_sh <= 0:
                ratio = 0.0
                passed = False
            else:
                ratio = min(float(r_sh), float(s_sh)) / orig_sh
                passed = evaluate_rank_sign_test(orig_sh, float(r_sh), float(s_sh), min_ratio=rs_min_ratio)

            item.rank_sign_ratio = round(ratio, 4)
            if passed:
                self.storage.update_alpha_audit_result(alpha_id=item.alpha_id, rank_sign_ratio=item.rank_sign_ratio)
                stage4_2_survivors.append(entry)
            else:
                item.status = "REJECTED"
                item.rejection_reasons.append(
                    f"Rank/Sign test failed (orig={orig_sh:.2f}, rank={r_sh}, sign={s_sh}, ratio={ratio:.2f} < {rs_min_ratio:.2f})"
                )
                self.storage.update_alpha_audit_result(
                    alpha_id=item.alpha_id,
                    status="REJECTED",
                    rank_sign_ratio=item.rank_sign_ratio,
                )

        for group_entries in grouped_rs.values():
            idx = 0
            # Pack pairs: [rank(A), sign(A), rank(B), sign(B)]
            while idx + 2 <= len(group_entries):
                if not budget.can_spend(4):
                    logger.info("[Auditor] Budget exhausted during paired Rank/Sign testing.")
                    break
                entry_a = group_entries[idx]
                entry_b = group_entries[idx + 1]
                idx += 2

                shared_settings = entry_a[1].settings
                batch_exprs = build_rank_sign_pair_batch(entry_a[0].expression, entry_b[0].expression)
                budget.spend(4)
                res_4 = self.adapter.submit_multi_simulation(
                    batch_exprs, shared_settings, fetch_pnl=False, fetch_yearly_stats=False
                )
                _record_tier9_variant(res_4[0], entry_a[0].alpha_id)
                _record_tier9_variant(res_4[1], entry_a[0].alpha_id)
                _record_tier9_variant(res_4[2], entry_b[0].alpha_id)
                _record_tier9_variant(res_4[3], entry_b[0].alpha_id)

                _evaluate_candidate_rs(entry_a, res_4[0], res_4[1])
                _evaluate_candidate_rs(entry_b, res_4[2], res_4[3])

            # Pack odd remainder: [rank(C), sign(C), zscore(C), ts_decay_linear(C, 5)]
            if idx < len(group_entries):
                if budget.can_spend(4):
                    entry_c = group_entries[idx]
                    shared_settings = entry_c[1].settings
                    batch_exprs = build_rank_sign_single_batch(entry_c[0].expression)
                    budget.spend(4)
                    res_4 = self.adapter.submit_multi_simulation(
                        batch_exprs, shared_settings, fetch_pnl=False, fetch_yearly_stats=False
                    )
                    for variant_sim in res_4:
                        _record_tier9_variant(variant_sim, entry_c[0].alpha_id)
                    _evaluate_candidate_rs(entry_c, res_4[0], res_4[1])
                else:
                    logger.info("[Auditor] Budget exhausted before trailing single Rank/Sign batch.")

        report.passed_stage4_2_rank_sign = len(stage4_2_survivors)

        # ---- Stage 4.3: ProdCorr (protected by 300s cross-process lock) ----
        stage4_3_survivors: list[tuple[AuditedCandidate, SimResult, dict[str, Any]]] = []
        for entry in stage4_2_survivors:
            item, sim, _row = entry
            if not skip_prod_corr and not dry_run:
                pc = float(self.adapter.check_prod_correlation(item.alpha_id))
                item.prod_corr = pc
                if pc > prod_corr_blue_flag:
                    item.status = "REJECTED"
                    item.rejection_reasons.append(
                        f"ProdCorr {pc:.4f} > prod_corr_blue_flag ({prod_corr_blue_flag:.2f})"
                    )
                    self.storage.update_alpha_audit_result(
                        alpha_id=item.alpha_id,
                        status="REJECTED",
                        prod_corr=pc,
                    )
                    continue
                self.storage.update_alpha_audit_result(alpha_id=item.alpha_id, prod_corr=pc)
            stage4_3_survivors.append(entry)

        report.passed_stage4_3_prod_corr = len(stage4_3_survivors)

        # ---- Stage 4.4: AI Two-Sided Debate & Mark Blue (NEVER submit_alpha) ----
        for item, sim, _row in stage4_3_survivors:
            used_fields = _safe_extract_fields(item.expression)
            field_descs = self._resolve_field_descriptions(
                region_upper,
                sim.settings.delay,
                sim.settings.universe,
                dataset_id,
                used_fields,
            )
            metrics_payload = {
                "sharpe": item.sharpe,
                "fitness": item.fitness,
                "turnover": item.turnover,
                "margin_bps": item.margin_bps,
                "self_corr": item.self_corr,
                "min_self_corr": item.min_self_corr,
                "mirror_warning": item.mirror_warning,
                "uses_seen_field": item.uses_seen_field,
                "rank_sign_ratio": item.rank_sign_ratio,
                "prod_corr": item.prod_corr,
            }
            sys_prompt, usr_prompt = build_final_review_prompts(
                alpha_id=item.alpha_id,
                expression=item.expression,
                field_descriptions=field_descs,
                metrics=metrics_payload,
                yearly_stats=item.yearly_stats,
            )
            review = self.llm_client.generate_structured(
                "review_reasoning",
                sys_prompt,
                usr_prompt,
                FinalReviewResponse,
            )
            item.review = review
            report.reviewed_by_ai += 1
            review_json_str = review.model_dump_json()

            if review.verdict == "REJECT":
                item.status = "REJECTED"
                item.rejection_reasons.append("AI two-sided review verdict: REJECT")
                self.storage.update_alpha_audit_result(
                    alpha_id=item.alpha_id,
                    status="REJECTED",
                    review_json=review_json_str,
                )
            else:
                # T12: humans approve via the review page; no automatic blue marking.
                item.status = "PENDING_REVIEW"
                self.storage.update_alpha_audit_result(
                    alpha_id=item.alpha_id,
                    status="PENDING_REVIEW",
                    review_json=review_json_str,
                )

        report.items = all_items
        report.rejected_count = sum(1 for it in all_items if it.status == "REJECTED")
        report.sims_spent = budget.spent - spent_before

        # ---- Stage 4.5: Export Markdown + CSV Reports ----
        md_path, csv_path = self._export_reports(report)
        report.markdown_report_path = str(md_path)
        report.csv_report_path = str(csv_path)
        return report

    def _export_reports(self, report: AuditReport) -> tuple[Path, Path]:
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        stem = f"phase2_review_{report.region}_{report.dataset_id}_{ts}"
        md_path = self.reports_dir / f"{stem}.md"
        csv_path = self.reports_dir / f"{stem}.csv"

        # Markdown human-readable report
        lines: list[str] = [
            f"# Phase 2 Final Audit Report — {report.region} / {report.dataset_id}",
            "",
            f"- Generated (UTC): `{ts}`",
            f"- Funnel: Loaded `{report.candidates_loaded}` → Local Pre-Check `{report.passed_stage4_1_local}` "
            f"→ Rank/Sign `{report.passed_stage4_2_rank_sign}` → ProdCorr `{report.passed_stage4_3_prod_corr}` "
            f"→ AI Reviewed `{report.reviewed_by_ai}` → Marked BLUE `{report.marked_blue_count}` "
            f"(Rejected `{report.rejected_count}`)",
            f"- Rank/Sign Simulations Spent: `{report.sims_spent}`",
            "",
        ]

        for idx, item in enumerate(report.items, start=1):
            mirror_tag = " **[MIRROR_WARNING]**" if item.mirror_warning else ""
            decay_tag = " **[2Y_DECAY_ALERT]**" if item.recent_2y_decay else ""
            lines.append(f"## {idx}. `{item.alpha_id}` — Status: `{item.status}`{mirror_tag}{decay_tag}")
            lines.append(f"- **Expression**: `{item.expression}`")
            lines.append(
                f"- **Metrics**: Sharpe=`{item.sharpe}`, Fitness=`{item.fitness}`, "
                f"Turnover=`{item.turnover}`, Margin=`{item.margin_bps}` bps, "
                f"SelfCorr=`{item.self_corr}` (min=`{item.min_self_corr}`, seen_field=`{item.uses_seen_field}`), "
                f"Portfolio ΔSharpe=`{item.portfolio_delta_sharpe}`, "
                f"Rank/Sign Ratio=`{item.rank_sign_ratio}`, ProdCorr=`{item.prod_corr}`, Marked BLUE=`{item.marked_blue}`"
            )
            if item.diagnostic_warnings:
                lines.append(f"- **Diagnostics**: {'; '.join(item.diagnostic_warnings)}")
            if item.yearly_stats:
                lines.append(f"- **Yearly Stats**: `{json.dumps(item.yearly_stats, ensure_ascii=False)}`")
            if item.rejection_reasons:
                lines.append(f"- **Rejection Reasons**: {'; '.join(item.rejection_reasons)}")
            if item.review is not None:
                r = item.review
                lines.append(f"- **AI Verdict**: `{r.verdict}`")
                lines.append(f"- **经济学含义**: {r.economic_explanation}")
                lines.append(f"- **高值含义**: {r.high_value_meaning}")
                lines.append(f"- **多空合理性**: {r.long_short_rationale}")
                lines.append("- **反面质疑与潜在风险**:")
                for risk in r.counter_arguments_and_risks:
                    lines.append(f"  - {risk}")
                lines.append(f"- **Platform Description**: `{r.platform_description}`")
            lines.append("")

        md_path.write_text("\n".join(lines), encoding="utf-8")

        # CSV structured report
        fieldnames = [
            "alpha_id",
            "status",
            "verdict",
            "marked_blue",
            "tier",
            "sharpe",
            "fitness",
            "turnover",
            "margin_bps",
            "self_corr",
            "min_self_corr",
            "mirror_warning",
            "uses_seen_field",
            "rank_sharpe",
            "sign_sharpe",
            "rank_sign_ratio",
            "portfolio_delta_sharpe",
            "recent_2y_decay",
            "prod_corr",
            "expression",
            "economic_explanation",
            "counter_arguments_and_risks",
            "platform_description",
            "diagnostic_warnings",
            "rejection_reasons",
        ]
        with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for item in report.items:
                writer.writerow(
                    {
                        "alpha_id": item.alpha_id,
                        "status": item.status,
                        "verdict": item.review.verdict if item.review else "",
                        "marked_blue": item.marked_blue,
                        "tier": item.tier,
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
                        "portfolio_delta_sharpe": item.portfolio_delta_sharpe,
                        "recent_2y_decay": item.recent_2y_decay,
                        "prod_corr": item.prod_corr,
                        "expression": item.expression,
                        "economic_explanation": item.review.economic_explanation if item.review else "",
                        "counter_arguments_and_risks": (
                            " | ".join(item.review.counter_arguments_and_risks) if item.review else ""
                        ),
                        "platform_description": item.review.platform_description if item.review else "",
                        "diagnostic_warnings": "; ".join(item.diagnostic_warnings),
                        "rejection_reasons": "; ".join(item.rejection_reasons),
                    }
                )

        return md_path, csv_path
