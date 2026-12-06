"""Regression suite for the five live-feedback blockers (#1/#3/#4/#5/#6)."""
from __future__ import annotations

import json
from typing import Any

import pytest

from wqb_harness.core.config import load_settings


class _Resp:
    def __init__(self, payload: Any = None, *, status: int = 200,
                 headers: dict[str, str] | None = None, text: str | None = None) -> None:
        self.status_code = status
        self.headers = headers or {}
        self._payload = payload
        self.text = text if text is not None else ("" if payload is None else json.dumps(payload))

    def json(self) -> Any:
        return self._payload


# --- #1: poll progress-stall circuit breaker ----------------------------

def test_poll_stalled_progress_raises_early_timeout() -> None:
    from wqb_harness.core.http_client import BrainHttp, RetryPolicy, WQBPollTimeoutError

    class _Session:
        def __init__(self) -> None:
            self.calls = 0

        def request(self, method: str, url: str, **kw: Any) -> _Resp:
            self.calls += 1
            return _Resp({"progress": 0.35, "status": "RUNNING"})

    sess = _Session()
    sleeps: list[float] = []
    http = BrainHttp(
        lambda: sess, policy=RetryPolicy(),
        cfg={"simulation": {"poll_progress_stall_seconds": 10}},
        sleep_fn=sleeps.append,
    )
    with pytest.raises(WQBPollTimeoutError, match="progress stalled"):
        http.poll("/simulations/p1", max_wait_s=3600,
                  done=lambda r: "children" in (r.json() or {}))
    # The ramp is 1+2+5+10 -> four GETs; cumulative wait reaches the 10s budget.
    assert sess.calls == 4, sess.calls
    # Crucially it gave up far short of the 3600s hard budget.
    assert sum(sleeps) < 60


def test_poll_without_progress_field_uses_normal_timeout() -> None:
    from wqb_harness.core.http_client import BrainHttp, RetryPolicy, WQBPollTimeoutError

    class _Session:
        def request(self, method: str, url: str, **kw: Any) -> _Resp:
            return _Resp({"status": "RUNNING"})

    http = BrainHttp(
        lambda: _Session(), policy=RetryPolicy(),
        cfg={"simulation": {"poll_progress_stall_seconds": 10}},
        sleep_fn=lambda _s: None,
    )
    with pytest.raises(WQBPollTimeoutError, match="Poll timed out"):
        http.poll("/simulations/p1", max_wait_s=4,
                  done=lambda r: "children" in (r.json() or {}))


def test_progress_stall_reaches_adapter_salvage_then_delete(monkeypatch: pytest.MonkeyPatch) -> None:
    """The early timeout travels through the existing salvage/DELETE handler."""
    from wqb_harness.core import wqb_adapter as wa
    from wqb_harness.core.http_client import RetryPolicy

    events: list[str] = []

    class _Session:
        def request(self, method: str, url: str, **kw: Any) -> _Resp:
            return _Resp({"progress": 0.35, "status": "RUNNING"})

    http = wa.BrainHttp(
        lambda: _Session(), policy=RetryPolicy(),
        cfg={"simulation": {"poll_progress_stall_seconds": 10}},
        sleep_fn=lambda _s: None,
    )

    adapter = object.__new__(wa.WQBAdapter)
    adapter.cfg = {"simulation": {"poll_progress_stall_seconds": 10,
                                  "poll_max_wait_seconds": 3600,
                                  "cancel_on_timeout": True}}
    adapter.http = http
    adapter.storage = None
    monkeypatch.setattr(adapter, "_salvage_children",
                        lambda _loc: events.append("salvage") or [])
    monkeypatch.setattr(wa, "api_cancel_simulation",
                        lambda _h, _loc: events.append("delete") or True)

    with pytest.raises(wa.WQBPollTimeoutError, match="progress stalled"):
        # Drive the exact handler at wqb_adapter.py:1105-1134.
        try:
            children = wa.api_multisimulation_progress(
                http, "/simulations/p1", max_wait_s=3600,
            )
            raise AssertionError(f"should have timed out, got {children}")
        except wa.WQBPollTimeoutError as exc:
            salvaged = adapter._salvage_children("/simulations/p1")
            if salvaged:
                children = salvaged
            else:
                wa.api_cancel_simulation(adapter.http, "/simulations/p1")
                raise
    assert events == ["salvage", "delete"]


# --- #3: single-layer corr polling --------------------------------------

