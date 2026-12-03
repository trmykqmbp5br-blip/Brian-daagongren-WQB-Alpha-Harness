"""LEGACY / STANDALONE: Deterministic Tier 0-3 enhancer (kept for run_phase2, SimBudgetTracker, and legacy tests; NOT invoked by orchestrator main loop - main loop uses evolve-payout QUICK + settings-sweep)."""
from __future__ import annotations

import json
import logging
from collections import defaultdict
from typing import Any

from pydantic import BaseModel, Field

from wqb_harness.core.ast_corrector import check_same_axis_neutralization, repair_expression
from wqb_harness.core.batch_policy import batch_bounds
from wqb_harness.core.config import (
    get_region_config,
    load_enhancement_templates,
    load_settings,
)
from wqb_harness.core.gates import evaluate_ra_checks, is_dead_or_invalid_alpha
from wqb_harness.core.local_corr import build_pnl_matrix, multichannel_decay_prune
from wqb_harness.core.models import AlphaCandidate, SimResult, SimSettings
from wqb_harness.core.portfolio_score import PortfolioBaseline, score_and_store
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.core.wqb_adapter import WQBAdapter

logger = logging.getLogger(__name__)


class SimBudgetTracker:
    """Hard simulation quota controller.

    The budget is counted in SIMULATIONS, not in batches: batches are elastic now, so
    any positive budget is legal and the submitter shrinks a batch to fit what is left.
    """

    def __init__(self, max_sims: int, *, quota: Any | None = None) -> None:
        self.quota = quota
        if not isinstance(max_sims, int) or max_sims <= 0:
            raise ValueError(f"max_sims must be a positive integer, got {max_sims}")
        self.max_sims = max_sims
        self.spent = 0
        self.budget_exhausted = False

    def remaining(self) -> int:
        return max(0, self.max_sims - self.spent)

    def can_spend(self, n: int = 4) -> bool:
        if self.spent + n > self.max_sims:
            self.budget_exhausted = True
            return False
        if self.quota is not None and not self.quota.try_reserve(n):
            self.budget_exhausted = True
            return False
        return True

    def spend(self, n: int = 2) -> None:
        if n <= 0:
            raise ValueError(f"Simulation spend must be a positive integer, got {n}")
        if self.spent + n > self.max_sims:
            self.budget_exhausted = True
            raise RuntimeError(
                f"Simulation budget exceeded: tried to spend {n}, remaining={self.remaining()} (max={self.max_sims})"
            )
        self.spent += n
        if self.quota is not None:
            self.quota.commit(n)
        if self.spent >= self.max_sims:
            self.budget_exhausted = True


class EnhancementSummary(BaseModel):
    """Structured funnel summary returned by ``TieredEnhancerPipeline.run``."""

    region: str
    delay: int
    universe: str
    dataset_id: str
    sims_spent: int = 0
    sims_remaining: int = 0
    budget_exhausted: bool = False
    early_stopped: bool = False
    early_stop_reason: str = ""
    dataset_health_warning: str = ""
    same_axis_filtered_count: int = 0
    dead_alpha_filtered_count: int = 0
    promising_count: int = 0
    deferred_queue_size: int = 0
    tiers_executed: list[int] = Field(default_factory=list)
    tier_stats: dict[str, dict[str, int]] = Field(default_factory=dict)


def _settings_signature(s: SimSettings) -> tuple[Any, ...]:
    return (
        s.region,
        s.universe,
        s.delay,
        s.neutralization,
        s.decay,
        round(float(s.truncation), 4),
        s.max_trade,
        s.pasteurization,
        s.nan_handling,
        s.unit_handling,
        s.language,
    )


