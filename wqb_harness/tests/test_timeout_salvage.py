"""Regression: a poll-timeout must not destroy a batch that already finished.

Measured on EUR/D1: a multi-simulation sat at progress 0.35 for ~30 minutes, then
reported COMPLETE with its children - but the timeout handler had already DELETEed
the parent. The children's alphas existed on the platform and were thrown away.
"""
from __future__ import annotations

from wqb_harness.core import wqb_adapter
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.wqb_adapter import WQBAdapter


class _Resp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.headers = {}
        self.text = ""

    def json(self):
        return self._payload


class _Http:
    """Parent poll always times out; the salvage read reports ready children."""

    def __init__(self, children):
        self.children = children
        self.cancelled = []
        self.salvage_calls = 0

    def _get_session(self):
        return None

    def request(self, method, url, **kw):
        if method == "GET":
            self.salvage_calls += 1
            return _Resp({"children": self.children})
        return _Resp({})

    def poll(self, url, *, max_wait_s, done):
        from wqb_harness.core.http_client import WQBPollTimeoutError
        raise WQBPollTimeoutError("Poll timed out")


def _adapter(http):
    a = WQBAdapter.__new__(WQBAdapter)
    a.http = http
    a.cfg = {"simulation": {"poll_max_wait_seconds": 1, "cancel_on_timeout": True},
             "regions": {}, "batch_size": 2}
    a.storage = None
    return a


def test_salvage_returns_children_when_parent_finished():
    http = _Http(["child-a", "child-b"])
    assert _adapter(http)._salvage_children("loc") == ["child-a", "child-b"]
    assert http.salvage_calls == 1


def test_salvage_is_empty_when_parent_still_running():
    assert _adapter(_Http([]))._salvage_children("loc") == []


def test_salvage_never_raises_on_404():
    class _Boom:
        def _get_session(self):
            return None

        def request(self, *a, **kw):
            raise RuntimeError("404 Client Error")

    assert _adapter(_Boom())._salvage_children("loc") == []