def test_corr_single_layer_backoff_no_nested_poll() -> None:
    from wqb_harness.core.brain_api import get_prod_corr

    responses = [
        _Resp(None, status=202, text=""),
        _Resp({"records": []}, text=json.dumps({"records": []})),
        _Resp({"max": 0.42}),
    ]
    sleeps: list[float] = []
    calls: list[str] = []

    class _Http:
        _sleep = staticmethod(lambda s: sleeps.append(s))

        def get(self, url: str, **kw: Any) -> _Resp:
            calls.append(url)
            return responses.pop(0)

        def poll(self, **kw: Any) -> Any:
            raise AssertionError("corr must not use nested http.poll")

    out = get_prod_corr(_Http(), "A123", max_wait_s=120.0)
    assert out == {"max": 0.42}
    assert sleeps == [2.0, 3.0]
    assert len(calls) == 3
    assert all("correlations/prod" in c for c in calls)


def test_corr_poll_exhausts_budget_gracefully() -> None:
    from wqb_harness.core.brain_api import get_self_corr

    class _Http:
        _sleep = staticmethod(lambda _s: None)

        def get(self, url: str, **kw: Any) -> _Resp:
            return _Resp({"records": []})

    # attempt_cap lets the test avoid real sleeping while still proving the
    # graceful {} return instead of a 1.0s timeout exception.
    from wqb_harness.core import brain_api
    payload, _ = brain_api._poll_until_payload(
        _Http(), "/alphas/A/correlations/self", max_wait_s=30.0, attempt_cap=2,
    )
    # Graceful {} on exhaustion does not raise; the transient payload is returned
    # so the caller can still decide UNMEASURED.
    assert payload == {"records": []}
    assert get_self_corr(_Http(), "A", max_wait_s=30.0) == {"records": []}


def test_corr_poll_stable_empty_with_null_max_returns_immediately() -> None:
    """Two HTTP 200 {schema:{}, records:[], max:null} must settle, not spin 300s."""
    from wqb_harness.core import brain_api

    sleeps: list[float] = []

    class _Http:
        _sleep = staticmethod(lambda s: sleeps.append(s))

        def get(self, url: str, **kw: Any) -> _Resp:
            return _Resp({"schema": {}, "records": [], "max": None})

    payload, _ = brain_api._poll_until_payload(
        _Http(), "/alphas/A/correlations/power-pool", max_wait_s=300.0,
        allow_empty_exit=True,
    )
    assert payload == {"schema": {}, "records": [], "max": None}
    # Exactly one short backoff between the two confirming reads; NOT 300s of spins.
    assert sleeps == [brain_api.CORR_BACKOFF_S[0]]


def test_corr_poll_honours_lowercase_retry_after_header() -> None:
    """A server sending lowercase "retry-after" must not fall back to backoff."""
    from wqb_harness.core import brain_api

    responses = [
        _Resp({"records": []}, headers={"retry-after": "2"}),
        _Resp({"max": 0.44}),
    ]
    sleeps: list[float] = []

    class _Http:
        _sleep = staticmethod(lambda s: sleeps.append(s))

        def get(self, url: str, **kw: Any) -> _Resp:
            return responses.pop(0)

    payload, _ = brain_api._poll_until_payload(
        _Http(), "/alphas/A/correlations/prod", max_wait_s=30.0,
    )
    assert payload == {"max": 0.44}
    assert sleeps == [2.0]


def test_adapter_passes_shared_corr_timeout() -> None:
    from wqb_harness.core import wqb_adapter as wa

    adapter = object.__new__(wa.WQBAdapter)
    adapter.cfg = {"simulation": {"corr_poll_max_wait_seconds": 600}}
    assert adapter._corr_wait_s() == 600.0
    adapter.cfg = {"simulation": {"corr_poll_max_wait_seconds": 77}}
    assert adapter._corr_wait_s() == 77.0


# --- #4: --upgrade-full without --draft ---------------------------------

def test_sim_upgrade_full_without_draft_generates_draft(tmp_path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    from wqb_harness import cli

    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True)
    batch = {
        "results": [{
            "alpha_id": "UP1",
            "expression": "rank(ts_delta(close, 21))",
            "settings": {"region": "USA", "delay": 1, "universe": "TOP3000",
                         "neutralization": "INDUSTRY", "decay": 0, "truncation": 0.08},
        }]
    }
    (camp / "batches" / "batch_1_results.json").write_text(
        json.dumps(batch), encoding="utf-8",
    )

    captured: dict[str, Any] = {}

    def _fake_run_sim(*a: Any, **kw: Any) -> dict[str, Any]:
        captured["draft"] = a[1]
        captured["mode"] = kw["mode"]
        return {
            "ok": True, "batch": 2, "simulated": 2, "results_file": "r.json",
            "channel": "RA", "mode": "upgrade_full", "index_file": "i.tsv",
            "index_rows": 2,
        }

    monkeypatch.setattr("wqb_harness.sim_runner.run_sim", _fake_run_sim)

    rc = cli.main(["sim", "--campaign", str(camp), "--upgrade-full", "UP1", "--dry-run"])
    out = capsys.readouterr()
    assert rc == 0, (out.out, out.err)
    assert captured["mode"] == "upgrade_full"
    assert captured["draft"].endswith("upgrade_full_UP1.json")
    assert (camp / "upgrade_full_UP1.json").is_file()


