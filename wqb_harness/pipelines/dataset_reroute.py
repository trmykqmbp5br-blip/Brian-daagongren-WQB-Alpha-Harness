"""Turn the Station-1 AI dataset verdict into an actual scheduling decision.

The AI is allowed to say "this dataset is not worth more simulations". Recording
that verdict is not enough: an unattended daemon would simply re-issue the same
dataset next round, the AI would abandon it again, and the loop would spin while
burning a task envelope each time. The verdict has to change what gets scheduled.

But an LLM CAN be wrong - this harness has already seen datasets judged "dead" on
one day of data. So rerouting is bounded by a circuit breaker:

  * at most ``max_per_day`` automatic reroutes per region/delay per day;
  * ``max_consecutive`` reroutes in a row trips the breaker and demands an explicit
    ``--dataset`` from the operator.

Both counters live in ``daemon_state`` so they survive across processes and runs.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from wqb_harness.core.storage import StorageManager

logger = logging.getLogger("wqb_harness.dataset_reroute")

_STATE_KEY = "dataset_reroute_state"


def _cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    return cfg.get("dataset_reroute") or {}


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _read_state(storage: StorageManager) -> dict[str, Any]:
    # daemon_state has no public accessor on StorageManager (QuotaGuard keeps private
    # helpers), so the two key/value calls are done directly here.
    try:
        with storage._connect() as conn:
            row = conn.execute(
                "SELECT value FROM daemon_state WHERE key = ?", (_STATE_KEY,),
            ).fetchone()
        raw = row[0] if row else None
    except Exception:
        return {}
    if not raw:
        return {}
    try:
        data = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except (ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_state(storage: StorageManager, state: dict[str, Any]) -> None:
    try:
        with storage._connect() as conn:
            conn.execute(
                "INSERT INTO daemon_state (key, value, updated_at) "
                "VALUES (?, ?, CURRENT_TIMESTAMP) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                "updated_at = CURRENT_TIMESTAMP",
                (_STATE_KEY, json.dumps(state)),
            )
    except Exception:  # pragma: no cover - bookkeeping must never break the conductor
        logger.debug("[reroute] could not persist reroute state")


def _scope_key(region: str, delay: int) -> str:
    return f"{str(region).upper()}/D{int(delay)}"


def breaker_status(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Return the current reroute budget for one region/delay scope."""
    rc = _cfg(cfg)
    max_per_day = int(rc.get("max_per_day", 2))
    max_consec = int(rc.get("max_consecutive", 2))
    state = _read_state(storage)
    scope = (state.get("scopes") or {}).get(_scope_key(region, delay)) or {}
    day = _today()
    used_today = int(scope.get("count", 0)) if str(scope.get("day") or "") == day else 0
    consecutive = int(scope.get("consecutive", 0))
    return {
        "used_today": used_today,
        "max_per_day": max_per_day,
        "consecutive": consecutive,
        "max_consecutive": max_consec,
        "tripped": consecutive >= max_consec or used_today >= max_per_day,
        "reason": (
            f"{consecutive} consecutive reroutes (limit {max_consec})"
            if consecutive >= max_consec
            else (
                f"{used_today}/{max_per_day} reroutes used today"
                if used_today >= max_per_day
                else ""
            )
        ),
    }


def record_reroute(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    from_dataset: str,
    to_dataset: str,
    reason: str,
    cfg: dict[str, Any],
) -> None:
    """Count one automatic reroute against the scope budget."""
    state = _read_state(storage)
    scopes = state.setdefault("scopes", {})
    key = _scope_key(region, delay)
    day = _today()
    scope = scopes.get(key) or {}
    if str(scope.get("day") or "") != day:
        scope = {"day": day, "count": 0, "consecutive": int(scope.get("consecutive", 0))}
    scope["count"] = int(scope.get("count", 0)) + 1
    scope["consecutive"] = int(scope.get("consecutive", 0)) + 1
    scope["last_from"] = str(from_dataset)
    scope["last_to"] = str(to_dataset)
    scope["last_reason"] = str(reason)[:300]
    scope["last_at"] = datetime.now(timezone.utc).isoformat()
    scopes[key] = scope
    _write_state(storage, state)
    logger.warning(
        "[reroute] %s: %s -> %s (today %d, consecutive %d) because %s",
        key, from_dataset, to_dataset, scope["count"], scope["consecutive"], reason,
    )


def reset_consecutive(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
) -> None:
    """Clear the consecutive counter once a wave is actually produced again."""
    state = _read_state(storage)
    scope = (state.get("scopes") or {}).get(_scope_key(region, delay))
    if not scope or not int(scope.get("consecutive", 0)):
        return
    scope["consecutive"] = 0
    _write_state(storage, state)


def candidate_pool(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    cfg: dict[str, Any],
) -> list[str]:
    """Datasets eligible for automatic selection, ranked most-promising first.

    Union of ``radar.candidate_targets`` (curated) and datasets that already have a
    usable field cache (so ``sync-fields`` will not be the next blocker).
    """
    reg = str(region).upper()
    dly = int(delay)
    rc = _cfg(cfg)
    min_fields = int(rc.get("min_fields", 20))
    ordered: list[str] = []
    seen: set[str] = set()

    for target in (cfg.get("radar") or {}).get("candidate_targets") or []:
        parts = str(target).strip().split("/")
        if len(parts) < 4:
            continue
        if parts[0].upper() != reg or str(parts[1]) != str(dly):
            continue
        ds = parts[3]
        if ds and ds not in seen:
            seen.add(ds)
            ordered.append(ds)

    try:
        with storage._connect() as conn:
            rows = conn.execute(
                "SELECT dataset_id, COUNT(*) n FROM datafields_cache "
                "WHERE region = ? AND delay = ? GROUP BY dataset_id "
                "HAVING n >= ? ORDER BY n DESC",
                (reg, dly, min_fields),
            ).fetchall()
        for r in rows:
            ds = str(r[0] or "")
            if ds and ds not in seen:
                seen.add(ds)
                ordered.append(ds)
    except Exception:  # pragma: no cover - cache may be absent on a cold DB
        pass
    return ordered


def reroute_target(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    abandonded: set[str],
    cfg: dict[str, Any],
) -> str | None:
    """Pick a replacement dataset that is neither abandoned nor already tried."""
    from wqb_harness.pipelines.allocator import Allocator

    pool = [d for d in candidate_pool(storage, region=region, delay=delay, cfg=cfg)
            if d not in abandonded]
    if not pool:
        return None
    reg = str(region).upper()
    universe = _universe_guess(storage, reg, int(delay))
    arms = [f"{reg}/{int(delay)}/{universe}/{d}" for d in pool]
    try:
        chosen = Allocator(storage, cfg).choose(arms)
    except Exception:
        chosen = None
    if chosen:
        parts = str(chosen).split("/")
        if len(parts) >= 4 and parts[3] in pool:
            return parts[3]
    return pool[0]


def _universe_guess(storage: StorageManager, region: str, delay: int) -> str:
    """Universal allocator arm format needs a universe; reuse any cached one."""
    try:
        with storage._connect() as conn:
            row = conn.execute(
                "SELECT universe FROM datafields_cache WHERE region = ? AND delay = ? "
                "ORDER BY updated_at DESC LIMIT 1",
                (region, delay),
            ).fetchone()
        if row and row[0]:
            return str(row[0])
    except Exception:
        pass
    return "TOP3000" if str(region).upper() == "USA" else "TOP500"


__all__ = [
    "breaker_status",
    "record_reroute",
    "reset_consecutive",
    "candidate_pool",
    "reroute_target",
]