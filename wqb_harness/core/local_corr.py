"""Task 4: Local Vectorized SelfCorr and GM Multi-Channel Decay Correlation Pruning.

PnL Format Convention (confirmed from legacy ``ace_lib.py``):
  - WQB ``/alphas/{id}/recordsets/pnl`` returns **cumulative** PnL.
  - ``compute_local_self_corr`` defaults to ``pnl_is_cumulative=True`` and applies ``.diff()``
    to convert cumulative PnL to daily incremental returns before Pearson correlation.
  - Rolling window cutoffs are anchored to the candidate's latest trading date (not wall-clock
    ``datetime.now()``) so historical evaluations and unit tests remain deterministic.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimResult

_CHANNEL_ATTR_MAP: dict[str, str] = {
    "sharpe": "sharpe",
    "fitness": "fitness",
    "margin": "margin_bps",
    "margin_bps": "margin_bps",
}


def _dict_to_series(pnl_dict: dict[str, float], *, is_cumulative: bool) -> pd.Series:
    if not pnl_dict:
        return pd.Series(dtype="float64")
    s = pd.Series(pnl_dict, dtype="float64")
    s.index = pd.to_datetime(s.index)
    s = s.sort_index()
    if is_cumulative:
        s = s.diff().dropna()
    return s


def compute_local_self_corr_stats(
    candidate_pnl: dict[str, float],
    os_pnls: dict[str, dict[str, float]],
    rolling_years: int = 4,
    *,
    pnl_is_cumulative: bool = True,
) -> dict[str, Any]:
    """Compute signed max and min Pearson SelfCorr across OS active alphas.

    Returns a dict with ``max_corr``, ``max_alpha_id``, ``min_corr``, ``min_alpha_id`` so callers
    can enforce signed ``max_corr`` gating while optionally raising ``MIRROR_WARNING`` when
    ``min_corr <= -0.75``.
    """
    empty = {"max_corr": 0.0, "max_alpha_id": None, "min_corr": 0.0, "min_alpha_id": None}
    if not candidate_pnl or not os_pnls:
        return empty

    cand_series = _dict_to_series(candidate_pnl, is_cumulative=pnl_is_cumulative)
    if cand_series.empty or len(cand_series) < 2:
        return empty

    end_date = cand_series.index.max()
    start_date = end_date - pd.DateOffset(years=int(rolling_years))
    cand_window = cand_series.loc[cand_series.index >= start_date]
    if len(cand_window) < 2 or float(cand_window.std(ddof=1)) == 0.0:
        return empty

    os_series_map: dict[str, pd.Series] = {}
    for alpha_id, pnl_dict in os_pnls.items():
        s = _dict_to_series(pnl_dict, is_cumulative=pnl_is_cumulative)
        if not s.empty:
            os_series_map[alpha_id] = s

    if not os_series_map:
        return empty

    os_df = pd.DataFrame(os_series_map).sort_index()
    os_window = os_df.loc[(os_df.index >= start_date) & (os_df.index <= end_date)]

    # Align on overlapping dates and compute vectorized Pearson correlation
    aligned_os, aligned_cand = os_window.align(cand_window, join="inner", axis=0)
    if aligned_os.empty or len(aligned_cand) < 2:
        return empty

    corrs = aligned_os.corrwith(aligned_cand).replace([np.inf, -np.inf], np.nan).dropna()
    if corrs.empty:
        return empty

    max_id = str(corrs.idxmax())
    min_id = str(corrs.idxmin())
    return {
        "max_corr": float(corrs.loc[max_id]),
        "max_alpha_id": max_id,
        "min_corr": float(corrs.loc[min_id]),
        "min_alpha_id": min_id,
    }


def compute_local_self_corr(
    candidate_pnl: dict[str, float],
    os_pnls: dict[str, dict[str, float]],
    rolling_years: int = 4,
    *,
    pnl_is_cumulative: bool = True,
) -> tuple[float, str | None]:
    """Compute vectorized maximum signed Pearson SelfCorr between candidate and OS active alphas."""
    stats = compute_local_self_corr_stats(
        candidate_pnl,
        os_pnls,
        rolling_years=rolling_years,
        pnl_is_cumulative=pnl_is_cumulative,
    )
    return float(stats["max_corr"]), stats["max_alpha_id"]


def compute_portfolio_marginal_sharpe(
    candidate_pnl: dict[str, float],
    os_pnls: dict[str, dict[str, float]],
    rolling_years: int = 4,
    *,
    pnl_is_cumulative: bool = True,
) -> dict[str, float | int | None]:
    """Compute marginal portfolio Sharpe uplift (`Compare`) of adding candidate to active OS alphas.

    Each alpha's daily incremental return series is standardized to unit volatility over the
    overlapping window (equal-risk allocation) so book-size differences do not distort the combine.
    """
    empty: dict[str, float | int | None] = {
        "os_count": 0,
        "base_portfolio_sharpe": None,
        "combined_portfolio_sharpe": None,
        "delta_portfolio_sharpe": None,
    }
    if not candidate_pnl or not os_pnls:
        return empty

    cand_s = _dict_to_series(candidate_pnl, is_cumulative=pnl_is_cumulative)
    if len(cand_s) < 10:
        return empty

    end_date = cand_s.index.max()
    start_date = end_date - pd.DateOffset(years=int(rolling_years))
    cand_win = cand_s.loc[cand_s.index >= start_date]
    cand_std = float(cand_win.std(ddof=1))
    if len(cand_win) < 10 or cand_std <= 1e-12 or np.isnan(cand_std):
        return empty

    os_norm_cols: dict[str, pd.Series] = {}
    for aid, pdict in os_pnls.items():
        s = _dict_to_series(pdict, is_cumulative=pnl_is_cumulative)
        w = s.loc[(s.index >= start_date) & (s.index <= end_date)]
        if len(w) >= 10:
            st = float(w.std(ddof=1))
            if st > 1e-12 and not np.isnan(st):
                os_norm_cols[aid] = w / st

    if not os_norm_cols:
        return empty

    os_df = pd.DataFrame(os_norm_cols).sort_index()
    common_idx = os_df.index.intersection(cand_win.index)
    if len(common_idx) < 10:
        return empty

    os_aligned = os_df.loc[common_idx]
    base_ret = os_aligned.mean(axis=1).dropna()
    if len(base_ret) < 10 or float(base_ret.std(ddof=1)) <= 1e-12:
        return empty

    cand_norm = (cand_win.loc[common_idx] / cand_std).reindex(base_ret.index).fillna(0.0)
    n_os = len(os_norm_cols)
    combined_ret = (base_ret * n_os + cand_norm) / (n_os + 1)

    base_sh = float(np.sqrt(252.0) * base_ret.mean() / base_ret.std(ddof=1))
    comb_sh = float(np.sqrt(252.0) * combined_ret.mean() / combined_ret.std(ddof=1))
    return {
        "os_count": n_os,
        "base_portfolio_sharpe": round(base_sh, 4),
        "combined_portfolio_sharpe": round(comb_sh, 4),
        "delta_portfolio_sharpe": round(comb_sh - base_sh, 4),
    }


def compute_portfolio_mean_pairwise_corr(
    pnls_by_id: dict[str, dict[str, float]],
    rolling_years: int = 4,
    *,
    pnl_is_cumulative: bool = True,
) -> dict[str, Any]:
    """Compute signed mean pairwise daily-return correlation (ZX39697 rho_bar).

    ZX39697 Post #1/#3 formula:
      Sharpe_portfolio ≈ S_bar / sqrt(1/N + (N-1)/N * rho_bar)
    Notice `rho_bar` keeps signs (negative pairs help reduce denominator).
    """
    empty: dict[str, Any] = {
        "count": 0,
        "pair_count": 0,
        "mean_pairwise_corr": 0.0,
        "max_pair_corr": 0.0,
        "min_pair_corr": 0.0,
    }
    if not pnls_by_id or len(pnls_by_id) < 2:
        return {**empty, "count": len(pnls_by_id or {})}

    series_map: dict[str, pd.Series] = {}
    for aid, pdict in pnls_by_id.items():
        s = _dict_to_series(pdict, is_cumulative=pnl_is_cumulative)
        if not s.empty and len(s) >= 2:
            series_map[str(aid)] = s
    if len(series_map) < 2:
        return {**empty, "count": len(series_map)}

    df = pd.DataFrame(series_map).sort_index()
    end_date = df.index.max()
    start_date = end_date - pd.DateOffset(years=int(rolling_years))
    win = df.loc[df.index >= start_date]
    if win.empty or len(win) < 2:
        return {**empty, "count": len(series_map)}

    corr_mat = win.corr(method="pearson").replace([np.inf, -np.inf], np.nan)
    vals: list[float] = []
    cols = list(corr_mat.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            v = corr_mat.iloc[i, j]
            if pd.notna(v):
                vals.append(float(v))
    if not vals:
        return {**empty, "count": len(cols)}

    return {
        "count": len(cols),
        "pair_count": len(vals),
        "mean_pairwise_corr": round(float(np.mean(vals)), 4),
        "max_pair_corr": round(float(np.max(vals)), 4),
        "min_pair_corr": round(float(np.min(vals)), 4),
    }


def evaluate_portfolio_candidate_impact(
    candidate_pnl: dict[str, float],
    existing_pnls: dict[str, dict[str, float]],
    *,
    candidate_id: str = "__candidate__",
    rolling_years: int = 4,
    pnl_is_cumulative: bool = True,
) -> dict[str, Any]:
    """Measure how adding one candidate alters rho_bar and equal-risk portfolio Sharpe."""
    sc_stats = compute_local_self_corr_stats(
        candidate_pnl, existing_pnls, rolling_years=rolling_years, pnl_is_cumulative=pnl_is_cumulative
    )
    marg = compute_portfolio_marginal_sharpe(
        candidate_pnl, existing_pnls, rolling_years=rolling_years, pnl_is_cumulative=pnl_is_cumulative
    )
    before_rho = compute_portfolio_mean_pairwise_corr(
        existing_pnls, rolling_years=rolling_years, pnl_is_cumulative=pnl_is_cumulative
    )
    merged = dict(existing_pnls)
    if candidate_pnl:
        merged[candidate_id] = candidate_pnl
    after_rho = compute_portfolio_mean_pairwise_corr(
        merged, rolling_years=rolling_years, pnl_is_cumulative=pnl_is_cumulative
    )
    return {
        "max_corr": sc_stats["max_corr"],
        "max_corr_alpha_id": sc_stats["max_alpha_id"],
        "min_corr": sc_stats["min_corr"],
        "mean_corr_before": before_rho["mean_pairwise_corr"],
        "mean_corr_after": after_rho["mean_pairwise_corr"],
        "delta_mean_corr": round(after_rho["mean_pairwise_corr"] - before_rho["mean_pairwise_corr"], 4),
        "base_portfolio_sharpe": marg["base_portfolio_sharpe"],
        "combined_portfolio_sharpe": marg["combined_portfolio_sharpe"],
        "delta_portfolio_sharpe": marg["delta_portfolio_sharpe"],
    }


def build_pnl_matrix(
    candidates: list[SimResult],
    *,
    pnl_is_cumulative: bool = True,
) -> pd.DataFrame:
    """Build a date-indexed daily-return DataFrame (columns = alpha_id) from SimResult objects."""
    series_map: dict[str, pd.Series] = {}
    for cand in candidates:
        if cand.alpha_id and cand.pnl_series:
            series_map[cand.alpha_id] = _dict_to_series(cand.pnl_series, is_cumulative=pnl_is_cumulative)
    if not series_map:
        return pd.DataFrame()
    return pd.DataFrame(series_map).sort_index()


def _resolve_decay_threshold(target_rank: int, rules: list[dict[str, Any]]) -> float:
    sorted_rules = sorted(rules, key=lambda r: int(r["max_rank"]))
    for rule in sorted_rules:
        if target_rank <= int(rule["max_rank"]):
            return float(rule["max_corr"])
    return float(sorted_rules[-1]["max_corr"]) if sorted_rules else 0.75


def _get_channel_metric(candidate: SimResult, channel: str) -> float:
    attr = _CHANNEL_ATTR_MAP.get(channel.lower(), channel)
    val = getattr(candidate, attr, None)
    if val is None:
        return float("-inf")
    return float(val)


def multichannel_decay_prune(
    candidates: list[SimResult],
    pnl_matrix: pd.DataFrame,
    config: dict[str, Any] | None = None,
    *,
    pnl_is_cumulative: bool = False,
) -> list[SimResult]:
    """Perform GM multi-channel correlation pruning with rank-decaying correlation thresholds.

    Ranks candidates independently across ``channels`` (default ``["sharpe", "fitness", "margin"]``).
    Within each channel:
      - Rank 1 enters unconditionally.
      - Candidate at slot ``k = len(selected) + 1`` enters only if its max correlation against
        all currently selected alphas in that channel is strictly ``< threshold(k)``
        (e.g., ``0.85`` for rank <= 5, ``0.80`` for 5 < rank <= 10, ``0.75`` for rank > 10).
    Returns the union of selected ``SimResult`` objects across all channels, keyed by ``alpha_id``.
    """
    if not candidates:
        return []

    full_cfg = config if config is not None else load_settings()
    corr_cfg = full_cfg.get("correlation", full_cfg)

    channels: list[str] = list(corr_cfg.get("pruning_channels", ["sharpe", "fitness", "margin"]))
    decay_rules: list[dict[str, Any]] = list(
        corr_cfg.get(
            "pruning_decay_thresholds",
            [
                {"max_rank": 5, "max_corr": 0.85},
                {"max_rank": 10, "max_corr": 0.80},
                {"max_rank": 999999, "max_corr": 0.75},
            ],
        )
    )

    returns_df = pnl_matrix.diff().dropna(how="all") if pnl_is_cumulative else pnl_matrix
    corr_matrix = returns_df.corr() if not returns_df.empty else pd.DataFrame()

    cand_by_id: dict[str, SimResult] = {c.alpha_id: c for c in candidates if c.alpha_id}
    valid_candidates = [c for c in candidates if c.alpha_id]

    union_selected_ids: set[str] = set()

    for channel in channels:
        ranked = sorted(
            valid_candidates,
            key=lambda c: (-_get_channel_metric(c, channel), str(c.alpha_id)),
        )
        selected_ids: list[str] = []

        for cand in ranked:
            aid = str(cand.alpha_id)
            if not selected_ids:
                selected_ids.append(aid)
                continue

            target_rank = len(selected_ids) + 1
            threshold = _resolve_decay_threshold(target_rank, decay_rules)

            if aid in corr_matrix.columns:
                existing_cols = [sid for sid in selected_ids if sid in corr_matrix.index]
                if existing_cols:
                    corrs = corr_matrix.loc[existing_cols, aid].dropna()
                    # Use abs(corr) to prevent mirrored (+/-) twins from entering the pool together
                    max_corr = float(corrs.abs().max()) if not corrs.empty else 0.0
                else:
                    max_corr = 0.0
            else:
                max_corr = 0.0

            if max_corr < threshold:
                selected_ids.append(aid)

        union_selected_ids.update(selected_ids)

    # Preserve input ordering for deterministic output
    seen: set[str] = set()
    pruned: list[SimResult] = []
    for cand in candidates:
        if cand.alpha_id and cand.alpha_id in union_selected_ids and cand.alpha_id not in seen:
            seen.add(cand.alpha_id)
            pruned.append(cand_by_id[cand.alpha_id])
    return pruned


def evaluate_local_corr_dual_mode(
    candidate_pnl: dict[str, float],
    regular_os_pnls: dict[str, dict[str, float]],
    ppa_os_pnls: dict[str, dict[str, float]] | None = None,
    *,
    mode: str = "SELF_ONLY",
    max_self_corr: float = 0.70,
    max_ppac_corr: float = 0.50,
    rolling_years: int = 4,
    pnl_is_cumulative: bool = True,
) -> dict[str, Any]:
    """Evaluate local SelfCorr and optional PowerPool (PPAC) correlation (Posts 31343962309143 / 36947868698519)."""
    mode_u = str(mode or "SELF_ONLY").strip().upper()
    sc_stats = compute_local_self_corr_stats(
        candidate_pnl,
        regular_os_pnls,
        rolling_years=rolling_years,
        pnl_is_cumulative=pnl_is_cumulative,
    )
    sc_val = float(sc_stats["max_corr"])
    reasons: list[str] = []
    if sc_val > float(max_self_corr):
        reasons.append(f"SelfCorr {sc_val:.4f} > {max_self_corr:.2f} (vs {sc_stats['max_alpha_id']})")

    ppac_val: float | None = None
    ppac_aid: str | None = None
    if mode_u == "PPA_AND_SELF" and ppa_os_pnls:
        ppac_stats = compute_local_self_corr_stats(
            candidate_pnl,
            ppa_os_pnls,
            rolling_years=rolling_years,
            pnl_is_cumulative=pnl_is_cumulative,
        )
        ppac_val = float(ppac_stats["max_corr"])
        ppac_aid = ppac_stats["max_alpha_id"]
        if ppac_val > float(max_ppac_corr):
            reasons.append(f"PPAC {ppac_val:.4f} > {max_ppac_corr:.2f} (vs {ppac_aid})")

    return {
        "passed": len(reasons) == 0,
        "mode": mode_u,
        "self_corr": sc_val,
        "self_corr_alpha_id": sc_stats["max_alpha_id"],
        "ppac_corr": ppac_val,
        "ppac_alpha_id": ppac_aid,
        "reasons": reasons,
    }


# --- Gap 4: same-batch |corr| cluster -> one representative per component ------
def cluster_same_batch(pnls: dict[str, dict[str, float]], *, threshold: float = 0.90) -> list[str]:
    """Return representative alpha ids: union-find over |corr| >= threshold.

    Inputs are cumulative PnL dicts; daily diffs and a 4-year common window are used.
    Fail-closed: each cluster keeps its lexicographically smallest id as representative.
    """
    if not pnls:
        return []
    series = {aid: _dict_to_series(p, is_cumulative=True) for aid, p in pnls.items() if p}
    ids = sorted(series)
    if len(ids) <= 1:
        return ids
    mat = pd.DataFrame(series).sort_index().tail(4 * 252)
    corr = mat.corr(min_periods=30).abs()
    parent = {i: i for i in ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            v = corr.loc[a, b] if a in corr.index and b in corr.columns else None
            if v is not None and pd.notna(v) and float(v) >= float(threshold):
                union(a, b)
    reps: dict[str, str] = {}
    for aid in ids:
        root = find(aid)
        if root not in reps or aid < reps[root]:
            reps[root] = aid
    return sorted(reps.values())
