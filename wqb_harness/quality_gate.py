"""Step 4: non-compensatory quality funnel facade.

Reuses deterministic wheels only; every verdict carries explicit ``evidence_rows``
and ``missing_count``. Missing data -> ``UNKNOWN`` (never a silent pass).
Subcommands: screen / prune / end-gate / selfcorr / prodcorr.
"""
from __future__ import annotations

from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.corr_policy import pc_hard_max, self_corr_hard_max
from wqb_harness.core.gates import (
    detect_step_flatline_pnl,
    evaluate_complexity_and_recent_decay,
    evaluate_evidence_completeness,
    evaluate_ra_checks,
    is_dead_or_invalid_alpha,
)
from wqb_harness.core.local_corr import (
    build_pnl_matrix,
    compute_local_self_corr_stats,
    multichannel_decay_prune,
)
from wqb_harness.core.models import SimResult

VALID_CHANNELS = ("RA", "ATOM", "PPA")


def _channel_strict_names(cfg: dict[str, Any], channel: str) -> set[str]:
    """Resolve the strict check-name set for a channel (never一刀切 RA)."""
    rule = ((cfg.get("channel_check_policy") or {}).get(channel)
            or (cfg.get("channel_check_policy") or {}).get("RA") or {})
    ref = str(rule.get("strict_names") or "ra_strict_check_names")
    names = cfg.get(ref)
    if not isinstance(names, (list, tuple, set)):
        names = cfg.get("ra_strict_check_names", [])
    return {str(n).upper() for n in (names or [])}


def _evaluate_channel_checks(
    checks: list[dict[str, Any]], cfg: dict[str, Any], channel: str,
) -> tuple[int, list[str], list[str]]:
    """Per-channel Failed determination.

    * FAIL always counts as a Failed item on every channel.
    * WARNING escalates only when the check is in the channel's strict set and
      NOT in that channel's ``ignore_warnings`` list.
    * ``always_strict`` (e.g. LOW_2Y_SHARPE) stays strict even when its sibling
      IS_LADDER_SHARPE is exempt for ATOM.
    """
    rule = ((cfg.get("channel_check_policy") or {}).get(channel)
            or (cfg.get("channel_check_policy") or {}).get("RA") or {})
    strict = _channel_strict_names(cfg, channel)
    ignore = {str(n).upper() for n in (rule.get("ignore_warnings") or [])}
    always_strict = {str(n).upper() for n in (rule.get("always_strict") or [])}
    failed: list[str] = []
    diagnostics: list[str] = []
    for check in checks or []:
        if not isinstance(check, dict):
            continue
        name = str(check.get("name", "")).strip().upper()
        result = str(check.get("result", "")).strip().upper()
        if not name:
            continue
        if result == "FAIL":
            failed.append(name)
        elif result == "WARNING":
            if name in always_strict or (name in strict and name not in ignore):
                failed.append(name)
            else:
                diagnostics.append(name)
    return len(failed), failed, diagnostics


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
        fail_cnt, failed_names, diagnostics = _evaluate_channel_checks(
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
    # Fail closed: CLOSE dominates; missing yearly stats -> UNKNOWN, never PASS.
    verdict = "CLOSE" if diag.get("recent_2y_decay") else ("UNKNOWN" if missing else "PASS")
    return {
        "verdict": verdict,
        "recent_2y_decay": bool(diag.get("recent_2y_decay")),
        "diagnostics": diag,
        "evidence_rows": [diag],
        "missing_count": missing,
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


__all__ = ["screen", "prune", "end_gate", "selfcorr", "prodcorr", "evidence"]