def _row_to_sim_result(row: dict[str, Any], pnl_cache: dict[str, dict[str, float]]) -> SimResult:
    settings = SimSettings(
        region=row["region"],
        universe=row["universe"],
        delay=int(row["delay"]),
        neutralization=row["neutralization"],
        decay=int(row["decay"]),
        truncation=float(row["truncation"]),
        max_trade=row.get("max_trade", "OFF"),
    )
    checks = json.loads(row["checks_json"]) if row.get("checks_json") else []
    yearly = json.loads(row["yearly_stats_json"]) if row.get("yearly_stats_json") else None
    aid = row.get("alpha_id")
    return SimResult(
        alpha_id=aid,
        expression=row["canonical_expression"] or row["expression"],
        settings=settings,
        sharpe=row.get("sharpe"),
        fitness=row.get("fitness"),
        turnover=row.get("turnover"),
        margin_bps=row.get("margin"),
        long_count=row.get("long_count"),
        short_count=row.get("short_count"),
        checks=checks,
        pnl_series=pnl_cache.get(aid) if aid else None,
        yearly_stats=yearly,
    )


class TieredEnhancerPipeline:
    """Deterministic Tier 0 -> Tier 1 -> Tier 2 -> Tier 3 enhancement funnel with elastic batching."""

    def __init__(
        self,
        adapter: WQBAdapter,
        storage: StorageManager,
        *,
        config: dict[str, Any] | None = None,
        templates: dict[str, Any] | None = None,
    ) -> None:
        self.adapter = adapter
        self.storage = storage
        self.cfg = config if config is not None else load_settings()
        self.templates = templates if templates is not None else load_enhancement_templates()
        self.deferred_queue: list[AlphaCandidate] = []
        self._pnl_cache: dict[str, dict[str, float]] = {}
        self._baseline: PortfolioBaseline | None = None

    def _default_base_settings(
        self,
        region: str,
        delay: int,
        universe: str,
        neutralization: str | None = None,
        decay: int = 0,
        truncation: float = 0.08,
    ) -> SimSettings:
        region_cfg = get_region_config(self.cfg, region)
        allowed_neuts = list(region_cfg.get("allowed_neutralizations", ["SUBINDUSTRY"]))
        chosen_neut = (
            neutralization.upper()
            if neutralization
            else ("SUBINDUSTRY" if "SUBINDUSTRY" in allowed_neuts else allowed_neuts[0])
        )
        sim_cfg = self.cfg.get("simulation", {})
        return SimSettings(
            region=region.upper(),
            universe=universe.upper(),
            delay=int(delay),
            neutralization=chosen_neut,
            decay=int(decay),
            truncation=float(truncation),
            max_trade=str(region_cfg.get("max_trade", "OFF")),
            pasteurization=str(sim_cfg.get("default_pasteurization", "ON")),
            nan_handling=str(sim_cfg.get("default_nan_handling", "OFF")),
            unit_handling=str(sim_cfg.get("default_unit_handling", "VERIFY")),
            language=str(sim_cfg.get("default_language", "FASTEXPR")),
        )

    def _count_promising(self, region: str, dataset_id: str) -> int:
        # T06: early-stop counts by portfolio_score, not legacy tier thresholds.
        min_score = float(self.cfg.get("portfolio_objective", {}).get("min_delta_for_promising", 0.0))
        with self.storage._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM alphas_record WHERE region = ? AND dataset_id = ? "
                "AND tier != 9 AND portfolio_score > ?",
                (region.upper(), dataset_id, min_score),
            ).fetchone()
        return int(row["n"]) if row else 0

    def _submit_candidates_batched(
        self,
        candidates: list[AlphaCandidate],
        *,
        tier: int,
        dataset_id: str,
        budget: SimBudgetTracker,
    ) -> tuple[list[SimResult], int, int]:
        """Deduplicate by MD5, pack at the region batch size by shared_settings, submit under budget.

        Returns:
            ``(simulated_results, skipped_md5_count, deferred_count)``
        """
        if not candidates:
            return [], 0, 0

        # Canonicalize via ast_corrector and compute MD5
        normalized: list[tuple[AlphaCandidate, str, str]] = []
        for cand in candidates:
            try:
                canonical, _ = repair_expression(cand.expression)
            except SyntaxError:
                continue
            md5_hash = compute_alpha_md5(canonical, cand.settings)
            normalized.append((cand, canonical, md5_hash))

        existing_md5s = self.storage.get_existing_md5_set([m for _, _, m in normalized])
        seen_batch_md5s: set[str] = set()
        fresh_items: list[tuple[AlphaCandidate, str, str]] = []
        skipped_md5 = 0

        for cand, canonical, md5_hash in normalized:
            if md5_hash in existing_md5s or md5_hash in seen_batch_md5s:
                skipped_md5 += 1
                continue
            seen_batch_md5s.add(md5_hash)
            fresh_items.append((cand, canonical, md5_hash))

        # Group by shared_settings signature
        grouped: dict[tuple[Any, ...], list[tuple[AlphaCandidate, str, str]]] = defaultdict(list)
        for item in fresh_items:
            grouped[_settings_signature(item[0].settings)].append(item)

        strict_names = set(self.cfg.get("ra_strict_check_names", []))
        min_score = float(self.cfg.get("portfolio_objective", {}).get("min_delta_for_promising", 0.0))

        results: list[SimResult] = []
        deferred_count = 0

        for group_items in grouped.values():
            region = group_items[0][0].settings.region
            min_size, region_size, region_max = batch_bounds(self.cfg, region)
            idx = 0
            while idx + min_size <= len(group_items):
                # Shrink the batch to whatever the remaining budget can pay for, as long
                # as it still clears min_batch_size - a hard "must fit 10" rule would
                # strand a 8-sim budget and silently simulate nothing.
                remaining = max(0, int(budget.max_sims) - int(budget.spent))
                allow = min(region_size, region_max, remaining)
                if allow < min_size:
                    logger.info(
                        "[Enhancer] Budget exhausted at tier %d (spent=%d/%d); stopping gracefully.",
                        tier,
                        budget.spent,
                        budget.max_sims,
                    )
                    return results, skipped_md5, deferred_count
                take = min(allow, len(group_items) - idx)
                if take < min_size:
                    break
                chunk = group_items[idx : idx + take]
                n_chunk = len(chunk)

                idx += take
                shared_settings = chunk[0][0].settings
                exprs_4 = [canonical for _, canonical, _ in chunk]

                budget.spend(n_chunk)
                sim_batch = self.adapter.submit_multi_simulation(exprs_4, shared_settings)
                region_margin_min = float(get_region_config(self.cfg, shared_settings.region)["margin_min_bps"])

                for (cand, canonical, _md5), sim in zip(chunk, sim_batch):
                    fail_ra_count, _, _ = evaluate_ra_checks(sim.checks, strict_names)
                    if sim.raw_error:
                        status = "ERROR"
                    else:
                        status = "SIMULATED"

                    final_status = status

                    self.storage.record_sim_result(
                        sim,
                        canonical_expression=canonical,
                        dataset_id=dataset_id,
                        seed_id=cand.seed_id,
                        parent_alpha_id=cand.parent_alpha_id,
                        fail_ra_count=fail_ra_count,
                        status=final_status,
                        tier=tier,
                    )
                    if sim.alpha_id and sim.pnl_series:
                        self._pnl_cache[sim.alpha_id] = sim.pnl_series
                    score_result = None
                    if self._baseline is not None and sim.alpha_id and sim.pnl_series:
                        score_result = score_and_store(self.storage, self._baseline, sim, canonical)
                    # Persist the score-derived status after scoring.
                    if (
                        final_status == "SIMULATED"
                        and fail_ra_count == 0
                        and sim.margin_bps is not None
                        and sim.margin_bps >= region_margin_min
                        and score_result is not None
                        and score_result.score is not None
                        and score_result.score > min_score
                    ):
                        final_status = "PROMISING"
                        self.storage.update_alpha_audit_result(alpha_id=sim.alpha_id, status="PROMISING")
                    if cand.seed_id is not None:
                        self.storage.mark_seed_explored(
                            cand.seed_id,
                            best_sharpe=sim.sharpe,
                            status="ACTIVE",
                        )
                    results.append(sim)

            # A sub-minimum remainder is NEVER degraded to single-sim; stash it for the
            # next round (a 2-3 expression tail is now a legal batch on its own).
            if idx < len(group_items):
                for cand, _, _ in group_items[idx:]:
                    self.deferred_queue.append(cand)
                    deferred_count += 1

        return results, skipped_md5, deferred_count

    # Backward-compatible alias for external callers using the old Exact-4 name.
    _submit_candidates_exact4 = _submit_candidates_batched

    def _filter_and_prune_tier(
        self,
        tier: int,
        candidates: list[SimResult],
        summary: EnhancementSummary,
    ) -> list[SimResult]:
        """Apply tier threshold gate -> dead-alpha filter -> GM multi-channel abs(corr) pruning."""
        if not candidates:
            return []

        thr = self.cfg.get("phase2", {}).get("tier_thresholds", {}).get(f"tier{tier}", {})
        min_sharpe = float(thr.get("min_sharpe", 0.60))
        min_fitness = float(thr.get("min_fitness", 0.40))

        alive: list[SimResult] = []
        for sim in candidates:
            if sim.raw_error or not sim.alpha_id:
                continue
            if sim.sharpe is None or float(sim.sharpe) < min_sharpe:
                continue
            if sim.fitness is None or float(sim.fitness) < min_fitness:
                continue

            if sim.pnl_series is None:
                if sim.alpha_id in self._pnl_cache:
                    sim.pnl_series = self._pnl_cache[sim.alpha_id]
                else:
                    try:
                        fetched_pnl = self.adapter.get_alpha_pnl(sim.alpha_id)
                        if fetched_pnl:
                            sim.pnl_series = fetched_pnl
                            self._pnl_cache[sim.alpha_id] = fetched_pnl
                    except Exception:
                        pass

            is_dead, _ = is_dead_or_invalid_alpha(sim, self.cfg)
            if is_dead:
                summary.dead_alpha_filtered_count += 1
                continue
            alive.append(sim)

        # T06: score-first ordering (None last), then existing guardrails/pruning.
        def _score_key(s: SimResult) -> float:
            with self.storage._connect() as conn:
                row = conn.execute(
                    "SELECT portfolio_score FROM alphas_record WHERE alpha_id = ?",
                    (s.alpha_id,),
                ).fetchone()
            val = row["portfolio_score"] if row else None
            return float(val) if val is not None else float("-inf")

        alive.sort(key=_score_key, reverse=True)
        if len(alive) <= 1:
            return alive

        pnl_matrix = build_pnl_matrix(alive, pnl_is_cumulative=True)
        return multichannel_decay_prune(alive, pnl_matrix, self.cfg, pnl_is_cumulative=False)
    def _expand_templates(
        self,
        parents: list[SimResult],
        template_list: list[str],
        *,
        dataset_id: str,
        summary: EnhancementSummary,
        alt_neutralizations: list[str] | None = None,
    ) -> list[AlphaCandidate]:
        """Apply deterministic templates and drop same-axis double-neutralization variants."""
        expanded: list[AlphaCandidate] = []
        for parent in parents:
            for tmpl in template_list:
                expr = tmpl.format(x=parent.expression)
                if check_same_axis_neutralization(expr, parent.settings.neutralization):
                    summary.same_axis_filtered_count += 1
                    continue
                expanded.append(
                    AlphaCandidate(
                        expression=expr,
                        settings=parent.settings.model_copy(),
                        dataset_id=dataset_id,
                        parent_alpha_id=parent.alpha_id,
                    )
                )

            if alt_neutralizations:
                for alt_neut in alt_neutralizations:
                    alt_upper = alt_neut.upper()
                    if alt_upper == parent.settings.neutralization.upper():
                        continue
                    if check_same_axis_neutralization(parent.expression, alt_upper):
                        summary.same_axis_filtered_count += 1
                        continue
                    alt_settings = parent.settings.model_copy(update={"neutralization": alt_upper})
                    expanded.append(
                        AlphaCandidate(
                            expression=parent.expression,
                            settings=alt_settings,
                            dataset_id=dataset_id,
                            parent_alpha_id=parent.alpha_id,
                        )
                    )
        return expanded

    def _load_tier_pool(self, region: str, dataset_id: str, tier: int, fresh_sims: list[SimResult]) -> list[SimResult]:
        """Combine freshly simulated results with previously persisted records for seamless resume."""
        by_id: dict[str, SimResult] = {}
        for row in self.storage.fetch_alphas_by_tier(region=region, dataset_id=dataset_id, tier=tier):
            if row.get("alpha_id"):
                by_id[row["alpha_id"]] = _row_to_sim_result(row, self._pnl_cache)
        for sim in fresh_sims:
            if sim.alpha_id:
                by_id[sim.alpha_id] = sim
        return list(by_id.values())

    def run(
        self,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        *,
        budget: SimBudgetTracker | None = None,
        neutralization: str | None = None,
        dry_run: bool = False,
    ) -> EnhancementSummary:
        """Run Tier 0 -> Tier 1 -> Tier 2 -> (optional Tier 3) funnel under hard budget control."""
        region_upper = region.upper()
        universe_upper = universe.upper()
        phase2_cfg = self.cfg.get("phase2", {})
        target_promising = int(phase2_cfg.get("target_promising_count", 5))
        default_max_sims = int(phase2_cfg.get("default_max_sims", 16))
        tracker = budget if budget is not None else SimBudgetTracker(default_max_sims)
        # T06: baseline computed once per run; each backtest is scored immediately.
        self._baseline = PortfolioBaseline.from_storage(self.storage, self.cfg, region=region_upper)

        summary = EnhancementSummary(
            region=region_upper,
            delay=int(delay),
            universe=universe_upper,
            dataset_id=dataset_id,
            sims_remaining=tracker.remaining(),
        )
        base_settings = self._default_base_settings(region_upper, int(delay), universe_upper, neutralization)

        # ---- Step 3.1: Tier 0 (Bare Signals) ----
        pending_seeds = self.storage.fetch_pending_seeds(
            region=region_upper,
            delay=int(delay),
            universe=universe_upper,
            dataset_id=dataset_id,
        )
        tier0_candidates = [
            AlphaCandidate(
                expression=seed["expression"],
                settings=base_settings.model_copy(),
                dataset_id=dataset_id,
                seed_id=int(seed["id"]),
                hypothesis=str(seed.get("hypothesis") or ""),
            )
            for seed in pending_seeds
        ]

        t0_sims, t0_skipped, t0_deferred = self._submit_candidates_batched(
            tier0_candidates, tier=0, dataset_id=dataset_id, budget=tracker
        )
        if t0_sims or pending_seeds:
            summary.tiers_executed.append(0)

        # Dataset health check on Tier 0 zero-sharpe ratio
        max_zero_ratio = float(self.cfg.get("funnel_gates", {}).get("dataset_max_zero_sharpe_ratio", 0.50))
        if len(t0_sims) >= 4:
            zero_count = sum(1 for s in t0_sims if s.sharpe is None or abs(float(s.sharpe)) < 1e-9)
            zero_ratio = zero_count / len(t0_sims)
            if zero_ratio > max_zero_ratio:
                summary.dataset_health_warning = (
                    f"Dataset circuit-breaker triggered: Tier 0 zero-Sharpe ratio={zero_ratio:.1%} "
                    f"(> {max_zero_ratio:.0%})"
                )
                logger.warning("[Enhancer] %s", summary.dataset_health_warning)
                summary.tier_stats["tier0"] = {
                    "simulated": len(t0_sims),
                    "skipped_md5": t0_skipped,
                    "deferred": t0_deferred,
                    "survived": 0,
                }
                return self._finalize_summary(summary, tracker, region_upper, dataset_id)

        t0_pool = self._load_tier_pool(region_upper, dataset_id, 0, t0_sims)
        t0_survivors = self._filter_and_prune_tier(0, t0_pool, summary)
        summary.tier_stats["tier0"] = {
            "simulated": len(t0_sims),
            "skipped_md5": t0_skipped,
            "deferred": t0_deferred,
            "survived": len(t0_survivors),
        }

        if tracker.budget_exhausted or not t0_survivors:
            return self._finalize_summary(summary, tracker, region_upper, dataset_id)

        # ---- Step 3.3a: Tier 1 ----
        tier1_templates = list(self.templates.get("tier1_templates", []))
        t1_candidates = self._expand_templates(
            t0_survivors, tier1_templates, dataset_id=dataset_id, summary=summary
        )
        t1_sims, t1_skipped, t1_deferred = self._submit_candidates_batched(
            t1_candidates, tier=1, dataset_id=dataset_id, budget=tracker
        )
        summary.tiers_executed.append(1)
        t1_pool = self._load_tier_pool(region_upper, dataset_id, 1, t1_sims)
        t1_survivors = self._filter_and_prune_tier(1, t1_pool, summary)
        summary.tier_stats["tier1"] = {
            "simulated": len(t1_sims),
            "skipped_md5": t1_skipped,
            "deferred": t1_deferred,
            "survived": len(t1_survivors),
        }

        promising_now = self._count_promising(region_upper, dataset_id)
        if promising_now >= target_promising:
            summary.early_stopped = True
            summary.early_stop_reason = (
                f"Reached {promising_now} >= target_promising_count ({target_promising}) after Tier 1"
            )
            return self._finalize_summary(summary, tracker, region_upper, dataset_id)

        if tracker.budget_exhausted or not t1_survivors:
            return self._finalize_summary(summary, tracker, region_upper, dataset_id)

        # ---- Step 3.3b: Tier 2 ----
        tier2_templates = list(self.templates.get("tier2_templates", []))
        t2_candidates = self._expand_templates(
            t1_survivors, tier2_templates, dataset_id=dataset_id, summary=summary
        )
        t2_sims, t2_skipped, t2_deferred = self._submit_candidates_batched(
            t2_candidates, tier=2, dataset_id=dataset_id, budget=tracker
        )
        summary.tiers_executed.append(2)
        t2_pool = self._load_tier_pool(region_upper, dataset_id, 2, t2_sims)
        t2_survivors = self._filter_and_prune_tier(2, t2_pool, summary)
        summary.tier_stats["tier2"] = {
            "simulated": len(t2_sims),
            "skipped_md5": t2_skipped,
            "deferred": t2_deferred,
            "survived": len(t2_survivors),
        }

        promising_now = self._count_promising(region_upper, dataset_id)
        if promising_now >= target_promising:
            summary.early_stopped = True
            summary.early_stop_reason = (
                f"Reached {promising_now} >= target_promising_count ({target_promising}) after Tier 2; skipping Tier 3"
            )
            return self._finalize_summary(summary, tracker, region_upper, dataset_id)

        if tracker.budget_exhausted or not t2_survivors:
            return self._finalize_summary(summary, tracker, region_upper, dataset_id)

        # ---- Step 3.3c: Tier 3 (only if promising < target & budget remains) ----
        tier3_templates = list(self.templates.get("tier3_templates", []))
        alt_neuts = list(
            self.templates.get("tier3_alt_neutralizations_by_region", {}).get(region_upper, [])
        )
        top_t2 = sorted(t2_survivors, key=lambda s: -(s.sharpe or 0.0))[:3]
        t3_candidates = self._expand_templates(
            top_t2,
            tier3_templates,
            dataset_id=dataset_id,
            summary=summary,
            alt_neutralizations=alt_neuts,
        )
        t3_sims, t3_skipped, t3_deferred = self._submit_candidates_batched(
            t3_candidates, tier=3, dataset_id=dataset_id, budget=tracker
        )
        summary.tiers_executed.append(3)
        t3_pool = self._load_tier_pool(region_upper, dataset_id, 3, t3_sims)
        t3_survivors = self._filter_and_prune_tier(3, t3_pool, summary)
        summary.tier_stats["tier3"] = {
            "simulated": len(t3_sims),
            "skipped_md5": t3_skipped,
            "deferred": t3_deferred,
            "survived": len(t3_survivors),
        }

        return self._finalize_summary(summary, tracker, region_upper, dataset_id)

    def _finalize_summary(
        self,
        summary: EnhancementSummary,
        tracker: SimBudgetTracker,
        region: str,
        dataset_id: str,
    ) -> EnhancementSummary:
        summary.sims_spent = tracker.spent
        summary.sims_remaining = tracker.remaining()
        summary.budget_exhausted = tracker.budget_exhausted
        summary.promising_count = self._count_promising(region, dataset_id)
        summary.deferred_queue_size = len(self.deferred_queue)
        return summary
