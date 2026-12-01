"""Task 5: Deterministic Risk Gates, WebDataScope Strict RA Checks, and Rank/Sign Builders."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Iterable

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


def is_dead_or_invalid_alpha(
    sim: SimResult,
    cfg: dict[str, Any] | None = None,
    *,
    pnl_is_cumulative: bool = True,
) -> tuple[bool, str]:
    """Identify low-coverage or trailing flat/dead alphas.

    Checks:
      1. ``raw_error`` present on ``SimResult``.
      2. ``long_count + short_count < min_long_short_count``.
      3. Last ``trailing_zero_pnl_days`` daily PnL increments are all zero (flatline/dead alpha).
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
    """Pack two candidates into an exact-4 Rank/Sign batch with zero wasted slots or duplicate MD5."""
    a = expr_a.strip()
    b = expr_b.strip()
    return [f"rank({a})", f"sign({a})", f"rank({b})", f"sign({b})"]


def build_rank_sign_single_batch(expr_a: str) -> list[str]:
    """Pack an odd trailing candidate into an exact-4 batch without re-running the original expression."""
    a = expr_a.strip()
    return [f"rank({a})", f"sign({a})", f"zscore({a})", f"ts_decay_linear({a}, 5)"]


def build_rank_sign_batch(expr: str, controls: list[str] | None = None) -> list[str]:
    """Build an exact-4 batch containing original, rank, sign, and control expression(s)."""
    cleaned = expr.strip()
    variants = build_rank_sign_variants(cleaned)
    extra = list(controls) if controls is not None else [cleaned, f"zscore({cleaned})"]
    batch = variants + extra
    if len(batch) != 4:
        raise ValueError(
            f"Rank/Sign batch must contain exactly 4 expressions for exact-4 submission, got {len(batch)}"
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


def evaluate_evidence_completeness(
    *,
    checks: list[dict[str, Any]] | None,
    yearly_stats: list[dict[str, Any]] | None,
    self_corr: float | None,
    prod_corr: float | None,
) -> dict[str, Any]:
    """Deterministic `brain-alpha-judge` evidence completeness gate.

    Numeric 0.0 is valid evidence; None, empty yearly PnL rows, or PENDING
    submission checks keep `complete=False` (`NEEDS_EVIDENCE`).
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
