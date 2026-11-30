"""T09 concurrency slot pool tests (offline)."""
from __future__ import annotations

import threading
import time

from wqb_harness.core.http_client import SimSlotPool


def test_slot_pool_limits_concurrency() -> None:
    pool = SimSlotPool(initial=2, minimum=1)
    active_max = 0
    lock = threading.Lock()

    def _worker() -> None:
        nonlocal active_max
        with pool:
            with lock:
                active_max = max(active_max, pool.active)
            time.sleep(0.05)

    threads = [threading.Thread(target=_worker) for _ in range(6)]
    for t in threads: t.start()
    for t in threads: t.join()
    assert active_max <= 2
    assert pool.active == 0


def test_shrink_respects_minimum() -> None:
    pool = SimSlotPool(initial=2, minimum=1)
    pool.shrink("test")
    assert pool.limit == 1
    pool.shrink("test")
    assert pool.limit == 1
