"""Task 5: Deterministic Risk Gates, WebDataScope Strict RA Checks, and Rank/Sign Builders."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Iterable

from wqb_harness.core.batch_policy import MAX_BATCH_SIZE, MIN_BATCH_SIZE
from wqb_harness.core.config import get_region_config, load_settings
from wqb_harness.core.models import SimResult


def _to_date(value: str | date | datetime) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return date.fromisoformat(text[:10])


def detect_step_flatline_pnl(
    pnl_series: dict[str, float] | None,
    *,
    max_interior_flat_days: int = 200,
    max_single_year_share: float = 0.85,
    pnl_is_cumulative: bool = True,
) -> tuple[bool, str]:
    """Detect '厂'-shape interior step-flatline PnLs and single-year PnL spikes (Post 32761924007703)."""
    if not pnl_series or len(pnl_series) < 2:
        return False, ""

    ordered = sorted((str(k), float(v)) for k, v in pnl_series.items() if v is not None)
    if len(ordered) < 2:
        return False, ""

    increments: list[tuple[str, float]] = []
    if pnl_is_cumulative:
        for i in range(1, len(ordered)):
            increments.append((ordered[i][0], ordered[i][1] - ordered[i - 1][1]))
    else:
        increments = ordered

    first_active = next((idx for idx, (_, d) in enumerate(increments) if abs(d) > 1e-12), None)
    if first_active is None:
        return False, ""

    cur_run = 0
    max_zero_run = 0
    for _, delta in increments[first_active:]:
        if abs(delta) <= 1e-12:
            cur_run += 1
            if cur_run > max_zero_run:
                max_zero_run = cur_run
        else:
            cur_run = 0

    if max_interior_flat_days > 0 and max_zero_run >= int(max_interior_flat_days):
        return (
            True,
            f"Step/flatline ('厂'-shape) PnL: {max_zero_run} consecutive zero-return days (>= {max_interior_flat_days})",
        )

    if max_single_year_share > 0 and len(increments) >= 500:
        year_pnls: dict[str, float] = {}
        for dt_str, delta in increments:
            yr = dt_str[:4]
            year_pnls[yr] = year_pnls.get(yr, 0.0) + delta
        if len(year_pnls) >= 4:
            total_net = sum(year_pnls.values())
            pos_years = {y: v for y, v in year_pnls.items() if v > 0.0}
            if abs(total_net) > 1e-9 and pos_years:
                dominant_year, dominant_val = max(pos_years.items(), key=lambda kv: kv[1])
                pos_sum = sum(pos_years.values())
                if pos_sum > 1e-9 and (dominant_val / pos_sum) > float(max_single_year_share):
                    return (
                        True,
                        f"Single-year PnL concentration: {dominant_year} accounts for {dominant_val / pos_sum:.1%} (> {max_single_year_share:.0%})",
                    )

    return False, ""


def is_dead_or_invalid_alpha(
    sim: SimResult,
    cfg: dict[str, Any] | None = None,
    *,
    pnl_is_cumulative: bool = True,
) -> tuple[bool, str]:
    """Identify low-coverage or trailing/interior flat/dead alphas.

    Checks:
      1. ``raw_error`` present on ``SimResult``.
      2. ``long_count + short_count < min_long_short_count``.
      3. Last ``trailing_zero_pnl_days`` daily PnL increments are all zero (flatline/dead alpha).
      4. Interior step-flatline ('厂'-shape) or single-year PnL concentration.
    """
    full_cfg = cfg if cfg is not None else load_settings()
    gates_cfg = full_cfg.get("funnel_gates", full_cfg)
    min_ls = int(gates_cfg.get("min_long_short_count", 50))
    zero_days = int(gates_cfg.get("trailing_zero_pnl_days", 20))

    if sim.raw_error:
        return True, f"Simulation error: {sim.raw_error}"

    if sim.long_count is not None and sim.short_count is not None:
        total_positions = int(sim.long_count) + int(sim.short_count)
        if total_positions < min_ls:
            return True, f"Insufficient coverage: long+short={total_positions} < {min_ls}"

    if sim.pnl_series and zero_days > 0:
        ordered_vals = [float(v) for _, v in sorted(sim.pnl_series.items(), key=lambda kv: kv[0])]
        if pnl_is_cumulative:
            increments = [ordered_vals[i] - ordered_vals[i - 1] for i in range(1, len(ordered_vals))]
        else:
            increments = ordered_vals

        if len(increments) >= zero_days:
            tail = increments[-zero_days:]
            if all(abs(delta) <= 1e-12 for delta in tail):
                return True, f"Dead/flatline PnL: trailing {zero_days} trading days had zero PnL change"

    step_flagged, step_reason = detect_step_flatline_pnl(
        sim.pnl_series,
        max_interior_flat_days=int(gates_cfg.get("max_interior_flat_days", 200)),
        max_single_year_share=float(gates_cfg.get("max_single_year_pnl_share", 0.85)),
        pnl_is_cumulative=pnl_is_cumulative,
    )
    if step_flagged:
        return True, step_reason

    return False, ""


def evaluate_ra_checks(
    checks: list[dict[str, Any]],
    strict_names: Iterable[str] | None = None,
) -> tuple[int, list[str], list[str]]:
    """Apply WebDataScope strict RA check gating.

    - ``result == "FAIL"`` -> always counted in ``failed_checks``.
    - ``result == "WARNING"`` and ``name in strict_names`` -> escalated to ``failed_checks``.
    - ``result == "WARNING"`` and ``name not in strict_names`` (e.g., ``MATCHES_THEMES``) ->
      recorded only in ``diagnostic_warnings`` (non-blocking).

    Returns:
        ``(len(failed_checks), failed_checks, diagnostic_warnings)``
    """
    if strict_names is None:
        strict_set = {str(n).upper() for n in load_settings().get("ra_strict_check_names", [])}
    else:
        strict_set = {str(n).upper() for n in strict_names}

    failed_checks: list[str] = []
    diagnostic_warnings: list[str] = []

    for chk in checks or []:
        if not isinstance(chk, dict):
            continue
        name = str(chk.get("name", "")).strip().upper()
        result = str(chk.get("result", "")).strip().upper()
        if not name:
            continue
        if result == "FAIL":
            failed_checks.append(name)
        elif result == "WARNING":
            if name in strict_set:
                failed_checks.append(name)
            else:
                diagnostic_warnings.append(name)

    return len(failed_checks), failed_checks, diagnostic_warnings


def channel_strict_names(cfg: dict[str, Any], channel: str) -> set[str]:
    """Canonical resolver for a channel's strict check-name set.

    Reads channel_check_policy.<channel>.strict_names from settings.yaml and
    falls back to the global ra_strict_check_names list.
    """
    policy = cfg.get("channel_check_policy") or {}
    rule = policy.get(channel) or policy.get("RA") or {}
    ref = str(rule.get("strict_names") or "ra_strict_check_names")
    names = cfg.get(ref)
    if not isinstance(names, (list, tuple, set)):
        names = cfg.get("ra_strict_check_names", [])
    return {str(n).upper() for n in (names or [])}


def evaluate_channel_checks(
    checks: list[dict[str, Any]], cfg: dict[str, Any], channel: str,
) -> tuple[int, list[str], list[str]]:
    """Canonical per-channel Failed determination.

    * FAIL always counts on every channel.
    * WARNING escalates only when in the channel strict set and NOT in
      that channel's ignore_warnings list.
    * always_strict (e.g. LOW_2Y_SHARPE) stays strict even when ATOM/PPA
      exempts a sibling check (IS_LADDER_SHARPE / SUBMISSION_LIMIT).
    """
    policy = cfg.get("channel_check_policy") or {}
    rule = policy.get(channel) or policy.get("RA") or {}
    strict = channel_strict_names(cfg, channel)
    ignore = {str(n).upper() for n in (rule.get("ignore_warnings") or [])}
    always_strict = {str(n).upper() for n in (rule.get("always_strict") or [])}
    failed: list[str] = []
    diagnostics: list[str] = []
    for chk in checks or []:
        if not isinstance(chk, dict):
            continue
        name = str(chk.get("name", "")).strip().upper()
        result = str(chk.get("result", "")).strip().upper()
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


def passes_official_checks(checks: list[dict[str, Any]]) -> tuple[bool, list[str]]:
    """T07: FAIL means blocked; PENDING checks are deferred to later stages."""
    failed: list[str] = []
    for chk in checks or []:
        if not isinstance(chk, dict):
            continue
        name = str(chk.get("name") or "").strip().upper()
        result = str(chk.get("result") or "").strip().upper()
        if name and result == "FAIL":
            failed.append(name)
    return (not failed), failed


def check_step1_funnel(
    batch_results: list[SimResult],
    cfg: dict[str, Any] | None = None,
) -> bool:
    """Return True if at least one variant in the first batch reaches ``abs(sharpe) >= step1_min_abs_sharpe``."""
    full_cfg = cfg if cfg is not None else load_settings()
    min_abs_sharpe = float(full_cfg.get("funnel_gates", {}).get("step1_min_abs_sharpe", 1.0))
    return any(sim.sharpe is not None and abs(float(sim.sharpe)) >= min_abs_sharpe for sim in batch_results)


def check_prod_corr_eligibility(
    sim: SimResult,
    local_sc: float,
    region: str,
    cfg: dict[str, Any] | None = None,
    *,
    uses_seen_field: bool = False,
) -> tuple[bool, list[str]]:
    """Gate whether an alpha is eligible to spend a 300s-locked ProdCorr API query.

    Validates simultaneously:
      1. ``sharpe >= step1_min_abs_sharpe`` (1.0)
      2. ``fail_ra_count == 0`` (under WebDataScope strict RA rules)
      3. ``margin_bps >= regions[region].margin_min_bps``
      4. ``local_sc <= self_corr_strict_seen_field`` (0.40) if ``uses_seen_field`` else ``self_corr_max`` (0.60)
    """
    full_cfg = cfg if cfg is not None else load_settings()
    region_cfg = get_region_config(full_cfg, region)
    corr_cfg = full_cfg.get("correlation", {})
    funnel_cfg = full_cfg.get("funnel_gates", {})
    strict_names = set(full_cfg.get("ra_strict_check_names", []))

    min_sharpe = float(funnel_cfg.get("step1_min_abs_sharpe", 1.0))
    margin_min_bps = float(region_cfg["margin_min_bps"])
    sc_limit = (
        float(corr_cfg.get("self_corr_strict_seen_field", 0.40))
        if uses_seen_field
        else float(corr_cfg.get("self_corr_max", 0.60))
    )

    reasons: list[str] = []
    if sim.sharpe is None or float(sim.sharpe) < min_sharpe:
        reasons.append(f"Sharpe {sim.sharpe} < {min_sharpe}")

    fail_count, failed_names, _ = evaluate_ra_checks(sim.checks, strict_names)
    if fail_count > 0:
        reasons.append(f"Strict RA checks failed ({fail_count}): {', '.join(failed_names)}")

    if sim.margin_bps is None or float(sim.margin_bps) < margin_min_bps:
        reasons.append(f"Margin {sim.margin_bps} bps < {margin_min_bps} bps ({region.upper()})")

    if float(local_sc) > sc_limit:
        tier_label = "seen-field strict" if uses_seen_field else "standard"
        reasons.append(f"Local SelfCorr {local_sc:.4f} > {sc_limit:.2f} ({tier_label} limit)")

    return len(reasons) == 0, reasons


def check_dataset_health(
    last_update_date: str | date | datetime,
    first_sim_date: str | date | datetime,
    zero_sharpe_ratio: float,
    cfg: dict[str, Any] | None = None,
    *,
    now: date | datetime | None = None,
) -> tuple[bool, str]:
    """Circuit-breaker check for dataset freshness, history length, and zero-sharpe ratio."""
    full_cfg = cfg if cfg is not None else load_settings()
    gates_cfg = full_cfg.get("funnel_gates", full_cfg)

    max_stale_days = int(gates_cfg.get("dataset_max_stale_days", 60))
    min_history_years = float(gates_cfg.get("dataset_min_history_years", 5))
    max_zero_ratio = float(gates_cfg.get("dataset_max_zero_sharpe_ratio", 0.50))

    ref_date = _to_date(now) if now is not None else datetime.now(timezone.utc).date()
    upd_date = _to_date(last_update_date)
    sim_start = _to_date(first_sim_date)

    issues: list[str] = []
    stale_days = (ref_date - upd_date).days
    if stale_days > max_stale_days:
        issues.append(f"Dataset stale: {stale_days} days since last update (> {max_stale_days})")

    history_days = (ref_date - sim_start).days
    min_history_days = int(min_history_years * 365.25)
    if history_days < min_history_days:
        issues.append(f"Dataset history too short: {history_days} days (< {min_history_years} years)")

    if float(zero_sharpe_ratio) > max_zero_ratio:
        issues.append(f"Zero-Sharpe ratio too high: {zero_sharpe_ratio:.2%} (> {max_zero_ratio:.0%})")

    if issues:
        return False, "; ".join(issues)
    return True, "OK"


def build_rank_sign_variants(expr: str) -> list[str]:
    """Build the core ``[rank(expr), sign(expr)]`` robustness test expressions."""
    cleaned = expr.strip()
    return [f"rank({cleaned})", f"sign({cleaned})"]


def build_rank_sign_pair_batch(expr_a: str, expr_b: str) -> list[str]:
    """Pack two candidates into one Rank/Sign batch with no wasted slots or duplicate MD5."""
    a = expr_a.strip()
    b = expr_b.strip()
    return [f"rank({a})", f"sign({a})", f"rank({b})", f"sign({b})"]


def build_rank_sign_single_batch(expr_a: str) -> list[str]:
    """Pack an odd trailing candidate into a batch without re-running the original expression."""
    a = expr_a.strip()
    return [f"rank({a})", f"sign({a})", f"zscore({a})", f"ts_decay_linear({a}, 5)"]


def build_rank_sign_batch(expr: str, controls: list[str] | None = None) -> list[str]:
    """Build a batch containing original, rank, sign, and control expression(s)."""
    cleaned = expr.strip()
    variants = build_rank_sign_variants(cleaned)
    extra = list(controls) if controls is not None else [cleaned, f"zscore({cleaned})"]
    batch = variants + extra
    # Elastic window: any length 2..10 is a legal request (GLB caps at 5 downstream), so
    # only a sub-minimum batch or an absurdly long one is rejected here.
    if not (MIN_BATCH_SIZE <= len(batch) <= MAX_BATCH_SIZE):
        raise ValueError(
            f"Rank/Sign batch must contain {MIN_BATCH_SIZE}..{MAX_BATCH_SIZE} expressions, "
            f"got {len(batch)}"
        )
    return batch


def evaluate_rank_sign_test(
    orig_sharpe: float,
    rank_sharpe: float,
    sign_sharpe: float,
    min_ratio: float = 0.50,
) -> bool:
    """Pass iff both ``rank(alpha)`` and ``sign(alpha)`` retain at least ``min_ratio`` of ``orig_sharpe``."""
    if orig_sharpe <= 0:
        return False
    floor = float(orig_sharpe) * float(min_ratio)
    return float(rank_sharpe) >= floor and float(sign_sharpe) >= floor


def evaluate_complexity_and_recent_decay(
    expression: str,
    *,
    yearly_stats: list[dict[str, Any]] | None = None,
    turnover: float | None = None,
    overall_sharpe: float | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic complexity, turnover, and recent-2Y decay diagnostics (zero LLM cost).

    Extracted from `D:\\打工人`'s `extra_submission_rubric.json` and conflict-arbitrated rules:
      - Hard turnover warning >= 40%; soft decay-hint in [20%, 40%).
      - Flags excessive conditionals (>2), distinct temporal windows (>5), or non-canonical windows.
      - Flags negative or cliff-decayed Sharpe in the latest 2 years of `yearly_stats`.
    """
    from wqb_harness.core.ast_corrector import (
        _parse_fastexpr,
        estimate_operator_count,
        extract_temporal_windows,
        repair_expression,
    )
    import ast as _ast

    full_cfg = cfg if cfg is not None else load_settings()
    anti_cfg = full_cfg.get("anti_overfit_and_dedup", {})

    max_tvr = float(anti_cfg.get("max_turnover", 0.40))
    soft_tvr = float(anti_cfg.get("soft_turnover_hint", 0.20))
    max_conds = int(anti_cfg.get("max_conditional_count", 2))
    max_win = int(anti_cfg.get("max_distinct_windows", 5))
    canonical_win = {int(w) for w in anti_cfg.get("canonical_windows", [1, 2, 3, 5, 10, 20, 21, 40, 60, 63, 120, 126, 160, 252, 500])}

    blocking_issues: list[str] = []
    warnings: list[str] = []

    op_count = 0
    windows: list[int] = []
    cond_count = 0
    try:
        repaired, _ = repair_expression(expression)
        op_count = estimate_operator_count(repaired)
        windows = extract_temporal_windows(repaired)
        tree, _ = _parse_fastexpr(repaired)
        for node in _ast.walk(tree):
            if isinstance(node, _ast.Call) and isinstance(node.func, _ast.Name):
                if node.func.id in {"__wqb_ternary__", "if_else", "trade_when"}:
                    cond_count += 1
    except SyntaxError:
        pass

    if cond_count > max_conds:
        warnings.append(f"High conditional complexity: {cond_count} conditionals (> {max_conds})")
    if len(windows) > max_win:
        warnings.append(f"Too many distinct temporal windows: {windows} (> {max_win})")
    odd_windows = [w for w in windows if w not in canonical_win]
    if odd_windows:
        warnings.append(f"Non-canonical lookback window(s) {odd_windows} (curve-fit risk)")

    if turnover is not None:
        tvr = float(turnover)
        # Handle both fraction (0.25) and percentage (25.0) conventions gracefully
        tvr_frac = tvr / 100.0 if tvr > 2.0 else tvr
        if tvr_frac > max_tvr:
            blocking_issues.append(f"Turnover {tvr_frac:.1%} exceeds ceiling {max_tvr:.0%}")
        elif tvr_frac > soft_tvr:
            warnings.append(
                f"Moderate turnover {tvr_frac:.1%} (20%-40%): consider modest decay/hump if Fitness lags"
            )

    recent_2y_decay = False
    recent_2y_sharpes: list[tuple[int, float]] = []
    if yearly_stats:
        parsed_years: list[tuple[int, float]] = []
        for row in yearly_stats:
            if not isinstance(row, dict):
                continue
            yr_raw = row.get("year") or row.get("yr") or row.get("date")
            sh_raw = row.get("sharpe")
            if yr_raw is None or sh_raw is None:
                continue
            try:
                yr_int = int(str(yr_raw)[:4])
                sh_flt = float(sh_raw)
                parsed_years.append((yr_int, sh_flt))
            except (TypeError, ValueError):
                continue
        parsed_years.sort(key=lambda kv: kv[0])
        recent_2y_sharpes = parsed_years[-2:]
        if recent_2y_sharpes:
            if any(sh <= 0.0 for _, sh in recent_2y_sharpes):
                recent_2y_decay = True
                warnings.append(f"Recent 2Y decay alert: non-positive yearly Sharpe in {recent_2y_sharpes}")
            elif overall_sharpe is not None and float(overall_sharpe) > 0:
                avg_2y = sum(sh for _, sh in recent_2y_sharpes) / len(recent_2y_sharpes)
                if avg_2y < 0.5 * float(overall_sharpe):
                    recent_2y_decay = True
                    warnings.append(
                        f"Recent 2Y cliff decay: avg 2Y Sharpe {avg_2y:.2f} < 50% of overall {float(overall_sharpe):.2f}"
                    )

    return {
        "operator_count": op_count,
        "conditional_count": cond_count,
        "temporal_windows": windows,
        "recent_2y_decay": recent_2y_decay,
        "recent_2y_sharpes": recent_2y_sharpes,
        "blocking_issues": blocking_issues,
        "warnings": warnings,
    }


