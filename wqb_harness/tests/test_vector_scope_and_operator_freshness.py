"""Regression tests for vector-scope reset, pure-AST vector guards, and operator freshness.

Requirements:
1. in_vec must not leak through non-vec_* calls (ts_*/group_*/cross-section).
2. NON_VECTOR_OP_INSIDE_VEC blocks matrix ops nested inside vec_* without any
   datafields_cache; EVENT_INPUT_IN_TS_BACKFILL blocks event first arguments.
3. Live backtests refresh the /operators whitelist (7-day TTL) before precheck.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from wqb_harness.core.ast_corrector import _parse_fastexpr
from wqb_harness.core.expression_gate import (
    _EVENT_EXPR_OPS,
    _VECTOR_ELEMENTWISE_OPS,
    _check_vector_scope,
    _find_bare_vector_fields,
)


# --- 1. scope reset ---------------------------------------------------------

def test_in_vec_does_not_leak_through_ts_op():
    # ts_mean is MATRIX output; the vector field inside it is still bare.
    expr = "vec_avg(ts_mean(vec_f, 5))"
    assert _find_bare_vector_fields(expr, {"vec_f"}) == {"vec_f"}


def test_in_vec_does_not_leak_through_group_or_rank():
    assert _find_bare_vector_fields("vec_avg(rank(vec_f))", {"vec_f"}) == {"vec_f"}
    assert _find_bare_vector_fields("vec_avg(group_mean(vec_f, sector))", {"vec_f"}) == {"vec_f"}


def test_vec_context_passes_through_elementwise_and_binop():
    # Element-wise whitelist and BinOp/UnaryOp keep the vector context.
    assert _find_bare_vector_fields("vec_avg(abs(vec_f))", {"vec_f"}) == set()
    assert _find_bare_vector_fields("vec_avg(log(vec_f) + sqrt(vec_f))", {"vec_f"}) == set()
    assert _VECTOR_ELEMENTWISE_OPS == {"abs", "log", "sqrt", "sign"}


def test_vec_context_starts_only_at_vec_op():
    # A bare vec field under a non-vec operator is rejected even if a vec_*
    # appears elsewhere in the same expression (old in_vec or-leak bug).
    expr = "add(vec_avg(vec_f), ts_mean(vec_f, 5))"
    assert _find_bare_vector_fields(expr, {"vec_f"}) == {"vec_f"}


# --- 2. pure AST structural guard ------------------------------------------

BAD_VEC_SCOPE = [
    "vec_max(ts_mean(vec_f, 5))",
    "vec_avg(rank(vec_f))",
    "vec_max(group_rank(vec_f, sector))",
    "vec_avg(zscore(vec_f))",
    "vec_avg(winsorize(vec_f))",
    "vec_avg(quantile(vec_f))",
    "vec_avg(scale(vec_f))",
    "vec_avg(trade_when(vec_f > 0, vec_f, -1))",
    "vec_avg(abs(ts_delta(vec_f, 5)))",
]
GOOD_VEC_SCOPE = [
    "vec_avg(abs(vec_f))",
    "vec_avg(log(vec_f))",
    "vec_avg(sign(vec_f) + sqrt(vec_f))",
    "rank(ts_backfill(vec_max(vec_f), 60))",
    "rank(ts_delta(vec_avg(vec_f), 5))",
]


@pytest.mark.parametrize("expr", BAD_VEC_SCOPE)
def test_non_vector_op_inside_vec_rejected_offline(expr):
    errs = _check_vector_scope(expr)
    assert any("NON_VECTOR_OP_INSIDE_VEC" in e for e in errs), (expr, errs)


@pytest.mark.parametrize("expr", GOOD_VEC_SCOPE)
def test_valid_vector_scope_accepted_offline(expr):
    assert _check_vector_scope(expr) == [], (expr, _check_vector_scope(expr))


def test_vector_guard_needs_no_storage_or_cache():
    # Pure AST: no StorageManager, no datafields_cache, no network.
    r = _check_vector_scope("vec_max(ts_mean(vec_f, 5))")
    assert r and "ts_backfill(vec_max(field), d)" in r[0]


BAD_BACKFILL = [
    "ts_backfill(close > 10, 60)",
    "ts_backfill(close < 10, 60)",
    "ts_backfill(close == 10, 60)",
    "ts_backfill(close > 10 && volume > 0, 60)",
    "ts_backfill(close > 10 || volume > 0, 60)",
    "ts_backfill(is_nan(close), 60)",
]


@pytest.mark.parametrize("expr", BAD_BACKFILL)
def test_event_input_in_ts_backfill_rejected(expr):
    errs = _check_vector_scope(expr)
    assert any("EVENT_INPUT_IN_TS_BACKFILL" in e for e in errs), (expr, errs)


def test_numeric_ts_backfill_accepted():
    assert _check_vector_scope("rank(ts_backfill(close, 60))") == []


def test_event_ops_constant_defined():
    assert {"is_nan", "is_invalid", "is_nil"} <= _EVENT_EXPR_OPS


# --- 3. live operator whitelist freshness ----------------------------------

def test_get_operators_refreshes_after_7_day_ttl(tmp_path, monkeypatch):
    """get_operators() re-fetches when the cached registry is older than 7 days."""
    import wqb_harness.core.wqb_adapter as adapter_mod
    from wqb_harness.core.wqb_adapter import WQBAdapter

    reg = tmp_path / "operators_registry.json"
    stale = json.dumps([{"name": "old_op", "scope": "REGULAR"}])
    reg.write_text(stale, encoding="utf-8")
    old = time.time() - 8 * 86400
    import os
    os.utime(reg, (old, old))

    fetched = {"count": 0}
    def fake_api_get(http):  # noqa: ANN001
        fetched["count"] += 1
        return [{"name": "rank", "scope": "REGULAR"}, {"name": "ts_delta", "scope": "REGULAR"}]

    monkeypatch.setattr(adapter_mod, "api_get_operators", fake_api_get)

    adapter = object.__new__(WQBAdapter)
    adapter.operators_cache_path = reg
    adapter._ensure_session = lambda: None  # noqa: E731
    adapter.http = object()
    ops = adapter.get_operators()
    assert fetched["count"] == 1
    assert [o["name"] for o in ops] == ["rank", "ts_delta"]
    assert json.loads(reg.read_text(encoding="utf-8")) == ops


def test_get_operators_trusts_fresh_cache(tmp_path, monkeypatch):
    import wqb_harness.core.wqb_adapter as adapter_mod
    from wqb_harness.core.wqb_adapter import WQBAdapter

    reg = tmp_path / "operators_registry.json"
    ops = [{"name": "rank", "scope": "REGULAR"}]
    reg.write_text(json.dumps(ops), encoding="utf-8")

    fetched = {"count": 0}
    def fake_api_get(http):  # noqa: ANN001
        fetched["count"] += 1
        return []
    monkeypatch.setattr(adapter_mod, "api_get_operators", fake_api_get)

    adapter = object.__new__(WQBAdapter)
    adapter.operators_cache_path = reg
    adapter.http = object()
    assert adapter.get_operators() == ops
    assert fetched["count"] == 0


def test_live_sim_refreshes_operators_before_precheck(tmp_path, monkeypatch):
    """run_batch (live=True) calls get_operators() before precheck_batch."""
    import wqb_harness.sim_runner as sr

    calls: list[str] = []

    class FakeAdapter:
        def get_operators(self):
            calls.append("get_operators")
            return [{"name": "rank", "scope": "REGULAR"}]

    class FakeSession:
        pass

    monkeypatch.setattr(
        "wqb_harness.core.auth.create_session_cached", lambda cfg: FakeSession()
    )
    import wqb_harness.core.wqb_adapter as adapter_mod
    monkeypatch.setattr(adapter_mod, "WQBAdapter", lambda **kw: FakeAdapter())
    # Stub everything after the refresh point.
    monkeypatch.setattr(sr, "_enforce_track_budget", lambda *a, **k: {"ok": True, "budget": {}})
    class FakeSettings:
        language = "FASTEXPR"
    monkeypatch.setattr(sr, "_settings_from_draft", lambda *a, **k: FakeSettings())
    monkeypatch.setattr(sr, "build_precheck_kwargs", lambda *a, **k: {"history_storage": None, "sim_mode": "QUICK"})
    class FakeReport:
        ok = False
        items = []
        batch_errors = []
        rejected = 1
        total = 1
    def fail_precheck(*a, **k):
        calls.append("precheck_batch")
        return FakeReport()
    monkeypatch.setattr(sr, "precheck_batch", fail_precheck)

    draft = tmp_path / "draft.json"
    draft.write_text(json.dumps({"expressions": ["rank(close)"]}), encoding="utf-8")
    camp = tmp_path / "camp"
    camp.mkdir()

    out = sr.run_sim(str(camp), str(draft), live=True, cfg={})
    assert out["ok"] is False
    assert calls == ["get_operators", "precheck_batch"], calls

# --- follow-up fixes --------------------------------------------------------

def test_logical_not_event_input_in_ts_backfill_rejected():
    """ts_backfill(!is_nan(x), 20) is an event input (logical NOT) -> reject."""
    errs = _check_vector_scope("ts_backfill(!is_nan(close), 20)")
    assert any("EVENT_INPUT_IN_TS_BACKFILL" in e for e in errs), errs


def test_ts_backfill_window_keyword_d_is_not_first_arg():
    """A keyword 'd' is the window, not the data argument; must not be scanned."""
    # d=20 is the window; x=close is the numeric data -> no event violation.
    assert _check_vector_scope("ts_backfill(x=close, d=20)") == []
    # Even if d were (incorrectly) an event node, skipping it avoids false REJECT.
    assert not any("EVENT_INPUT_IN_TS_BACKFILL" in e
                   for e in _check_vector_scope("ts_backfill(x=close, d=close > 10)"))


def test_injected_adapter_live_sim_skips_session_creation(tmp_path, monkeypatch):
    """run_sim(..., adapter=fake, live=True) must not call create_session_cached."""
    import wqb_harness.sim_runner as sr

    calls: list[str] = []
    class FakeAdapter:
        def submit_multi_simulation(self, expressions, settings):
            return []

    monkeypatch.setattr(
        "wqb_harness.core.auth.create_session_cached",
        lambda cfg: calls.append("session") or object(),
    )
    monkeypatch.setattr(sr, "_enforce_track_budget", lambda *a, **k: {"ok": True, "budget": {}})
    class FakeSettings:
        language = "FASTEXPR"
        simulation_mode = "QUICK"
        model_copy = lambda self, **kw: self  # noqa: E731
    monkeypatch.setattr(sr, "_settings_from_draft", lambda *a, **k: FakeSettings())
    monkeypatch.setattr(sr, "build_precheck_kwargs", lambda *a, **k: {"history_storage": None, "sim_mode": "QUICK"})
    class FakeReport:
        ok = False
        items = []
        batch_errors = []
        rejected = 1
        total = 1
    monkeypatch.setattr(sr, "precheck_batch", lambda *a, **k: FakeReport())

    draft = tmp_path / "draft.json"
    draft.write_text(json.dumps({"expressions": ["rank(close)"]}), encoding="utf-8")
    camp = tmp_path / "camp"
    camp.mkdir()

    sr.run_sim(str(camp), str(draft), live=True, cfg={}, adapter=FakeAdapter())
    assert "session" not in calls, calls
