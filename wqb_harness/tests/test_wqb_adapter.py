"""Unit tests for Task 1: WQBAdapter, Exact-4 guard, and ProdCorrLock."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from wqb_harness.core.models import SimSettings
from wqb_harness.core.wqb_adapter import (
    BRAIN_API_URL,
    BatchSizeError,
    ProdCorrLock,
    WQBAdapter,
    parse_pnl_payload,
    parse_prod_corr_payload,
)


class _FakeResponse:
    def __init__(self, status_code: int = 200, json_data: Any = None, headers: dict[str, str] | None = None):
        self.status_code = status_code
        self._json = json_data
        self.headers = headers or {}
        self.text = "" if json_data is None else json.dumps(json_data)

    def json(self) -> Any:
        return self._json

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _FakeSession:
    def __init__(self, routes: dict[tuple[str, str], _FakeResponse]):
        self.routes = routes
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def get(self, url: str, **kwargs: Any) -> _FakeResponse:
        self.calls.append(("GET", url, kwargs))
        return self.routes[("GET", url)]

    def post(self, url: str, **kwargs: Any) -> _FakeResponse:
        self.calls.append(("POST", url, kwargs))
        return self.routes[("POST", url)]

    def patch(self, url: str, **kwargs: Any) -> _FakeResponse:
        self.calls.append(("PATCH", url, kwargs))
        return self.routes[("PATCH", url)]


def test_exact_4_batch_size_rejects_3_and_5(tmp_path: Path) -> None:
    adapter = WQBAdapter(data_dir=tmp_path, session=_FakeSession({}), legacy_root=tmp_path)
    settings = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")

    with pytest.raises(BatchSizeError):
        adapter.submit_multi_simulation(["rank(a)", "rank(b)", "rank(c)"], settings)

    with pytest.raises(BatchSizeError):
        adapter.submit_multi_simulation(["rank(a)", "rank(b)", "rank(c)", "rank(d)", "rank(e)"], settings)


def test_exact_4_multi_simulation_parses_results_and_margin_bps(tmp_path: Path) -> None:
    parent_url = f"{BRAIN_API_URL}/simulations/multi-123"
    routes: dict[tuple[str, str], _FakeResponse] = {
        ("POST", f"{BRAIN_API_URL}/simulations"): _FakeResponse(201, headers={"Location": parent_url}),
        ("GET", parent_url): _FakeResponse(200, {"children": ["c1", "c2", "c3", "c4"]}),
    }
    for idx in range(1, 5):
        alpha_id = f"ALP0000{idx}"
        routes[("GET", f"{BRAIN_API_URL}/simulations/c{idx}")] = _FakeResponse(200, {"alpha": alpha_id})
        routes[("GET", f"{BRAIN_API_URL}/alphas/{alpha_id}")] = _FakeResponse(
            200,
            {
                "id": alpha_id,
                "regular": {"code": f"rank(f{idx})"},
                "is": {
                    "sharpe": 1.2 + idx * 0.1,
                    "fitness": 0.9,
                    "turnover": 0.15,
                    "margin": 0.0012,  # 12 bps
                    "longCount": 120,
                    "shortCount": 110,
                    "checks": [{"name": "LOW_SHARPE", "result": "PASS"}],
                },
            },
        )
        routes[("GET", f"{BRAIN_API_URL}/alphas/{alpha_id}/recordsets/pnl")] = _FakeResponse(
            200,
            {
                "schema": {"properties": [{"name": "date"}, {"name": "pnl"}]},
                "records": [["2025-01-02", 100.0], ["2025-01-03", 125.0]],
            },
        )
        routes[("GET", f"{BRAIN_API_URL}/alphas/{alpha_id}/recordsets/yearly-stats")] = _FakeResponse(
            200,
            {
                "schema": {"properties": [{"name": "year"}, {"name": "sharpe"}]},
                "records": [[2024, 1.5]],
            },
        )

    adapter = WQBAdapter(data_dir=tmp_path, session=_FakeSession(routes), legacy_root=tmp_path)
    settings = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")
    results = adapter.submit_multi_simulation(
        ["rank(f1)", "rank(f2)", "rank(f3)", "rank(f4)"],
        settings,
    )

    assert len(results) == 4
    assert results[0].alpha_id == "ALP00001"
    assert results[0].margin_bps == pytest.approx(12.0)
    assert results[0].pnl_series == {"2025-01-02": 100.0, "2025-01-03": 125.0}
    assert results[0].yearly_stats == [{"year": 2024, "sharpe": 1.5}]


def test_prod_corr_lock_enforces_300s_cooldown(tmp_path: Path) -> None:
    clock = [1000.0]
    sleeps: list[float] = []

    def fake_time() -> float:
        return clock[0]

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    lock_file = tmp_path / "prod_corr_last_time.lock"
    lock = ProdCorrLock(lock_path=lock_file, cooldown_seconds=300.0, time_fn=fake_time, sleep_fn=fake_sleep)

    # First call proceeds immediately
    waited_1 = lock.acquire()
    assert waited_1 == pytest.approx(0.0)
    assert sleeps == []

    # Second call 50s later must wait 250s
    clock[0] += 50.0
    waited_2 = lock.acquire()
    assert waited_2 == pytest.approx(250.0)
    assert sleeps == [pytest.approx(250.0)]

    # Third call 305s after the second slot proceeds immediately
    clock[0] += 305.0
    waited_3 = lock.acquire()
    assert waited_3 == pytest.approx(0.0)


def test_check_prod_correlation_triggers_lock_and_parses_max(tmp_path: Path) -> None:
    clock = [2000.0]
    sleeps: list[float] = []
    lock = ProdCorrLock(
        lock_path=tmp_path / "prod_corr_last_time.lock",
        cooldown_seconds=300.0,
        time_fn=lambda: clock[0],
        sleep_fn=lambda s: (sleeps.append(s), clock.__setitem__(0, clock[0] + s)),
    )
    routes = {
        ("GET", f"{BRAIN_API_URL}/alphas/ABC12345/correlations/prod"): _FakeResponse(
            200, {"schema": {"max": 0.42}, "records": []}
        )
    }
    adapter = WQBAdapter(
        data_dir=tmp_path,
        session=_FakeSession(routes),
        prod_corr_lock=lock,
        legacy_root=tmp_path,
    )

    val1 = adapter.check_prod_correlation("ABC12345")
    clock[0] += 10.0
    val2 = adapter.check_prod_correlation("ABC12345")

    assert val1 == pytest.approx(0.42)
    assert val2 == pytest.approx(0.42)
    assert len(sleeps) == 1
    assert sleeps[0] == pytest.approx(290.0)


def test_phase1_forbids_submit_alpha_and_allows_mark_blue(tmp_path: Path) -> None:
    assert not hasattr(WQBAdapter, "submit_alpha")

    routes = {
        ("PATCH", f"{BRAIN_API_URL}/alphas/ABC12345"): _FakeResponse(200, {"id": "ABC12345", "color": "BLUE"})
    }
    sess = _FakeSession(routes)
    adapter = WQBAdapter(data_dir=tmp_path, session=sess, legacy_root=tmp_path)
    assert adapter.mark_alpha_blue("ABC12345", "Verified hypothesis") is True
    assert sess.calls[0][0] == "PATCH"
    assert sess.calls[0][2]["json"] == {"color": "BLUE", "regular": {"description": "Verified hypothesis"}}


def test_get_operators_caches_to_registry_json(tmp_path: Path) -> None:
    ops = [{"name": "ts_mean", "definition": "ts_mean(x, d)"}]
    routes = {("GET", f"{BRAIN_API_URL}/operators"): _FakeResponse(200, ops)}
    sess = _FakeSession(routes)
    adapter = WQBAdapter(data_dir=tmp_path, session=sess, legacy_root=tmp_path)

    first = adapter.get_operators()
    second = adapter.get_operators()
    assert first == ops
    assert second == ops
    assert (tmp_path / "operators_registry.json").is_file()
    assert len(sess.calls) == 1  # Second call served from disk cache


def test_parse_helpers_handle_dataframe_from_legacy_ace_lib() -> None:
    pnl_df = pd.DataFrame(
        {"pnl": [10.0, 25.5], "alpha_id": ["A1", "A1"]},
        index=pd.to_datetime(["2025-01-02", "2025-01-03"]),
    )
    assert parse_pnl_payload(pnl_df) == {"2025-01-02": 10.0, "2025-01-03": 25.5}

    corr_df = pd.DataFrame({"correlation": [0.15, 0.63, 0.41]})
    assert parse_prod_corr_payload(corr_df) == pytest.approx(0.63)


def test_sync_os_alphas_populates_pnl_and_field_usage(tmp_path: Path) -> None:
    from wqb_harness.core.storage import StorageManager

    routes = {
        ("GET", f"{BRAIN_API_URL}/users/self/alphas"): _FakeResponse(
            200,
            {
                "count": 1,
                "results": [
                    {
                        "id": "OS999999",
                        "dateSubmitted": "2026-10-15T12:00:00Z",
                        "settings": {"region": "USA", "universe": "TOP3000", "delay": 1},
                        "regular": {"code": "rank(ts_mean(ebitda / assets, 20))"},
                    }
                ],
            },
        ),
        ("GET", f"{BRAIN_API_URL}/alphas/OS999999/recordsets/pnl"): _FakeResponse(
            200,
            {
                "schema": {"properties": [{"name": "date"}, {"name": "pnl"}]},
                "records": [["2025-01-02", 10.0], ["2025-01-03", 18.0]],
            },
        ),
    }
    storage = StorageManager(db_path=tmp_path / "sync_test.db")
    adapter = WQBAdapter(data_dir=tmp_path, session=_FakeSession(routes), legacy_root=tmp_path)

    synced = adapter.sync_os_alphas("USA", storage)
    assert synced == 1
    assert storage.get_os_pnls("USA") == {"OS999999": {"2025-01-02": 10.0, "2025-01-03": 18.0}}

    # Second call should be incremental (0 newly synced when fresh)
    assert adapter.sync_os_alphas("USA", storage, stale_days=7) == 0

    # Backdate updated_at by 10 days -> stale_days=7 should automatically refresh it
    with storage._connect() as conn:
        conn.execute("UPDATE os_alphas_pnl SET updated_at = '2026-01-01 00:00:00' WHERE alpha_id = 'OS999999'")
    assert adapter.sync_os_alphas("USA", storage, stale_days=7) == 1


def test_authenticate_fast_fails_by_default_and_bridges_persona_when_enabled(tmp_path: Path) -> None:
    from types import SimpleNamespace
    from wqb_harness.core.wqb_adapter import WQBAuthError

    def failing_start_session(**_kwargs: Any) -> Any:
        raise RuntimeError("BRAIN authentication requires attention (HTTP 401)")

    fake_brain_runtime = SimpleNamespace(start_session=failing_start_session)

    # Default allow_interactive_persona=False -> fast fail
    adapter_fast = WQBAdapter(
        data_dir=tmp_path,
        legacy_root=tmp_path,
        brain_runtime_mod=fake_brain_runtime,
    )
    with pytest.raises(WQBAuthError):
        adapter_fast.authenticate()

    # allow_interactive_persona=True -> bridges to BrainSessionProvider & polls complete_biometric
    prompted_urls: list[str] = []
    sleeps: list[float] = []
    fake_live_session = _FakeSession({})

    class _FakeBrainSessionProvider:
        def __init__(self, root: Path, credentials_loader: Any = None) -> None:
            self.attempts = 0

        def create_session(self) -> dict[str, Any]:
            return {
                "success": False,
                "session_id": "brain_test123",
                "requires_biometric": True,
                "biometric_url": "https://api.worldquantbrain.com/authentication/persona",
            }

        def complete_biometric(self, session_id: str) -> dict[str, Any]:
            self.attempts += 1
            if self.attempts < 2:
                return {"success": False, "requires_biometric": True}
            return {"success": True, "session_id": session_id}

        def get_session(self, session_id: str) -> dict[str, Any]:
            return {"session": fake_live_session, "username": "test@example.com"}

    fake_provider_mod = SimpleNamespace(BrainSessionProvider=_FakeBrainSessionProvider)
    adapter_persona = WQBAdapter(
        data_dir=tmp_path,
        legacy_root=tmp_path,
        brain_runtime_mod=fake_brain_runtime,
        session_provider_mod=fake_provider_mod,
    )

    assert (
        adapter_persona.authenticate(
            allow_interactive_persona=True,
            persona_poll_interval=1.0,
            persona_timeout_seconds=10.0,
            persona_prompt_cb=prompted_urls.append,
            sleep_fn=sleeps.append,
        )
        is True
    )
    assert adapter_persona.session is fake_live_session
    assert prompted_urls == ["https://api.worldquantbrain.com/authentication/persona"]
    assert sleeps == [1.0, 1.0]