def compute_value_factor_diversity(
    alphas: Iterable[dict[str, Any]],
    *,
    total_pyramid_categories: int = 1,
) -> dict[str, Any]:
    """Compute brain-alpha-judge Value Factor diversity metrics: S_A * S_P * S_H.

    - N: total OS/selected regular alphas
    - A: single-dataset ATOM count (`is_atom=True`)
    - P: distinct covered `(region, delay, category/dataset)` pyramid buckets
    - S_A = A / N, S_P = P / P_max, S_H = normalized Shannon entropy across buckets
    """
    import math

    items = list(alphas)
    n = len(items)
    if n == 0:
        return {
            "N": 0, "A": 0, "P": 0, "P_max": max(1, int(total_pyramid_categories)),
            "S_A": 0.0, "S_P": 0.0, "S_H": 0.0, "diversity_score": 0.0,
        }

    atom_cnt = sum(1 for a in items if bool(a.get("is_atom", False)))
    buckets: dict[str, int] = {}
    for a in items:
        reg = str(a.get("region") or "UNK").upper()
        dly = str(a.get("delay") if a.get("delay") is not None else 1)
        cat = str(a.get("pyramid_category") or a.get("category") or a.get("dataset_id") or "general")
        key = f"{reg}/D{dly}/{cat}"
        buckets[key] = buckets.get(key, 0) + 1

    p = len(buckets)
    p_max = max(p, int(total_pyramid_categories))
    s_a = atom_cnt / float(n)
    s_p = p / float(p_max)
    if p <= 1:
        s_h = 0.0 if p == 0 else 1.0
    else:
        entropy = 0.0
        for cnt in buckets.values():
            prob = cnt / float(n)
            if prob > 0:
                entropy -= prob * math.log(prob)
        s_h = min(1.0, entropy / math.log(p))
    return {
        "N": n,
        "A": atom_cnt,
        "P": p,
        "P_max": p_max,
        "S_A": round(s_a, 4),
        "S_P": round(s_p, 4),
        "S_H": round(s_h, 4),
        "diversity_score": round(s_a * s_p * s_h, 4),
    }


