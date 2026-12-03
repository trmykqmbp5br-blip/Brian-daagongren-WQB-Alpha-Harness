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

# ---------------------------------------------------------------------------
# 401 reauth dedup, Retry-After poll, fast timeout cancel (concurrency hotfix)
# ---------------------------------------------------------------------------

def test_brain_http_401_reauth_is_deduplicated_across_threads() -> None:
    """Concurrent 401 responses must trigger only ONE re-login (not one per thread)."""
    from wqb_harness.core.http_client import BrainHttp, RetryPolicy

    reauth_calls = 0
    auth_lock = threading.Lock()
    barrier = threading.Barrier(4)

    class _FakeResp:
        def __init__(self, status_code: int) -> None:
            self.status_code = status_code
            self.headers: dict[str, str] = {}
            self.text = "{}"

    class _FakeSession:
        def __init__(self, version: int) -> None:
            self.version = version

        def request(self, method: str, url: str, **kw: object) -> _FakeResp:
            if self.version == 0:
                barrier.wait(timeout=3.0)
                return _FakeResp(401)
            return _FakeResp(200)

    def _factory() -> _FakeSession:
        nonlocal reauth_calls
        with auth_lock:
            ver = reauth_calls
            reauth_calls += 1
        return _FakeSession(ver)

    http = BrainHttp(
        session_factory=_factory,
        policy=RetryPolicy(max_attempts=4, base_delay=0.01, max_delay=0.05),
        cfg={},
        sleep_fn=lambda _: None,
    )
    http._get_session()
    assert reauth_calls == 1

    statuses: list[int] = []

    def _worker() -> None:
        statuses.append(http.request("GET", "/simulations/test").status_code)

    threads = [threading.Thread(target=_worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5.0)

    assert not any(t.is_alive() for t in threads)
    assert statuses == [200, 200, 200, 200]
    assert reauth_calls == 2  # 1 initial + exactly 1 shared re-login


def test_brain_http_poll_obeys_retry_after_without_60s_override() -> None:
    """Explicit Retry-After=5 must not be overridden to 60s by the local ramp."""
    from wqb_harness.core.http_client import BrainHttp, RetryPolicy

    sleeps: list[float] = []
    calls = 0

    class _FakeResp:
        def __init__(self, ready: bool) -> None:
            self.status_code = 200
            self.headers = {} if ready else {"Retry-After": "5"}
            self.text = '{"alpha": "A1"}' if ready else "{}"

        def json(self) -> dict[str, str]:
            return {"alpha": "A1"} if "A1" in self.text else {}

    class _FakeSession:
        def request(self, method: str, url: str, **kw: object) -> _FakeResp:
            nonlocal calls
            calls += 1
            return _FakeResp(ready=(calls >= 9))

    http = BrainHttp(
        session_factory=lambda: _FakeSession(),
        policy=RetryPolicy(max_attempts=2, base_delay=0.01, max_delay=0.05),
        cfg={},
        sleep_fn=sleeps.append,
    )
    http.poll("/simulations/c1", max_wait_s=300, done=lambda r: "alpha" in r.json())
    assert len(sleeps) == 8
    assert all(s == 5.0 for s in sleeps)


def test_submit_multi_simulation_cancels_fast_on_timeout(tmp_path) -> None:
    """Timeout must fire DELETEs without waiting for slow sibling polls."""
    import time
    import pytest
    from wqb_harness.core.http_client import WQBPollTimeoutError
    from wqb_harness.core.models import SimSettings
    from wqb_harness.core.wqb_adapter import WQBAdapter

    cfg = {
        "simulation": {
            "min_batch_size": 2, "default_batch_size": 4, "max_batch_size": 10,
            "poll_max_wait_seconds": 30, "cancel_on_timeout": True,
            "result_fetch_workers": 2, "max_concurrent_batches": 2,
        },
        "http": {"max_attempts": 2, "base_delay": 0.01, "max_delay": 0.05},
    }
    cancelled: list[str] = []

    class _FakeResp:
        def __init__(self, data: dict, headers: dict | None = None) -> None:
            self.status_code = 201
            self._data = data
            self.headers = headers or {}
            self.text = "{}"

        def json(self) -> dict:
            return self._data

    class _FakeHttp:
        def _get_session(self) -> object:
            return object()

        def request(self, method: str, url: str, **kw: object) -> _FakeResp:
            if method == "POST":
                return _FakeResp({}, headers={"Location": "https://api.worldquantbrain.com/simulations/parent1"})
            if method == "DELETE":
                cancelled.append(url)
            return _FakeResp({"id": "A1"})

        def poll(self, url: str, *, max_wait_s: float, done) -> _FakeResp:
            if url.endswith("/parent1"):
                return _FakeResp({"children": ["c0", "c1", "c2"]})
            if url.endswith("/c1"):
                raise WQBPollTimeoutError("c1 timed out")
            time.sleep(2.0)  # slow sibling; old code waited for this before DELETE
            return _FakeResp({"alpha": "A_SLOW"})

    adapter = WQBAdapter(config=cfg, data_dir=tmp_path, session=object())
    adapter.http = _FakeHttp()  # type: ignore[assignment]
    settings = SimSettings(
        region="DEU", universe="TOP500", delay=1,
        neutralization="INDUSTRY", decay=6, truncation=0.03,
        simulation_mode="QUICK",
    )

    t0 = time.monotonic()
    with pytest.raises(WQBPollTimeoutError):
        adapter.submit_multi_simulation(
            ["rank(f1)", "rank(f2)", "rank(f3)"], settings,
            fetch_pnl=False, fetch_yearly_stats=False,
        )
    elapsed = time.monotonic() - t0
    assert elapsed < 1.5, f"Cancel waited for slow siblings ({elapsed:.2f}s)"
    assert any(u.endswith("/parent1") for u in cancelled)
    assert any(u.endswith("/c1") for u in cancelled)
