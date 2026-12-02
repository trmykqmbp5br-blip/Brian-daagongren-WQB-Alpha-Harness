"""Correlation / submission policy thresholds read from settings.yaml.

B (config wiring): ``family_strategy`` used to be YAML-only - eight keys that looked
like an implemented policy but were read by nobody, while the real gates hard-coded
0.70 / 0.30 in three different modules. This module is the single reader so the YAML
finally means what it says (KB ZX39697 family strategy + Post 44790178030487).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

DEFAULT_PC_HARD_MAX = 0.70
DEFAULT_PC_IDEAL_MAX = 0.55
DEFAULT_PC_ACCEPTABLE_MAX = 0.60
DEFAULT_SELF_CORR_HARD_MAX = 0.50
DEFAULT_SELF_CORR_STRICT_MAX = 0.45
DEFAULT_PC_TTL_HOURS = 24.0


def _family_cfg(cfg: dict[str, Any] | None) -> dict[str, Any]:
    return (cfg or {}).get("family_strategy") or {}


def _corr_cfg(cfg: dict[str, Any] | None) -> dict[str, Any]:
    return (cfg or {}).get("correlation") or {}


def pc_hard_max(cfg: dict[str, Any] | None) -> float:
    """Platform hard ceiling: ProdCorr at or above this is never Tier A."""
    return float(
        _family_cfg(cfg).get(
            "pc_hard_max", _corr_cfg(cfg).get("prod_corr_max", DEFAULT_PC_HARD_MAX)
        )
    )


def pc_ideal_max(cfg: dict[str, Any] | None) -> float:
    """Low-PC band that earns the full payout-score correlation weight."""
    return float(_family_cfg(cfg).get("pc_ideal_max", DEFAULT_PC_IDEAL_MAX))


def pc_acceptable_max(cfg: dict[str, Any] | None) -> float:
    """Upper edge of the acceptable band (needs margin/低 corr 补偿 beyond it)."""
    return float(_family_cfg(cfg).get("pc_acceptable_max", DEFAULT_PC_ACCEPTABLE_MAX))


def self_corr_hard_max(cfg: dict[str, Any] | None) -> float:
    """Pairwise daily-increment SelfCorr admission ceiling for a portfolio."""
    return float(
        _family_cfg(cfg).get(
            "self_corr_hard_max", _corr_cfg(cfg).get("self_corr_max", DEFAULT_SELF_CORR_HARD_MAX)
        )
    )


def self_corr_strict_max(cfg: dict[str, Any] | None) -> float:
    """Stricter informational SelfCorr band (not enforced, used for hints)."""
    return float(_family_cfg(cfg).get("self_corr_strict_max", DEFAULT_SELF_CORR_STRICT_MAX))


def replacement_triggers(cfg: dict[str, Any] | None) -> dict[str, float]:
    """Thresholds that flag a LIVE alpha for replacement review."""
    raw = _family_cfg(cfg).get("replacement_triggers") or {}
    return {
        "pc_drift_above": float(raw.get("pc_drift_above", 0.68)),
        "vf_decline_consecutive_periods": float(raw.get("vf_decline_consecutive_periods", 2)),
    }


def pc_ttl_hours(cfg: dict[str, Any] | None) -> float:
    """How long a ProdCorr measurement stays usable.

    KB 44790178030487: measure once and book it, but a value from another day is
    worthless - the candidate may have been optimised since. Defaults to 24h and is
    configurable as ``correlation.prod_corr_ttl_hours``.
    """
    raw = _corr_cfg(cfg).get("prod_corr_ttl_hours", DEFAULT_PC_TTL_HOURS)
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return DEFAULT_PC_TTL_HOURS


def is_prod_corr_fresh(
    prod_corr: float | None,
    prod_corr_at: str | datetime | None,
    cfg: dict[str, Any] | None,
    *,
    now: datetime | None = None,
) -> bool:
    """True only when a ProdCorr value exists AND is young enough to trust."""
    if prod_corr is None:
        return False
    ttl = pc_ttl_hours(cfg)
    if ttl <= 0:
        return True  # TTL disabled: behave like the old permanent-value semantics
    observed = _to_utc(prod_corr_at)
    if observed is None:
        # No stamp (pre-A2 rows): treat as stale so the gate re-measures instead of
        # silently trusting an unbounded-age number.
        return False
    moment = _to_utc(now) or datetime.now(timezone.utc)
    return (moment - observed) <= timedelta(hours=ttl)


def _to_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)