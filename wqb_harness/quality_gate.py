"""Step 4: non-compensatory quality funnel facade.

Reuses deterministic wheels only; every verdict carries explicit ``evidence_rows``
and ``missing_count``. Missing data -> ``UNKNOWN`` (never a silent pass).
Subcommands: screen / prune / end-gate / selfcorr / prodcorr.
"""
from __future__ import annotations

from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.corr_policy import (
    lower_bound_prod_corr, pc_hard_max, self_corr_hard_max, should_skip_platform_pc,
)
from wqb_harness.core.gates import (
    detect_step_flatline_pnl,
    evaluate_channel_checks,
    evaluate_complexity_and_recent_decay,
    evaluate_evidence_completeness,
    is_dead_or_invalid_alpha,
)
from wqb_harness.core.local_corr import (
    build_pnl_matrix,
    cluster_same_batch,
    compute_local_self_corr_stats,
    multichannel_decay_prune,
)
from wqb_harness.core.models import SimResult

VALID_CHANNELS = ("RA", "ATOM", "PPA")


def screen(
    sims: list[SimResult], *, cfg: dict[str, Any] | None = None,
    channel: str = "RA",
) -> dict[str, Any]:
    """厂字形 PnL 剔除 + 通道专属 Failed 判定 (non-compensatory)."""
    cfg = cfg or load_settings()
    channel = str(channel or "RA").upper()
    if channel not in VALID_CHANNELS:
        raise ValueError(f"unknown channel {channel!r}; expected {VALID_CHANNELS}")
    kept: list[str] = []
    rejected: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    missing = 0
    for sim in sims:
        flat, flat_reason = detect_step_flatline_pnl(
            sim.pnl_series, pnl_is_cumulative=True
        )
        dead, dead_reason = is_dead_or_invalid_alpha(sim, cfg, pnl_is_cumulative=True)
        fail_cnt, failed_names, diagnostics = evaluate_channel_checks(
            sim.checks or [], cfg, channel
        )
        row = {
            "alpha_id": sim.alpha_id,
            "flatline": flat,
            "dead_or_invalid": dead,
            "channel": channel,
            "fail_count": fail_cnt,
            "fail_ra_count": fail_cnt,
            "failed_checks": failed_names,
            "diagnostic_checks": diagnostics,
        }
        evidence.append(row)
        if sim.pnl_series is None or sim.checks is None:
            missing += 1
        if flat or dead or fail_cnt > 0:
            rejected.append({"alpha_id": sim.alpha_id, "reasons": [flat_reason, dead_reason] + failed_names})
        else:
            kept.append(str(sim.alpha_id))
    # Fail closed: rejections dominate; otherwise any missing data -> UNKNOWN.
    verdict = "REJECT" if rejected else ("UNKNOWN" if missing else "PASS")
    return {
        "verdict": verdict,
        "channel": channel,
        "kept": kept,
        "rejected": rejected,
        "evidence_rows": evidence,
        "missing_count": missing,
    }


