"""T15: Deflated Sharpe Ratio and family-based anti-overfit helpers."""
from __future__ import annotations

import math
import statistics
from typing import Any

_E = math.e
_GAMMA = 0.5772156649


def deflated_sharpe(daily_returns: list[float], trial_sharpes: list[float]) -> float:
    """Probability that the observed Sharpe exceeds the multiple-testing threshold."""
    if len(daily_returns) < 2:
        return 0.0
    t = len(daily_returns)
    mean = statistics.fmean(daily_returns)
    std = statistics.stdev(daily_returns)
    if std <= 1e-12:
        return 0.0
    sr = mean / std
    n = len(trial_sharpes)
    gamma3 = 0.0
    gamma4 = 3.0
    try:
        m3 = statistics.fmean([(x - mean) ** 3 for x in daily_returns])
        m4 = statistics.fmean([(x - mean) ** 4 for x in daily_returns])
        gamma3 = m3 / (std ** 3)
        gamma4 = m4 / (std ** 4)
    except (ValueError, ZeroDivisionError):
        pass
    if n <= 1:
        sr0 = 0.0
    else:
        sigma_s = statistics.stdev(trial_sharpes) if n >= 2 else 0.5 / math.sqrt(252)
        if sigma_s <= 1e-12:
            sigma_s = 0.5 / math.sqrt(252)
        nd = statistics.NormalDist()
        p1 = 1.0 - 1.0 / n
        p2 = 1.0 - 1.0 / (n * _E)
        sr0 = sigma_s * ((1 - _GAMMA) * nd.inv_cdf(p1) + _GAMMA * nd.inv_cdf(p2))
    denom = 1 - gamma3 * sr + (gamma4 - 1) / 4 * sr * sr
    if denom <= 1e-12:
        return 0.0
    z = (sr - sr0) * math.sqrt(max(0, t - 1)) / math.sqrt(denom)
    return float(statistics.NormalDist().cdf(z))


def assign_family_id(row: dict[str, Any], storage: Any) -> str:
    """T15: family = seed:<id> for tier0, else inherit from parent/seed record."""
    tier = int(row.get("tier") or 0)
    if tier == 0:
        return "seed:" + str(row.get("seed_id") or row.get("id") or row.get("alpha_id"))
    parent = row.get("parent_alpha_id")
    if parent:
        with storage._connect() as conn:
            found = conn.execute(
                "SELECT family_id FROM alphas_record WHERE alpha_id = ?", (parent,)
            ).fetchone()
        if found and found["family_id"]:
            return str(found["family_id"])
    return "seed:" + str(row.get("seed_id") or row.get("alpha_id"))
