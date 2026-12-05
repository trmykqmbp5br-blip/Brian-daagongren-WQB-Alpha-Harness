"""Robust HTTP client for WQB BRAIN (T02).

Centralises retries, 401 re-authentication, 429 throttling, 5xx backoff,
network errors and long-poll total timeout so the daemon can run unattended.
"""
from __future__ import annotations

import logging
import random
import re
import time
from dataclasses import dataclass
from typing import Any, Callable

import requests

from wqb_harness.core.config import PACKAGE_ROOT

logger = logging.getLogger(__name__)

# Poll backoff ramp (seconds) used only when the platform sends no Retry-After.
# 1s -> 60s keeps a fast simulation responsive while capping a 30-minute one at
# roughly 60 GETs instead of ~1800 (KB 44315363826071 / 33770224526999).
_POLL_RAMP: tuple[float, ...] = (1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 60.0)
BRAIN_API_URL = "https://api.worldquantbrain.com"


class WQBAuthError(RuntimeError):
    """Raised when WorldQuant BRAIN authentication fails or is unavailable."""


class WQBHttpError(RuntimeError):
    """Base class for WQB HTTP failures."""


class WQBRateLimitError(WQBHttpError):
    """429 retries exhausted."""


class WQBQuotaExceededError(WQBHttpError):
    """Daily simulation quota exhausted (matched by message markers)."""


class WQBConcurrencyLimitError(WQBHttpError):
    """Concurrent simulation limit reached (matched by message markers)."""


class WQBPollTimeoutError(WQBHttpError):
    """Long-poll exceeded its total wait budget."""


class WQBPollAborted(WQBPollTimeoutError):
    """A batch aborted, so this poll stopped early on purpose.

    Subclasses WQBPollTimeoutError so existing `except WQBPollTimeoutError`
    cleanup paths (cancel sweep, slot release) keep working unchanged.
    """


@dataclass
class RetryPolicy:
    max_attempts: int = 8
    base_delay: float = 2.0
    max_delay: float = 120.0
    connect_timeout: float = 10.0
    read_timeout: float = 60.0


def _scrub_headers(headers: Any) -> dict[str, str]:
    """Drop sensitive headers before recording."""
    out: dict[str, str] = {}
    try:
        items = headers.items()
    except AttributeError:
        return out
    for key, value in items:
        if str(key).lower() in {"cookie", "set-cookie", "authorization"}:
            continue
        out[str(key)] = str(value)
    return out


def _scrub_text(text: str) -> str:
    """Replace e-mail addresses with masked form."""
    return re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "***@***", text)