_UNSPECIFIED = object()


def evaluate_evidence_completeness(
    *,
    checks: list[dict[str, Any]] | None,
    yearly_stats: list[dict[str, Any]] | None,
    self_corr: float | None,
    prod_corr: float | None,
    margin_bps: float | None | object = _UNSPECIFIED,
) -> dict[str, Any]:
    """Deterministic `brain-alpha-judge` evidence completeness gate.

    Numeric 0.0 is valid evidence; None, empty yearly PnL rows, or PENDING
    submission checks keep `complete=False` (`NEEDS_EVIDENCE`).

    ``margin_bps`` is checked only when the caller supplies it: a real 0.0 margin is
    measured evidence (the alpha simply made nothing), whereas a missing margin means
    the platform never returned one and the fee-cushion gate cannot be evaluated.
    ``_UNSPECIFIED`` keeps older callers working unchanged.
    """
    missing: list[str] = []
    pending_checks: list[str] = []

    if not checks:
        missing.append("platform_checks")
    else:
        for c in checks:
            if isinstance(c, dict) and str(c.get("result") or "").upper() == "PENDING":
                pending_checks.append(str(c.get("name") or "UNKNOWN"))
        if pending_checks:
            missing.append("pending_checks:" + ",".join(pending_checks))

    if not yearly_stats:
        missing.append("yearly_stats")
    else:
        bad_rows = sum(
            1 for r in yearly_stats
            if not isinstance(r, dict) or r.get("pnl") is None
        )
        if bad_rows > 0:
            missing.append(f"yearly_stats_incomplete_pnl({bad_rows})")

    if self_corr is None:
        missing.append("self_correlation")
    if prod_corr is None:
        missing.append("prod_correlation")
    if margin_bps is not _UNSPECIFIED and margin_bps is None:
        # Without a margin the Genius fee-cushion check cannot run at all, so the
        # submission case is unproven rather than merely unprofitable.
        missing.append("margin")

    # Inspect investability constrained check if platform returned it
    investability_sharpe: float | None = None
    investability_result: str | None = None
    for c in checks or []:
        if not isinstance(c, dict):
            continue
        cname = str(c.get("name") or "").upper()
        if "INVESTABILITY" in cname:
            investability_result = str(c.get("result") or "").upper()
            if c.get("value") is not None:
                try:
                    investability_sharpe = float(c["value"])
                except (TypeError, ValueError):
                    pass

    return {
        "complete": len(missing) == 0,
        "status": "COMPLETE" if not missing else "NEEDS_EVIDENCE",
        "missing": missing,
        "investability_result": investability_result,
        "investability_sharpe": investability_sharpe,
    }


