"""Single Deterministic State-Machine Conductor & Task Solver (v3).

Python owns the train track:
  1. ``compute_next_action`` inspects ``workspace/tasks/``, ``datafields_cache``,
     ``alphas_record``, ``seed_signals``, and ``optimization_runs`` in strict
     deterministic priority order and emits the single next action.
  2. ``solve_and_optionally_ingest`` routes any pending ``TaskEnvelope`` through
     ``AutoTaskRunner`` and dispatches the validated result to its exact ingest
     handler.
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

from datetime import datetime, timedelta, timezone

from wqb_harness.core.batch_policy import batch_bounds
from wqb_harness.core.config import DEFAULT_REPORTS_DIR, load_settings
from wqb_harness.core.corr_policy import pc_hard_max, pc_ttl_hours
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.llm_client import BaseLLMClient
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange
from wqb_harness.pipelines.allocator import Allocator
from wqb_harness.pipelines.auto_task_runner import AutoTaskRunner
from wqb_harness.pipelines.handoff import build_handoff_summary

logger = logging.getLogger("wqb_harness.orchestrator")


def _hours_since(iso_ts: str) -> float | None:
    """Age of an ISO timestamp in hours, or None when it cannot be parsed."""
    if not iso_ts:
        return None
    try:
        stamp = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return round((datetime.now(timezone.utc) - stamp).total_seconds() / 3600.0, 1)
    except (ValueError, TypeError):
        return None


def compute_next_action(
    storage: StorageManager,
    exchange: TaskExchange,
    *,
    region: str = "DEU",
    delay: int = 1,
    universe: str | None = None,
    dataset_id: str | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically compute the next single-trunk action (halting on WAITING_FOR_AI)."""
    full_cfg = cfg if cfg is not None else load_settings()
    reg_u = region.upper()
    dly = int(delay)
    distill_cfg = full_cfg.get("delta_distiller") or {}
    qcfg = full_cfg.get("quick_mode") or {}
    min_batch = batch_bounds(full_cfg, reg_u)[0]
    symptom_cfg = full_cfg.get("symptom_optimizer") or {}
    min_parent_sharpe = float(symptom_cfg.get("min_parent_sharpe", 1.25))
    allow_quick_parents = bool(symptom_cfg.get("allow_quick_parents", True))
    quick_parent_min_sh = float(symptom_cfg.get("quick_parent_min_sharpe", 0.90))
    quick_parent_max_rounds = int(symptom_cfg.get("quick_parent_max_rounds", 1))
    # QUICK_AMPLIFY windows are config-driven (no .py hardcodes).
    amp_neg_max_sh = float(qcfg.get("amplify_neg_max_sharpe", -0.90))
    amp_neg_max_fit = float(qcfg.get("amplify_neg_max_fitness", -0.40))
    amp_pos_min_sh = float(qcfg.get("amplify_pos_min_sharpe", 0.70))
    amp_pos_max_sh = float(qcfg.get("amplify_pos_max_sharpe", 1.25))
    allow_ppa = bool(qcfg.get("promote_allow_ppa_default", False))

    # 1. Pending TaskEnvelopes take strict precedence (WAITING_FOR_AI)
    pending_tasks = exchange.list_pending_tasks()
    if pending_tasks:
        waiting = exchange.describe_waiting_state(pending_tasks)
        first_task = str(pending_tasks[0])
        return {
            "stage": "WAITING_FOR_AI",
            "blocked_by_pending_tasks": True,
            **waiting,
            "recommended_command": (
                f"python -m wqb_harness.pipelines.harness_cli solve-task --task \"{first_task}\" --ingest"
            ),
        }

    # 2. Unaudited PROMISING -> Station 3 FinalAudit (submit-window priority).
    # Ship-ready alphas must not be starved by a backlog of distillation work: the
    # US-Eastern submission window is time-critical, knowledge capture is not.
    with storage._connect() as conn:
        early_prom = conn.execute(
            """
            SELECT dataset_id, COUNT(*) FROM alphas_record
            WHERE region = ? AND delay = ? AND status = 'PROMISING'
              AND review_json IS NULL AND alpha_id IS NOT NULL
            GROUP BY dataset_id
            ORDER BY COUNT(*) DESC
            LIMIT 1
            """,
            (reg_u, dly),
        ).fetchone()
    if early_prom and int(early_prom[1] or 0) > 0:
        top_ds = str(early_prom[0] or dataset_id or "")
        return {
            "stage": "FINAL_AUDIT",
            "blocked_by_pending_tasks": False,
            "count": int(early_prom[1]),
            "audit_dataset_id": top_ds,
            "region": reg_u,
            "delay": dly,
            "recommended_command": (
                f"python -m wqb_harness.pipelines.harness_cli prepare-audit "
                f"--region {reg_u} --dataset {top_ds}"
            ),
        }

    # 3. Undistilled Delta-Gate breakthroughs -> Station 4 (HARD BLOCKER)
    #
    # This used to be a soft suggestion further down the chain, so a mining loop that
    # kept producing PREPARE_HYPOTHESIS simply starved it. The audit found 57
    # delta_gate_passed runs with distilled=0 and one envelope sitting unprocessed for
    # 24h: the whole learning loop was stalled while Station 2 kept doing surgery with
    # no new knowledge. Knowledge capture now gates further exploration.
    breakthroughs = storage.fetch_undistilled_breakthroughs(region=reg_u)
    if breakthroughs:
        batch_size = int(distill_cfg.get("batch_size", 10))
        oldest_at = str(breakthroughs[0].get("created_at") or "") if breakthroughs else ""
        waited_h = _hours_since(oldest_at)
        return {
            "stage": "DISTILL_BREAKTHROUGHS",
            "blocked_by_pending_tasks": False,
            "blocking": True,
            "count": len(breakthroughs),
            "batch_size": batch_size,
            "batches_remaining": max(1, -(-len(breakthroughs) // max(1, batch_size))),
            "oldest_breakthrough_age_h": waited_h,
            "reason": (
                f"{len(breakthroughs)} Delta-Gate breakthrough(s) are not distilled; "
                "further mining is blocked until the knowledge is captured "
                "(KB 45182799569559: back-test results must feed the next round)"
            ),
            "recommended_command": (
                f"python -m wqb_harness.pipelines.harness_cli prepare-distill "
                f"--region {reg_u} --max-items {batch_size}"
            ),
            # base_extra is not built yet at this point (dataset resolution happens
            # below), so the minimal identity is supplied explicitly.
            "region": reg_u,
            "delay": dly,
            "dataset_id": dataset_id,
        }

    # 4. Resolve target (region, delay, universe, dataset)
    univ_u = universe.upper() if universe else ("TOP3000" if reg_u == "USA" else "TOP500")
    ds_sel = dataset_id
    if not ds_sel:
        candidates = list(full_cfg.get("radar", {}).get("candidate_targets", []) or [])
        reg_candidates = [c for c in candidates if str(c).upper().startswith(f"{reg_u}/{dly}/")]
        chosen = Allocator(storage, full_cfg).choose(reg_candidates or candidates) if (reg_candidates or candidates) else None
        if chosen:
            parts = str(chosen).strip().split("/")
            if len(parts) >= 4:
                univ_u = parts[2].upper()
                ds_sel = parts[3]
    if not ds_sel:
        ds_sel = "fundamental6" if reg_u == "USA" else "model109"

    # NOTE: this used to skip datasets flagged "exhausted" by a statistical test and by
    # the Station-1 AI verdict. That auto-skip was removed: the corpus only spans 4 days
    # and each dataset was explored for 1-2 of them, so "0 hits" was mostly "not shipped
    # yet" rather than "dead". Automatic selection is owned by Allocator (Beta-Bernoulli
    # over portfolio_score); see pipelines/dataset_triage.py for the yield REPORT only.
    #
    # The AI can still abandon a dataset, but that is a considered judgement recorded on
    # the spec (dataset_verdict) and surfaced in handoff - it does not silently rewrite
    # the target behind the operator's back. However, an unattended loop would otherwise
    # re-send the same abandoned dataset forever (each abandon returns an empty wave and
    # closes its envelope). Emit a NON-BLOCKING warning for the caller/daemon to notice;
    # rerouting stays an explicit operator decision (pass --dataset).
    dataset_warning: str | None = None
    reroute_info: dict[str, Any] | None = None
    if dataset_id is None:
        try:
            _verdicts = storage.latest_dataset_verdicts(region=reg_u, delay=dly)
            _abandoned = {
                str(d) for d, v in _verdicts.items()
                if str(v.get("verdict") or "").lower() == "abandon"
            }
            if str(ds_sel) in _abandoned:
                from wqb_harness.pipelines.dataset_reroute import (
                    breaker_status, record_reroute, reroute_target,
                )

                _rcfg = full_cfg.get("dataset_reroute") or {}
                if not bool(_rcfg.get("enabled", True)):
                    dataset_warning = (
                        f"dataset {ds_sel!r} has an abandon verdict from Station-1 AI; "
                        "auto-reroute is disabled (dataset_reroute.enabled=false)"
                    )
                else:
                    _br = breaker_status(storage, region=reg_u, delay=dly, cfg=full_cfg)
                    if _br["tripped"]:
                        # CIRCUIT BREAKER: the AI has abandoned too many datasets in a row.
                        # Stop automating and demand an explicit operator choice, otherwise a
                        # single bad judgement could drain the whole candidate pool.
                        dataset_warning = (
                            f"dataset {ds_sel!r} is abandoned and the auto-reroute breaker "
                            f"is TRIPPED ({_br['reason']}); pass --dataset explicitly"
                        )
                        logger.warning("[orchestrator] %s", dataset_warning)
                    else:
                        # Exclude EVERY abandoned dataset, not just the current one,
                        # otherwise a reroute can bounce straight back to another
                        # dataset the AI already rejected.
                        _alt = reroute_target(
                            storage, region=reg_u, delay=dly,
                            abandonded=_abandoned | {str(ds_sel)}, cfg=full_cfg,
                        )
                        if _alt:
                            record_reroute(
                                storage, region=reg_u, delay=dly,
                                from_dataset=str(ds_sel), to_dataset=str(_alt),
                                reason=str((_verdicts.get(str(ds_sel)) or {}).get("reason") or ""),
                                cfg=full_cfg,
                            )
                            reroute_info = {
                                "from": str(ds_sel),
                                "to": str(_alt),
                                "breaker": breaker_status(
                                    storage, region=reg_u, delay=dly, cfg=full_cfg,
                                ),
                            }
                            # keep the universe that belongs to the new dataset
                            _u_row = None
                            with storage._connect() as _conn:
                                _u_row = _conn.execute(
                                    "SELECT universe FROM datafields_cache WHERE region = ? "
                                    "AND delay = ? AND dataset_id = ? "
                                    "ORDER BY updated_at DESC LIMIT 1",
                                    (reg_u, dly, str(_alt)),
                                ).fetchone()
                            if _u_row and _u_row[0]:
                                univ_u = str(_u_row[0]).upper()
                            ds_sel = str(_alt)
                        else:
                            dataset_warning = (
                                f"dataset {ds_sel!r} is abandoned and no alternative "
                                "candidate remains; pass --dataset explicitly"
                            )
        except Exception as exc:  # pragma: no cover - never block the conductor
            logger.debug("[orchestrator] dataset reroute skipped: %s", exc)

    # P1-3: "ready for ranking" means PC below the configured ceiling AND still fresh,
    # matching what rank_payout/submit-alpha will actually accept.
    pc_ceiling = pc_hard_max(full_cfg)
    pc_cutoff = (
        datetime.now(timezone.utc) - timedelta(hours=pc_ttl_hours(full_cfg))
    ).isoformat()
    handoff = build_handoff_summary(storage, region=reg_u, delay=dly, cfg=full_cfg)
    active_slot = "PURE_ATOM" if handoff.get("atom_recovery_priority") else "PYRAMID_RA"

    with storage._connect() as conn:
        audited_ready = int(
            conn.execute(
                """
                SELECT COUNT(*) FROM alphas_record
                WHERE region = ? AND delay = ? AND status = 'PENDING_REVIEW'
                  AND review_json IS NOT NULL AND prod_corr IS NOT NULL AND prod_corr < ?
                  AND prod_corr_at IS NOT NULL AND prod_corr_at >= ?
                """,
                (reg_u, dly, pc_ceiling, pc_cutoff),
            ).fetchone()[0]
            or 0
        )

    base_extra: dict[str, Any] = {
        "region": reg_u,
        "delay": dly,
        "universe": univ_u,
        "dataset_id": ds_sel,
        "slot_priority": active_slot,
        "ready_for_ranking_count": audited_ready,
    }
    if dataset_warning:
        base_extra["warning"] = dataset_warning
    if reroute_info:
        base_extra["dataset_reroute"] = reroute_info
    elif dataset_warning is None:
        # A normal resolution (no abandon involved) means the streak is over, so the
        # consecutive counter can go back to zero. Resetting also when the breaker is
        # TRIPPED would erase the very counter that tripped it and re-arm the loop -
        # the bug this guard exists to prevent.
        try:
            from wqb_harness.pipelines.dataset_reroute import reset_consecutive

            reset_consecutive(storage, region=reg_u, delay=dly)
        except Exception:
            pass

    # 4. Complete field snapshot check
    cached_fields = storage.get_cached_datafields(
        region=reg_u, delay=dly, universe=univ_u, dataset_id=ds_sel, require_complete=True,
    )
    if not cached_fields:
        return {
            "stage": "SYNC_FIELDS",
            "blocked_by_pending_tasks": False,
            "recommended_command": (
                f"python -m wqb_harness.pipelines.harness_cli sync-fields "
                f"--targets {reg_u}/{dly}/{univ_u} --datasets {ds_sel}"
            ),
            **base_extra,
        }

    # 5. Gather candidate counts for QUICK promote / evolve / seed compile
    with storage._connect() as conn:
        quick_by_delay = conn.execute(
            """
            SELECT delay, COUNT(*) FROM alphas_record
            WHERE region = ? AND status = 'QUICK_CANDIDATE'
            GROUP BY delay
            ORDER BY (delay = ?) DESC, COUNT(*) DESC
            """,
            (reg_u, dly),
        ).fetchall()
        stuck_cnt = int(
            conn.execute(
                """
                SELECT COUNT(*) FROM alphas_record
                WHERE region = ? AND delay = ? AND alpha_id IS NOT NULL
                  AND COALESCE(sharpe, 0) >= ?
                  AND (COALESCE(fail_ra_count, 0) > 0 OR COALESCE(prod_corr, 0) >= 0.58)
                  AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE', 'QUICK_PROMOTED', 'REJECTED', 'REJECTED_BY_USER', 'APPROVED', 'PENDING_REVIEW')
                """,
                (reg_u, dly, min_parent_sharpe),
            ).fetchone()[0]
            or 0
        )
        quick_stuck_cnt = 0
        if allow_quick_parents:
            # Filter with the SAME criteria as prepare_evolve_task's QUICK-mother
            # selection (hard faults / low coverage excluded, rounds counted by
            # DISTINCT task_id) so the conductor can never dispatch SYMPTOM_EVOLVE
            # for a seed that prepare-evolve will silently drop -> empty-loop spin.
            _hard_quick_faults = {"CONCENTRATED_WEIGHT", "UNITS", "LOW_TURNOVER"}
            quick_rows = conn.execute(
                """
                SELECT a.alpha_id, a.checks_json FROM alphas_record a
                WHERE a.region = ? AND a.delay = ? AND a.alpha_id IS NOT NULL
                  AND a.status IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')
                  AND COALESCE(a.sharpe, 0) >= ?
                  AND COALESCE(a.sharpe, 0) < ?
                  AND (a.long_count IS NULL OR COALESCE(a.long_count, 0) + COALESCE(a.short_count, 0) >= 50)
                  AND (
                    SELECT COUNT(DISTINCT o.task_id) FROM optimization_runs o
                    WHERE o.parent_alpha_id = a.alpha_id
                  ) < ?
                """,
                (
                    reg_u, dly, quick_parent_min_sh,
                    float(qcfg.get("promote_ra_min_sharpe", 1.25)),
                    quick_parent_max_rounds,
                ),
            ).fetchall()
            for _qrow in quick_rows:
                try:
                    _checks = json.loads(_qrow["checks_json"] or "[]") or []
                except (TypeError, ValueError):
                    _checks = []
                if any(
                    isinstance(c, dict)
                    and str(c.get("name") or "").strip().upper() in _hard_quick_faults
                    and str(c.get("result") or "").strip().upper() == "FAIL"
                    for c in _checks
                ):
                    continue
                quick_stuck_cnt += 1
        pending_seeds = int(
            conn.execute(
                "SELECT COUNT(*) FROM seed_signals WHERE region = ? AND delay = ? AND universe = ? AND dataset_id = ? AND status = 'PENDING'",
                (reg_u, dly, univ_u, ds_sel),
            ).fetchone()[0]
            or 0
        )
        total_seeds_for_ds = int(
            conn.execute(
                "SELECT COUNT(*) FROM seed_signals WHERE region = ? AND delay = ? AND universe = ? AND dataset_id = ?",
                (reg_u, dly, univ_u, ds_sel),
            ).fetchone()[0]
            or 0
        )
        quick_neg_cnt = int(
            conn.execute(
                """
                SELECT COUNT(*) FROM alphas_record
                WHERE region = ? AND delay = ? AND alpha_id IS NOT NULL
                  AND status IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')
                  AND sharpe <= ? AND COALESCE(fitness, 0) <= ?
                  AND expression NOT LIKE 'reverse(%'
                """,
                (reg_u, dly, amp_neg_max_sh, amp_neg_max_fit),
            ).fetchone()[0]
            or 0
        )
        quick_pos_cnt = int(
            conn.execute(
                """
                SELECT COUNT(*) FROM alphas_record
                WHERE region = ? AND delay = ? AND alpha_id IS NOT NULL
                  AND status IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')
                  AND sharpe >= ? AND sharpe < ?
                  AND LENGTH(expression) <= 140
                """,
                (reg_u, dly, amp_pos_min_sh, amp_pos_max_sh),
            ).fetchone()[0]
            or 0
        )

    # 6. QUICK_CANDIDATE >= min_batch -> promote-quick (only emit when promotable batches > 0)
    if quick_by_delay:
        from wqb_harness.pipelines.quick_promoter import promote_quick_candidates

        for cand_dly_raw, cand_cnt in quick_by_delay:
            if int(cand_cnt or 0) < min_batch:
                continue
            cand_dly = int(cand_dly_raw if cand_dly_raw is not None else dly)
            promote_preview = promote_quick_candidates(
                storage, region=reg_u, delay=cand_dly, cfg=full_cfg,
                allow_ppa=allow_ppa,
            )
            if len(promote_preview.get("batches") or []) >= 1:
                return {
                    "stage": "PROMOTE_QUICK",
                    "blocked_by_pending_tasks": False,
                    "count": int(cand_cnt),
                    "promote_delay": cand_dly,
                    "promotable_batches": len(promote_preview["batches"]),
                    "recommended_command": (
                        f"python -m wqb_harness.pipelines.harness_cli promote-quick --region {reg_u} --delay {cand_dly} "
                        f"--carry-path workspace/waves/promote_carry_{reg_u}_D{cand_dly}.json "
                        f"--out workspace/waves/promote_{reg_u}_D{cand_dly}.json"
                        + (" --allow-ppa" if allow_ppa else "")
                    ),
                    **base_extra,
                }
            base_extra["unpromotable_quick_summary"] = promote_preview.get("summary")

    # 6.5 QUICK_AMPLIFY: zero-LLM Rule A/B amplification for live seeds not yet
    #     promoted to FULL (windows from quick_mode.amplify_*), QUICK still spends sim quota
    if quick_neg_cnt >= 1 or quick_pos_cnt >= 2:
        from wqb_harness.pipelines.auto_evolve_payout import evolve

        amp_preview = evolve(
            storage,
            region=reg_u,
            delay=dly,
            max_batches=4,
            enable_rules=("A", "B"),
            cfg=full_cfg,
            sim_mode="QUICK",
        )
        if len(amp_preview.get("batches") or []) >= 1:
            return {
                "stage": "QUICK_AMPLIFY",
                "blocked_by_pending_tasks": False,
                "quick_neg_count": quick_neg_cnt,
                "quick_pos_count": quick_pos_cnt,
                "amplifiable_batches": len(amp_preview["batches"]),
                "reason": (
                    "QUICK live seeds found; amplify with zero-LLM QUICK pre-screen "
                    "Rule A (reverse) + Rule B (orthogonal pair -> 4+ fields) before FULL"
                ),
                "recommended_command": (
                    f"python -m wqb_harness.pipelines.harness_cli evolve-payout "
                    f"--region {reg_u} --rules A,B --sim-mode QUICK "
                    f"--out workspace/waves/quick_amplify_{reg_u}_D{dly}.json"
                ),
                **base_extra,
            }

    # 7. Stuck high-potential parents (FULL or QUICK) -> Station 2 prepare-evolve
    if stuck_cnt > 0 or quick_stuck_cnt > 0:
        return {
            "stage": "SYMPTOM_EVOLVE",
            "blocked_by_pending_tasks": False,
            "count": stuck_cnt + quick_stuck_cnt,
            "full_stuck_count": stuck_cnt,
            "quick_stuck_count": quick_stuck_cnt,
            "recommended_command": (
                f"python -m wqb_harness.pipelines.harness_cli prepare-evolve --region {reg_u} --delay {dly}"
            ),
            **base_extra,
        }

    # 8. PENDING seed_signals >= min_batch -> compile-seeds
    if pending_seeds >= min_batch:
        return {
            "stage": "COMPILE_SEEDS",
            "blocked_by_pending_tasks": False,
            "count": pending_seeds,
            "recommended_command": (
                f"python -m wqb_harness.pipelines.harness_cli compile-seeds "
                f"--region {reg_u} --delay {dly} --universe {univ_u} --dataset {ds_sel} "
                f"--out workspace/waves/seeds_{reg_u}_{ds_sel}.json"
            ),
            **base_extra,
        }

    # 9. Default discovery entry: GM/AEGIS bare-signal cold start (PREPARE_SEEDS)
    # or legacy thematic template expansion (PREPARE_HYPOTHESIS) by config.
    discovery_mode = str(
        (full_cfg.get("harness") or {}).get("default_discovery_mode", "seeds")
    ).strip().lower()
    if discovery_mode == "seeds":
        return {
            "stage": "PREPARE_SEEDS",
            "blocked_by_pending_tasks": False,
            "existing_seeds_count": total_seeds_for_ds,
            "reason": (
                f"No pending seeds for {reg_u}/D{dly}/{ds_sel}; generate 30-50 clean "
                "2-4 op bare economic signals first (GM/AEGIS Stage-0)"
            ),
            "recommended_command": (
                f"python -m wqb_harness.pipelines.harness_cli prepare-seeds "
                f"--region {reg_u} --delay {dly} --universe {univ_u} --dataset {ds_sel}"
            ),
            **base_extra,
        }
    return {
        "stage": "PREPARE_HYPOTHESIS",
        "blocked_by_pending_tasks": False,
        "recommended_command": (
            f"python -m wqb_harness.pipelines.harness_cli prepare-hypothesis "
            f"--region {reg_u} --delay {dly} --universe {univ_u} --dataset {ds_sel} --slot-type {active_slot}"
        ),
        **base_extra,
    }


def solve_and_optionally_ingest(
    task_path: Path,
    *,
    cfg: dict[str, Any],
    storage: StorageManager,
    adapter: Any,
    kb: KBStore,
    exchange: TaskExchange,
    llm: BaseLLMClient,
    ingest: bool = False,
    out_wave_path: Path | None = None,
    max_sims: int = 4,
    dry_run: bool = False,
    reports_dir: Path | None = None,
) -> dict[str, Any]:
    """Solve one TaskEnvelope via AutoTaskRunner and optionally ingest into the pipeline."""
    t_path = Path(task_path)
    env = exchange.load_envelope(t_path)
    res_path = AutoTaskRunner(exchange, llm, cfg).solve(t_path)

    out: dict[str, Any] = {
        "task_id": env.task_id,
        "task_type": env.task_type,
        "task_path": str(t_path),
        "result_path": str(res_path),
        "ingested": False,
    }
    if not ingest:
        return out

    ns = argparse.Namespace(
        result=str(res_path),
        task=str(t_path),
        dry_run=dry_run,
        db_path=str(storage.db_path),
        config=None,
        kb_dir=str(kb.kb_dir),
        tasks_dir=str(exchange.tasks_dir),
        reports_dir=str(reports_dir or DEFAULT_REPORTS_DIR),
        allow_interactive_persona=False,
        max_sims=int(max_sims),
    )

    tt = str(env.task_type)
    if tt == "seed_generation":
        from wqb_harness.pipelines.cli.seeds import handle_ingest_seeds
        summary = handle_ingest_seeds(ns, cfg, exchange)
        out["ingest_summary"] = summary.model_dump()
    elif tt == "hypothesis_spec":
        from wqb_harness.pipelines.hypothesis_compiler import ingest_hypothesis_task
        wave_out = out_wave_path or (exchange.tasks_dir.parent / "waves" / f"hyp_{env.task_id}.json")
        res = ingest_hypothesis_task(storage, kb, exchange, result_path=res_path, out_wave_path=wave_out, task_path=t_path, cfg=cfg)
        out["ingest_summary"] = res["summary"]
    elif tt == "symptom_optimization":
        from wqb_harness.pipelines.enhancer import SimBudgetTracker
        from wqb_harness.pipelines.symptom_optimizer import SymptomOptimizerPipeline
        opt = SymptomOptimizerPipeline(adapter, storage, kb, exchange, config=cfg)
        summary = opt.ingest_optimize(
            result_path=res_path, budget=SimBudgetTracker(int(max_sims)), task_path=t_path, dry_run=dry_run,
        )
        out["ingest_summary"] = summary.model_dump()
    elif tt == "evolve_plan":
        from wqb_harness.pipelines.auto_evolve_payout import ingest_evolve_task
        wave_out = out_wave_path or (exchange.tasks_dir.parent / "waves" / f"evolve_{env.task_id}.json")
        res = ingest_evolve_task(storage, kb, exchange, result_path=res_path, out_wave_path=wave_out, task_path=t_path, cfg=cfg)
        out["ingest_summary"] = res["summary"]
    elif tt == "final_audit":
        from wqb_harness.pipelines.cli.audit import handle_ingest_audit
        rep = handle_ingest_audit(ns, cfg, exchange, reports_dir or DEFAULT_REPORTS_DIR)
        out["ingest_summary"] = rep.model_dump()
    elif tt == "knowledge_distillation":
        from wqb_harness.pipelines.delta_distiller import DeltaDistillerPipeline
        distiller = DeltaDistillerPipeline(storage, kb, exchange, config=cfg)
        summary = distiller.ingest_distill(result_path=res_path, task_path=t_path)
        out["ingest_summary"] = summary.model_dump()
    else:
        raise ValueError(f"Unsupported task_type for ingest: {tt}")

    out["ingested"] = True
    return out
