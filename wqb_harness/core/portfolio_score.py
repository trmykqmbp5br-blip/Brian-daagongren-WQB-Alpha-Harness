"""T05: single portfolio-value metric (portfolio_score) based on Delta Sharpe.

Baseline OS book is computed once; each candidate is scored in O(T).

Step 0 downgrade (semantic only, no API/behavior change): this module is NO LONGER
an admission gate.  It is kept intact and is now used solely as an auxiliary
sort column ``rank_score`` in ``alpha-index.tsv``.  Hard admission belongs to
the non-compensatory gates in ``core/gates.py`` and to the manual confirmation
desk; never treat a positive ``score`` here as a pass.  See the refactor manual
§0.1 ("portfolio_score 降级").
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from wqb_harness.core.config import load_settings
from wqb_harness.core.gates import evaluate_complexity_and_recent_decay
from wqb_harness.core.local_corr import compute_local_self_corr_stats
from wqb_harness.core.storage import StorageManager

_ANNUAL = math.sqrt(252.0)


@dataclass(frozen=True)
class ScoreResult:
    delta_sharpe: float | None
    base_sharpe: float | None
    combined_sharpe: float | None
    max_corr: float | None
    max_corr_alpha_id: str | None
    overlap_days: int
    recent_decay: bool
    score: float | None
    version: str


def _daily_returns(pnl: dict[str, float], rolling_years: int) -> pd.Series:
    if not pnl:
        return pd.Series(dtype="float64")
    s = pd.Series(pnl, dtype="float64")
    s.index = pd.to_datetime(s.index)
    s = s.sort_index().diff().dropna()
    end = s.index.max()
    start = end - pd.DateOffset(years=int(rolling_years))
    s = s.loc[s.index >= start]
    std = float(s.std(ddof=1)) if len(s) > 1 else 0.0
    if not std or math.isnan(std):
        return pd.Series(dtype="float64")
    return s / std


class PortfolioBaseline:
    def __init__(self, os_pnls: dict[str, dict[str, float]], cfg: dict[str, Any]):
        self.cfg = cfg
        self.os_pnls = os_pnls
        objective = cfg.get("portfolio_objective", {})
        self.rolling_years = int(objective.get("rolling_years", 4))
        self.scope = str(objective.get("scope", "all_regions"))
        self.version = str(objective.get("score_version", "v1"))
        self.min_overlap = int(objective.get("min_overlap_days", 250))
        self.decay_mult = float(objective.get("decay_multiplier", 0.5))
        self.corr_soft = float(objective.get("corr_soft", 0.50))
        self.corr_hard = float(objective.get("corr_hard", 0.70))

        norm = {aid: _daily_returns(p, self.rolling_years) for aid, p in os_pnls.items()}
        self.norm = {aid: s for aid, s in norm.items() if not s.empty}
        if not self.norm:
            self._df = pd.DataFrame()
            self._sum = pd.Series(dtype="float64")
            self._n = 0
            self._base = pd.Series(dtype="float64")
            self.base_sharpe: float | None = None
            return
        self._df = pd.DataFrame(self.norm).sort_index()
        if self.scope == "all_regions":
            self._df = self._df.fillna(0.0)
        self._sum = self._df.sum(axis=1)
        self._n = self._df.shape[1]
        self._base = self._sum / self._n
        std = float(self._base.std(ddof=1)) if len(self._base) > 1 else 0.0
        self.base_sharpe = (
            float(_ANNUAL * self._base.mean() / std) if std and not math.isnan(std) else None
        )

    @classmethod
    def from_storage(
        cls, storage: StorageManager, cfg: dict[str, Any], *, region: str | None = None
    ) -> "PortfolioBaseline":
        objective = cfg.get("portfolio_objective", {})
        scope = str(objective.get("scope", "all_regions"))
        if scope == "same_region" and region:
            pnls = storage.get_os_pnls(region)
        else:
            pnls = storage.get_all_os_pnls()
        return cls(pnls, cfg)

    def score(
        self,
        cand_pnl: dict[str, float],
        *,
        yearly_stats: list[dict[str, Any]] | None,
        sharpe: float | None,
        turnover: float | None,
        expr: str,
    ) -> ScoreResult:
        cand = _daily_returns(cand_pnl, self.rolling_years)
        if cand.empty:
            return ScoreResult(None, self.base_sharpe, None, None, None, 0, False, None, self.version)

        corr_stats = compute_local_self_corr_stats(
            cand_pnl, self.os_pnls, rolling_years=self.rolling_years, pnl_is_cumulative=True
        ) if self.norm else {"max_corr": 0.0, "max_alpha_id": None}
        max_corr = float(corr_stats.get("max_corr") or 0.0)
        max_id = corr_stats.get("max_alpha_id")

        decay_info = evaluate_complexity_and_recent_decay(
            expr, yearly_stats=yearly_stats, turnover=turnover,
            overall_sharpe=sharpe, cfg=self.cfg,
        )
        recent_decay = bool(decay_info.get("recent_2y_decay", False))

        aligned = cand.reindex(self._base.index) if not self._base.empty else cand
        overlap = int(aligned.notna().sum())
        if self._base.empty:
            std = float(cand.std(ddof=1))
            own_sharpe = float(_ANNUAL * cand.mean() / std) if std and not math.isnan(std) else None
            delta = own_sharpe
            combined = own_sharpe
            base = None
        else:
            cand_filled = aligned.fillna(0.0)
            combined_ret = (self._sum.reindex(cand_filled.index).fillna(0.0) + cand_filled) / (self._n + 1)
            std = float(combined_ret.std(ddof=1))
            combined = float(_ANNUAL * combined_ret.mean() / std) if std and not math.isnan(std) else None
            base = self.base_sharpe
            delta = (combined - base) if (combined is not None and base is not None) else None

        if delta is None or overlap < self.min_overlap:
            final = None
        elif delta <= 0:
            final = float(delta)
        else:
            m_decay = self.decay_mult if recent_decay else 1.0
            if max_corr <= self.corr_soft:
                m_corr = 1.0
            else:
                m_corr = max(0.0, (self.corr_hard - max_corr) / (self.corr_hard - self.corr_soft))
            final = float(delta * m_decay * m_corr)

        return ScoreResult(
            delta_sharpe=float(delta) if delta is not None else None,
            base_sharpe=base,
            combined_sharpe=combined,
            max_corr=max_corr,
            max_corr_alpha_id=str(max_id) if max_id else None,
            overlap_days=overlap,
            recent_decay=recent_decay,
            score=final,
            version=self.version,
        )


def score_and_store(
    storage: StorageManager,
    baseline: PortfolioBaseline,
    sim: Any,
    expr: str,
) -> ScoreResult:
    """Score a SimResult-like object and persist score columns on its record."""
    result = baseline.score(
        getattr(sim, "pnl_series", None) or {},
        yearly_stats=getattr(sim, "yearly_stats", None),
        sharpe=getattr(sim, "sharpe", None),
        turnover=getattr(sim, "turnover", None),
        expr=expr,
    )
    if getattr(sim, "alpha_id", None):
        storage.update_alpha_score(str(sim.alpha_id), result)
    return result
