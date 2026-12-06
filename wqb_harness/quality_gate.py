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
    classify_next_round_action,
    detect_step_flatline_pnl,
    evaluate_income_quality,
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






_GLB_REGION_CHECKS = (
    "LOW_GLB_AMER_SHARPE",
    "LOW_GLB_EMEA_SHARPE",
    "LOW_GLB_APAC_SHARPE",
)




_THEME_CHECKS = ("MATCHES_THEMES", "MATCHES_PYRAMID")










STRUCTURAL_UNFIXABLE_CHECKS = frozenset({
    "UNITS",
    "CONCENTRATED_WEIGHT",
    "LOW_TURNOVER",
})




_CONCENTRATION_FATAL_SHARE = 0.50
_MIN_TRADING_TURNOVER = 0.01


def _check_value(sim: SimResult, name: str) -> float | None:
    """Measured value for a named check, tolerant of percent vs fraction."""
    for chk in sim.checks or []:
        if not isinstance(chk, dict):
            continue
        if str(chk.get("name") or "").strip().upper() != name:
            continue
        val = chk.get("value")
        if val is None:
            continue
        try:
            return float(val)
        except (TypeError, ValueError):
            return None
    return None


def _structural_fail_is_fatal(
    sim: SimResult, name: str, cfg: dict[str, Any],
) -> bool:
    """Is this structural FAIL actually unrecoverable, given its measured value?"""
    if name not in STRUCTURAL_UNFIXABLE_CHECKS:
        return False
    if name == "UNITS":
        return True
    if name == "CONCENTRATED_WEIGHT":
        val = _check_value(sim, name)
        if val is None:

            return True
        frac = val / 100.0 if val > 1.0 else val
        return frac > _CONCENTRATION_FATAL_SHARE
    if name == "LOW_TURNOVER":
        val = _check_value(sim, name)
        if val is not None and val > 1.0:
            val = val / 100.0
        if val is None:
            val = sim.turnover
        if val is None:
            return True
        return float(val) < _MIN_TRADING_TURNOVER
    return False


_PPA_ELIGIBLE_ID = "POWER_POOL:POWER_POOL_ELIGIBLE"
_ATOM_ID = "DATA_USAGE:SINGLE_DATA_SET"




_PPA_ELIGIBLE_NAMES = frozenset({
    "POWER POOL ALPHA", "POWER_POOL_ALPHA", "POWERPOOLALPHA",
    "POWER POOL ELIGIBLE", "POWER_POOL_ELIGIBLE",
})


_PPC_TERMINAL = frozenset({"PASS", "WARNING", "FAIL"})
_PPC_PASS = frozenset({"PASS", "WARNING"})


def _classification_names(sim: SimResult) -> set[str]:
    """Upper-cased display names of every classification on the result."""
    out: set[str] = set()
    for item in sim.classifications or []:
        if not isinstance(item, dict):
            continue
        for key in ("name", "label", "title"):
            raw = item.get(key)
            if raw:
                out.add(str(raw).strip().upper())
    return out