class BrainHttp:
    def __init__(
        self,
        session_factory: Callable[[], requests.Session],
        *,
        policy: RetryPolicy,
        cfg: dict[str, Any],
        sleep_fn: Callable[[float], None] | None = None,
        recorder: Callable[[dict[str, Any]], None] | None = None,
        reauth_hook: Callable[[], None] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._reauth_hook = reauth_hook
        self.policy = policy
        self.cfg = cfg
        self._sleep = sleep_fn or time.sleep
        # True when sleep is injected, so the poll loop uses it verbatim instead of
        # the interruptible Event wait (keeps the test/fake seam working).
        self._custom_sleep = sleep_fn is not None
        self._recorder = recorder
        self._session: Any = None  # lazily created on first request
        self._auth_lock = __import__("threading").Lock()
        # Cooperative poll cancellation. A batch that aborts on one child's timeout
        # must not leave sibling pollers sleeping out their full 30-minute budget:
        # concurrent.futures joins every worker at interpreter shutdown, so the
        # process used to hang AFTER printing the traceback (measured: main thread
        # parked in _python_exit -> Thread.join, one child still in BrainHttp.poll).
        self._poll_abort = __import__("threading").Event()
        self._auth_generation: int = 0  # bumped on each reauth for 401 storm dedup
        http_cfg = cfg.get("http", {})
        self._quota_markers = list(http_cfg.get(
            "quota_exceeded_markers", ["SIMULATION_LIMIT", "daily limit", "quota"]
        ))
        self._concurrency_markers = list(http_cfg.get(
            "concurrency_markers", ["CONCURRENT", "concurrent simulation"]
        ))

    def _url(self, url: str) -> str:
        return url if str(url).startswith("http") else BRAIN_API_URL.rstrip("/") + "/" + str(url).lstrip("/")

    def _record(self, method: str, url: str, resp: Any) -> None:
        if self._recorder is None:
            return
        try:
            body = _scrub_text(resp.text or "")[:200_000]
        except Exception:
            body = ""
        self._recorder(
            {
                "method": method,
                "url": url,
                "status": getattr(resp, "status_code", None),
                "headers": _scrub_headers(getattr(resp, "headers", {})),
                "body": body,
                "ts": time.time(),
            }
        )

    def _backoff(self, attempt: int) -> float:
        delay = min(self.policy.max_delay, self.policy.base_delay * (2 ** attempt))
        return delay * random.uniform(0.8, 1.2)

    def reauthenticate(self) -> None:
        """Create a fresh authenticated session (called under _auth_lock).

        Do NOT close the previous session immediately: sibling worker threads may
        still be dispatching on it. Left to GC once their references drop.
        """
        if self._reauth_hook is not None:
            self._reauth_hook()
        self._session = self._session_factory()
        self._auth_generation += 1

    def request(self, method: str, url: str, **kw: Any) -> Any:
        full_url = self._url(url)
        kw.setdefault("timeout", (self.policy.connect_timeout, self.policy.read_timeout))
        reauth_done = False
        last_exc: Exception | None = None
        for attempt in range(self.policy.max_attempts):
            gen_before = self._auth_generation
            try:
                resp = self._dispatch(method.upper(), full_url, **kw)
            except (requests.ConnectionError, requests.Timeout) as exc:
                last_exc = exc
                if attempt + 1 >= self.policy.max_attempts:
                    raise
                self._sleep(self._backoff(attempt))
                continue

            self._record(method.upper(), full_url, resp)
            status = getattr(resp, "status_code", 0)

            if status == 401:
                if reauth_done:
                    raise WQBAuthError("Authentication failed after re-authentication")
                with self._auth_lock:
                    # Only re-login if no sibling already refreshed the session
                    # since this failing request was dispatched (401 storm dedup).
                    if self._auth_generation == gen_before:
                        self.reauthenticate()
                    reauth_done = True
                self._sleep(self._backoff(0))
                continue

            if status == 429:
                retry_after = self._retry_after(resp)
                if attempt + 1 >= self.policy.max_attempts:
                    raise WQBRateLimitError("Rate limited (429) after retries exhausted")
                self._sleep(retry_after if retry_after > 0 else self._backoff(attempt))
                continue

            if status in {500, 502, 503, 504}:
                last_exc = WQBHttpError("Server error " + str(status))
                if attempt + 1 >= self.policy.max_attempts:
                    raise last_exc
                self._sleep(self._backoff(attempt))
                continue

            if 400 <= status < 500:
                text = getattr(resp, "text", "") or ""
                for marker in self._quota_markers:
                    if marker.lower() in text.lower():
                        raise WQBQuotaExceededError("Daily quota exceeded: " + text[:200])
                for marker in self._concurrency_markers:
                    if marker.lower() in text.lower():
                        raise WQBConcurrencyLimitError("Concurrency limit: " + text[:200])
                raise_for = getattr(resp, "raise_for_status", None)
                if callable(raise_for):
                    raise_for()
                raise WQBHttpError("HTTP " + str(status))

            return resp

        if last_exc is not None:
            raise last_exc
        raise WQBHttpError("Request failed: " + method + " " + full_url)

    def get(self, url: str, **kw: Any) -> Any:
        """Single GET with the central retry/auth/throttle policy."""
        return self.request("GET", url, **kw)

    def _get_session(self) -> Any:
        if self._session is None:
            with self._auth_lock:
                if self._session is None:
                    self._session = self._session_factory()
        return self._session

    def _dispatch(self, method: str, url: str, **kw: Any) -> Any:
        session = self._get_session()
        helper = getattr(session, "request", None)
        if callable(helper):
            return helper(method, url, **kw)
        # Fallback for simple fake sessions used in tests.
        fn = getattr(session, method.lower(), None)
        if fn is None:
            raise WQBHttpError("Session has no method " + method)
        return fn(url, **kw)

    @staticmethod
    def _retry_after(resp: Any) -> float:
        try:
            return float((resp.headers or {}).get("Retry-After", 0) or 0)
        except (TypeError, ValueError):
            return 0.0

    def _poll_interval(self, attempt: int) -> float:
        """Fallback wait before the next poll when the platform sends no hint.

        The old code used a flat 1.0s, which turns a 15-minute simulation into
        ~900 GETs per child and is exactly the "变相高频刷" pattern the knowledge
        base warns about (Post 44315363826071: 固定间隔轮询在平台排队后反而变成
        高频刷，把单条等待从 8s 拖到 500s+). Ramp instead: a result that lands in
        the first seconds is still picked up quickly, a long one stops hammering.
        """
        idx = min(max(0, int(attempt)), len(_POLL_RAMP) - 1)
        return _POLL_RAMP[idx]

    def poll(
        self,
        url: str,
        *,
        max_wait_s: float,
        done: Callable[[Any], bool],
        abort_event: Any | None = None,
    ) -> Any:
        """GET url repeatedly until done(resp) or total wait budget expires.

        ``abort_event`` is a per-batch threading.Event. When omitted, the legacy
        instance-level ``self._poll_abort`` is used so older callers keep working.
        Passing a local event is REQUIRED for concurrent batches: a shared Event
        lets one batch clear/set another batch's cancellation (BUG-B).

        Wait policy: when the platform sends ``Retry-After``, obey it (floor 2.0s
        to avoid hammering); only when absent fall back to the exponential ramp.
        The old ``max(Retry-After, ramp)`` let the 60s ramp cap override an
        explicit 5s hint, adding minutes of tail latency to every slow child.

        A poll whose ``progress`` value does not move for
        ``simulation.poll_progress_stall_seconds`` is failed early with
        WQBPollTimeoutError so the adapter can salvage finished children before
        cancelling, instead of blocking a slot for the whole ``max_wait_s``.
        """
        abort = abort_event if abort_event is not None else self._poll_abort
        stall_s = float(
            (self.cfg.get("simulation") or {}).get("poll_progress_stall_seconds", 1800)
        )
        elapsed = 0.0
        stalled_s = 0.0
        last_progress: Any = None
        attempt = 0
        while True:
            if abort.is_set():
                raise WQBPollAborted("Poll cancelled: " + str(url))
            resp = self.request("GET", url)
            # Only a NUMERIC progress participates. A missing/malformed value means
            # the endpoint does not report progress (most endpoints do not), which
            # must never be mistaken for a stalled one.
            try:
                payload = resp.json()
            except Exception:
                payload = None
            progress: Any = None
            if isinstance(payload, dict):
                candidate = payload.get("progress")
                if isinstance(candidate, (int, float)) and not isinstance(candidate, bool):
                    progress = candidate
            if progress is None or progress != last_progress:
                stalled_s = 0.0
                last_progress = progress
            if done(resp):
                return resp
            retry_after = self._retry_after(resp)
            wait = max(retry_after, 2.0) if retry_after > 0 else self._poll_interval(attempt)
            elapsed += wait
            if last_progress is not None:
                stalled_s += wait
                if stalled_s >= stall_s:
                    raise WQBPollTimeoutError(
                        f"progress stalled at {last_progress} for {stalled_s:.0f}s: {url}"
                    )
            if elapsed > max_wait_s:
                raise WQBPollTimeoutError(
                    "Poll timed out after " + str(max_wait_s) + "s: " + str(url)
                )
            # Interruptible wait: a real poll sleeps on the abort Event so a sibling
            # failure frees this thread immediately instead of parking it for the
            # full budget. An injected sleep_fn keeps its role (tests / fakes).
            if getattr(self, "_custom_sleep", False):
                self._sleep(wait)
                if abort.is_set():
                    raise WQBPollAborted("Poll cancelled: " + str(url))
            elif abort.wait(timeout=wait):
                raise WQBPollAborted("Poll cancelled: " + str(url))
            attempt += 1


class SimSlotPool:
    """Bounded semaphore of concurrent simulation slots with shrink-on-limit."""

    def __init__(self, initial: int, minimum: int = 1) -> None:
        import threading
        self._min = max(1, int(minimum))
        self._limit = max(self._min, int(initial))
        self._cond = threading.Condition()
        self._active = 0

    @property
    def limit(self) -> int:
        with self._cond:
            return self._limit

    @property
    def active(self) -> int:
        with self._cond:
            return self._active

    def acquire(self, timeout: float | None = None) -> bool:
        with self._cond:
            if not self._cond.wait_for(lambda: self._active < self._limit, timeout=timeout):
                return False
            self._active += 1
            return True

    def release(self) -> None:
        with self._cond:
            self._active = max(0, self._active - 1)
            self._cond.notify_all()

    def shrink(self, reason: str = "") -> None:
        with self._cond:
            if self._limit > self._min:
                self._limit -= 1
                logger.warning("SimSlotPool shrunk to %d: %s", self._limit, reason)
            self._cond.notify_all()

    def __enter__(self) -> "SimSlotPool":
        self.acquire()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.release()

