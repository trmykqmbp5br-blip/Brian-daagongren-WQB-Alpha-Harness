"""VF / PC / OS Expected Payout Ranker & Greedy Orthogonal Portfolio Selector.

Recommends ONLY Tier A alphas (ZERO-FAIL + fresh ProdCorr below family_strategy.pc_hard_max);
unverified Tier B alphas are reported separately in `tier_b_pending_pc`.
All pairwise SelfCorr calculations strictly use daily incremental returns (`.diff()`).
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd

from wqb_harness.core.config import load_settings
from wqb_harness.core.corr_policy import (
    is_prod_corr_fresh,
    pc_hard_max as pc_hard_max_cfg_fn,
    pc_ideal_max as pc_ideal_max_fn,
    pc_ttl_hours,
    self_corr_hard_max as self_corr_hard_max_fn,
    self_corr_strict_max as self_corr_strict_max_fn,
)
from wqb_harness.core.gates import (
    compute_value_factor_diversity,
    evaluate_evidence_completeness,
    evaluate_genius_net_impact,
    is_dead_or_invalid_alpha,
)
from wqb_harness.core.local_corr import (
    _dict_to_series,
    compute_local_self_corr_stats,
    compute_portfolio_mean_pairwise_corr,
)
from wqb_harness.core.models import SimResult
from wqb_harness.core.op_compressor import measure_expression_complexity
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.payout_common import (
    extract_fields,
    normalize_margin_bps,
    pyramid_multiplier_for,
    settings_from_dict,
)

logger = logging.getLogger("wqb_harness.payout_ranker")

SINGLE_DATASET_ATOM_IDS = {
    "predictive_starmine",
    "model216",
    "model109",
    "model26",
    "model25",
    "model28",
    "model30",
    "model36",
    "model238",
    "model250",
    "model262",
    "multifactor_return_pred",
}


def _parse_pnl(raw: str | None) -> dict[str, float]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return {str(k): float(v) for k, v in data.items() if v is not None}
    except Exception:
        return {}
    return {}


def _is_single_dataset_atom(
    expr: str,
    ds_str: str,
    field_dataset_map: dict[str, str],
) -> bool:
    """Determine ATOM single-dataset status via datafields_cache lookup with legacy fallback."""
    fields = extract_fields(expr) if expr else set()
    matched_datasets = {field_dataset_map[f] for f in fields if f in field_dataset_map}
    if matched_datasets:
        return len(matched_datasets) == 1
    return ds_str in SINGLE_DATASET_ATOM_IDS


def compute_payout_score(
    *,
    sharpe: float,
    fitness: float,
    margin_bps: float,
    prod_corr: float | None,
    portfolio_delta_sharpe: float,
    is_atom: bool,
    pyramid_mult: float,
    weights: dict[str, float] | None = None,
    pc_ideal_max: float = 0.55,
    pc_hard_max: float = 0.70,
) -> float:
    """Weighted payout score.

    ``pc_ideal_max`` / ``pc_hard_max`` come from ``family_strategy`` (B): the correlation
    weight used to hard-code 0.70/0.30, so editing settings.yaml changed nothing.
    """
    w = weights or {}
    w_sh = float(w.get("sharpe", 0.25))
    w_fit = float(w.get("fitness", 0.20))
    w_mgn = float(w.get("margin", 0.15))
    w_pc = float(w.get("prod_corr", 0.25))
    w_atom = float(w.get("atom", 0.10))
    w_os = float(w.get("os_delta", 0.05))
    sh_term = min(max(sharpe, 0.0), 3.0) / 3.0
    fit_term = min(max(fitness, 0.0), 3.0) / 3.0
    mgn_term = min(max(margin_bps, 0.0), 45.0) / 45.0
    pc_val = 0.65 if prod_corr is None else float(prod_corr)
    ideal = float(pc_ideal_max)
    hard = float(pc_hard_max)
    span = max(1e-6, hard - ideal)
    pc_term = min(1.0, max(0.0, (hard - pc_val) / span))
    atom_term = 1.0 if is_atom else 0.6
    os_term = min(max(portfolio_delta_sharpe, 0.0), 0.20) / 0.20
    raw = (
        w_sh * sh_term
        + w_fit * fit_term
        + w_mgn * mgn_term
        + w_pc * pc_term
        + w_atom * atom_term
        + w_os * os_term
    )
    return round(raw * float(pyramid_mult), 4)


def pairwise_self_corr(
    scored: Sequence[dict[str, Any]],
    *,
    rolling_years: int = 4,
) -> pd.DataFrame:
    """Compute exact pairwise Pearson SelfCorr matrix using daily incremental returns (.diff())."""
    series_map: dict[str, pd.Series] = {}
    for row in scored:
        aid = str(row["alpha_id"])
        pnl = _parse_pnl(row.get("pnl_json"))
        if not pnl:
            continue
        s = _dict_to_series(pnl, is_cumulative=True)
        if not s.empty and len(s) >= 2:
            series_map[aid] = s

    if not series_map:
        return pd.DataFrame()

    df = pd.DataFrame(series_map).sort_index()
    end_date = df.index.max()
    start_date = end_date - pd.DateOffset(years=int(rolling_years))
    window = df.loc[df.index >= start_date]
    if window.empty:
        return pd.DataFrame()
    corr = window.corr(method="pearson").replace([np.inf, -np.inf], np.nan).fillna(0.0)
    return corr


def greedy_orthogonal_select(
    scored: Sequence[dict[str, Any]],
    corr_df: pd.DataFrame,
    *,
    top_n: int = 8,
    max_pair_corr: float = 0.50,
) -> list[dict[str, Any]]:
    """Greedily pick Top-N highest payout_score alphas with |pairwise SelfCorr| <= max_pair_corr.

    BUG-05: conflict is judged on the ABSOLUTE correlation. A -0.95 mirror twin cancels the
    candidate in live PnL just as badly as a +0.95 clone, so it must conflict too.
    """
    ordered = sorted(scored, key=lambda r: float(r.get("payout_score", 0.0)), reverse=True)
    selected: list[dict[str, Any]] = []
    selected_ids: list[str] = []

    for row in ordered:
        if len(selected) >= int(top_n):
            break
        aid = str(row["alpha_id"])
        conflict = False
        if not corr_df.empty and aid in corr_df.index:
            for sid in selected_ids:
                if sid in corr_df.columns:
                    val = float(corr_df.loc[aid, sid])
                    if abs(val) > float(max_pair_corr):
                        conflict = True
                        break
        if conflict:
            continue
        selected.append(row)
        selected_ids.append(aid)

    return selected


def mwis_orthogonal_select(
    scored: Sequence[dict[str, Any]],
    corr_df: pd.DataFrame,
    *,
    top_n: int = 8,
    max_pair_corr: float = 0.50,
    max_exact_candidates: int = 64,
) -> list[dict[str, Any]]:
    """Branch-and-bound Maximum Weight Independent Set (MWIS) orthogonal selector (Post 31816302894487)."""
    ordered = sorted(scored, key=lambda r: float(r.get("payout_score", 0.0)), reverse=True)
    if not ordered or int(top_n) <= 0:
        return []

    greedy_sol = greedy_orthogonal_select(ordered, corr_df, top_n=top_n, max_pair_corr=max_pair_corr)
    n = len(ordered)
    if n <= 1 or corr_df.empty or n > int(max_exact_candidates):
        return greedy_sol

    ids = [str(r["alpha_id"]) for r in ordered]
    id_to_idx = {aid: i for i, aid in enumerate(ids)}
    weights = [max(0.0, float(r.get("payout_score", 0.0))) for r in ordered]
    conflict_mask = [0] * n
    thr = float(max_pair_corr)
    for i, aid_i in enumerate(ids):
        if aid_i not in corr_df.index:
            continue
        for j in range(i + 1, n):
            aid_j = ids[j]
            if aid_j not in corr_df.columns:
                continue
            v_ij = float(corr_df.loc[aid_i, aid_j])
            v_ji = float(corr_df.loc[aid_j, aid_i]) if (aid_j in corr_df.index and aid_i in corr_df.columns) else v_ij
            # BUG-05: absolute value, consistent with local_corr.multichannel_decay_prune.
            if max(abs(v_ij), abs(v_ji)) > thr:
                conflict_mask[i] |= 1 << j
                conflict_mask[j] |= 1 << i

    best_weight = sum(max(0.0, float(r.get("payout_score", 0.0))) for r in greedy_sol)
    best_indices = [id_to_idx[str(r["alpha_id"])] for r in greedy_sol if str(r["alpha_id"]) in id_to_idx]
    cap = int(top_n)

    def _dfs(idx: int, chosen_mask: int, chosen_count: int, cur_weight: float, chosen_list: list[int]) -> None:
        nonlocal best_weight, best_indices
        rem_cap = cap - chosen_count
        if rem_cap == 0 or idx >= n:
            if cur_weight > best_weight + 1e-9:
                best_weight = cur_weight
                best_indices = list(chosen_list)
            return

        optimistic = 0.0
        taken_ub = 0
        for k in range(idx, n):
            if (conflict_mask[k] & chosen_mask) == 0 and weights[k] > 0.0:
                optimistic += weights[k]
                taken_ub += 1
                if taken_ub >= rem_cap:
                    break
        if cur_weight + optimistic <= best_weight + 1e-9:
            return

        if (conflict_mask[idx] & chosen_mask) == 0 and weights[idx] > 0.0:
            chosen_list.append(idx)
            _dfs(idx + 1, chosen_mask | (1 << idx), chosen_count + 1, cur_weight + weights[idx], chosen_list)
            chosen_list.pop()

        _dfs(idx + 1, chosen_mask, chosen_count, cur_weight, chosen_list)

    _dfs(0, 0, 0, 0.0, [])
    return [ordered[i] for i in best_indices]


def _compute_selected_portfolio_health(
    selected: Sequence[dict[str, Any]],
    os_pnls: dict[str, dict[str, float]],
    region: str,
    *,
    rolling_years: int = 4,
) -> dict[str, Any]:
    """Compute ZX39697 portfolio metrics (rho_bar, equal-risk combined Sharpe) & brain-alpha-judge VF diversity."""
    sel_pnls: dict[str, dict[str, float]] = {}
    for r in selected:
        p = _parse_pnl(r.get("pnl_json"))
        if p:
            sel_pnls[str(r["alpha_id"])] = p

    sel_rho = compute_portfolio_mean_pairwise_corr(sel_pnls, rolling_years=rolling_years, pnl_is_cumulative=True)
    os_rho = compute_portfolio_mean_pairwise_corr(os_pnls, rolling_years=rolling_years, pnl_is_cumulative=True)

    # Combined equal-risk daily-return Sharpe of selected candidates
    combined_sharpe: float | None = None
    if sel_pnls:
        norm_cols: dict[str, pd.Series] = {}
        for aid, p in sel_pnls.items():
            s = _dict_to_series(p, is_cumulative=True)
            if len(s) >= 2:
                st = float(s.std(ddof=1))
                if st > 1e-12:
                    norm_cols[aid] = s / st
        if norm_cols:
            comb = pd.DataFrame(norm_cols).sort_index().mean(axis=1).dropna()
            st = float(comb.std(ddof=1)) if len(comb) > 1 else 0.0
            if st > 1e-12:
                combined_sharpe = round(float(np.sqrt(252.0) * comb.mean() / st), 3)

    vf_div = compute_value_factor_diversity(
        [{"region": region, "delay": r.get("delay", 1), "dataset_id": r.get("dataset_id", ""), "is_atom": r.get("is_atom", False)} for r in selected],
        total_pyramid_categories=max(1, len({str(r.get("dataset_id") or "") for r in selected})),
    )
    avg_sh = round(float(np.mean([float(r["sharpe"]) for r in selected])), 3) if selected else 0.0
    return {
        "selected_count": len(selected),
        "avg_single_sharpe": avg_sh,
        "selected_mean_pairwise_corr": sel_rho["mean_pairwise_corr"],
        "combined_equal_risk_sharpe": combined_sharpe,
        "os_count": len(os_pnls),
        "os_mean_pairwise_corr": os_rho["mean_pairwise_corr"],
        "value_factor_diversity": vf_div,
    }


def _format_genius_status(rec: dict[str, Any]) -> str:
    """Compact Genius Net-Impact status cell for the report table (BUG-01)."""
    ni = rec.get("genius_net_impact") or {}
    vetoes = [str(v) for v in (ni.get("vetoes") or [])]
    if ni.get("passed", True) and not vetoes:
        ops = ni.get("effective_operator_count", "?")
        fields = ni.get("effective_field_count", "?")
        return f"PASS(op={ops}/f={fields})"
    codes = ", ".join(sorted({v.split(":", 1)[0].strip() for v in vetoes})) or "FAIL"
    return f"**GENIUS_VETO: {codes}**"


def _format_demote_reason(rec: dict[str, Any]) -> str:
    """Tier B row annotation listing every demotion / genius-veto reason."""
    reasons = [str(x) for x in (rec.get("demote_reasons") or []) if str(x).strip()]
    if not reasons and rec.get("demote_reason"):
        reasons = [str(rec["demote_reason"])]
    if not reasons:
        return "-"
    shown = [r if len(r) <= 80 else r[:77] + "..." for r in reasons]
    return "<br>".join(f"`{r}`" for r in shown)


def _build_report(
    region: str,
    tier_a_count: int,
    tier_b_count: int,
    max_pair_corr: float,
    selected: Sequence[dict[str, Any]],
    corr_df: pd.DataFrame,
    tier_b_pending: Sequence[dict[str, Any]],
    portfolio_health: dict[str, Any] | None = None,
    pc_ceiling: float = 0.70,
) -> str:
    lines: list[str] = [
        f"# {region} Model Payout Ranking & Orthogonal Portfolio",
        "",
        f"- **Tier A (ZERO-FAIL + fresh ProdCorr < {pc_ceiling:.2f})**: `{tier_a_count}`",
        f"- **Tier B (ZERO-FAIL, ProdCorr Pending)**: `{tier_b_count}`",
        f"- **Orthogonal Portfolio Rule**: Tier A only, pairwise daily-increment `SelfCorr <= {max_pair_corr:.2f}`",
        "- **Safety**: All candidates remain `PENDING_REVIEW` (never auto-submitted or auto-blued).",
    ]
    if portfolio_health:
        vf = portfolio_health.get("value_factor_diversity") or {}
        lines.extend(
            [
                f"- **Portfolio Health (ZX39697)**: Selected `{portfolio_health['selected_count']}` | "
                f"Avg Sharpe `S_avg={portfolio_health['avg_single_sharpe']:.2f}` | "
                f"Mean Pairwise Corr `rho_bar={portfolio_health['selected_mean_pairwise_corr']:.4f}` | "
                f"Combined Sharpe=`{portfolio_health['combined_equal_risk_sharpe']}` | "
                f"OS Pool `rho_bar={portfolio_health['os_mean_pairwise_corr']:.4f}` (`N={portfolio_health['os_count']}`)",
                f"- **VF Diversity (`S_A * S_P * S_H`)**: `S_A={vf.get('S_A', 0):.2f}` | "
                f"`S_P={vf.get('S_P', 0):.2f}` | `S_H={vf.get('S_H', 0):.2f}` | "
                f"`score={vf.get('diversity_score', 0):.4f}`",
            ]
        )
    lines.extend(
        [
            "",
            "## 1. Selected Orthogonal Submission Portfolio (Tier A Only)",
            "",
            "| # | Alpha ID | Dataset | Neut | Decay | OP(d/ppa) | Sharpe | Fitness | Tvr% | Margin(bps) | ProdCorr | OS Corr | Payout Score | Genius NI |",
            "| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for idx, r in enumerate(selected, 1):
        op_str = f"{r.get('distinct_ops', '?')}/{r.get('ppa_calls', '?')}"
        os_c_s = f"{r['max_os_corr']:.3f}" if r.get("max_os_corr") is not None else "N/A"
        genius_s = _format_genius_status(r)
        lines.append(
            f"| {idx} | `{r['alpha_id']}` | `{r['dataset_id']}` | {r['neutralization']} | {r['decay']} "
            f"| {op_str} | {r['sharpe']:.2f} | {r['fitness']:.2f} | {r['turnover_pct']:.1f}% | {r['margin_bps']:.1f} "
            f"| **{r['prod_corr']:.4f}** | {os_c_s} | **{r['payout_score']:.4f}** | {genius_s} |"
        )

    if selected and not corr_df.empty:
        ids = [str(r["alpha_id"]) for r in selected if str(r["alpha_id"]) in corr_df.index]
        if ids:
            lines.extend(["", "## 2. Pairwise Daily-Increment SelfCorr Matrix", ""])
            lines.append("| Alpha | " + " | ".join(f"`{i}`" for i in ids) + " |")
            lines.append("| :--- | " + " | ".join(":---:" for _ in ids) + " |")
            for i in ids:
                vals = [f"{float(corr_df.loc[i, j]):.3f}" for j in ids]
                lines.append(f"| `{i}` | " + " | ".join(vals) + " |")

    if tier_b_pending:
        lines.extend(
            [
                "",
                "## 3. Tier B (Pending ProdCorr / Demoted incl. Genius Veto, Top 10)",
                "",
                "| Alpha ID | Dataset | Sharpe | Fitness | Margin(bps) | Demote / Veto Reason |",
                "| :--- | :--- | :---: | :---: | :---: | :--- |",
            ]
        )
        for b in tier_b_pending[:10]:
            lines.append(
                f"| `{b['alpha_id']}` | `{b['dataset_id']}` | {b['sharpe']:.2f} "
                f"| {b['fitness']:.2f} | {b['margin_bps']:.1f} | {_format_demote_reason(b)} |"
            )

    lines.append("")
    return "\n".join(lines)


def rank_payout(
    storage: StorageManager,
    *,
    region: str = "DEU",
    cfg: dict[str, Any] | None = None,
    top_n: int = 8,
    max_pair_corr: float | None = None,
    require_audited: bool = False,
) -> dict[str, Any]:
    """Score Tier A & Tier B candidates; select orthogonal portfolio strictly from Tier A.

    ``max_pair_corr=None`` (default) falls back to ``family_strategy.self_corr_hard_max``
    so the portfolio selector obeys settings.yaml instead of a duplicated literal.
    """
    full_cfg = cfg if cfg is not None else load_settings()
    reg = region.upper()
    weights = (full_cfg.get("payout_ranker") or {}).get("weights")
    # B: read the family_strategy thresholds instead of hard-coded 0.70 / 0.30 so that
    # settings.yaml actually governs behaviour, and so the PC band matches the score.
    pc_hard_cfg = pc_hard_max_cfg_fn(full_cfg)
    pc_ideal_max_cfg = pc_ideal_max_fn(full_cfg)
    # P1-3: the SELF_CORR_VETO threshold is the family_strategy ADMISSION ceiling
    # (self_corr_hard_max, 0.50), never the informational strict line (0.45). Wiring the
    # strict line into the hard veto demoted perfectly admissible candidates sitting
    # between 0.45 and 0.50, and it made ranking disagree with submission.
    self_corr_hard_cfg = self_corr_hard_max_fn(full_cfg)
    self_corr_strict_hint = self_corr_strict_max_fn(full_cfg)  # report/warning only
    if max_pair_corr is None:
        max_pair_corr = self_corr_hard_cfg

    with storage._connect() as conn:
        os_rows = conn.execute("SELECT alpha_id, pnl_json FROM os_alphas_pnl WHERE region = ?", (reg,)).fetchall()
        df_rows = conn.execute(
            "SELECT field_id, dataset_id FROM datafields_cache WHERE region = ?",
            (reg,),
        ).fetchall()
        rows = conn.execute(
            """
            SELECT alpha_id, dataset_id, delay, decay, neutralization,
                   sharpe, fitness, turnover, margin, prod_corr, prod_corr_at,
                   portfolio_delta_sharpe, pnl_json, expression,
                   checks_json, yearly_stats_json, self_corr,
                   long_count, short_count, status, review_json
            FROM alphas_record
            WHERE region = ?
              AND fail_ra_count = 0
              AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE', 'QUICK_PROMOTED', 'REJECTED', 'REJECTED_BY_USER', 'ERROR')
              AND alpha_id IS NOT NULL
              AND (
                  (prod_corr IS NOT NULL)
                  OR (prod_corr IS NULL AND COALESCE(sharpe, 0) >= 1.60)
              )
            """,
            (reg,),
        ).fetchall()

    field_dataset_map: dict[str, str] = {
        str(fid): str(ds_id) for fid, ds_id in df_rows if fid and ds_id
    }

    os_pnls: dict[str, dict[str, float]] = {}
    for aid, pnl_raw in os_rows:
        p = _parse_pnl(pnl_raw)
        if p:
            os_pnls[str(aid)] = p

    tier_a: list[dict[str, Any]] = []
    tier_b: list[dict[str, Any]] = []

    for row in rows:
        (
            aid, ds, delay, decay, neut,
            sh, fit, tvr, mgn, pc, pc_at,
            p_dsh, pnl_raw, expr,
            checks_raw, yearly_raw, stored_sc,
            l_cnt, s_cnt, status_str, review_raw,
        ) = row
        # A2: a ProdCorr from another day is no longer evidence (KB 44790178030487).
        pc_is_fresh = is_prod_corr_fresh(pc, pc_at, full_cfg)
        pc_stale = (pc is not None) and (not pc_is_fresh)
        if pc_stale:
            pc_for_gate: float | None = None
        else:
            pc_for_gate = float(pc) if pc is not None else None
        s_aid = str(aid)
        ds_str = str(ds or "")
        mgn_bps = normalize_margin_bps(mgn)
        pnl = _parse_pnl(pnl_raw)
        os_corr: float | None = None
        if pnl and os_pnls:
            os_corr = float(compute_local_self_corr_stats(pnl, os_pnls, pnl_is_cumulative=True)["max_corr"])

        dly_int = int(delay if delay is not None else 1)
        expr_s = str(expr or "")
        is_atom = _is_single_dataset_atom(expr_s, ds_str, field_dataset_map)
        try:
            cm = measure_expression_complexity(expr_s, delay=dly_int) if expr_s else None
        except Exception:
            cm = None
        try:
            checks_list = json.loads(checks_raw) if checks_raw else []
        except Exception:
            checks_list = []
        try:
            yearly_list = json.loads(yearly_raw) if yearly_raw else []
        except Exception:
            yearly_list = []

        ev = evaluate_evidence_completeness(
            checks=checks_list,
            yearly_stats=yearly_list,
            self_corr=stored_sc if stored_sc is not None else (os_corr if os_pnls else None),
            prod_corr=pc,
            # A NULL margin means the platform never reported one: the Genius fee-cushion
            # check (and therefore the payout case) is unproven, not merely zero.
            margin_bps=(normalize_margin_bps(mgn) if mgn is not None else None),
        )
        sim_chk = SimResult(
            alpha_id=s_aid,
            expression=expr_s,
            settings=settings_from_dict({"region": reg, "delay": dly_int, "neutralization": str(neut or "INDUSTRY")}),
            sharpe=float(sh or 0.0),
            fitness=float(fit or 0.0),
            margin_bps=mgn_bps,
            long_count=int(l_cnt) if l_cnt is not None else None,
            short_count=int(s_cnt) if s_cnt is not None else None,
            pnl_series=pnl or None,
        )
        is_dead, dead_reason = is_dead_or_invalid_alpha(sim_chk, full_cfg)

        has_pending_or_fail_chk = any(
            isinstance(c, dict) and str(c.get("result") or "").upper() in {"PENDING", "FAIL"}
            for c in (checks_list or [])
        )
        inv_failed = str(ev.get("investability_result") or "").upper() == "FAIL"

        genius_ni = evaluate_genius_net_impact(
            expr_s,
            delay=dly_int,
            margin_bps=mgn_bps if mgn is not None else None,
            turnover=float(tvr) if tvr is not None else None,
            prod_corr=pc_for_gate,
            self_corr=float(stored_sc) if stored_sc is not None else os_corr,
            pc_hard_max=pc_hard_cfg,
            self_corr_hard_max=self_corr_hard_cfg,
            # V5: region-specific fee floor. The ranker knows the market; it does not
            # know the submission channel, so it asks for the RA floor (the strict
            # one) and the PPA tag hint stays advisory at the confirm desk.
            region=reg,
            channel="RA",
            cfg=full_cfg,
        )
        # BUG-01: the Genius Net-Impact gate must actually VETO, not just be recorded.
        genius_vetoes = (
            [f"GENIUS_VETO: {v}" for v in (genius_ni.get("vetoes") or [])]
            if not genius_ni.get("passed", True)
            else []
        )

        demote_reasons: list[str] = []
        if is_dead:
            demote_reasons.append(dead_reason)
        elif has_pending_or_fail_chk:
            demote_reasons.append("pending_or_failed_platform_checks")
        elif inv_failed:
            demote_reasons.append("investability_constrained_fail")
        elif "margin" in (ev.get("missing") or []):
            # A candidate with no platform-reported margin cannot be checked against the
            # Genius fee cushion, so it is unproven - never Tier-A material.
            demote_reasons.append("missing_margin_evidence")
        elif pc_stale:
            # A2: the stored ProdCorr predates the window we are willing to trust.
            demote_reasons.append(f"stale_prod_corr:{pc_at}")
        elif require_audited and (str(status_str or "") != "PENDING_REVIEW" or not review_raw or not ev["complete"]):
            demote_reasons.append("unaudited_or_incomplete_evidence")
        if genius_vetoes:
            demote_reasons.extend(genius_vetoes)
        demote_reason = "; ".join(demote_reasons)

        # The strict line is a HINT, not a gate: report it so the operator can see the
        # candidate is inside the advisory band, but never demote on it alone.
        warnings: list[str] = []
        self_corr_seen = float(stored_sc) if stored_sc is not None else os_corr
        if (
            self_corr_seen is not None
            and self_corr_hard_cfg > self_corr_strict_hint
            and self_corr_strict_hint <= float(self_corr_seen) < self_corr_hard_cfg
        ):
            warnings.append(
                f"self_corr_in_strict_band:{float(self_corr_seen):.4f}"
                f" (advisory {self_corr_strict_hint:.2f}, hard {self_corr_hard_cfg:.2f})"
            )

        pyr = pyramid_multiplier_for(reg, full_cfg, delay=dly_int)
        score = compute_payout_score(
            sharpe=float(sh or 0.0),
            fitness=float(fit or 0.0),
            margin_bps=mgn_bps,
            prod_corr=pc_for_gate,
            portfolio_delta_sharpe=float(p_dsh or 0.0),
            is_atom=is_atom,
            pyramid_mult=pyr,
            weights=weights,
            pc_ideal_max=pc_ideal_max_cfg,
            pc_hard_max=pc_hard_cfg,
        )
        tier_ok = bool(pc_is_fresh) and (not demote_reasons)
        rec = {
            "alpha_id": s_aid,
            "dataset_id": ds_str,
            "delay": dly_int,
            "decay": int(decay or 0),
            "neutralization": str(neut or "INDUSTRY"),
            "sharpe": round(float(sh or 0.0), 3),
            "fitness": round(float(fit or 0.0), 3),
            "turnover_pct": round(float(tvr or 0.0) * 100.0, 2),
            "margin_bps": round(mgn_bps, 2),
            "prod_corr": round(float(pc), 4) if pc is not None else None,
            "portfolio_delta_sharpe": round(float(p_dsh or 0.0), 4),
            "max_os_corr": round(os_corr, 4) if os_corr is not None else None,
            "is_atom": is_atom,
            "distinct_ops": cm.genius_distinct_ops if cm else None,
            "ppa_calls": cm.ppa_calls if cm else None,
            "ppa_eligible": cm.ppa_eligible if cm else False,
            "evidence_status": ev["status"],
            "os_pool_empty": not bool(os_pnls),
            "investability_result": ev["investability_result"],
            "investability_sharpe": ev["investability_sharpe"],
            "demote_reason": demote_reason,
            "demote_reasons": list(demote_reasons),
            "warnings": list(warnings),
            "payout_score": score,
            "genius_net_impact": genius_ni,
            "genius_vetoes": list(genius_vetoes),
            "pnl_json": pnl_raw,
            "expression": expr_s,
            "tier": "A" if tier_ok else "B",
        }
        if tier_ok:
            tier_a.append(rec)
        else:
            tier_b.append(rec)

    tier_a.sort(key=lambda r: r["payout_score"], reverse=True)
    tier_b.sort(key=lambda r: r["sharpe"], reverse=True)
    scored = tier_a + tier_b

    corr_a = pairwise_self_corr(tier_a, rolling_years=4)
    # Strictly Tier A only for submission recommendations!
    selector_mode = str((full_cfg.get("payout_ranker") or {}).get("selector", "mwis")).lower()
    if selector_mode == "mwis":
        selected = mwis_orthogonal_select(tier_a, corr_a, top_n=top_n, max_pair_corr=max_pair_corr)
    else:
        selected = greedy_orthogonal_select(tier_a, corr_a, top_n=top_n, max_pair_corr=max_pair_corr)
    health = _compute_selected_portfolio_health(selected, os_pnls, reg, rolling_years=4)

    report = _build_report(
        reg, len(tier_a), len(tier_b), max_pair_corr, selected, corr_a, tier_b,
        portfolio_health=health, pc_ceiling=pc_hard_cfg,
    )
    return {
        "region": reg,
        "tier_a_count": len(tier_a),
        "tier_b_count": len(tier_b),
        "scored": scored,
        "selected": selected,
        "tier_b_pending_pc": tier_b,
        "pairwise_corr": corr_a,
        "portfolio_health": health,
        "report": report,
    }


def rank_payout_to_file(
    storage: StorageManager,
    *,
    region: str = "DEU",
    cfg: dict[str, Any] | None = None,
    max_pair_corr: float = 0.50,
    top_n: int = 8,
    require_audited: bool = False,
    write_report: str | Path | None = None,
) -> dict[str, Any]:
    res = rank_payout(
        storage,
        region=region,
        cfg=cfg,
        top_n=top_n,
        max_pair_corr=max_pair_corr,
        require_audited=require_audited,
    )
    print(res["report"])
    if write_report:
        p = Path(write_report)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(res["report"], encoding="utf-8")
    return res