def _region_margin_floors(
    cfg: dict[str, Any] | None, *, region: str, delay: int, channel: str,
) -> tuple[float, float]:
    """Return ``(hard_margin_floor_bps, ppa_tag_floor_bps)`` for one region.

    V5: the submission gate used two hard-coded literals (8.0 / 12.0) for every
    region, so a DEU alpha (floor 15) could pass the fee-cushion check at 9 bps and
    a USA alpha (floor 8) was vetoed at 9.7. Both numbers now come from
    ``settings.yaml -> regions.<R>.margin_min_bps``, and the PPA tag floor is the
    documented half-of-region rule (never below 5 bps).
    """
    cfg = cfg if cfg is not None else load_settings()
    region_cfg = get_region_config(cfg, str(region or "USA"))
    hard = float(region_cfg.get("margin_min_bps", 15.0))
    ppa_tag = max(5.0, hard * 0.5)
    return (hard, ppa_tag)


def evaluate_genius_net_impact(
    expression: str,
    *,
    delay: int = 1,
    margin_bps: float | None = None,
    turnover: float | None = None,
    prod_corr: float | None = None,
    self_corr: float | None = None,
    pc_hard_max: float = 0.70,
    self_corr_hard_max: float = 0.70,
    # V5: the fee cushion is a REGION fact. Callers that know which market the
    # alpha belongs to must say so; the defaults keep older callers working.
    region: str = "USA",
    channel: str = "RA",
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Genius Net-Impact pre-submit quantitative gate & effective op/field counter (Post 45271583845783).

    Operator accounting is delegated to ``wqb_harness.core.op_compressor.measure_expression_complexity``
    so it matches the official Genius Tie-Breaker definition (``Avg distinct Operators``):

      - infix / unary operators count too (``+ - * / **`` -> add/subtract/multiply/divide/power,
        ``-x`` -> reverse, ``not``, comparisons, bool ops);
      - operator NAMES are de-duplicated (``add(rank(a), rank(b))`` is TWO distinct operators,
        not three), because the tie-breaker rewards operator *variety*;
      - ``ts_backfill`` / ``group_backfill`` stay exempt from the Genius operator count.

    The previous implementation walked only ``ast.Call`` nodes and counted *calls*, which
    under-counted infix arithmetic and over-counted repeated operators.
    """
    # Resolve the config ONCE: the region floor, the turnover ceiling and the PPA tag
    # floor all read settings.yaml, and a None here silently disabled every one of
    # them (the previous literals needed no config, so the miss never showed).
    cfg = cfg if cfg is not None else load_settings()
    eff_ops = 0
    eff_field_cnt = 0
    eff_calls = 0
    try:
        from wqb_harness.core.op_compressor import measure_expression_complexity

        comp = measure_expression_complexity(expression or "", delay=int(delay))
        eff_ops = int(comp.genius_distinct_ops)
        eff_calls = int(comp.ppa_calls)
        eff_field_cnt = int(comp.field_count)
    except Exception:
        # Degraded fallback: never fabricate a pass when measurement itself breaks.
        eff_ops = 0
        eff_field_cnt = 0
        eff_calls = 0

    vetoes: list[str] = []
    warnings: list[str] = []

    tvr_frac: float | None = None
    if turnover is not None:
        t_val = float(turnover)
        tvr_frac = t_val / 100.0 if t_val > 2.0 else t_val

    # V5: the fee floor is a REGION fact, not a constant. The old 8.0 / 12.0 literals
    # told a EUR alpha (floor 10) that 8 bps was fine and a DEU alpha (floor 15) the
    # same, so the gate either waved through an expensive-market alpha or vetoed a
    # cheap-market one. Read regions.<R>.margin_min_bps, defaulting to the strictest
    # shipped floor when the region is unknown.
    if margin_bps is not None:
        m_val = float(margin_bps)
        margin_floor, erosion_floor = _region_margin_floors(cfg, region=region,
                                                           delay=int(delay),
                                                           channel=channel)
        # On a PPA slot a thin margin is NOT a death sentence: the alpha can still be
        # submitted, it just must not carry PowerPoolSelected. Vetoing it threw away
        # submittable alphas, which is the whole reason PPA has a lower margin line.
        # The PPA line is the documented half-of-region rule (never below 5 bps).
        floor_for_channel = erosion_floor if channel == "PPA" else margin_floor
        below = m_val < floor_for_channel and not (
            tvr_frac is not None and tvr_frac <= 0.06
            and m_val >= floor_for_channel * 0.75
        )
        if below and channel == "PPA":
            warnings.append(
                "SUBMIT_WITHOUT_PPA_TAG_RECOMMENDED: margin "
                + format(m_val, ".1f") + " bps < " + format(floor_for_channel, ".1f")
                + " bps (PPA tag floor, " + str(region).upper() + ")"
            )
        elif below:
            vetoes.append(
                "LOW_FEE_CUSHION: margin " + format(m_val, ".1f") + " bps < "
                + format(floor_for_channel, ".1f") + " bps ("
                + str(region).upper() + " " + str(channel).upper() + ")"
            )

    if tvr_frac is not None:
        _tvr_hard = float((cfg.get("anti_overfit_and_dedup") or {}).get("max_turnover", 0.45))
        _margin_for_tvr = float((cfg.get("anti_overfit_and_dedup") or {}).get(
            "high_turnover_margin_floor_bps", 12.0))
        if tvr_frac > _tvr_hard or (
            tvr_frac > 0.30 and margin_bps is not None and float(margin_bps) < _margin_for_tvr
        ):
            vetoes.append(f"HIGH_TURNOVER_EROSION: turnover={tvr_frac:.1%}, margin={margin_bps}")

    # P1-3: the veto thresholds come from family_strategy (via corr_policy), so editing
    # settings.yaml actually changes behaviour instead of leaving a second literal here.
    if prod_corr is not None and float(prod_corr) >= float(pc_hard_max):
        vetoes.append(f"PROD_CORR_VETO: {float(prod_corr):.4f} >= {float(pc_hard_max):.2f}")
    if self_corr is not None and float(self_corr) >= float(self_corr_hard_max):
        vetoes.append(
            f"SELF_CORR_VETO: {float(self_corr):.4f} >= {float(self_corr_hard_max):.2f}"
        )

    if eff_ops > 8:
        warnings.append(f"OPERATOR_AVG_DILUTION_RISK: effective_ops={eff_ops} > 8")
    if eff_field_cnt > 4:
        warnings.append(f"FIELD_AVG_DILUTION_RISK: effective_fields={eff_field_cnt} > 4")

    return {
        "passed": len(vetoes) == 0,
        "vetoes": vetoes,
        "warnings": warnings,
        "effective_operator_count": eff_ops,
        "effective_field_count": eff_field_cnt,
        "effective_call_count": eff_calls,
    }


def largest_remainder_allocate(
    scores: dict[str, float],
    *,
    total: int = 100_000,
    min_pts: int = 1_000,
    max_items: int | None = None,
) -> dict[str, int]:
    """Hamilton / Largest-Remainder Osmosis points allocator (dry-run planning only, Post 45271583845783)."""
    positive = [(str(k), max(0.0, float(v))) for k, v in (scores or {}).items() if float(v) > 0.0]
    positive.sort(key=lambda kv: (-kv[1], kv[0]))
    if max_items is not None and int(max_items) > 0:
        positive = positive[: int(max_items)]
    if not positive or int(total) <= 0:
        return {}

    n = len(positive)
    eff_min = min(int(min_pts), int(total) // n)
    rem_pool = int(total) - eff_min * n
    score_sum = sum(v for _, v in positive)
    if score_sum <= 0.0:
        base_extra = rem_pool // n
        alloc = {k: eff_min + base_extra for k, _ in positive}
        for i in range(rem_pool - base_extra * n):
            k = positive[i][0]
            alloc[k] += 1
        return alloc

    floors: dict[str, int] = {}
    rems: list[tuple[float, str]] = []
    used_extra = 0
    for k, val in positive:
        exact = rem_pool * (val / score_sum)
        fl = int(exact)
        floors[k] = eff_min + fl
        used_extra += fl
        rems.append((exact - fl, k))

    leftover = rem_pool - used_extra
    rems.sort(key=lambda kv: (-kv[0], kv[1]))
    for i in range(leftover):
        floors[rems[i][1]] += 1
    return floors


# P0 §1.2: 收益质量门 pure function (single source of truth in settings.yaml).
INCOME_QUALITY_PRESCRIPTION = (
    "SWITCH_NEUTRALIZATION_OR_REMOVE_TRADE_WHEN_NEG1_DO_NOT_INCREASE_DECAY"
)


# ---------------------------------------------------------------------------
# V2/V5: the ONE deterministic answer to "what happens to this alpha next?"
# ---------------------------------------------------------------------------
# Before this, four separate places each had their own opinion (quick_promoter,
# simulate_candidates, symptom_optimizer, the repair near-gate check) and they
# disagreed. An alpha at Sharpe 0.80 was simultaneously "promotable" to one
# module and "not a candidate" to another, so the same seed was retried, dropped
# or promoted depending on which code path happened to see it last.
NEXT_ACTIONS = (
    "DROP_HARD",           # structurally dead: flatline / UNITS / zombie / extreme concentration
    "DROP_WEAK",           # no signal at all - and only once >=4 operator families agree
    "NEXT_ROUND_DIAGNOSE", # alive but under-powered: settings sweep, then re-measure
    "NEXT_ROUND_REPAIR",   # near the line: symptom surgery, <=3 rounds, <=8 legs
    "PROMOTE_FULL",        # cleared the QUICK line: spend the audit reserve on FULL
)

# Structural defects no repair can fix. Mirrors _HARD_DISQUALIFYING_CHECKS minus
# the concentration case, which needs the measured share to decide.
_HARD_UNFIXABLE_CHECKS = frozenset({"UNITS"})
# Weight concentration above this share is not a fixable tilt: the alpha is one
# position wearing a portfolio costume (Post 29878528858135).
CONCENTRATION_FATAL_SHARE = 0.50


def _channel_promote_line(cfg: dict[str, Any], channel: str, delay: int) -> tuple[float, float]:
    """Return ``(min_sharpe, min_fitness)`` for the FULL promotion line.

    Read entirely from settings.yaml; ATOM applies the documented discount, and the
    two product lines (RA vs PPA) never share a number because the platform quota
    they consume is not the same.
    """
    qm = cfg.get("quick_mode") or {}
    ch = str(channel or "RA").upper()
    if int(delay or 0) == 0:
        return (float(qm.get("promote_d0_ra_min_sharpe", 1.55)),
                float(qm.get("promote_d0_ra_min_fitness", 1.00)))
    if ch == "PPA":
        return (float(qm.get("promote_ppa_min_sharpe", 1.15)),
                float(qm.get("promote_ppa_min_fitness", 0.60)))
    # ATOM runs the SAME promotion line as RA. The documented `×0.68` discount
    # applies to the PLATFORM FAIL limits a single-dataset alpha is allowed to
    # translate (`limit * 0.68` in quick_promoter._translate), not to the line it
    # must clear to earn a FULL measurement. Discounting the line itself would let a
    # 0.85/0.51 alpha spend the audit reserve on a run it cannot pass.
    return (float(qm.get("promote_ra_min_sharpe", 1.25)),
            float(qm.get("promote_ra_min_fitness", 0.75)))


def classify_next_round_action(
    sim: SimResult,
    *,
    channel: str = "RA",
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic 5-tier routing verdict for one simulated alpha.

    The tiers are NON-COMPENSATORY: an alpha falls into the FIRST tier it matches,
    and a higher metric can never buy back a lower tier. Every verdict carries the
    numbers it was decided on, so a later reader never has to re-derive them.

    D1 / D0 thresholds (the D0 lane runs the same rules, shifted, because it has no
    IS-LADDER relief and its promotion line is stricter):

      DROP_HARD            flatline / dead / UNITS / turnover<1% / concentration>50%
      DROP_WEAK            |Sharpe| < 0.60              (D0 < 0.90)
      NEXT_ROUND_DIAGNOSE  0.60 <= |Sharpe| < 0.80, or Sharpe <= -0.80 (D0 0.90-1.15)
      NEXT_ROUND_REPAIR    Sharpe >= 0.80 and Fitness >= 0.45, below the FULL line
      PROMOTE_FULL         cleared the FULL line (0.05 Sharpe tolerance on the line)
    """
    cfg = cfg if cfg is not None else load_settings()
    ch = str(channel or "RA").upper()
    delay = int(getattr(sim.settings, "delay", 1) or 0)
    sharpe = sim.sharpe
    fitness = sim.fitness
    turnover = sim.turnover

    def _out(action: str, *reasons: str, **extra: Any) -> dict[str, Any]:
        row: dict[str, Any] = {
            "alpha_id": sim.alpha_id,
            "next_action": action,
            "channel": ch,
            "delay": delay,
            "sharpe": sharpe,
            "fitness": fitness,
            "turnover": turnover,
            "reasons": [r for r in reasons if r],
        }
        row.update(extra)
        return row

    # --- tier 1: structurally dead ---------------------------------------
    flat, flat_reason = detect_step_flatline_pnl(sim.pnl_series, pnl_is_cumulative=True)
    dead, dead_reason = is_dead_or_invalid_alpha(sim, cfg, pnl_is_cumulative=True)
    if flat or dead:
        return _out("DROP_HARD", flat_reason, dead_reason)
    income = evaluate_income_quality(sim, cfg)
    if income.get("hard_reasons"):
        return _out("DROP_HARD", *(income.get("hard_reasons") or []),
                    income_quality=income)
    for chk in sim.checks or []:
        if not isinstance(chk, dict):
            continue
        name = str(chk.get("name") or "").strip().upper()
        if str(chk.get("result") or "").strip().upper() != "FAIL":
            continue
        if name in _HARD_UNFIXABLE_CHECKS:
            return _out("DROP_HARD", name + " FAIL is not repairable")
        if name == "CONCENTRATED_WEIGHT":
            try:
                share = float(chk.get("value") or 0.0)
            except (TypeError, ValueError):
                share = 0.0
            # Older reports carry the share as a percentage, newer ones as a fraction.
            frac = share / 100.0 if share > 1.0 else share
            if frac > CONCENTRATION_FATAL_SHARE:
                return _out(
                    "DROP_HARD",
                    "CONCENTRATED_WEIGHT " + str(share)
                    + " > " + str(int(CONCENTRATION_FATAL_SHARE * 100)) + "%",
                )

    # --- no usable metrics: UNKNOWN is not a tier -------------------------
    if sharpe is None or fitness is None:
        return _out(
            "NEXT_ROUND_DIAGNOSE",
            "MISSING_EVIDENCE: sharpe/fitness absent, tiering impossible",
        )

    sh = abs(float(sharpe))
    fit = float(fitness)
    d0 = delay == 0
    weak_cut = 0.90 if d0 else 0.60
    diag_floor = 1.15 if d0 else 0.80
    promote_sh, promote_fit = _channel_promote_line(cfg, ch, delay)

    # --- tier 2: no signal -------------------------------------------------
    if sh < weak_cut:
        return _out(
            "DROP_WEAK",
            "|sharpe| " + format(sh, ".3f") + " < " + format(weak_cut, ".2f")
            + " (" + ("D0" if d0 else "D1") + " weak floor)",
            # A single operator family failing proves nothing about the FIELD;
            # only >=4 families failing counts as evidence (Post 42525132903831).
            verdict_scope="family_only",
        )

    # --- tier 3: strong negative, or alive but far from the line ------------
    if float(sharpe) <= -diag_floor or sh < diag_floor:
        reasons = []
        if float(sharpe) <= -diag_floor:
            reasons.append(
                "sharpe " + format(float(sharpe), ".3f")
                + " <= -" + format(diag_floor, ".2f") + ": FLIP_CANDIDATE"
            )
        else:
            reasons.append(
                "|sharpe| " + format(sh, ".3f") + " in ["
                + format(weak_cut, ".2f") + ", " + format(diag_floor, ".2f") + ")"
            )
        return _out(
            "NEXT_ROUND_DIAGNOSE", *reasons,
            flip_candidate=float(sharpe) <= -diag_floor,
            max_legs=6,
            allowed_axis=["universe", "neutralization", "decay"],
        )

    # --- tier 5 first: a cleared alpha is never demoted by a lesser tier ----
    if float(sharpe) >= promote_sh - 0.05 and fit >= promote_fit:
        return _out(
            "PROMOTE_FULL",
            "sharpe " + format(float(sharpe), ".3f") + " >= "
            + format(promote_sh - 0.05, ".2f") + " and fitness "
            + format(fit, ".3f") + " >= " + format(promote_fit, ".2f"),
            promote_line={"sharpe": promote_sh, "fitness": promote_fit},
        )

    # --- tier 4: near the line ---------------------------------------------
    if fit < 0.45:
        # Real Sharpe with no fitness is a leverage problem, not a repair problem:
        # normalise risk first, do not start cutting the signal.
        return _out(
            "NEXT_ROUND_DIAGNOSE",
            "sharpe " + format(float(sharpe), ".3f")
            + " is above the repair line but fitness " + format(fit, ".3f")
            + " < 0.45 (risk-scaled return too low)",
            max_legs=6,
            allowed_axis=["neutralization", "decay"],
        )
    return _out(
        "NEXT_ROUND_REPAIR",
        "sharpe " + format(float(sharpe), ".3f") + " >= "
        + format(diag_floor, ".2f") + " but below " + format(promote_sh, ".2f"),
        max_rounds=3,
        max_legs=8,
        dedup_corr=0.50,
    )


def evaluate_income_quality(sim: SimResult, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Block low-return / low-turnover zombie alphas before wasting ProdCorr quota.

    Pure function: no I/O, no mutation. Consumes only ``settings.yaml ->
    income_quality_gate`` and the SimResult metrics. Returns a dict with
    ``passed``, ``hard_reasons``, ``warnings``, ``effective_returns`` and
    ``prescription`` (never None on a low-return/zombie hard failure).
    """
    full = cfg if cfg is not None else load_settings()
    g = full.get("income_quality_gate") or {}
    # L5: absolute return / drawdown / turnover cut-offs are scale-free nonsense.
    # A 4%-return, 1.5%-drawdown ballast alpha (Calmar 2.67, Sharpe 2.4) is
    # excellent, and a 25%-return, 11%-drawdown attacker (Calmar 2.27) is too - yet
    # both were killed by min_returns=5% / max_drawdown=10%. Risk normalisation now
    # comes from the Calmar ratio, with only genuine zombie conditions hard-failing.
    min_returns = g.get("min_returns")           # None = disabled (legacy configs)
    min_product = float(g.get("min_margin_tvr_product", 100.0))
    min_tvr_hard = float(g.get("min_turnover_hard", 0.01))
    warn_below = float(g.get("low_turnover_warn_below", 0.05))
    low_tvr_min_returns = float(g.get("low_turnover_min_returns", 0.02))
    max_dd = g.get("max_drawdown")               # None = disabled
    min_ratio = float(g.get("min_ret_dd_ratio", 1.0))
    stale_tvr_max = float(g.get("stale_trade_when_max_tvr", 0.08))

    returns = getattr(sim, "returns", None)
    drawdown = getattr(sim, "drawdown", None)
    turnover = sim.turnover
    margin_bps = sim.margin_bps
    low_margin_product = False  # FIX(68ee2fa): fallback margin*turnover below floor
    if returns is not None:
        try:
            effective = float(returns)
        except (TypeError, ValueError):
            effective = None
    else:
        # Fallback proxy: Returns ~= margin(bp) * turnover(%) / 2000.
        # margin_tvr_product >= 100 <=> Returns >= 0.05.
        effective = None
        if margin_bps is not None and turnover is not None:
            try:
                product = float(margin_bps) * float(turnover) * 100.0
                effective = product / 2000.0 if product > 0 else 0.0
                # KB: margin(bp) * turnover(%) >= 100 <=> Returns >= 5%,
                # so the proxy is product / 2000 (100/2000 = 0.05).
                # FIX(68ee2fa): min_margin_tvr_product must actually gate. Check
                # the raw product directly so a low-product alpha is rejected even
                # when its (rounded) effective proxy happens to clear min_returns.
                low_margin_product = product < min_product
            except (TypeError, ValueError):
                effective = None

    hard: list[str] = []
    warnings: list[str] = []
    zombie = False

    if turnover is not None and float(turnover) < min_tvr_hard:
        hard.append("LOW_TVR_ZOMBIE")
        zombie = True
    elif turnover is not None and float(turnover) < warn_below:
        warnings.append("LOW_TURNOVER_WARN")

    if effective is None:
        # Missing evidence is UNKNOWN, never a fabricated REJECT (§1.1.3).
        # The caller increments missing_count; no hard reason is emitted.
        pass
    elif low_margin_product or (min_returns is not None
                                and effective < float(min_returns)):
        # ``min_returns`` stays supported but OPT-IN: the shipped config no
        # longer sets it, so a low-volatility ballast alpha is judged on Calmar.
        hard.append("LOW_RETURNS")
        zombie = True
    elif (turnover is not None and float(turnover) < warn_below
          and effective < low_tvr_min_returns):
        warnings.append("LOW_TURNOVER_RETURNS_SHORTFALL")

    # L5: the REAL risk gate is Calmar (returns / max drawdown). Only a drawdown
    # configuration that explicitly sets ``max_drawdown`` keeps the absolute cap,
    # and it is applied AFTER the ratio so the reason names the true defect.
    if drawdown is not None:
        try:
            dd = float(drawdown)
            if max_dd is not None and dd > float(max_dd):
                hard.append("HIGH_DRAWDOWN")
            if effective is not None and dd > 0 and effective / dd < min_ratio:
                hard.append("LOW_RET_DD_RATIO")
        except (TypeError, ValueError):
            pass

    expression = str(getattr(sim, "expression", "") or "")
    if ("trade_when" in expression and "-1" in expression
            and turnover is not None and float(turnover) < stale_tvr_max):
        warnings.append("STALE_HOLDING_RISK")

    # No income metrics at all -> the gate has no opinion (legacy/synthetic SimResults).
    evaluable = any(v is not None for v in (returns, turnover, margin_bps, drawdown))
    calmar = None
    try:
        if effective is not None and drawdown is not None and float(drawdown) > 0:
            calmar = float(effective) / max(float(drawdown), 1e-6)
    except (TypeError, ValueError):
        calmar = None
    return {
        "evaluable": evaluable,
        "calmar": calmar,
        "passed": not hard,
        "hard_reasons": hard if evaluable else [],
        "warnings": warnings if evaluable else [],
        "effective_returns": effective,
        "prescription": INCOME_QUALITY_PRESCRIPTION if (zombie and evaluable) else None,
    }
