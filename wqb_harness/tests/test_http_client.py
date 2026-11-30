"""Unit tests for T02 robust BrainHttp layer (all offline)."""
from __future__ import annotations

from typing import Any

import pytest

from wqb_harness.core.http_client import (
    BrainHttp, RetryPolicy, WQBAuthError, WQBConcurrencyLimitError,
    WQBPollTimeoutError, WQBRateLimitError, WQBQuotaExceededError,
)


class FakeResponse:
    def __init__(self, status: int, json_data: Any = None, headers: dict[str, str] | None = None, text: str | None = None):
        self.status_code = status
        self._json = json_data
        self.headers = headers or {}
        self.text = text if text is not None else ("" if json_data is None else str(json_data))

    def json(self) -> Any:
        return self._json

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError("HTTP " + str(self.status_code))


class FakeSession:
    def __init__(self, script: list[FakeResponse | Exception]):
        # Share the script so re-authenticated sessions continue the same sequence.
        self.script = script
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def request(self, method: str, url: str, **kw: Any) -> FakeResponse:
        self.calls.append((method, url, kw))
        item = self.script.pop(0) if self.script else FakeResponse(200)
        if isinstance(item, Exception):
            raise item
        return item


def _client(script: list[FakeResponse | Exception], **policy_kw: Any):
    sleeps: list[float] = []
    sessions: list[FakeSession] = []

    def factory() -> FakeSession:
        sess = FakeSession(script)
        sessions.append(sess)
        return sess

    client = BrainHttp(
        session_factory=factory,
        policy=RetryPolicy(max_attempts=4, base_delay=1.0, max_delay=5.0, **policy_kw),
        cfg={"http": {}},
        sleep_fn=sleeps.append,
    )
    return client, sleeps, sessions


def test_401_reauthenticates_once_then_succeeds() -> None:
    client, sleeps, sessions = _client([FakeResponse(401), FakeResponse(200, {"ok": True})])
    reauths: list[int] = []
    client._reauth_hook = lambda: reauths.append(1)
    resp = client.request("GET", "/thing")
    assert resp.status_code == 200
    assert len(reauths) == 1
    assert len(sessions) >= 2
    assert sleeps


def test_401_twice_raises_auth_error() -> None:
    client, _, _ = _client([FakeResponse(401), FakeResponse(401)])
    with pytest.raises(WQBAuthError):
        client.request("GET", "/thing")


def test_429_with_retry_after_uses_header() -> None:
    client, sleeps, _ = _client([FakeResponse(429, headers={"Retry-After": "3"}), FakeResponse(200)])
    client.request("GET", "/thing")
    assert sleeps == [3.0]


def test_429_without_retry_after_backs_off_then_raises() -> None:
    client, sleeps, _ = _client([FakeResponse(429) for _ in range(4)])
    with pytest.raises(WQBRateLimitError):
        client.request("GET", "/thing")
    assert len(sleeps) == 3
    assert all(0.8 <= s / (2 ** i) <= 1.2 for i, s in enumerate(sleeps))


def test_503_three_times_then_success() -> None:
    client, sleeps, _ = _client([FakeResponse(503), FakeResponse(503), FakeResponse(503), FakeResponse(200)])
    assert client.request("GET", "/thing").status_code == 200
    assert len(sleeps) == 3


def test_retry_exhaustion_raises() -> None:
    client, _, _ = _client([FakeResponse(503) for _ in range(4)])
    with pytest.raises(RuntimeError):
        client.request("GET", "/thing")


def test_quota_marker_raises_dedicated_error() -> None:
    client, _, _ = _client([FakeResponse(400, text="SIMULATION_LIMIT reached")])
    with pytest.raises(WQBQuotaExceededError):
        client.request("GET", "/thing")


def test_concurrency_marker_raises_dedicated_error() -> None:
    client, _, _ = _client([FakeResponse(400, text="CONCURRENT simulation limit")])
    with pytest.raises(WQBConcurrencyLimitError):
        client.request("GET", "/thing")


def test_poll_timeout() -> None:
    client, sleeps, _ = _client([FakeResponse(200, {"status": "PENDING"}, headers={"Retry-After": "2"}) for _ in range(10)])
    with pytest.raises(WQBPollTimeoutError):
        client.poll("/progress", max_wait_s=4, done=lambda r: "children" in (r.json() or {}))
    assert sleeps == [2.0, 2.0]


def test_recorder_scrubs_sensitive_data() -> None:
    recorded: list[dict[str, Any]] = []
    sleeps: list[float] = []
    resp = FakeResponse(200, {"ok": True})
    resp.headers = {"Set-Cookie": "secret", "X-Trace": "abc"}
    resp.text = "contact user@example.com for help"
    sess = FakeSession([resp])
    client = BrainHttp(
        session_factory=lambda: sess,
        policy=RetryPolicy(max_attempts=2),
        cfg={"http": {}},
        sleep_fn=sleeps.append,
        recorder=recorded.append,
    )
    client.request("GET", "/thing")
    assert len(recorded) == 1
    rec = recorded[0]
    assert "set-cookie" not in {k.lower() for k in rec["headers"]}
    assert "abc" in rec["headers"].values()
    assert "***@***" in rec["body"]
    assert "user@example.com" not in rec["body"]
