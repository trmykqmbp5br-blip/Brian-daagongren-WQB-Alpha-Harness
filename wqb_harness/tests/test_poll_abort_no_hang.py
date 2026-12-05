"""Regression: an aborted batch must not hang at interpreter shutdown.

Measured failure this locks down: one child raised WQBPollTimeoutError, the batch
re-raised, and the process then hung AFTER printing the traceback - main thread in
_python_exit -> Thread.join while a sibling was still inside BrainHttp.poll. The
sibling slept out its full poll budget because the wait was a plain sleep.
"""
from __future__ import annotations

import threading
import time

import pytest

from wqb_harness.core.http_client import (
    BrainHttp,
    RetryPolicy,
    WQBPollAborted,
    WQBPollTimeoutError,
)


class _Resp:
    status_code = 200
    headers: dict = {}
    text = "{}"

    def json(self):
        return {"status": "RUNNING"}

    def raise_for_status(self):
        return None


class _Session:
    def request(self, *a, **kw):
        return _Resp()


def _http():
    return BrainHttp(lambda: _Session(), policy=RetryPolicy(), cfg={}, sleep_fn=lambda s: None)


def test_aborted_poll_is_a_timeout_subclass():
    """Cleanup paths catch WQBPollTimeoutError; aborting must not bypass them."""
    assert issubclass(WQBPollAborted, WQBPollTimeoutError)


def test_poll_returns_early_when_abort_already_set():
    http = _http()
    http._poll_abort.set()
    started = time.time()
    with pytest.raises(WQBPollAborted):
        http.poll("https://example.invalid/x", max_wait_s=1800, done=lambda r: False)
    assert time.time() - started < 5


def test_abort_interrupts_a_parked_poller():
    """A sibling aborting mid-wait must free this poller immediately."""
    # No sleep_fn: exercise the real interruptible path the adapter uses.
    http = BrainHttp(lambda: _Session(), policy=RetryPolicy(), cfg={})
    result = {}

    def _poll():
        try:
            http.poll("https://example.invalid/y", max_wait_s=1800, done=lambda r: False)
        except WQBPollAborted:
            result["aborted"] = True

    t = threading.Thread(target=_poll, daemon=True)
    t.start()
    time.sleep(0.3)          # let it enter the wait
    http._poll_abort.set()   # what the adapter now does before re-raising
    t.join(timeout=10)
    assert not t.is_alive(), "poller did not observe the abort - it would hang shutdown"
    assert result.get("aborted") is True


def test_cleared_flag_lets_polling_continue():
    http = _http()
    http._poll_abort.set()
    http._poll_abort.clear()
    with pytest.raises(WQBPollTimeoutError):
        http.poll("https://example.invalid/z", max_wait_s=0.001, done=lambda r: False)
