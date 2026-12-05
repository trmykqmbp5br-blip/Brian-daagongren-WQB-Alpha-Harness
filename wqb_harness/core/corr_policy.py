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
DEFAULT_PPAC_HARD_MAX = 0.50  # T1.5: Power Pool correlation ceiling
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


def ppac_hard_max(cfg: dict[str, Any] | None) -> float:
    """T1.5: Power Pool/ATOM correlation ceiling for the PPA channel."""
    return float(
        _family_cfg(cfg).get(
            "ppac_hard_max", _corr_cfg(cfg).get("power_pool_corr_max", DEFAULT_PPAC_HARD_MAX)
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


# --- Gap 4: triangle-inequality ProdCorr lower-bound pruning ---------------
def lower_bound_prod_corr(corr_to_ref: float, known_pc: float) -> float | None:
    """Lower bound on PC(candidate, OS) given corr to a reference with known PC.

    Uses |corr(c, r) - corr(os, r)| <= sqrt(1-corr(c,r)^2)*sqrt(1-corr(os,r)^2)
    (a correlation-space triangle inequality), so:
        PC_min = y*pc - sqrt(1-pc^2)*sqrt(1-y^2)
    where y = corr(candidate, reference), pc = ProdCorr(reference, OS).
    Returns None when inputs are missing/out of range (never fabricate a pass).
    """
    try:
        y = float(corr_to_ref)
        pc = float(known_pc)
    except (TypeError, ValueError):
        return None
    if not (-1.0 <= y <= 1.0 and 0.0 <= pc <= 1.0):
        return None
    return y * pc - (1.0 - pc * pc) ** 0.5 * (1.0 - y * y) ** 0.5


def should_skip_platform_pc(lower_bounds: list[float | None], ceiling: float = 0.70) -> bool:
    """Skip platform PC when ANY known lower bound exceeds the ceiling.

    FIX(ced11a4-audit): a single historical curve whose derived lower bound is
    already > ceiling proves the candidate must exceed the ceiling; requiring
    `all()` almost never pruned anything (Post 31431137051927).
    """
    vals = [v for v in lower_bounds if v is not None]
    return bool(vals) and any(v > float(ceiling) for v in vals)

def evaluate_corr_gate(
    *,
    channel: str,
    prod_corr: float | None,
    power_pool_corr: float | None = None,
    self_corr: float | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Single source of truth for the PC / PPAC / SC admission decision.

    Before this existed the same comparison was hand-written in four places and they
    disagreed: the PPA lane compared PROD corr against the 0.50 Power-Pool ceiling,
    and the SC boundary was ``<=`` in one gate and ``<`` in another, so exactly 0.50
    passed in one module and failed in the next.

    Rules (all fail-closed: a missing number is never a pass):
      * PC   - every channel needs ``prod_corr < pc_hard_max`` (0.70).
      * PPAC - the PPA channel ALSO needs ``power_pool_corr < ppac_hard_max`` (0.50).
               ProdCorr is never compared against the PPAC ceiling.
      * SC   - every channel needs ``self_corr < self_corr_hard_max`` (0.50).
               Strictly below: 0.50 is a REJECT everywhere.
    """
    ch = str(channel or "RA").strip().upper()
    pc_limit = pc_hard_max(cfg)
    sc_limit = self_corr_hard_max(cfg)
    ppac_limit = ppac_hard_max(cfg)
    reasons: list[str] = []
    if prod_corr is None:
        reasons.append("prod_corr missing/invalid: None")
    elif float(prod_corr) >= pc_limit:
        reasons.append(f"prod_corr={float(prod_corr):.4f} >= limit {pc_limit:.2f}")
    if ch == "PPA":
        if power_pool_corr is None:
            reasons.append(
                f"power_pool_corr missing/invalid: None (the PPA lane is held to the "
                f"{ppac_limit:.2f} Power-Pool ceiling and no measurement exists; "
                "ProdCorr is never used as a substitute)"
            )
        elif float(power_pool_corr) >= ppac_limit:
            reasons.append(
                f"power_pool_corr={float(power_pool_corr):.4f} >= limit {ppac_limit:.2f}"
            )
    if self_corr is None:
        reasons.append("local_sc missing/invalid: None")
    elif float(self_corr) >= sc_limit:
        reasons.append(f"local_sc={float(self_corr):.4f} >= limit {sc_limit:.2f}")
    return {
        "status": "PASS" if not reasons else "REJECT",
        "channel": ch,
        "reasons": reasons,
        "prod_corr": prod_corr,
        "power_pool_corr": power_pool_corr,
        "self_corr": self_corr,
        "pc_limit": pc_limit,
        "ppac_limit": ppac_limit,
        "sc_limit": sc_limit,
    }