def prune(
    sims: list[SimResult], *, cfg: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Multi-channel Sharpe/Fitness/Margin decay pruning."""
    cfg = cfg or load_settings()
    if len(sims) < 2 or any(not s.pnl_series for s in sims):
        return {
            "verdict": "UNKNOWN", "reason": "insufficient PnL for matrix",
            "kept": [str(s.alpha_id) for s in sims], "evidence_rows": [],
            "missing_count": sum(1 for s in sims if not s.pnl_series),
        }
    # build_pnl_matrix consumes SimResult objects (it reads .alpha_id/.pnl_series),
    # not bare PnL dicts.
    matrix = build_pnl_matrix(sims)
    survivors = multichannel_decay_prune(sims, matrix, cfg)
    kept = {str(s.alpha_id) for s in survivors}
    evidence = [
        {"alpha_id": s.alpha_id, "survived": str(s.alpha_id) in kept}
        for s in sims
    ]
    return {
        "verdict": "PASS",
        "kept": sorted(kept),
        "pruned": sorted({str(s.alpha_id) for s in sims} - kept),
        "evidence_rows": evidence,
        "missing_count": 0,
    }


def _end_segment_health(sim: SimResult, cfg: dict[str, Any]) -> dict[str, Any]:
    """Gap 4 stage 1: recent Sharpe floor + stale tail; old years only YEAR_WARN."""
    funnel = cfg.get("prodcorr_funnel") or {}
    floor = float(funnel.get("end_segment_min_sharpe", 1.4))
    stale_days = int(funnel.get("end_segment_stale_days", 60))
    years: list[tuple[int, float]] = []
    for row in sim.yearly_stats or []:
        if not isinstance(row, dict) or row.get("sharpe") is None:
            continue
        yr = str(row.get("year") or row.get("yr") or row.get("date") or "")[:4]
        if yr.isdigit():
            years.append((int(yr), float(row["sharpe"])))
    years.sort()
    recent = years[-3:]
    critical = [sh for _, sh in recent if sh < floor]
    # FIX(ced11a4-audit): never derive staleness from a hardcoded year (2026 -
    # last_year kills every normal alpha whose IS table ends in 2023/2024).
    # Instead detect a flat tail: >=stale_days consecutive zero daily deltas.
    stale = False
    flat_tail_days = 0
    pnl = sim.pnl_series or {}
    if pnl:
        ordered = [float(pnl[k]) for k in sorted(pnl.keys())]
        deltas = [round(ordered[i] - ordered[i - 1], 12) for i in range(1, len(ordered))]
        run = 0
        max_run = 0
        for d in deltas[::-1]:
            if d == 0.0:
                run += 1
                max_run = max(max_run, run)
            else:
                break
        flat_tail_days = max_run
        stale = flat_tail_days >= stale_days
    old_drawdown = [sh for yr, sh in years[:-3] if sh < floor]
    reasons: list[str] = []
    if critical:
        reasons.append(f"recent Sharpe {min(critical):.2f} < {floor}")
    if stale:
        reasons.append(f"tail stale: {flat_tail_days} flat days >= {stale_days}")
    return {
        "reject": bool(reasons),
        "reasons": reasons,
        "year_warn": bool(old_drawdown),
        "recent_sharpe_floor": floor,
    }


def end_gate(
    sim: SimResult, *, cfg: dict[str, Any] | None = None
) -> dict[str, Any]:
    """PC 前末端健康闸: recent-2Y Sharpe risk tiers (省 PC 额度)."""
    cfg = cfg or load_settings()
    diag = evaluate_complexity_and_recent_decay(
        sim.expression,
        yearly_stats=sim.yearly_stats,
        turnover=sim.turnover,
        overall_sharpe=sim.sharpe,
        cfg=cfg,
    )
    missing = 0
    if sim.yearly_stats is None:
        missing += 1
    health = _end_segment_health(sim, cfg)
    # Fail closed: CLOSE dominates; missing yearly stats -> UNKNOWN, never PASS.
    verdict = "CLOSE" if (diag.get("recent_2y_decay") or health["reject"]) \
        else ("UNKNOWN" if missing else "PASS")
    return {
        "verdict": verdict,
        "recent_2y_decay": bool(diag.get("recent_2y_decay")),
        "end_segment_health": health,
        "diagnostics": diag,
        "evidence_rows": [diag],
        "missing_count": missing,
    }




def pc_preflight(
    candidate: SimResult,
    *,
    os_pnls: dict[str, dict[str, float]] | None = None,
    pc_curves: dict[str, tuple[float, float]] | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    # FIX(ced11a4-audit): zero-quota PC preflight using cluster + triangle wheels.
    cfg = cfg or load_settings()
    funnel = cfg.get("prodcorr_funnel") or {}
    threshold = float(funnel.get("batch_cluster_corr", 0.90))
    ceiling = float(funnel.get("pc_lower_bound_ceiling", 0.70))
    reps: list[str] = []
    if candidate.pnl_series:
        pnls = dict(os_pnls or {})
        pnls.setdefault(str(candidate.alpha_id), dict(candidate.pnl_series))
        reps = cluster_same_batch(pnls, threshold=threshold)
    bounds: list[float | None] = []
    for corr, known_pc in (pc_curves or {}).values():
        lb = lower_bound_prod_corr(corr, known_pc)
        if lb is not None:
            bounds.append(lb)
    skip = should_skip_platform_pc(bounds, ceiling)
    return {
        "verdict": "SKIP_PC" if skip else "PROCEED_PC",
        "cluster_representatives": reps,
        "lower_bounds": bounds,
        "ceiling": ceiling,
        "evidence_rows": [{"alpha_id": candidate.alpha_id, "reps": reps, "bounds": bounds}],
        "missing_count": 0 if (reps or not os_pnls) else 1,
    }

def selfcorr(
    candidate: SimResult,
    os_pnls: dict[str, dict[str, float]],
    *, cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Local vectorized SelfCorr (max + min), dual-mode aware."""
    cfg = cfg or load_settings()
    if not candidate.pnl_series or not os_pnls:
        return {
            "verdict": "UNKNOWN", "reason": "missing PnL or OS book",
            "evidence_rows": [], "missing_count": 1,
        }
    stats = compute_local_self_corr_stats(
        candidate.pnl_series, os_pnls,
        rolling_years=int((cfg.get("portfolio_objective") or {}).get("rolling_years", 4)),
        pnl_is_cumulative=True,
    )
    limit = self_corr_hard_max(cfg)
    max_corr = float(stats.get("max_corr") or 0.0)
    return {
        "verdict": "PASS" if max_corr <= limit else "REJECT",
        "max_corr": max_corr,
        "min_corr": stats.get("min_corr"),
        "limit": limit,
        "evidence_rows": [stats],
        "missing_count": 0,
    }


def prodcorr(
    sim: SimResult,
    *, prod_corr: float | None = None, cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Platform serial ProdCorr verdict; empty/stale -> UNKNOWN (never pass)."""
    cfg = cfg or load_settings()
    if prod_corr is None:
        return {
            "verdict": "UNKNOWN", "reason": "no fresh ProdCorr value",
            "evidence_rows": [], "missing_count": 1,
        }
    hard = pc_hard_max(cfg)
    return {
        "verdict": "PASS" if float(prod_corr) < hard else "REJECT",
        "prod_corr": float(prod_corr),
        "limit": hard,
        "evidence_rows": [{"alpha_id": sim.alpha_id, "prod_corr": prod_corr}],
        "missing_count": 0,
    }


def evidence(sim: SimResult, *, self_corr: float | None = None,
             prod_corr: float | None = None,
             cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Explicit evidence completeness (PENDING/missing -> UNKNOWN)."""
    cfg = cfg or load_settings()
    verdict = evaluate_evidence_completeness(
        checks=sim.checks, yearly_stats=sim.yearly_stats,
        self_corr=self_corr, prod_corr=prod_corr, margin_bps=sim.margin_bps,
    )
    return {**verdict, "evidence_rows": [verdict]}


__all__ = ["screen", "prune", "end_gate", "pc_preflight", "selfcorr", "prodcorr", "evidence"]