def ppa_eligibility(sim: SimResult) -> dict[str, Any]:
    """§2.1: is this alpha actually Power-Pool eligible, per the PLATFORM?

    The theme row is NOT the answer. `MATCHES_THEMES` only says the expression
    geometrically matched a theme; eligibility lives in `classifications`
    (POWER_POOL:POWER_POOL_ELIGIBLE, and DATA_USAGE:SINGLE_DATA_SET for the
    ATOM dual), with POWER_POOL_CORRELATION as the correlation gate. Grading the
    theme text as proof promoted alphas the platform never made eligible.
    """
    ids = sim.classification_ids()
    names = _classification_names(sim)
    eligible = _PPA_ELIGIBLE_ID in ids or bool(names & _PPA_ELIGIBLE_NAMES)
    atom = _ATOM_ID in ids
    ppc = None
    for chk in sim.checks or []:
        if not isinstance(chk, dict):
            continue
        if str(chk.get("name") or "").strip().upper() == "POWER_POOL_CORRELATION":
            ppc = str(chk.get("result") or "").strip().upper() or None



    if ppc == "FAIL":
        status = "FAIL"
    elif eligible:
        status = "ELIGIBLE"
    elif ppc is not None:
        status = "UNCONFIRMED"
    elif ids:
        status = "NOT_ELIGIBLE"
    else:
        status = "UNKNOWN"
    reasons: list[str] = []
    if status == "UNKNOWN":
        reasons.append("platform classifications absent: PPA eligibility unproven")
    elif status == "UNCONFIRMED":
        reasons.append(
            "POWER_POOL_CORRELATION present but no POWER_POOL_ELIGIBLE "
            "classification: eligibility not confirmed"
        )
    elif status == "NOT_ELIGIBLE":
        reasons.append("no POWER_POOL:POWER_POOL_ELIGIBLE classification")
    if ppc == "PENDING":
        reasons.append("POWER_POOL_CORRELATION still PENDING")
    elif ppc == "FAIL":
        reasons.append("POWER_POOL_CORRELATION FAIL")






    confirmed = bool(eligible and ppc in _PPC_PASS)
    return {
        "status": status,
        "eligible": eligible,
        "confirmed": confirmed,
        "atom_dual": eligible and atom,
        "power_pool_correlation": ppc,
        "power_pool_correlation_terminal": ppc in _PPC_TERMINAL,
        "classifications": sorted(ids),
        "names": sorted(names),
        "reasons": reasons,
    }


