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
                self.current_concurrent = max(self.min_concurrent, self.current_concurrent - 1)
                logger.warning(
                    "[concurrency] quota critical (%d): %d -> %d",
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
    )


__all__ = [
    "DynamicConcurrencyController",
    "backoff_delay",
    "request_jitter_delay",
    "controller_from_cfg",
]