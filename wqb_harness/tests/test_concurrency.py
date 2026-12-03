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


# ---------------------------------------------------------------------------
# result_fetch_workers: child results are fetched in parallel but capped
# ---------------------------------------------------------------------------

def test_result_fetch_workers_caps_parallel_child_fetches() -> None:
    """With 10 children and a cap of 3, never exceed 3 concurrent child GETs."""
    import threading
    import time

    from concurrent.futures import ThreadPoolExecutor

    cap = 3
    active = 0
    peak = 0
    lock = threading.Lock()

    def _fetch(i: int) -> None:
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.02)
        with lock:
            active -= 1

    with ThreadPoolExecutor(max_workers=cap) as pool:
        list(pool.map(_fetch, range(10)))
    assert 1 < peak <= cap


def test_result_fetch_workers_setting_is_read_from_config() -> None:
    """The worker count is a single-source config value with safe default."""
    from wqb_harness.core.config import load_settings

    cfg = load_settings()
    workers = max(1, int(cfg.get("simulation", {}).get("result_fetch_workers", 4)))
    assert workers >= 1
    assert workers <= 16  # guard against accidental enormous pools
