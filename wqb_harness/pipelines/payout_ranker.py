"""VF / PC / OS Expected Payout Ranker & Greedy Orthogonal Portfolio Selector.

Recommends ONLY Tier A alphas (ZERO-FAIL + officially verified ProdCorr < 0.70);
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
from wqb_harness.core.local_corr import _dict_to_series, compute_local_self_corr_stats
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.payout_common import (
    extract_fields,
    normalize_margin_bps,
    pyramid_multiplier_for,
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
) -> float:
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
    pc_term = max(0.0, (0.70 - pc_val) / 0.30)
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
    max_pair_corr: float = 0.55,
) -> list[dict[str, Any]]:
    """Greedily pick Top-N highest payout_score alphas with pairwise SelfCorr <= max_pair_corr."""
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
                    if val > float(max_pair_corr):
                        conflict = True
                        break
        if conflict:
            continue
        selected.append(row)
        selected_ids.append(aid)

    return selected


def _build_report(
    region: str,
    tier_a_count: int,
    tier_b_count: int,
    max_pair_corr: float,
    selected: Sequence[dict[str, Any]],
    corr_df: pd.DataFrame,
    tier_b_pending: Sequence[dict[str, Any]],
) -> str:
    lines: list[str] = [
        f"# {region} Model Payout Ranking & Orthogonal Portfolio",
        "",
        f"- **Tier A (ZERO-FAIL + Verified ProdCorr < 0.70)**: `{tier_a_count}`",
        f"- **Tier B (ZERO-FAIL, ProdCorr Pending)**: `{tier_b_count}`",
        f"- **Orthogonal Portfolio Rule**: Tier A only, pairwise daily-increment `SelfCorr <= {max_pair_corr:.2f}`",
        "- **Safety**: All candidates remain `PENDING_REVIEW` (never auto-submitted or auto-blued).",
        "",
        "## 1. Selected Orthogonal Submission Portfolio (Tier A Only)",
        "",
        "| # | Alpha ID | Dataset | Neut | Decay | Sharpe | Fitness | Tvr% | Margin(bps) | ProdCorr | OS Corr | Payout Score |",
        "| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for idx, r in enumerate(selected, 1):
        lines.append(
            f"| {idx} | `{r['alpha_id']}` | `{r['dataset_id']}` | {r['neutralization']} | {r['decay']} "
            f"| {r['sharpe']:.2f} | {r['fitness']:.2f} | {r['turnover_pct']:.1f}% | {r['margin_bps']:.1f} "
            f"| **{r['prod_corr']:.4f}** | {r['max_os_corr']:.3f} | **{r['payout_score']:.4f}** |"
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
                "## 3. Tier B Pending ProdCorr Verification (Top 10)",
                "",
                "| Alpha ID | Dataset | Sharpe | Fitness | Margin(bps) |",
                "| :--- | :--- | :---: | :---: | :---: |",
            ]
        )
        for b in tier_b_pending[:10]:
            lines.append(
                f"| `{b['alpha_id']}` | `{b['dataset_id']}` | {b['sharpe']:.2f} "
                f"| {b['fitness']:.2f} | {b['margin_bps']:.1f} |"
            )

    lines.append("")
    return "\n".join(lines)


def rank_payout(
    storage: StorageManager,
    *,
    region: str = "DEU",
    cfg: dict[str, Any] | None = None,
    top_n: int = 8,
    max_pair_corr: float = 0.55,
) -> dict[str, Any]:
    """Score Tier A & Tier B candidates; select orthogonal portfolio strictly from Tier A."""
    full_cfg = cfg if cfg is not None else load_settings()
    reg = region.upper()
    weights = (full_cfg.get("payout_ranker") or {}).get("weights")

    with storage._connect() as conn:
        os_rows = conn.execute("SELECT alpha_id, pnl_json FROM os_alphas_pnl").fetchall()
        df_rows = conn.execute(
            "SELECT field_id, dataset_id FROM datafields_cache WHERE region = ?",
            (reg,),
        ).fetchall()
        rows = conn.execute(
            """
            SELECT alpha_id, dataset_id, delay, decay, neutralization,
                   sharpe, fitness, turnover, margin, prod_corr,
                   portfolio_delta_sharpe, pnl_json, expression
            FROM alphas_record
            WHERE region = ?
              AND fail_ra_count = 0
              AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')
              AND alpha_id IS NOT NULL
              AND (
                  (prod_corr IS NOT NULL AND prod_corr < 0.70)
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
            sh, fit, tvr, mgn, pc,
            p_dsh, pnl_raw, expr,
        ) = row
        s_aid = str(aid)
        ds_str = str(ds or "")
        mgn_bps = normalize_margin_bps(mgn)
        pnl = _parse_pnl(pnl_raw)
        os_corr = 0.0
        if pnl and os_pnls:
            os_corr = float(compute_local_self_corr_stats(pnl, os_pnls, pnl_is_cumulative=True)["max_corr"])

        is_atom = _is_single_dataset_atom(str(expr or ""), ds_str, field_dataset_map)
        dly_int = int(delay if delay is not None else 1)
        pyr = pyramid_multiplier_for(reg, full_cfg, delay=dly_int)
        score = compute_payout_score(
            sharpe=float(sh or 0.0),
            fitness=float(fit or 0.0),
            margin_bps=mgn_bps,
            prod_corr=float(pc) if pc is not None else None,
            portfolio_delta_sharpe=float(p_dsh or 0.0),
            is_atom=is_atom,
            pyramid_mult=pyr,
            weights=weights,
        )
        rec = {
            "alpha_id": s_aid,
            "dataset_id": ds_str,
            "delay": int(delay if delay is not None else 1),
            "decay": int(decay or 0),
            "neutralization": str(neut or "INDUSTRY"),
            "sharpe": round(float(sh or 0.0), 3),
            "fitness": round(float(fit or 0.0), 3),
            "turnover_pct": round(float(tvr or 0.0) * 100.0, 2),
            "margin_bps": round(mgn_bps, 2),
            "prod_corr": round(float(pc), 4) if pc is not None else None,
            "portfolio_delta_sharpe": round(float(p_dsh or 0.0), 4),
            "max_os_corr": round(os_corr, 4),
            "is_atom": is_atom,
            "payout_score": score,
            "pnl_json": pnl_raw,
            "expression": str(expr or ""),
            "tier": "A" if pc is not None else "B",
        }
        if pc is not None:
            tier_a.append(rec)
        else:
            tier_b.append(rec)

    tier_a.sort(key=lambda r: r["payout_score"], reverse=True)
    tier_b.sort(key=lambda r: r["sharpe"], reverse=True)
    scored = tier_a + tier_b

    corr_a = pairwise_self_corr(tier_a, rolling_years=4)
    # Strictly Tier A only for submission recommendations!
    selected = greedy_orthogonal_select(tier_a, corr_a, top_n=top_n, max_pair_corr=max_pair_corr)

    report = _build_report(reg, len(tier_a), len(tier_b), max_pair_corr, selected, corr_a, tier_b)
    return {
        "region": reg,
        "tier_a_count": len(tier_a),
        "tier_b_count": len(tier_b),
        "scored": scored,
        "selected": selected,
        "tier_b_pending_pc": tier_b,
        "pairwise_corr": corr_a,
        "report": report,
    }


def rank_payout_to_file(
    storage: StorageManager,
    *,
    region: str = "DEU",
    cfg: dict[str, Any] | None = None,
    max_pair_corr: float = 0.55,
    top_n: int = 8,
    write_report: str | Path | None = None,
) -> dict[str, Any]:
    res = rank_payout(
        storage,
        region=region,
        cfg=cfg,
        top_n=top_n,
        max_pair_corr=max_pair_corr,
    )
    print(res["report"])
    if write_report:
        p = Path(write_report)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(res["report"], encoding="utf-8")
    return res