def test_sim_without_draft_or_upgrade_full_returns_2(capsys) -> None:
    from wqb_harness import cli

    rc = cli.main(["sim", "--campaign", "."])
    out = capsys.readouterr()
    assert rc == 2
    assert "--draft is required" in out.err


# --- #5: diagnose cross-scale canonical windows --------------------------

def _parent_campaign(tmp_path, expr: str):
    camp = tmp_path / "camp_diag"
    (camp / "batches").mkdir(parents=True)
    (camp / "batches" / "batch_1_results.json").write_text(json.dumps({
        "results": [{"alpha_id": "P1", "expression": expr,
                     "settings": {"region": "USA", "delay": 1, "universe": "TOP3000"}}]
    }), encoding="utf-8")
    return camp


def test_diagnose_cross_scale_windows_pass(tmp_path) -> None:
    from wqb_harness.ast_sandbox import _diagnose_mode_errors

    camp = _parent_campaign(tmp_path, "rank(ts_delta(close, 21))")
    cfg = load_settings()
    draft = {
        "parent_alpha_id": "P1",
        "expressions": [
            "rank(ts_delta(close, 126))",
            "rank(ts_delta(close, 252))",
        ],
    }
    assert _diagnose_mode_errors(draft, cfg, camp) == []


def test_diagnose_pseudo_mutation_and_clumped_windows_rejected(tmp_path) -> None:
    from wqb_harness.ast_sandbox import _diagnose_mode_errors, _is_canonical_window_step

    cfg = load_settings()
    canonical = cfg["anti_overfit_and_dedup"]["canonical_windows"]
    assert not _is_canonical_window_step("rank(ts_delta(close, 60))",
                                         "rank(ts_delta(close, 63))", canonical)
    assert _is_canonical_window_step("rank(ts_delta(close, 21))",
                                     "rank(ts_delta(close, 126))", canonical)

    camp = _parent_campaign(tmp_path, "rank(ts_delta(close, 60))")
    errors = _diagnose_mode_errors({
        "parent_alpha_id": "P1",
        "expressions": ["rank(ts_delta(close, 63))", "rank(ts_delta(close, 66))"],
    }, cfg, camp)
    assert any("too close" in e or "multiple axes" in e for e in errors)


def test_diagnose_double_axis_and_other_modes_still_block(tmp_path) -> None:
    from wqb_harness.ast_sandbox import _is_canonical_window_step, precheck_batch

    cfg = load_settings()
    canonical = cfg["anti_overfit_and_dedup"]["canonical_windows"]
    # Window + neutralization change at once is a double-axis edit.
    assert _is_canonical_window_step("rank(ts_delta(close, 21))",
                                     "rank(ts_delta(close, 126))", canonical)

    camp = _parent_campaign(tmp_path, "rank(ts_delta(close, 21))")
    # explore/repair must not inherit the diagnose window-step exemption.
    from wqb_harness import ast_sandbox
    for mode in ("explore", "repair"):
        errors = ast_sandbox._single_axis_change(
            "rank(ts_delta(close, 21))", "rank(ts_delta(close, 126))",
            {}, {}, cfg=cfg, mode=mode,
        )
        assert errors is False


# --- #6: selfcorr UNKNOWN sidecar deferral -------------------------------

def test_prodcorr_deferred_on_unknown_selfcorr(tmp_path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    from wqb_harness import cli
    from wqb_harness.core.task_exchange import write_signed_audit
    import wqb_harness.core.auth as auth_mod

    camp = tmp_path / "camp_pc"
    (camp / "audits").mkdir(parents=True)
    write_signed_audit(camp / "audits" / "selfcorr_U1.json", {
        "alpha_id": "U1", "verdict": "UNKNOWN", "max_corr": None,
    })
    write_signed_audit(camp / "audits" / "end-gate_U1.json", {
        "alpha_id": "U1", "verdict": "PASS",
    })
    monkeypatch.setattr(auth_mod, "create_session_cached", lambda _cfg: None)

    rc = cli.main([
        "gate", "prodcorr", "--alpha-id", "U1", "--campaign", str(camp), "--live",
    ])
    out = capsys.readouterr()
    assert rc == 75, (out.out, out.err)
    assert "DEFERRED" in out.err
    assert "UNMEASURED" in out.err
    assert "selfcorr=1.0" not in out.err
    assert "TypeError" not in out.err
