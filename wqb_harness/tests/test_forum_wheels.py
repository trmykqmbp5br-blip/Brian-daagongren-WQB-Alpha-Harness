"""Unit tests for the 7 assembled Forum Wheels (offline, deterministic)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from wqb_harness.core.brain_api import get_daily_simulation_activity
from wqb_harness.core.config import load_settings
from wqb_harness.core.gates import (
    evaluate_genius_net_impact,
    is_dead_or_invalid_alpha,
    largest_remainder_allocate,
)
from wqb_harness.core.http_client import BrainHttp, RetryPolicy, WQBPollTimeoutError
from wqb_harness.core.local_corr import evaluate_local_corr_dual_mode
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.quota import QuotaGuard
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange
from wqb_harness.core.wqb_adapter import BRAIN_API_URL, ProdCorrLock, WQBAdapter
from wqb_harness.pipelines.alpha_submitter import submit_authorized_alphas
from wqb_harness.pipelines.hypothesis_compiler import (
    build_relay_session_feedback,
    prepare_hypothesis_task,
)
from wqb_harness.pipelines.payout_ranker import (
    greedy_orthogonal_select,
    mwis_orthogonal_select,
    pairwise_self_corr,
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
    def __init__(self, handler: Any):
        self.handler = handler
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> _FakeResponse:
        self.calls.append((method.upper(), url, kwargs))
        return self.handler(method.upper(), url, kwargs)


def _pnl_curve(deltas: list[float], start: str = "2020-01-01") -> dict[str, float]:
    dates = pd.bdate_range(start, periods=len(deltas))
    cum = np.cumsum(deltas)
    return {d.strftime("%Y-%m-%d"): float(v) for d, v in zip(dates, cum)}


# ---------------------------------------------------------------------------
# Wheel 1: QuotaGuard BJ 12:00 noon rollover + official activity reconciliation
# ---------------------------------------------------------------------------


def test_wheel1_bj_noon_rollover_and_reconcile(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "q.db")
    cfg = {
        "quota": {
            "daily_sim_limit": 5000,
            "reset_timezone": "Asia/Shanghai",
            "reset_offset_hours": -12,
            "reserve_ratio_for_audit": 0.15,
        }
    }
    # 2026-12-02 03:59 UTC == 11:59 CST -> still 2026-12-01
    g_before = QuotaGuard(st, cfg, now_fn=lambda: datetime(2026, 12, 2, 3, 59, tzinfo=timezone.utc))
    assert g_before.today() == "2026-12-01"

    # 2026-12-02 04:01 UTC == 12:01 CST -> rolled over to 2026-12-02
    g_after = QuotaGuard(st, cfg, now_fn=lambda: datetime(2026, 12, 2, 4, 1, tzinfo=timezone.utc))
    assert g_after.today() == "2026-12-02"

    assert g_after.try_reserve(16) is True
    g_after.commit(16)
    res = g_after.reconcile_official_spent({"2026-12-02": 120})
    assert res["local_before"] == 16
    assert res["sims_spent"] == 120
    assert g_after.remaining_today() == 5000 - 120

    # Never decreases if local count is already higher than platform count
    res2 = g_after.reconcile_official_spent({"2026-12-02": 80})
    assert res2["sims_spent"] == 120

    # Official activity parser
    sess = _FakeSession(
        lambda m, u, kw: _FakeResponse(
            200,
            {"type": "DAILY", "records": {"records": [["2026-12-02", 44], ["2026-12-01", 100]]}},
        )
    )
    http = BrainHttp(lambda: sess, policy=RetryPolicy(max_attempts=1), cfg={})
    parsed = get_daily_simulation_activity(http, start_date="2026-12-01")
    assert parsed == {"2026-12-02": 44, "2026-12-01": 100}


# ---------------------------------------------------------------------------
# Wheel 2: Adaptive ProdCorrLock headers + Dual SC/PPAC local filter
# ---------------------------------------------------------------------------


def test_wheel2_adaptive_prodcorr_headers_and_dual_corr(tmp_path: Path) -> None:
    clock = [1000.0]
    sleeps: list[float] = []
    lock = ProdCorrLock(
        lock_path=tmp_path / "pc.lock",
        cooldown_seconds=300.0,
        min_remaining_buffer=3,
        adaptive_min_spacing_s=1.5,
        time_fn=lambda: clock[0],
        sleep_fn=lambda s: (sleeps.append(s), clock.__setitem__(0, clock[0] + s)),
    )

    # High remaining quota -> next acquire waits only ~1.5s instead of 300s
    assert lock.acquire() == pytest.approx(0.0)
    assert lock.update_from_headers({"RateLimit-Remaining": "45", "RateLimit-Reset": "180"}) == pytest.approx(1.5)
    clock[0] += 2.0
    assert lock.acquire() == pytest.approx(0.0)
    assert sleeps == []

    # Near quota exhaustion -> waits reset_s + 1.0
    assert lock.update_from_headers({"RateLimit-Remaining": "2", "RateLimit-Reset": "40"}) == pytest.approx(41.0)
    clock[0] += 10.0
    waited = lock.acquire()
    assert waited == pytest.approx(31.0)

    # Dual SC + PPAC check
    rng = np.random.default_rng(42)
    base_d = list(rng.normal(0.01, 0.02, size=80))
    cand_pnl = _pnl_curve(base_d)
    reg_pnl = {"R1": _pnl_curve(list(rng.normal(0.01, 0.02, size=80)))}
    ppa_pnl = {"P1": _pnl_curve(base_d)}  # identical to PPA -> corr ~ 1.0

    res_self = evaluate_local_corr_dual_mode(cand_pnl, reg_pnl, ppa_pnl, mode="SELF_ONLY")
    assert res_self["passed"] is True

    res_dual = evaluate_local_corr_dual_mode(cand_pnl, reg_pnl, ppa_pnl, mode="PPA_AND_SELF", max_ppac_corr=0.50)
    assert res_dual["passed"] is False
    assert res_dual["ppac_corr"] > 0.90


# ---------------------------------------------------------------------------
# Wheel 3: Stuck simulation timeout active DELETE slot release
# ---------------------------------------------------------------------------


def test_wheel3_timeout_deletes_stuck_simulation(tmp_path: Path) -> None:
    parent_url = f"{BRAIN_API_URL}/simulations/stuck-multi-1"

    def _handler(method: str, url: str, kw: dict[str, Any]) -> _FakeResponse:
        if method == "POST" and url == f"{BRAIN_API_URL}/simulations":
            return _FakeResponse(201, headers={"Location": parent_url})
        if method == "GET" and url == parent_url:
            return _FakeResponse(200, {"status": "RUNNING"}, headers={"Retry-After": "10"})
        if method == "DELETE" and url == parent_url:
            return _FakeResponse(204, {})
        raise AssertionError(f"Unexpected call {method} {url}")

    sess = _FakeSession(_handler)
    st = StorageManager(db_path=tmp_path / "timeout.db")
    cfg = load_settings()
    cfg["simulation"]["poll_max_wait_seconds"] = 5
    cfg["simulation"]["cancel_on_timeout"] = True

    adapter = WQBAdapter(data_dir=tmp_path, session=sess, storage=st, config=cfg, legacy_root=tmp_path)
    adapter.http._sleep = lambda _s: None
    settings = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="INDUSTRY")

    with pytest.raises(WQBPollTimeoutError):
        adapter.submit_multi_simulation(["rank(a)", "rank(b)", "rank(c)", "rank(d)"], settings)

    delete_calls = [c for c in sess.calls if c[0] == "DELETE" and c[1] == parent_url]
    assert len(delete_calls) == 1
    with st._connect() as conn:
        row = conn.execute("SELECT status FROM inflight_batches").fetchone()
    assert row is not None and row[0] == "CANCELLED_TIMEOUT"


# ---------------------------------------------------------------------------
# Wheel 4: '厂'-shape interior flatline & single-year concentration detector
# ---------------------------------------------------------------------------


def test_wheel4_step_flatline_and_single_year_concentration() -> None:
    settings = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY")

    # 30 active days + 220 flat days + 30 active days (escapes trailing_zero_pnl_days=20!)
    deltas_step = [1.0] * 30 + [0.0] * 220 + [0.05] * 30
    sim_step = SimResult(
        alpha_id="STEP1",
        expression="rank(f1)",
        settings=settings,
        long_count=100,
        short_count=100,
        pnl_series=_pnl_curve(deltas_step),
    )
    dead, reason = is_dead_or_invalid_alpha(sim_step)
    assert dead is True
    assert "Step/flatline" in reason

    # 4-year curve where year 1 accounts for >90% of positive PnL
    deltas_spike = [2.0] * 252 + [0.02] * 252 + [0.02] * 252 + [0.02] * 252
    sim_spike = SimResult(
        alpha_id="SPIKE1",
        expression="rank(f2)",
        settings=settings,
        long_count=100,
        short_count=100,
        pnl_series=_pnl_curve(deltas_spike, start="2021-01-01"),
    )
    dead_sp, reason_sp = is_dead_or_invalid_alpha(sim_spike)
    assert dead_sp is True
    assert "Single-year PnL concentration" in reason_sp

    # Healthy steady curve passes cleanly
    sim_ok = SimResult(
        alpha_id="OK1",
        expression="rank(f3)",
        settings=settings,
        long_count=100,
        short_count=100,
        pnl_series=_pnl_curve([0.1 + (i % 3) * 0.02 for i in range(60)]),
    )
    assert is_dead_or_invalid_alpha(sim_ok) == (False, "")


# ---------------------------------------------------------------------------
# Wheel 5: Dual-order sync_os_alphas + PowerPool tag + Canary PATCH + Genius Gate + Osmosis
# ---------------------------------------------------------------------------


def test_wheel5_sync_pagination_ppa_tag_canary_patch_and_genius_gate(tmp_path: Path) -> None:
    seen_offsets: list[tuple[str | None, int]] = []

    def _handler(method: str, url: str, kw: dict[str, Any]) -> _FakeResponse:
        if method == "GET" and url == f"{BRAIN_API_URL}/users/self/alphas":
            params = kw.get("params") or {}
            order_p = params.get("order")
            off = int(params.get("offset", 0))
            seen_offsets.append((order_p, off))
            assert off < 1000
            if order_p is None and off == 0:
                return _FakeResponse(
                    200,
                    {
                        "count": 1150,
                        "results": [
                            {
                                "id": "OS_PPA_1",
                                "dateSubmitted": "2026-10-15T12:00:00Z",
                                "tags": ["PowerPoolSelected"],
                                "settings": {"region": "USA", "universe": "TOP3000", "delay": 1},
                                "regular": {"code": "rank(f1)"},
                            }
                        ],
                    },
                )
            if order_p == "dateSubmitted" and off == 0:
                return _FakeResponse(
                    200,
                    {
                        "count": 1150,
                        "results": [
                            {
                                "id": "OS_OLD_1",
                                "dateSubmitted": "2025-01-10T12:00:00Z",
                                "tags": [],
                                "settings": {"region": "USA", "universe": "TOP3000", "delay": 1},
                                "regular": {"code": "rank(f2)"},
                            }
                        ],
                    },
                )
            return _FakeResponse(200, {"count": 1150, "results": []})
        if method == "GET" and url.endswith("/recordsets/pnl"):
            return _FakeResponse(
                200,
                {
                    "schema": {"properties": [{"name": "date"}, {"name": "pnl"}]},
                    "records": [["2025-01-02", 10.0], ["2025-01-03", 15.0]],
                },
            )
        raise AssertionError(f"Unexpected call {method} {url}")

    st = StorageManager(db_path=tmp_path / "sync5.db")
    adapter = WQBAdapter(data_dir=tmp_path, session=_FakeSession(_handler), storage=st, legacy_root=tmp_path)
    synced = adapter.sync_os_alphas("USA", st)
    assert synced == 2
    assert any(o == "dateSubmitted" for o, _ in seen_offsets)
    assert "OS_PPA_1" in st.get_ppa_pnls("USA")
    assert "OS_OLD_1" not in st.get_ppa_pnls("USA")

    # Genius Net-Impact Gate
    g_ok = evaluate_genius_net_impact(
        "group_neutralize(rank(ts_backfill(close, 63)), subindustry)",
        delay=1,
        margin_bps=12.0,
        turnover=0.18,
        prod_corr=0.40,
    )
    assert g_ok["passed"] is True
    assert g_ok["effective_operator_count"] == 2  # ts_backfill exempt
    assert g_ok["effective_field_count"] == 1     # close counted, subindustry exempt

    g_bad = evaluate_genius_net_impact("rank(f1)", delay=1, margin_bps=5.5, turnover=0.20)
    assert g_bad["passed"] is False
    assert any("LOW_FEE_CUSHION" in v for v in g_bad["vetoes"])

    # Osmosis Largest-Remainder allocator
    alloc = largest_remainder_allocate({"A": 3.0, "B": 2.0, "C": 1.0}, total=100_000, min_pts=1_000)
    assert sum(alloc.values()) == 100_000
    assert all(v >= 1_000 for v in alloc.values())
    assert alloc["A"] > alloc["B"] > alloc["C"]

    # Canary PATCH tag restoration in alpha_submitter
    with st._connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO datafields_cache "
            "(region,delay,universe,instrument_type,dataset_id,field_id,field_type,description,updated_at) "
            "VALUES ('USA',1,'TOP3000','EQUITY','pv1','close','MATRIX','close price',datetime('now'))"
        )
        conn.execute(
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, region, universe, delay, "
            "neutralization, decay, truncation, fail_ra_count, prod_corr, status, checks_json) "
            "VALUES ('m1', 'CAN1', 'rank(close)', 'rank(close)', 'USA', 'TOP3000', 1, 'INDUSTRY', 4, 0.03, 0, 0.30, 'PENDING_REVIEW', '[]')"
        )
    patch_calls: list[dict[str, Any]] = []
    alpha_get_count = [0]

    def _sub_handler(method: str, url: str, kw: dict[str, Any]) -> _FakeResponse:
        if method == "GET" and url == f"{BRAIN_API_URL}/alphas/CAN1":
            alpha_get_count[0] += 1
            if alpha_get_count[0] == 1:
                return _FakeResponse(200, {"id": "CAN1", "status": "UNSUBMITTED", "tags": ["PowerPoolSelected"], "is": {"checks": []}})
            if alpha_get_count[0] == 2:
                # Simulate WQB wiping tags after first PATCH
                return _FakeResponse(200, {"id": "CAN1", "status": "UNSUBMITTED", "tags": [], "is": {"checks": []}})
            return _FakeResponse(200, {"id": "CAN1", "status": "ACTIVE", "tags": ["PowerPoolSelected"], "is": {"checks": []}})
        if method == "PATCH" and url == f"{BRAIN_API_URL}/alphas/CAN1":
            patch_calls.append(dict(kw.get("json") or {}))
            return _FakeResponse(200, {"id": "CAN1"})
        if method == "POST" and url == f"{BRAIN_API_URL}/alphas/CAN1/submit":
            return _FakeResponse(200, {})
        raise AssertionError(f"Unexpected {method} {url}")

    sub_adapter = WQBAdapter(data_dir=tmp_path, session=_FakeSession(_sub_handler), storage=st, legacy_root=tmp_path)
    outcomes = submit_authorized_alphas(
        sub_adapter,
        st,
        ["CAN1"],
        authorized=True,
        description="Test desc",
        skip_local_checks=True,
    )
    assert outcomes[0].verified_active is True
    assert any("canary: restored wiped tags" in n for n in outcomes[0].notes)
    assert len(patch_calls) == 2
    assert patch_calls[1]["tags"] == ["PowerPoolSelected"]


# ---------------------------------------------------------------------------
# Wheel 6: MWIS portfolio selector beats greedy on hub-conflict graph
# ---------------------------------------------------------------------------


def test_wheel6_mwis_beats_greedy_on_hub_conflict() -> None:
    rng = np.random.default_rng(7)
    x = list(rng.normal(0.01, 0.02, size=80))
    y = list(rng.normal(0.01, 0.02, size=80))
    z = list(rng.normal(0.01, 0.02, size=80))
    # Hub H is sum of X, Y, Z -> correlated (~0.58) with all three, blocking all 3 under max_pair_corr=0.45
    h = [xi + yi + zi for xi, yi, zi in zip(x, y, z)]

    scored = [
        {"alpha_id": "H", "payout_score": 1.00, "pnl_json": json.dumps(_pnl_curve(h))},
        {"alpha_id": "X", "payout_score": 0.75, "pnl_json": json.dumps(_pnl_curve(x))},
        {"alpha_id": "Y", "payout_score": 0.75, "pnl_json": json.dumps(_pnl_curve(y))},
        {"alpha_id": "Z", "payout_score": 0.75, "pnl_json": json.dumps(_pnl_curve(z))},
    ]
    corr_df = pairwise_self_corr(scored, rolling_years=4)
    greedy_ids = [r["alpha_id"] for r in greedy_orthogonal_select(scored, corr_df, top_n=4, max_pair_corr=0.45)]
    mwis_ids = sorted(r["alpha_id"] for r in mwis_orthogonal_select(scored, corr_df, top_n=4, max_pair_corr=0.45))

    assert greedy_ids == ["H"]
    assert mwis_ids == ["X", "Y", "Z"]


# ---------------------------------------------------------------------------
# Wheel 7: RELAY 3-layer <=60-line session feedback digest
# ---------------------------------------------------------------------------


def test_wheel7_relay_session_feedback_and_prepare_hypothesis(tmp_path: Path) -> None:
    from wqb_harness.core.kb_store import KBStore

    st = StorageManager(db_path=tmp_path / "relay.db")
    cfg = load_settings()
    settings = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY")

    with st._connect() as conn:
        conn.execute(
            "INSERT INTO datafields_cache (region,delay,universe,instrument_type,dataset_id,field_id,field_type,description,updated_at) "
            "VALUES ('DEU',1,'TOP500','EQUITY','ds_test','f_alpha','MATRIX','alpha field',datetime('now'))"
        )

    for i in range(6):
        sh = 1.8 - i * 0.35
        fail_cnt = 0 if i < 2 else 1
        chks = [{"name": "LOW_2Y_SHARPE", "result": "FAIL"}] if fail_cnt else [{"name": "LOW_2Y_SHARPE", "result": "PASS"}]
        st.record_sim_result(
            SimResult(
                alpha_id=f"R_{i}",
                expression=f"rank(ts_mean(f_alpha, {5 + i}))",
                settings=settings,
                sharpe=sh,
                fitness=sh * 0.8,
                margin_bps=18.0,
                checks=chks,
            ),
            dataset_id="ds_test",
            template_id="standalone_rank" if i % 2 == 0 else "pair_sum_gaussian",
            fail_ra_count=fail_cnt,
            status="SIMULATED",
        )

    fb = build_relay_session_feedback(st, region="DEU", delay=1, dataset_id="ds_test")
    assert fb["scope"] == "dataset"
    assert fb["total_trials"] == 6
    assert fb["bottlenecks"][0]["check"] == "LOW_2Y_SHARPE"
    assert len(fb["template_stats"]) == 2
    assert len(fb["top_examples"]) == 2
    assert len(fb["bottom_examples"]) == 2
    assert len(fb["digest_markdown"].splitlines()) <= 60

    ex = TaskExchange(tasks_dir=tmp_path / "tasks")
    kb = KBStore(config=cfg)
    task_path = prepare_hypothesis_task(
        st,
        kb,
        ex,
        region="DEU",
        delay=1,
        universe="TOP500",
        dataset_id="ds_test",
        category="analyst",
        cfg=cfg,
        dry_run=True,
    )
    env = ex.load_envelope(task_path)
    assert "relay_feedback" in env.context
    assert env.context["relay_feedback"]["total_trials"] == 6
