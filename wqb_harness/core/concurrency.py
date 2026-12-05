"""Dynamic concurrency controller for WQB simulations.

Transcribed from the knowledge base rather than invented here, because a fixed
concurrency number is provably wrong for this platform:

  * KB 39224259294999 (2026-03-23, "遇到429时用代码动态控制并发数") - the reference
    implementation: start at 3, promote one slot per 5 consecutive successes up to
    a maximum, collapse to the floor on the first 429, and pre-emptively slow down
    from X-RateLimit-Remaining. Reported result: average 5-6 concurrent, +60-80%.
  * KB 44506972640535 (2026-10-25, "45天34,355次回测") - the measured campaign
    config: CONCURRENCY 8 (GLB 4), and "无理由串行视为违规" - serial is the anomaly,
    not the norm.
  * KB 45023102938519 (2026-11-14, "BOUNDARY") - the layering that reconciles the
    different numbers seen in different posts:
        account-level concurrency 8
          -> at most 3 independent cells in parallel
               -> one slot per cell at a time
                    -> at most 3 concurrent simulations per slot
    So "3" in some posts is a PER-SLOT figure, not the account ceiling. Reading it
    as the ceiling is what produced an earlier, wrong "2 is optimal" calibration.

The controller is deliberately pure bookkeeping: it holds no locks over network
calls, so it can be shared by threads inside one worker process. Cross-process
coordination stays with SimSlotSemaphore.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

logger = logging.getLogger("wqb_harness.concurrency")


def backoff_delay(
    attempt: int,
    *,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: int = 2,
    jitter: bool = True,
) -> float:
    """Exponential backoff with +/-25% jitter (KB 39224259294999 part 1)."""
    delay = float(base_delay) * (int(exponential_base) ** max(0, int(attempt)))
    if jitter:
        # 0.75 + random * 0.5 == +/-25%, the range the KB calls out as avoiding the
        # thundering-herd effect when many clients retry together.
        import random

        delay *= 0.75 + random.random() * 0.5
    return min(delay, float(max_delay))


def request_jitter_delay(min_seconds: float = 0.1, max_seconds: float = 0.3) -> float:
    """Small random delay between requests, so workers do not fire in lockstep."""
    import random

    lo, hi = float(min_seconds), float(max_seconds)
    if hi <= lo:
        return max(0.0, lo)
    return random.uniform(lo, hi)


_STATE_PATH_DEFAULT = None  # resolved lazily (repo .state/concurrency_state.json)


def _state_path() -> "Path":
    """Shared cross-process throttle state file (R4).

    Parallel miners each build their own controller, so an in-memory 429 only
    slowed down the one process that hit it while the others kept hammering the
    same account. One small JSON file next to the other shared locks fixes that
    with no new daemon and no new dependency.
    """
    from pathlib import Path as _Path

    from wqb_harness.core.config import PACKAGE_ROOT

    return _Path(PACKAGE_ROOT).parent / ".state" / "concurrency_state.json"


def _read_shared_state(path: "Path | None" = None) -> dict[str, Any]:
    """Best-effort read of the shared throttle state (missing/corrupt -> {})."""
    import json as _json

    p = path or _state_path()
    try:
        if not p.is_file():
            return {}
        data = _json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_shared_state(state: dict[str, Any], path: "Path | None" = None) -> None:
    """Atomically publish the shared throttle state; failures are non-fatal."""
    from wqb_harness.core.task_exchange import atomic_write_text

    import json as _json

    p = path or _state_path()
    try:
        atomic_write_text(p, _json.dumps(state, ensure_ascii=False, sort_keys=True, indent=2))
    except Exception:  # noqa: BLE001 - throttle sharing must never break a submit
        pass


class DynamicConcurrencyController:
    """Promote on 5 consecutive successes, collapse to the floor on 429.

    Defaults are the KB 39224259294999 values, with max raised to 8 to match the
    measured campaign configuration in KB 44506972640535.
    """

    def __init__(
        self,
        initial_concurrent: int = 3,
        max_concurrent: int = 8,
        min_concurrent: int = 1,
        success_to_promote: int = 5,
        failure_to_demote: int = 1,
        first_429_wait: float = 100.0,
        max_wait: float = 600.0,
        low_remaining_threshold: int = 20,
        critical_remaining_threshold: int = 10,
        state_path: "Path | str | None" = None,
        shared_ttl_s: float = 1800.0,
        sync_shared: bool = True,
    ) -> None:
        self.min_concurrent = max(1, int(min_concurrent))
        self.max_concurrent = max(self.min_concurrent, int(max_concurrent))
        self.initial_concurrent = min(
            max(self.min_concurrent, int(initial_concurrent)), self.max_concurrent,
        )
        self.current_concurrent = self.initial_concurrent
        self.success_to_promote = max(1, int(success_to_promote))
        self.failure_to_demote = max(1, int(failure_to_demote))
        self.first_429_wait = float(first_429_wait)
        self.max_wait = float(max_wait)
        self.low_remaining_threshold = int(low_remaining_threshold)
        self.critical_remaining_threshold = int(critical_remaining_threshold)
        self.success_count = 0
        self.failure_count = 0
        self.total_429 = 0
        self.last_remaining: int | None = None
        self._lock = threading.Lock()
        # R4: cross-process throttle sharing. state_path=None uses the repo's
        # .state/concurrency_state.json; sync_shared=False keeps the controller
        # purely in-memory (unit tests, DryRun).
        self.state_path = state_path
        self.shared_ttl_s = max(0.0, float(shared_ttl_s))
        self.sync_shared = bool(sync_shared)
        self._cooldown_until = 0.0
        if self.sync_shared:
            self._adopt_shared_state()

    # -- cross-process sharing (R4) -----------------------------------------
    def _shared_file(self) -> "Path":
        if self.state_path is not None:
            from pathlib import Path as _Path

            return _Path(self.state_path)
        return _state_path()

    def _adopt_shared_state(self) -> None:
        """Pull the account-wide throttle level from the shared file.

        A controller created AFTER another process hit a 429 must START at the
        demoted level: that is the whole point of shared state. A cooldown older
        than the TTL is treated as expired, so one bad afternoon cannot pin the
        whole pool at one slot forever.
        """
        state = _read_shared_state(self._shared_file())
        if not state:
            return
        now = time.time()
        try:
            until = float(state.get("cooldown_until_ts") or 0.0)
        except (TypeError, ValueError):
            until = 0.0
        if until > 0 and until < now - self.shared_ttl_s:
            return  # expired: ignore the stale demotion
        try:
            shared_level = int(state.get("current_concurrent") or 0)
        except (TypeError, ValueError):
            shared_level = 0
        with self._lock:
            if shared_level > 0:
                bounded = min(shared_level, self.max_concurrent)
                self.current_concurrent = max(self.min_concurrent, bounded)
            if until > now:
                self._cooldown_until = until

    def _publish_shared_state(self) -> None:
        """Republish the current level so every other process sees it at once."""
        if not self.sync_shared:
            return
        with self._lock:
            level = self.current_concurrent
            until = float(getattr(self, "_cooldown_until", 0.0) or 0.0)
            streak = self.success_count
        _write_shared_state(
            {
                "current_concurrent": int(level),
                "success_streak": int(streak),
                "cooldown_until_ts": round(until, 3),
                "updated_at": round(time.time(), 3),
            },
            self._shared_file(),
        )

    def shared_cooldown_remaining(self) -> float:
        """Seconds another process must still wait before its next request."""
        state = _read_shared_state(self._shared_file())
        try:
            until = float(state.get("cooldown_until_ts") or 0.0)
        except (TypeError, ValueError):
            until = 0.0
        return max(0.0, until - time.time())

    # -- observation -------------------------------------------------------
    def get_current_concurrent(self) -> int:
        with self._lock:
            return self.current_concurrent

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "current_concurrent": self.current_concurrent,
                "initial_concurrent": self.initial_concurrent,
                "min_concurrent": self.min_concurrent,
                "max_concurrent": self.max_concurrent,
                "success_count": self.success_count,
                "failure_count": self.failure_count,
                "total_429": self.total_429,
                "rate_limit_remaining": self.last_remaining,
            }

    # -- feedback ----------------------------------------------------------
    def record_success(self) -> int:
        """Count a success; promote one slot every N consecutive successes."""
        with self._lock:
            self.success_count += 1
            self.failure_count = 0
            if (
                self.success_count >= self.success_to_promote
                and self.current_concurrent < self.max_concurrent
            ):
                old = self.current_concurrent
                self.current_concurrent += 1
                self.success_count = 0
                logger.info(
                    "[concurrency] %d consecutive successes: %d -> %d",
                    self.success_to_promote, old, self.current_concurrent,
                )
            return self.current_concurrent

    def record_failure_429(self, retry_count: int = 0) -> float:
        """Collapse to the floor on a 429 and return how long to wait."""
        with self._lock:
            self.failure_count += 1
            self.success_count = 0
            self.total_429 += 1
            if int(retry_count) == 0:
                wait_seconds = self.first_429_wait
            else:
                wait_seconds = min(
                    self.first_429_wait * (2 ** int(retry_count)), self.max_wait,
                )
            if (
                self.failure_count >= self.failure_to_demote
                and self.current_concurrent > self.min_concurrent
            ):
                old = self.current_concurrent
                self.current_concurrent = self.min_concurrent
                self.failure_count = 0
                logger.warning(
                    "[concurrency] 429: %d -> %d (min); waiting %.0fs",
                    old, self.current_concurrent, wait_seconds,
                )
            # R4: publish while holding our own lock is not needed (the helper takes
            # it again), but the value must be visible to every sibling process the
            # moment this one backs off - otherwise the other miners keep hammering.
            self._cooldown_until = max(
                float(getattr(self, "_cooldown_until", 0.0) or 0.0),
                time.time() + float(wait_seconds),
            )
        self._publish_shared_state()
        return float(wait_seconds)

    def update_from_response_header(self, remaining: int | None) -> None:
        """Pre-emptive slow-down from X-RateLimit-Remaining (KB part 3)."""
        if remaining is None:
            return
        try:
            rem = int(remaining)
        except (TypeError, ValueError):
            return
        with self._lock:
            self.last_remaining = rem
            if rem <= self.critical_remaining_threshold and self.current_concurrent > self.min_concurrent:
                old = self.current_concurrent
                self.current_concurrent = self.min_concurrent
                logger.warning(
                    "[concurrency] quota critical (%d): %d -> %d (min)",
                    rem, old, self.current_concurrent,
                )
            elif (
                rem <= self.low_remaining_threshold
                and self.current_concurrent > self.min_concurrent + 1
            ):
                old = self.current_concurrent
                self.current_concurrent -= 1
                logger.warning(
                    "[concurrency] quota low (%d): %d -> %d",
                    rem, old, self.current_concurrent,
                )
            else:
                return
        # R4: only a real change is worth the disk write.
        self._publish_shared_state()

    def reset(self) -> None:
        """Reset the streak counters (a new batch), keeping the learned ceiling."""
        with self._lock:
            self.success_count = 0
            self.failure_count = 0


def controller_from_cfg(
    cfg: dict[str, Any] | None,
    *,
    region: str | None = None,
) -> DynamicConcurrencyController:
    """Build a controller from settings.yaml -> simulation.dynamic_concurrency.

    GLB is capped lower (KB 44506972640535: concurrency 8, GLB 4) because one GLB
    task occupies two concurrency slots on the platform.
    """
    from wqb_harness.core.config import load_settings

    full = cfg if cfg is not None else load_settings()
    raw = (full.get("simulation") or {}).get("dynamic_concurrency") or {}
    max_conc = int(raw.get("max_concurrent", 8))
    if str(region or "").strip().upper() == "GLB":
        max_conc = int(raw.get("glb_max_concurrent", 4))
    return DynamicConcurrencyController(
        initial_concurrent=int(raw.get("initial_concurrent", 3)),
        max_concurrent=max_conc,
        min_concurrent=int(raw.get("min_concurrent", 1)),
        success_to_promote=int(raw.get("success_to_promote", 5)),
        failure_to_demote=int(raw.get("failure_to_demote", 1)),
        first_429_wait=float(raw.get("first_429_wait", 100.0)),
        max_wait=float(raw.get("max_wait", 600.0)),
        low_remaining_threshold=int(raw.get("low_remaining_threshold", 20)),
        critical_remaining_threshold=int(raw.get("critical_remaining_threshold", 10)),
        # R4: share the 429 throttle across processes unless explicitly disabled in
        # settings (a test harness or an isolated DryRun sets this to false).
        sync_shared=bool(raw.get("share_across_processes", True)),
        shared_ttl_s=float(raw.get("shared_state_ttl_s", 1800)),
    )


__all__ = [
    "DynamicConcurrencyController",
    "backoff_delay",
    "request_jitter_delay",
    "controller_from_cfg",
]