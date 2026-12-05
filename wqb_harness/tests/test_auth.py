"""Unit tests for T03 clean auth and BRAIN endpoint wrappers (offline)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core import auth as auth_mod
from wqb_harness.core.auth import BrainSession, create_session, load_credentials
from wqb_harness.core.brain_api import (
    get_alpha_pnl, get_alpha_yearly_stats, get_datafields, get_operators,
    get_prod_corr, get_simulation_result_json, set_alpha_properties, start_simulation,
)
from wqb_harness.core.http_client import WQBAuthError


class FakeResp:
    def __init__(self, status: int, data: Any = None, headers: dict[str, str] | None = None):
        self.status_code = status
        self._data = data
        self.headers = headers or {}
        self.text = "" if data is None else json.dumps(data)

    def json(self) -> Any:
        return self._data


class FakeHttp:
    def __init__(self, resp: FakeResp):
        self.resp = resp
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def request(self, method: str, url: str, **kw: Any) -> FakeResp:
        self.calls.append((method, url, kw))
        return self.resp

    def poll(self, url: str, *, max_wait_s: float, done: Any) -> FakeResp:
        return self.request("GET", url)

    def get(self, url: str, **kw: Any) -> FakeResp:
        return self.request("GET", url, **kw)


def test_load_credentials_env_first(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("WQB_EMAIL", "env_user@example.com")
    monkeypatch.setenv("WQB_PASSWORD", "env_pass")
    cfg = {"auth": {"credentials_file": str(tmp_path / "missing.json")}}
    assert load_credentials(cfg) == ("env_user@example.com", "env_pass")


def test_load_credentials_from_config_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("WQB_EMAIL", raising=False)
    monkeypatch.delenv("WQB_PASSWORD", raising=False)
    path = tmp_path / "creds.json"
    path.write_text(json.dumps({"credentials": {"email": "file_user@example.com", "password": "secret"}}), encoding="utf-8")
    cfg = {"auth": {"credentials_file": str(path)}}
    assert load_credentials(cfg) == ("file_user@example.com", "secret")


def test_create_session_success_and_biometric(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WQB_EMAIL", "u@example.com")
    monkeypatch.setenv("WQB_PASSWORD", "p")
    prompted: list[str] = []
    sleeps: list[float] = []
    posts: list[str] = []

    class FakeSession:
        def __init__(self) -> None:
            self.auth: Any = None
            self.closed = False

        def post(self, url: str, **kw: Any) -> FakeResp:
            posts.append(url)
            if len(posts) == 1:
                return FakeResp(401, headers={"WWW-Authenticate": "persona", "Location": "/authentication/persona"})
            return FakeResp(201)

        def close(self) -> None:
            self.closed = True

    session = create_session(
        {},
        on_biometric=prompted.append,
        biometric_timeout_s=10,
        sleep_fn=sleeps.append,
        session_factory=FakeSession,
    )
    assert isinstance(session, FakeSession)
    assert prompted == ["https://api.worldquantbrain.com/authentication/persona"]
    assert sleeps == [2.0]
    assert len(posts) == 2


def test_create_session_non_persona_401_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WQB_EMAIL", "u@example.com")
    monkeypatch.setenv("WQB_PASSWORD", "p")

    class FakeSession:
        def __init__(self) -> None:
            self.auth: Any = None

        def post(self, url: str, **kw: Any) -> FakeResp:
            return FakeResp(401)

        def close(self) -> None:
            pass

    with pytest.raises(WQBAuthError):
        create_session({}, session_factory=FakeSession)


def test_brain_api_endpoints_use_expected_methods_and_urls() -> None:
    http = FakeHttp(FakeResp(200, {"results": [], "count": 0, "children": ["c1"]}))
    assert start_simulation(http, [{"a": 1}]) is http.resp
    assert http.calls[-1][0] == "POST"
    assert http.calls[-1][1].endswith("/simulations")
    assert get_datafields(http, dataset_id="fundamental6") == []
    assert http.calls[-1][0] == "GET" and "data-fields" in http.calls[-1][1]
    assert get_operators(http) == []
    assert http.calls[-1][1].endswith("/operators")
    assert get_simulation_result_json(http, "A1") == {"results": [], "count": 0, "children": ["c1"]}
    assert get_alpha_pnl(http, "A1") == {"results": [], "count": 0, "children": ["c1"]}
    assert get_alpha_yearly_stats(http, "A1") == []
    assert get_prod_corr(http, "A1") == {"results": [], "count": 0, "children": ["c1"]}
    resp = set_alpha_properties(http, "A1", color="BLUE", regular_desc="desc")
    assert resp is http.resp
    assert http.calls[-1][2]["json"] == {"color": "BLUE", "regular": {"description": "desc"}}