def _unverified_required_checks(sim: SimResult, channel: str) -> list[str]:
    """Required checks a QUICK report cannot prove, so the verdict must be UNKNOWN."""
    names = {
        str((c or {}).get("name", "")).strip().upper()
        for c in (sim.checks or [])
        if isinstance(c, dict)
    }


    if str(getattr(sim.settings, "simulation_mode", "") or "").upper() != "QUICK":
        return []
    region = str(getattr(sim.settings, "region", "") or "").upper()
    required: list[str] = []
    if region == "GLB":
        required.extend(_GLB_REGION_CHECKS)
    if str(channel or "").upper() == "PPA":

        required.extend(_THEME_CHECKS)
    return [n for n in required if n not in names]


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
    routed: list[dict[str, Any]] = []


    pending_review: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    missing = 0



    hard_failures = 0
    soft_routes = 0
    for sim in sims:
        flat, flat_reason = detect_step_flatline_pnl(
            sim.pnl_series, pnl_is_cumulative=True
        )
        dead, dead_reason = is_dead_or_invalid_alpha(sim, cfg, pnl_is_cumulative=True)
        fail_cnt, failed_names, diagnostics = evaluate_channel_checks(
            sim.checks or [], cfg, channel
        )

        income = evaluate_income_quality(sim, cfg)

        unverified = _unverified_required_checks(sim, channel)
        mode = str(getattr(sim.settings, "simulation_mode", "") or "").upper()





        structural_only = mode == "QUICK"





        ppa = ppa_eligibility(sim)
        structural_fails = sorted(
            n for n in failed_names if _structural_fail_is_fatal(sim, n, cfg)
        )





        soft_fails = sorted(n for n in failed_names if n not in structural_fails)
        row = {
            "alpha_id": sim.alpha_id,
            "flatline": flat,
            "dead_or_invalid": dead,
            "channel": channel,
            "simulation_mode": mode,
            "fail_count": fail_cnt,
            "fail_ra_count": fail_cnt,
            "failed_checks": failed_names,
            "structural_failed_checks": structural_fails,
            "diagnostic_checks": diagnostics,
            "unverified_required_checks": unverified,
            "ppa_eligibility": ppa,
            "income_quality": income,
        }
        evidence.append(row)
        if (sim.pnl_series is None or sim.checks is None or unverified
                or (income.get("evaluable") and income.get("effective_returns") is None)):
            missing += 1
        income_reasons = list(income.get("hard_reasons") or [])
        if income.get("prescription"):
            income_reasons.append(income["prescription"])
        if flat or dead or structural_fails or income_reasons:
            hard_failures += 1
            rejected.append({
                "alpha_id": sim.alpha_id,
                "reasons": ([flat_reason, dead_reason] + structural_fails
                            + income_reasons),
            })
        elif unverified:


            rejected.append({
                "alpha_id": sim.alpha_id,
                "reasons": ["UNVERIFIED_REQUIRED_CHECKS: " + ", ".join(unverified)],
            })
        elif channel == "PPA" and mode == "FULL" and ppa["status"] not in {
            "ELIGIBLE", "UNCONFIRMED",
        }:
            if ppa["status"] in {"NOT_ELIGIBLE", "FAIL"}:
                hard_failures += 1
                code = "PPA_CORR_FAIL" if ppa["status"] == "FAIL" else "PPA_NOT_ELIGIBLE"
                rejected.append({
                    "alpha_id": sim.alpha_id,
                    "reasons": [f"{code}: " + "; ".join(ppa["reasons"])],
                })
            else:
                missing += 1
                rejected.append({
                    "alpha_id": sim.alpha_id,
                    "reasons": ["UNVERIFIED_PPA_ELIGIBILITY: " + "; ".join(ppa["reasons"])],
                })
        elif soft_fails and structural_only:
            route = classify_next_round_action(sim, channel=channel, cfg=cfg)
            route["platform_soft_fails"] = soft_fails
            routed.append(route)
            row["next_action"] = route["next_action"]
            row["next_action_reasons"] = route["reasons"]
            soft_routes += 1
        elif soft_fails:
            hard_failures += 1
            rejected.append({
                "alpha_id": sim.alpha_id,
                "reasons": soft_fails,
            })
        elif channel == "PPA" and ppa["status"] == "UNCONFIRMED":
            kept.append(str(sim.alpha_id))
            pending_review.append({
                "alpha_id": sim.alpha_id,
                "status": "UNCONFIRMED",
                "reasons": list(ppa["reasons"]),
                "next_action": "REFETCH_ALPHA_DETAIL",
            })
            row["ppa_pending_review"] = True
            row["next_action"] = "REFETCH_ALPHA_DETAIL"
        else:
            kept.append(str(sim.alpha_id))




    if hard_failures:
        verdict = "REJECT"
    elif missing:
        verdict = "UNKNOWN"
    elif soft_routes:
        verdict = "ROUTE"
    else:
        verdict = "PASS"
    return {
        "verdict": verdict,
        "channel": channel,
        "kept": kept,
        "rejected": rejected,
        "routed": routed,


        "pending_review": pending_review,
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


def prune_multi_campaign(
    sims: list[SimResult], *, cfg: dict[str, Any] | None = None,
    threshold: float = 0.90,
) -> dict[str, Any]:
    """S3: cluster same-PnL twins ACROSS campaigns, keep one champion per cluster.

    Sibling miners working one library routinely land on the same mechanism from
    different directions. ``prune`` only ever sees ONE batch, while the shared
    300s ProdCorr lock is the scarcest resource in the system - so duplicates must
    collapse BEFORE anything queues for a measurement. Each cluster contributes
    exactly one representative (the member with the largest |sharpe|); the others
    are reported as duplicates, never silently dropped.
    """
    cfg = cfg or load_settings()
    with_pnl = [s for s in sims if s.pnl_series and s.alpha_id]
    if len(with_pnl) < 2:
        return {
            "verdict": "UNKNOWN",
            "reason": "fewer than 2 alphas with PnL across the given campaigns",
            "kept": [str(s.alpha_id) for s in sims],
            "duplicates": [], "evidence_rows": [],
            "missing_count": sum(1 for s in sims if not s.pnl_series),
        }
    pnls = {str(s.alpha_id): s.pnl_series for s in with_pnl}
    by_id = {str(s.alpha_id): s for s in with_pnl}
    reps = cluster_same_batch(pnls, threshold=float(threshold))



    members_of = _component_members(pnls, threshold=float(threshold), reps=reps)
    kept: list[str] = []
    duplicates: list[dict[str, Any]] = []
    for root in sorted(members_of):
        members = members_of[root]
        ranked = sorted(
            members,
            key=lambda aid: -abs(float(by_id[aid].sharpe or 0.0)) if aid in by_id else 0.0,
        )
        champion = ranked[0]
        kept.append(champion)
        for other in ranked[1:]:
            duplicates.append({
                "alpha_id": other,
                "duplicate_of": champion,
                "reason": f"|corr| >= {float(threshold):.2f} across campaigns",
            })
    return {
        "verdict": "PASS",
        "kept": sorted(kept),
        "duplicates": duplicates,
        "evidence_rows": [
            {"alpha_id": str(s.alpha_id), "kept": str(s.alpha_id) in kept}
            for s in sims
        ],
        "missing_count": sum(1 for s in sims if not s.pnl_series),
    }


def _component_members(
    pnls: dict[str, dict[str, float]], *, threshold: float, reps: list[str],
) -> dict[str, list[str]]:
    """Group ids by |corr| >= threshold, rooted at the given representatives."""
    ids = sorted(pnls)
    parent = {i: i for i in ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    try:
        from wqb_harness.core.local_corr import _dict_to_series
        import pandas as pd

        series = {aid: _dict_to_series(p, is_cumulative=True) for aid, p in pnls.items()}
        corr = pd.DataFrame(series).sort_index().tail(4 * 252).corr(min_periods=30).abs()
        for idx, a in enumerate(ids):
            for b in ids[idx + 1:]:
                if a not in corr.index or b not in corr.columns:
                    continue
                val = corr.loc[a, b]
                if pd.notna(val) and float(val) >= float(threshold):
                    ra, rb = find(a), find(b)
                    if ra != rb:
                        parent[rb] = ra
    except Exception:
        pass
    groups: dict[str, list[str]] = {}
    rep_set = set(reps)
    for aid in ids:
        root = find(aid)
        groups.setdefault(root, []).append(aid)

    out: dict[str, list[str]] = {}
    for root, members in groups.items():
        anchor = next((m for m in sorted(members) if m in rep_set), root)
        out.setdefault(anchor, []).extend(m for m in members if m not in out.get(anchor, []))
    return out

def _end_segment_floor(funnel: dict[str, Any], channel: str, delay: int) -> float:
    """Per-channel end-segment Sharpe floor (L5).

    A single 1.4 floor for every lane was statistically absurd: it demands that a
    genuine Sharpe-2.0 alpha clear 1.4 in EVERY recent year, which rejects >61% of
    real candidates on ordinary annual noise. The floor is now channel-specific,
    with the D0 lane (which has no IS-LADDER relief) kept strictest.
    """
    by_ch = funnel.get("end_segment_min_sharpe_by_channel") or {}
    key = "D0" if int(delay or 0) == 0 else str(channel or "RA").upper()
    if key in by_ch:
        try:
            return float(by_ch[key])
        except (TypeError, ValueError):
            pass
    return float(funnel.get("end_segment_min_sharpe", 1.4))


def _end_segment_health(
    sim: SimResult, cfg: dict[str, Any], *, channel: str = "RA",
) -> dict[str, Any]:
    """Gap 4 stage 1: mean-of-recent-3Y floor + single-year floor + stale tail.

    L5: "every recent year >= floor" (the old rule) is not a statistical test, it
    is a coin flip against annual sampling noise. Replaced by two conditions:
      1. mean(recent 3Y Sharpe) >= the channel floor  - the signal must be real;
      2. min(recent 3Y Sharpe)  >= end_segment_single_year_floor (0.0 by default)
         - only an actual losing year is disqualifying.
    """
    funnel = cfg.get("prodcorr_funnel") or {}
    delay = int(getattr(sim.settings, "delay", 1) or 0)
    floor = _end_segment_floor(funnel, channel, delay)
    year_floor = float(funnel.get("end_segment_single_year_floor", 0.0))
    stale_days = int(funnel.get("end_segment_stale_days", 60))
    years: list[tuple[int, float]] = []
    invalid_years: list[int] = []
    for row in sim.yearly_stats or []:
        if not isinstance(row, dict):
            continue
        yr = str(row.get("year") or row.get("yr") or row.get("date") or "")[:4]
        if not yr.isdigit():
            continue





        sharpe_raw = row.get("sharpe")
        drawdown_raw = row.get("drawdown") if "drawdown" in row else row.get("maxDrawdown")
        if sharpe_raw is None:
            invalid_years.append(int(yr))
            continue
        try:
            sharpe_val = float(sharpe_raw)
        except (TypeError, ValueError):
            invalid_years.append(int(yr))
            continue
        if drawdown_raw is not None:
            try:
                if float(drawdown_raw) == 0.0 and abs(sharpe_val) < 1e-9:
                    invalid_years.append(int(yr))
                    continue
            except (TypeError, ValueError):
                pass
        years.append((int(yr), sharpe_val))
    years.sort()


    min_valid_years = int(funnel.get("min_valid_years", 5))
    short_history = bool(years) and len(years) < min_valid_years
    recent = years[-3:]
    recent_vals = [sh for _, sh in recent]
    recent_mean = (sum(recent_vals) / len(recent_vals)) if recent_vals else None
    recent_min = min(recent_vals) if recent_vals else None
    critical: list[float] = []
    if recent_mean is not None and recent_mean < floor:
        critical.append(recent_mean)
    if recent_min is not None and recent_min < year_floor:
        critical.append(recent_min)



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




    dome = False
    dome_reason = ""
    dome_min_end = float(funnel.get("end_segment_dome_end_max", 0.50))
    if len(years) >= 3:
        last3 = [sh for _yr, sh in years[-3:]]
        if last3[0] > last3[1] > last3[2] and last3[2] < dome_min_end:
            dome = True
            dome_reason = (
                "recent 3Y monotone decline "
                + " > ".join(format(v, ".2f") for v in last3)
                + " ending < " + format(dome_min_end, ".2f") + " (big dome)"
            )
    reasons: list[str] = []
    if short_history:
        reasons.append(
            "SHORT_HISTORY_REJECT: only " + str(len(years))
            + " valid year(s) < " + str(min_valid_years)
        )
    if recent_mean is not None and recent_mean < floor:
        reasons.append(
            f"recent 3Y mean Sharpe {recent_mean:.2f} < {floor:.2f} ({channel})"
        )
    if recent_min is not None and recent_min < year_floor:
        reasons.append(
            f"recent 3Y worst year {recent_min:.2f} < {year_floor:.2f} "
            "(a losing recent year)"
        )
    if stale:
        reasons.append(f"tail stale: {flat_tail_days} flat days >= {stale_days}")
    if dome:
        reasons.append(dome_reason)
    return {
        "reject": bool(reasons),
        "dome_decline": dome,
        "reasons": reasons,
        "year_warn": bool(old_drawdown),
        "recent_sharpe_floor": floor,
        "recent_3y_mean": recent_mean,
        "recent_3y_min": recent_min,
        "single_year_floor": year_floor,
        "valid_years": len(years),
        "min_valid_years": min_valid_years,
        "invalid_years": sorted(invalid_years),
        "short_history": short_history,
        "channel": str(channel).upper(),
    }


def _investability_collapse(sim: SimResult, cfg: dict[str, Any]) -> dict[str, Any]:
    """IC / RN collapse detector (V5).

    Compares gross IS Sharpe against the investability-constrained Sharpe the
    platform reports (after-cost / after-constraint).

    The platform's LOW_INVESTABILITY_CONSTRAINED_SHARPE limit is DYNAMIC (seen at
    1.65 / 1.92) and screen() already judges it on the platform check list, so we
    do NOT hardcode that level as a CLOSE here. Only EXTREME collapse
    (ic_sharpe < 0.50) closes at the exit. Retention (ic/gross) WARNs by region:

      * ASI / JPN / HKG / TWN / KOR with maxTrade=OFF -> retention < 0.70
      * all other regions (USA / EUR / GLB)          -> retention < 0.50

    A MISSING block (IC_NOT_REPORTED) is an exemption: the platform does not emit
    it for every alpha; end-gate must still PASS. The UNKNOWN verdicts that can
    block end-gate come ONLY from missing yearly_stats or an unconfirmed PPA.
    """
    funnel = cfg.get("prodcorr_funnel") or {}
    warn_ratio = float(funnel.get("ic_collapse_warn_ratio", 0.5))
    warn_floor = float(funnel.get("ic_collapse_warn_sharpe", 0.80))
    close_floor = float(funnel.get("ic_collapse_close_sharpe", 0.50))
    gross = getattr(sim, "sharpe", None)
    ic_sharpe: float | None = None
    ic_result: str | None = None


    ic_block = getattr(sim, "investability_constrained", None)
    if isinstance(ic_block, dict):
        ic_result = str(ic_block.get("result") or "").upper() or None
        for key in ("sharpe", "icSharpe", "value"):
            if ic_block.get(key) is not None:
                try:
                    ic_sharpe = float(ic_block[key])
                except (TypeError, ValueError):
                    ic_sharpe = None
                break
    if ic_sharpe is None:
        for chk in sim.checks or []:
            if not isinstance(chk, dict):
                continue
            name = str(chk.get("name") or "").upper()
            if "INVESTABILITY" in name:
                ic_result = str(chk.get("result") or "").upper() or None
                if chk.get("value") is not None:
                    try:
                        ic_sharpe = float(chk["value"])
                    except (TypeError, ValueError):
                        ic_sharpe = None




    rn_sharpe: float | None = None
    rn_block = getattr(sim, "risk_neutralized", None)
    if isinstance(rn_block, dict):
        for key in ("sharpe", "riskNeutralizedSharpe", "value"):
            if rn_block.get(key) is not None:
                try:
                    rn_sharpe = float(rn_block[key])
                except (TypeError, ValueError):
                    rn_sharpe = None
                break
    if rn_sharpe is None:
        for chk in sim.checks or []:
            if not isinstance(chk, dict):
                continue
            cname = str(chk.get("name") or "").upper()
            if "RISK_NEUTRAL" in cname or cname in {"RN_SHARPE", "RISK_NEUTRALIZED_SHARPE"}:
                if chk.get("value") is not None:
                    try:
                        rn_sharpe = float(chk["value"])
                    except (TypeError, ValueError):
                        rn_sharpe = None
    rn_warn = rn_sharpe is not None and rn_sharpe < float(
        funnel.get("rn_weak_sharpe", 0.50)
    )
    rn_reasons = []
    if rn_warn:
        rn_reasons.append(
            "RN_WEAK_WARN: risk-neutralised sharpe "
            + format(float(rn_sharpe), ".3f") + " < "
            + format(float(funnel.get("rn_weak_sharpe", 0.50)), ".2f")
        )
    if ic_sharpe is None or gross is None:




        return {
            "verdict": "PASS",
            "status": "IC_NOT_REPORTED",
            "ic_sharpe": ic_sharpe,
            "gross_sharpe": gross,
            "rn_sharpe": rn_sharpe,
            "rn_weak": rn_warn,
            "reasons": rn_reasons,
        }
    reasons: list[str] = []
    verdict = "PASS"
    retention = (ic_sharpe / float(gross)) if gross and float(gross) > 0 else None

    _region = str(getattr(getattr(sim, "settings", None), "region", "") or "").upper()
    _max_trade = str(getattr(getattr(sim, "settings", None), "max_trade", "") or "").upper()
    _high_retention_regions = {"ASI", "JPN", "HKG", "TWN", "KOR"}
    band_warn_ratio = (
        float(funnel.get("ic_collapse_warn_ratio_high", 0.70))
        if _region in _high_retention_regions and _max_trade != "ON"
        else warn_ratio
    )
    if ic_sharpe < close_floor:


        verdict = "CLOSE"
        reasons.append(
            "IC_COLLAPSE: investability sharpe " + format(ic_sharpe, ".3f")
            + " < " + format(close_floor, ".2f")
        )
    elif retention is not None and retention < band_warn_ratio:
        verdict = "WARN"
        reasons.append(
            "IC_COLLAPSE_WARN: retention " + format(retention, ".3f")
            + " < " + format(band_warn_ratio, ".2f") + " (" + (_region or "?") + ")"
        )
    reasons.extend(rn_reasons)
    return {
        "verdict": verdict,
        "status": "IC_MEASURED",
        "ic_sharpe": ic_sharpe,
        "ic_result": ic_result,
        "gross_sharpe": gross,
        "retention": retention,
        "retention_warn_threshold": band_warn_ratio,
        "rn_sharpe": rn_sharpe,
        "rn_weak": rn_warn,
        "reasons": reasons,
    }


def end_gate(
    sim: SimResult, *, cfg: dict[str, Any] | None = None, channel: str = "RA",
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



    _overall = float(sim.sharpe or 0.0)
    _dated_years: list[tuple[int, float]] = []
    _fallback_vals: list[float] = []
    for _y in (sim.yearly_stats or []):
        if not isinstance(_y, dict):
            continue
        _v = _y.get("sharpe")
        if not isinstance(_v, (int, float)) or isinstance(_v, bool):
            continue
        _sh_f = float(_v)
        _dd_raw = _y.get("drawdown") if "drawdown" in _y else _y.get("maxDrawdown")
        if _dd_raw is not None:
            try:
                if float(_dd_raw) == 0.0 and abs(_sh_f) < 1e-9:
                    continue
            except (TypeError, ValueError):
                pass
        _yr_s = str(_y.get("year") or _y.get("yr") or _y.get("date") or "")[:4]
        if _yr_s.isdigit():
            _dated_years.append((int(_yr_s), _sh_f))
        else:
            _fallback_vals.append(_sh_f)
    if _dated_years:
        _dated_years.sort(key=lambda pair: pair[0])
        _recent_vals = [sh for _, sh in _dated_years]
    else:
        _recent_vals = _fallback_vals
    _recent_2y = (sum(_recent_vals[-2:]) / len(_recent_vals[-2:])) if _recent_vals[-2:] else None
    _expired = (
        (_overall > 0 and _recent_2y is not None and _recent_2y > 0
         and _overall / _recent_2y > 2.0)
        or (_recent_2y is not None and _recent_2y <= 0 and _overall >= 1.0)
    )
    if _expired:
        diag["signal_expired_2y"] = True
        diag.setdefault("warnings", []).append(
            "SIGNAL_EXPIRED_2Y: full Sharpe / recent 2Y Sharpe > 2.0 "
            "(or recent<=0 with full>=1.0) - switch mechanism, do not spend polish legs"
        )
    missing = 0
    if sim.yearly_stats is None:
        missing += 1
    health = _end_segment_health(sim, cfg, channel=channel)



    ic = _investability_collapse(sim, cfg)





    elig = ppa_eligibility(sim)





    elig_close = False
    elig_unknown = False
    if str(channel or "").upper() == "PPA":
        if (
            elig["status"] in {"NOT_ELIGIBLE", "FAIL"}
            or str(elig.get("power_pool_correlation") or "").upper() == "FAIL"
        ):
            elig_close = True
        elif not elig["confirmed"]:
            elig_unknown = True

    verdict = "CLOSE" if (diag.get("recent_2y_decay") or health["reject"]
                          or ic["verdict"] == "CLOSE" or elig_close) \
        else ("UNKNOWN" if (missing or elig_unknown) else "PASS")
    return {
        "verdict": verdict,
        "recent_2y_decay": bool(diag.get("recent_2y_decay")),
        "end_segment_health": health,


        "investability": ic,
        "diagnostics": diag,


        "ppa_eligibility": elig,
        "ppa_eligibility_verdict": (
            "CLOSE" if elig_close else ("UNKNOWN" if elig_unknown else "PASS")
        ),


        "unknown_sources": [
            name for name, flag in (
                ("missing_yearly_stats", bool(missing)),
                ("ppa_unconfirmed", bool(elig_unknown)),
            ) if flag
        ],



        "yearly_stats": [dict(r) for r in (sim.yearly_stats or []) if isinstance(r, dict)],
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
    region_book_verified_empty: bool = False,
) -> dict[str, Any]:
    """Local vectorized SelfCorr (max + min), dual-mode aware.

    A newly opened region (GLB / EUR / ASI) has no submitted OS alphas yet.
    With an EMPTY correlation pool the platform self-correlation is exactly
    0.0, so treating "no OS book" as UNKNOWN deadlocks every candidate in those
    regions. The caller may pass region_book_verified_empty=True ONLY when it
    has verified the local OS ledger is synced (non-empty globally) yet this
    region genuinely holds 0 alphas. Without that proof the gate stays closed.
    """
    cfg = cfg or load_settings()
    if not candidate.pnl_series:
        return {
            "verdict": "UNKNOWN", "reason": "missing candidate PnL",
            "evidence_rows": [], "missing_count": 1,
        }
    if not os_pnls:
        if region_book_verified_empty:
            return {
                "verdict": "PASS", "max_corr": 0.0, "min_corr": 0.0,
                "limit": self_corr_hard_max(cfg),
                "source": "local_empty_region_book",
                "evidence_rows": [], "missing_count": 0,
            }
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
    if stats.get("max_alpha_id") is None:
        return {
            "verdict": "UNKNOWN",
            "reason": "no valid overlapping PnL correlation with OS book",
            "max_corr": None,
            "min_corr": None,
            "limit": limit,
            "evidence_rows": [stats],
            "missing_count": 1,
        }
    max_corr = float(stats.get("max_corr") or 0.0)
    return {



        "verdict": "PASS" if max_corr < limit else "REJECT",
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
    pc = float(prod_corr)
    funnel = cfg.get("prodcorr_funnel") or {}
    micro_max = float(funnel.get("pc_repair_micro_max", 0.75))
    backup_max = float(funnel.get("pc_cluster_backup_max", 0.80))
    abandon_min = float(funnel.get("pc_abandon_source_min", 0.85))
    if pc < hard:
        pc_tier, pc_action = "PASS", "PROCEED_SUBMIT_PIPELINE"
    elif pc < micro_max:
        pc_tier, pc_action = "NEAR_LINE_MICRO", "MICRO_DECORR_OR_1_CLUSTER_BACKUP"
    elif pc < backup_max:
        pc_tier, pc_action = "MID_CROWDED", "SWAP_FIELD_AND_STRUCTURE_OR_1_BACKUP"
    elif pc < abandon_min:
        pc_tier, pc_action = "HIGH_CROWDED", "KILL_CLUSTER_SWAP_FIELD_OR_DATASET"
    else:
        pc_tier, pc_action = "SATURATED_DEAD", "ABANDON_FIELD_SWITCH_DATASET_OR_REGION"
    return {
        "verdict": "PASS" if pc < hard else "REJECT",
        "prod_corr": pc,
        "limit": hard,
        "pc_tier": pc_tier,
        "pc_action": pc_action,
        "evidence_rows": [{"alpha_id": sim.alpha_id, "prod_corr": prod_corr}],
        "missing_count": 0,
    }


def evidence(sim: SimResult, *, self_corr: float | None = None,
             prod_corr: float | None = None,
             cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Explicit evidence completeness (PENDING/missing -> UNKNOWN)."""
    cfg = cfg or load_settings()




    result = evaluate_evidence_completeness(
        checks=sim.checks, yearly_stats=sim.yearly_stats,
        self_corr=self_corr if self_corr is not None else getattr(sim, "self_corr", None),
        prod_corr=prod_corr if prod_corr is not None else getattr(sim, "prod_corr", None),
        margin_bps=sim.margin_bps,
    )







    completeness = str(result.get("status") or "").upper()
    verdict = {
        "COMPLETE": "PASS",
        "NEEDS_EVIDENCE": "UNKNOWN",
    }.get(completeness, "UNKNOWN")
    rows = [{**result, "verdict": verdict, "missing_count": len(result.get("missing") or [])}]
    return {
        "verdict": verdict,
        "status": result.get("status"),
        "complete": result.get("complete"),
        "missing": result.get("missing") or [],
        "missing_count": len(result.get("missing") or []),
        "evidence_rows": rows,
    }


__all__ = ["screen", "prune", "end_gate", "pc_preflight", "selfcorr", "prodcorr", "evidence"]