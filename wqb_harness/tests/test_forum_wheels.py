"""Unit tests for the 7 assembled Forum Wheels (offline, deterministic)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from wqb_harness.core.brain_api import get_daily_simulation_activity
from wqb_harness.core.config import load_settings
from wqb_harness.core.gates import (
    evaluate_evidence_completeness,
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
            # A2: a ProdCorr without a fresh timestamp is no longer evidence.
            # slot_type=PPA: this alpha is deliberately tagged PowerPoolSelected and
            # ``rank(close)`` is force-routed there, so it must not be labelled RA.
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, region, universe, delay, "
            "neutralization, decay, truncation, fail_ra_count, prod_corr, prod_corr_at, status, checks_json, margin, slot_type) "
            "VALUES ('m1', 'CAN1', 'rank(close)', 'rank(close)', 'USA', 'TOP3000', 1, 'INDUSTRY', 4, 0.03, 0, 0.30, "
            "strftime('%Y-%m-%dT%H:%M:%S+00:00','now'), 'PENDING_REVIEW', '[]', 25.0, 'PPA')"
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
    # All six expressions share one SHAPE (1 field, ts_mean, xsec) even though the
    # fixture sets two different template_ids - and that is the point: shape groups
    # by what the expression actually looks like.
    assert len(fb["template_stats"]) == 1
    assert fb["template_stats"][0]["trials"] == 6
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

# ---------------------------------------------------------------------------
# Forum-Wheels BUGFIX regressions (BUG-01 ~ BUG-09 / RISK-10)
# ---------------------------------------------------------------------------

from wqb_harness.core.expression_gate import GateConfig, check_expression  # noqa: E402
from wqb_harness.pipelines import alpha_submitter as _sub  # noqa: E402
from wqb_harness.pipelines import hypothesis_compiler as _hc  # noqa: E402
from wqb_harness.pipelines import payout_ranker as _pr  # noqa: E402
from wqb_harness.pipelines.handoff import build_handoff_summary  # noqa: E402


def _deu_settings() -> SimSettings:
    return SimSettings(region="DEU", universe="TOP500", delay=1,
                       neutralization="INDUSTRY", decay=6, truncation=0.03)


def _mk_fields(
    st: StorageManager,
    field_ids: list[str],
    *,
    region: str = "DEU",
    delay: int = 1,
    dataset_id: str = "ds1",
) -> None:
    with st._connect() as conn:
        for fid in field_ids:
            conn.execute(
                "INSERT OR IGNORE INTO datafields_cache "
                "(region,delay,universe,instrument_type,dataset_id,field_id,field_type,description,updated_at) "
                "VALUES (?,?,'TOP3000','EQUITY',?,?,'MATRIX','test field',datetime('now'))",
                (region, delay, dataset_id, fid),
            )


def _insert_alpha(
    st: StorageManager,
    alpha_id: str,
    expr: str,
    *,
    sharpe: float,
    prod_corr: float | None,
    margin_bps: float | None,
    pnl: dict[str, float] | None = None,
    turnover: float = 0.20,
    checks: list[dict[str, Any]] | None = None,
    dataset_id: str = "ds1",
    status: str = "PENDING_REVIEW",
) -> None:
    st.record_sim_result(
        SimResult(
            alpha_id=alpha_id,
            expression=expr,
            settings=_deu_settings(),
            sharpe=sharpe,
            fitness=sharpe * 0.8,
            turnover=turnover,
            margin_bps=margin_bps,
            checks=checks if checks is not None else [{"name": "LOW_SHARPE", "result": "PASS"}],
            pnl_series=pnl,
        ),
        dataset_id=dataset_id,
        fail_ra_count=0,
        status=status,
        tier=2,
        prod_corr=prod_corr,
    )


class _FakeKB:
    """Minimal KBStore stand-in: no blocker file on disk means no blockers."""

    def load_blockers(self, region: str, *, symptom: str | None = None, category: str | None = None) -> list[Any]:
        return []

def test_bug01_genius_distinct_ops_and_veto(tmp_path: Path) -> None:
    """Infix ops count, repeats dedupe, and the gate actually VETOES downstream."""
    g = evaluate_genius_net_impact("rank(a - b) / rank(c)", delay=1, margin_bps=20.0, turnover=0.10)
    assert g["passed"] is True
    assert g["effective_operator_count"] == 3  # rank + subtract + divide
    assert g["effective_field_count"] == 3

    g_dup = evaluate_genius_net_impact(
        "add(rank(close), rank(open))", delay=1, margin_bps=20.0, turnover=0.10
    )
    assert g_dup["effective_operator_count"] == 2  # add + rank (rank is ONE operator)

    g_bf = evaluate_genius_net_impact(
        "group_neutralize(rank(ts_backfill(close, 63)), subindustry)",
        delay=1, margin_bps=12.0, turnover=0.18, prod_corr=0.40,
    )
    assert g_bf["effective_operator_count"] == 2  # ts_backfill exempt
    assert g_bf["effective_field_count"] == 1

    st = StorageManager(db_path=tmp_path / "g1.db")
    _mk_fields(st, ["f1", "f2"])
    _insert_alpha(st, "GENIUS_LOW_FEE", "rank(f1)", sharpe=2.4, prod_corr=0.30,
                  margin_bps=6.0, pnl=_pnl_curve([0.01 + (i % 5) * 0.002 for i in range(80)]))
    _insert_alpha(st, "GENIUS_OK", "rank(f2)", sharpe=2.2, prod_corr=0.30,
                  margin_bps=30.0, pnl=_pnl_curve([0.008 + (i % 7) * 0.0015 for i in range(80)]))

    res = _pr.rank_payout(st, region="DEU", cfg=load_settings(), top_n=4)
    tier_a_ids = {r["alpha_id"] for r in res["scored"] if r["tier"] == "A"}
    assert "GENIUS_OK" in tier_a_ids
    assert "GENIUS_LOW_FEE" not in tier_a_ids
    low = next(r for r in res["scored"] if r["alpha_id"] == "GENIUS_LOW_FEE")
    assert any("LOW_FEE_CUSHION" in reason for reason in low["demote_reasons"])
    assert "GENIUS_VETO" in res["report"]

    ok, errs, _ = _sub.preflight_check_alpha(st, "GENIUS_LOW_FEE", cfg=load_settings())
    assert ok is False
    assert any("GENIUS_NET_IMPACT_VETO" in e for e in errs)
    _, errs_bypass, _ = _sub.preflight_check_alpha(
        st, "GENIUS_LOW_FEE", cfg=load_settings(), bypass_genius_gate=True
    )
    assert not any("GENIUS_NET_IMPACT_VETO" in e for e in errs_bypass)


def test_bug02_handoff_counts_power_pool_with_underscore(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "h2.db")
    with st._connect() as conn:
        for aid, atype in (("PPA_1", "POWER_POOL"), ("PPA_2", "PPA"), ("REG_1", "REGULAR")):
            conn.execute(
                "INSERT INTO os_alphas_pnl "
                "(alpha_id, region, universe, delay, expression, submitted_at, pnl_json, alpha_type) "
                "VALUES (?, 'DEU', 'TOP500', 1, 'rank(f1)', '2026-01-01', '{}', ?)",
                (aid, atype),
            )
    summary = build_handoff_summary(st, region="DEU", delay=1, cfg=load_settings())
    assert summary["os_counts"]["ppa"] == 2
    assert summary["os_counts"]["total"] == 3
    assert summary["os_counts"]["regular"] == 1


def test_bug03_prodcorr_lock_headers_and_no_overwrite_future_slot(tmp_path: Path) -> None:
    clock = [5_000.0]
    lock = ProdCorrLock(
        lock_path=tmp_path / "b3.lock",
        cooldown_seconds=300.0,
        min_remaining_buffer=3,
        adaptive_min_spacing_s=1.5,
        time_fn=lambda: clock[0],
        sleep_fn=lambda s: clock.__setitem__(0, clock[0] + s),
    )
    # x- prefixed headers are understood
    assert lock.update_from_headers(
        {"X-RateLimit-Remaining": "40", "X-RateLimit-Reset": "90"}
    ) == pytest.approx(1.5)
    # Retry-After (429) is honoured
    assert lock.update_from_headers({"Retry-After": "120"}) == pytest.approx(120.0)
    # bare headers still work; near exhaustion waits reset + 1
    assert lock.update_from_headers(
        {"RateLimit-Remaining": "2", "RateLimit-Reset": "30"}
    ) == pytest.approx(31.0)

    # A future reservation held by another process must NOT be pulled backwards.
    future_ts = clock[0] + 120.0
    lock._write_timestamp(future_ts)
    lock.update_from_headers({"RateLimit-Remaining": "99", "RateLimit-Reset": "0"})
    assert lock._read_last_timestamp() == pytest.approx(future_ts)


def test_prodcorr_lock_empty_headers_do_not_leave_long_cooldown(tmp_path: Path) -> None:
    """A normal 200 with no rate-limit headers must NOT keep a 300s dead lock."""
    clock = [1000.0]
    lock = ProdCorrLock(
        lock_path=tmp_path / "pc_empty.lock", cooldown_seconds=300.0,
        min_remaining_buffer=3, adaptive_min_spacing_s=1.5,
        time_fn=lambda: clock[0], sleep_fn=lambda s: None,
    )
    assert lock.acquire() == pytest.approx(0.0)
    # Old behaviour: returned None and left the 300s physical cooldown intact.
    waited = lock.update_from_headers({})
    assert waited is not None and waited <= 10.0
    clock[0] += 11.0
    assert lock.acquire() == pytest.approx(0.0)


def test_prodcorr_lock_slow_breaker_needs_3_samples_and_no_double_count(tmp_path: Path) -> None:
    """One 1s sample must not trip the breaker; when it trips, total wait == cooldown."""
    clock = [2000.0]
    lock = ProdCorrLock(
        lock_path=tmp_path / "pc_breaker.lock", cooldown_seconds=60.0,
        time_fn=lambda: clock[0], sleep_fn=lambda s: None,
    )
    cfg = {"prodcorr_funnel": {"slow_response_multiplier": 2.5,
                               "slow_response_min_s": 8.0,
                               "slow_response_cooldown_s": 60.0}}
    # First sample 1s: no breaker (history was empty).
    assert lock.record_latency(1.0, cfg=cfg) is False
    # Second sample 30s against a single 1s history: still must NOT trip.
    assert lock.record_latency(30.0, cfg=cfg) is False
    # Two more normal samples, then a genuine outlier on a >=3 history.
    assert lock.record_latency(28.0, cfg=cfg) is False
    assert lock.record_latency(30.0, cfg=cfg) is False
    assert lock.record_latency(120.0, cfg=cfg) is True
    # next reserve() must wait EXACTLY 60s, not 60 + 60 from double counting.
    assert lock.reserve()[0] == pytest.approx(60.0)


def test_bug03b_adapter_forwards_adaptive_corr_settings(tmp_path: Path) -> None:
    cfg = load_settings()
    cfg["correlation"] = {
        **cfg.get("correlation", {}),
        "prod_corr_cooldown_seconds": 111,
        "min_remaining_buffer": 7,
        "adaptive_min_spacing_s": 4.5,
    }
    adapter = WQBAdapter(
        data_dir=tmp_path, config=cfg, legacy_root=tmp_path,
        session=_FakeSession(lambda m, u, kw: _FakeResponse(200, {})),
    )
    lock = adapter.prod_corr_lock
    assert lock.cooldown_seconds == pytest.approx(111.0)
    assert lock.min_remaining_buffer == 7
    assert lock.adaptive_min_spacing_s == pytest.approx(4.5)


def _write_hypothesis_result(
    tmp_path: Path,
    payload_templates: list[str],
    custom_templates: Any,
) -> tuple[TaskExchange, Path, Path]:
    cfg = load_settings()
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)
    env = ex.create_envelope(
        task_type="hypothesis_spec",
        context={
            "region": "DEU", "delay": 1, "universe": "TOP500",
            "dataset_id": "ds1", "category": "model",
        },
        instructions=["t"],
        payload={"fields": [{"id": "f1"}, {"id": "f2"}]},
        response_model=_hc.HypothesisSpecResponse,
    )
    task_path = ex.write_task(env, quiet=True)
    result_path = Path(env.expected_result_path)
    result_path.write_text(json.dumps({
        "envelope_sha256": env.envelope_sha256,
        "spec_name": "bug04",
        "slot_type": "PPA",
        "economic_thesis": "Value and momentum dislocation across clean analytic signals.",
        "falsification_rule": "Reject if Quick Sharpe < 1.2.",
        "kb_citations": ["DT-WQR-001"],
        "rationale": "Grounded in KB level-1 to level-4 rules with ts_rank normalization.",
        "pillars": {"p1": ["f1"], "p2": ["f2"]},
        "templates": payload_templates,
        "custom_templates": custom_templates,
        "grid": {"decay": [6], "neutralization": ["INDUSTRY"], "truncation": [0.03]},
    }), encoding="utf-8")
    return ex, task_path, result_path


def _ingest_captured_spec(
    st: StorageManager,
    ex: TaskExchange,
    task_path: Path,
    result_path: Path,
    tmp_path: Path,
) -> dict[str, Any]:
    captured: dict[str, Any] = {}
    real_compile = _hc.compile_spec

    def _capture(spec: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        captured.update(spec)
        return real_compile(spec, **kwargs)

    _hc.compile_spec = _capture
    try:
        _hc.ingest_hypothesis_task(
            st, _FakeKB(), ex,
            result_path=result_path,
            out_wave_path=tmp_path / "wave.json",
            task_path=task_path,
            cfg=load_settings(),
        )
    finally:
        _hc.compile_spec = real_compile
    return captured


def test_bug04_ingest_hypothesis_custom_templates_dedup(tmp_path: Path) -> None:
    """A template already referenced as custom:ai_1 must not be expanded twice."""
    st = StorageManager(db_path=tmp_path / "b4.db")
    _mk_fields(st, ["f1", "f2"])
    ex, task_path, result_path = _write_hypothesis_result(
        tmp_path, ["custom:ai_1"], ["rank(ts_delta({field}, 5))"]
    )
    captured = _ingest_captured_spec(st, ex, task_path, result_path, tmp_path)
    assert captured["templates"] == ["custom:ai_1"]
    assert list(captured["custom_templates"]) == ["ai_1"]


def test_bug04b_ingest_hypothesis_accepts_named_custom_templates(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "b4b.db")
    _mk_fields(st, ["f1", "f2"])
    ex, task_path, result_path = _write_hypothesis_result(
        tmp_path, ["custom:my_tpl"], {"my_tpl": "rank(ts_delta({field}, 5))"}
    )
    captured = _ingest_captured_spec(st, ex, task_path, result_path, tmp_path)
    assert captured["templates"] == ["custom:my_tpl"]
    assert captured["custom_templates"] == {"my_tpl": {"template": "rank(ts_delta({field}, 5))"}}


def test_bug05_mwis_blocks_negative_mirror_correlation() -> None:
    rng = np.random.default_rng(11)
    base = list(rng.normal(0.01, 0.02, size=90))
    mirror = [-v for v in base]
    other = list(rng.normal(0.01, 0.02, size=90))
    scored = [
        {"alpha_id": "POS", "payout_score": 1.00, "pnl_json": json.dumps(_pnl_curve(base))},
        {"alpha_id": "MIRROR", "payout_score": 0.95, "pnl_json": json.dumps(_pnl_curve(mirror))},
        {"alpha_id": "OTHER", "payout_score": 0.60, "pnl_json": json.dumps(_pnl_curve(other))},
    ]
    corr = pairwise_self_corr(scored, rolling_years=4)
    assert float(corr.loc["POS", "MIRROR"]) < -0.90

    greedy_ids = [r["alpha_id"] for r in greedy_orthogonal_select(scored, corr, top_n=3, max_pair_corr=0.50)]
    mwis_ids = [r["alpha_id"] for r in mwis_orthogonal_select(scored, corr, top_n=3, max_pair_corr=0.50)]
    for ids in (greedy_ids, mwis_ids):
        assert not ("POS" in ids and "MIRROR" in ids), ids


def test_bug06_quota_today_tracks_us_eastern_dst(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "b6.db")
    cfg = load_settings()
    assert cfg["quota"]["reset_timezone"] == "America/New_York"
    assert float(cfg["quota"]["reset_offset_hours"]) == 0.0

    # Winter (EST = UTC-5): the rollover is US-Eastern midnight == 05:00 UTC == 13:00 Beijing.
    winter_before = QuotaGuard(st, cfg, now_fn=lambda: datetime(2026, 12, 2, 4, 59, tzinfo=timezone.utc))
    winter_after = QuotaGuard(st, cfg, now_fn=lambda: datetime(2026, 12, 2, 5, 1, tzinfo=timezone.utc))
    assert winter_before.today() == "2026-12-01"
    assert winter_after.today() == "2026-12-02"

    # Summer (EDT = UTC-4): rollover at 04:00 UTC == 12:00 Beijing. The old hard-coded
    # "Asia/Shanghai -12h" flipped an hour too early all winter, which is BUG-06.
    summer_before = QuotaGuard(st, cfg, now_fn=lambda: datetime(2026, 7, 1, 3, 59, tzinfo=timezone.utc))
    summer_after = QuotaGuard(st, cfg, now_fn=lambda: datetime(2026, 7, 1, 4, 1, tzinfo=timezone.utc))
    assert summer_before.today() == "2026-06-30"
    assert summer_after.today() == "2026-07-01"

    # The winter 12:00-13:00 Beijing window that used to flip a day early now stays put.
    mid_window = QuotaGuard(st, cfg, now_fn=lambda: datetime(2026, 12, 2, 4, 30, tzinfo=timezone.utc))
    assert mid_window.today() == "2026-12-01"


def test_bug07_canary_patch_restores_partial_tag_loss(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "b7.db")
    _mk_fields(st, ["close"], region="USA")
    with st._connect() as conn:
        conn.execute(
            # A2: the ProdCorr must carry a fresh timestamp or the preflight treats it
            # as missing evidence.
            # slot_type must be PPA: ``rank(close)`` is force-routed to Power Pool, so a
            # default "RA" label would trip the (now RA-inclusive) Lesson 61 check and
            # the test would exercise routing instead of tag-loss recovery.
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, region, "
            "universe, delay, neutralization, decay, truncation, fail_ra_count, prod_corr, prod_corr_at, status, "
            "checks_json, margin, slot_type) VALUES ('m7', 'CAN7', 'rank(close)', 'rank(close)', 'USA', 'TOP3000', "
            "1, 'INDUSTRY', 4, 0.03, 0, 0.30, "
            "strftime('%Y-%m-%dT%H:%M:%S+00:00','now'), 'PENDING_REVIEW', '[]', 25.0, 'PPA')"
        )

    get_count = [0]
    patch_calls: list[dict[str, Any]] = []

    def _handler(method: str, url: str, kw: dict[str, Any]) -> _FakeResponse:
        if method == "GET" and url == f"{BRAIN_API_URL}/alphas/CAN7":
            get_count[0] += 1
            if get_count[0] == 1:
                return _FakeResponse(200, {"id": "CAN7", "status": "UNSUBMITTED",
                                           "tags": ["tagA", "tagB"], "is": {"checks": []}})
            if get_count[0] == 2:
                # PATCH dropped exactly one tag: the old code never noticed
                return _FakeResponse(200, {"id": "CAN7", "status": "UNSUBMITTED",
                                           "tags": ["tagA"], "is": {"checks": []}})
            return _FakeResponse(200, {"id": "CAN7", "status": "ACTIVE",
                                       "tags": ["tagA", "tagB"], "is": {"checks": []}})
        if method == "PATCH" and url == f"{BRAIN_API_URL}/alphas/CAN7":
            patch_calls.append(dict(kw.get("json") or {}))
            return _FakeResponse(200, {"id": "CAN7", "tags": ["tagA", "tagB"]})
        if method == "POST" and url == f"{BRAIN_API_URL}/alphas/CAN7/submit":
            return _FakeResponse(200, {})
        raise AssertionError(f"Unexpected {method} {url}")

    adapter = WQBAdapter(data_dir=tmp_path, session=_FakeSession(_handler), storage=st, legacy_root=tmp_path)
    outcomes = submit_authorized_alphas(
        adapter, st, ["CAN7"], authorized=True, description="desc",
        skip_local_checks=True, cfg=load_settings(),
    )
    assert outcomes[0].verified_active is True, outcomes[0].errors
    assert any("partially-lost" in n for n in outcomes[0].notes), outcomes[0].notes
    assert len(patch_calls) == 2
    assert patch_calls[1]["tags"] == ["tagA", "tagB"]


def test_bug08_timeout_cancels_every_sibling_child(tmp_path: Path) -> None:
    """A timed-out child must cancel the whole batch, not just itself."""
    parent_url = f"{BRAIN_API_URL}/simulations/sib-parent"
    child_urls = [f"{BRAIN_API_URL}/simulations/child-{i}" for i in range(1, 5)]
    cancelled: list[str] = []

    def _handler(method: str, url: str, kw: dict[str, Any]) -> _FakeResponse:
        if method == "POST" and url == f"{BRAIN_API_URL}/simulations":
            return _FakeResponse(201, headers={"Location": parent_url})
        if method == "GET" and url == parent_url:
            return _FakeResponse(200, {"children": child_urls})
        if method == "GET" and url == child_urls[0]:
            return _FakeResponse(200, {"alpha": "CH_1"})
        if method == "GET" and url == child_urls[1]:
            # This child never finishes -> WQBPollTimeoutError
            return _FakeResponse(200, {"status": "RUNNING"}, headers={"Retry-After": "5"})
        if method == "GET" and url in child_urls[2:]:
            return _FakeResponse(200, {"status": "RUNNING"})
        if method == "DELETE":
            cancelled.append(url)
            return _FakeResponse(204, {})
        if method == "GET" and url.startswith(f"{BRAIN_API_URL}/alphas/CH_1"):
            return _FakeResponse(200, {"id": "CH_1", "is": {"checks": []}})
        raise AssertionError(f"Unexpected call {method} {url}")

    sess = _FakeSession(_handler)
    st = StorageManager(db_path=tmp_path / "sib.db")
    cfg = load_settings()
    cfg["simulation"]["poll_max_wait_seconds"] = 5
    cfg["simulation"]["cancel_on_timeout"] = True

    adapter = WQBAdapter(data_dir=tmp_path, session=sess, storage=st, config=cfg, legacy_root=tmp_path)
    adapter.http._sleep = lambda _s: None
    settings = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="INDUSTRY")

    with pytest.raises(WQBPollTimeoutError):
        adapter.submit_multi_simulation(["rank(a)", "rank(b)", "rank(c)", "rank(d)"], settings)

    # every child still in flight (and the parent) got a DELETE
    for url in child_urls[1:]:
        assert url in cancelled, (url, cancelled)
    assert parent_url in cancelled


def test_bug09_relay_feedback_ignores_error_and_null_sharpe(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "b9.db")
    settings = _deu_settings()
    _mk_fields(st, ["f_alpha"], dataset_id="ds_b9")
    for i in range(4):
        st.record_sim_result(
            SimResult(
                alpha_id=f"OK_{i}",
                expression=f"rank(ts_mean(f_alpha, {5 + i}))",
                settings=settings,
                sharpe=1.9,
                fitness=1.5,
                margin_bps=18.0,
                checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
            ),
            dataset_id="ds_b9", template_id="good_tpl", fail_ra_count=0, status="SIMULATED",
        )
    # ERROR row with no sharpe: must never drag the template average to 0
    st.record_sim_result(
        SimResult(
            alpha_id="ERR_1",
            expression="rank(ts_mean(f_alpha, 99))",
            settings=settings,
            sharpe=None,
            fitness=None,
            margin_bps=None,
            checks=[],
        ),
        dataset_id="ds_b9", template_id="good_tpl", fail_ra_count=0, status="ERROR",
    )

    fb = build_relay_session_feedback(st, region="DEU", delay=1, dataset_id="ds_b9")
    assert fb["total_trials"] == 4
    # Aggregation is on expression SHAPE now: template_id held the RULE name and was
    # empty for ~99% of rows, so it could not group anything. All four OK rows share
    # one shape bucket, so the largest bucket is the one under test.
    good = max(fb["template_stats"], key=lambda t: t["trials"])
    assert good["trials"] == 4
    assert good["avg_sharpe"] == pytest.approx(1.9, abs=1e-6)
    assert all(ex["alpha_id"] != "ERR_1" for ex in fb["bottom_examples"])


def test_risk10_fastplus_is_advisory_by_default(monkeypatch: Any) -> None:
    import wqb_harness.core.expression_gate as eg

    monkeypatch.setattr(eg, "_fastplus_precheck", lambda expr: (["fastplus: unknown operator"], {}))
    cfg = load_settings()
    registry = Path("does-not-exist.json")

    gc_advisory = GateConfig(
        use_fastplus=True, fastplus_strict=False,
        validate_fields=False, operators_registry_path=registry,
    )
    res = check_expression("rank(close)", cfg=cfg, gate_cfg=gc_advisory)
    assert res.ok is True, res.errors
    assert any("advisory" in w for w in res.warnings)

    gc_strict = GateConfig(
        use_fastplus=True, fastplus_strict=True,
        validate_fields=False, operators_registry_path=registry,
    )
    res_strict = check_expression("rank(close)", cfg=cfg, gate_cfg=gc_strict)
    assert res_strict.ok is False
    assert any("fastplus" in e for e in res_strict.errors)

def test_kb_platform_usage_day_beats_timezone_clock(tmp_path: Path) -> None:
    """KB 43058251853847: trust the platform's own activity buckets for the usage day."""
    st = StorageManager(db_path=tmp_path / "b10.db")
    cfg = load_settings()
    # Winter: the platform already reports 2026-12-02 while our clock (UTC 04:30) still
    # says 2026-12-01, so the platform bucket wins without any DST guesswork.
    guard = QuotaGuard(
        st, cfg,
        now_fn=lambda: datetime(2026, 12, 2, 4, 30, tzinfo=timezone.utc),
    )
    assert guard.today() == "2026-12-01"
    assert guard.resolve_quota_date({"2026-12-01": 900, "2026-12-02": 10}) == "2026-12-02"

    # A wildly stale or garbage bucket must never drag the ledger onto a wrong day.
    assert guard.resolve_quota_date({"2019-01-01": 5}) == "2026-12-01"
    # No records at all -> timezone clock.
    assert guard.resolve_quota_date({}) == "2026-12-01"

    # Reconciliation books the platform bucket, not the clock bucket.
    res = guard.reconcile_official_spent({"2026-12-01": 900, "2026-12-02": 10})
    assert res["quota_date"] == "2026-12-02"
    assert res["official_used"] == 10


def test_kb_server_quota_snapshot_from_post_headers(tmp_path: Path) -> None:
    """KB 44644492783255: the remaining count rides only the batch POST response headers."""
    st = StorageManager(db_path=tmp_path / "b11.db")
    cfg = load_settings()
    fixed = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
    guard = QuotaGuard(st, cfg, now_fn=lambda: fixed)

    # No snapshot yet -> local ledger is the only source.
    assert guard.server_remaining() is None
    assert guard.remaining_today() == guard.limit

    # POST /simulations carried the remaining count: it wins over the local ledger.
    snap = guard.record_server_quota(
        {"x-ratelimit-remaining": "4210", "x-ratelimit-reset": "3600"}
    )
    assert snap is not None and snap["remaining"] == 4210
    assert guard.server_remaining() == 4210
    assert guard.remaining_today() == 4210

    # Once the window described by the headers rolls over, the snapshot expires instead
    # of throttling the new day (reset 3600s from 09:00Z -> dead after 10:00Z).
    rolled = QuotaGuard(
        st, cfg,
        now_fn=lambda: datetime(2026, 12, 2, 10, 30, tzinfo=timezone.utc),
    )
    assert rolled.server_remaining() is None

    # Without a reset header the snapshot expires at the next quota-day boundary.
    guard.record_server_quota({"x-ratelimit-limit": "5000", "x-ratelimit-used": "1200"})
    assert guard.server_remaining() == 3800
    assert guard.server_remaining(now=datetime(2026, 12, 3, 6, 0, tzinfo=timezone.utc)) is None

    # Unparseable headers are simply ignored.
    assert guard.record_server_quota({"ratelimit-remaining": "n/a"}) is None


def test_kb_adapter_captures_quota_snapshot_after_batch_post(tmp_path: Path) -> None:
    """The adapter must stash the POST-time quota snapshot before polling starts."""
    parent_url = f"{BRAIN_API_URL}/simulations/quota-snap"
    children = [f"{BRAIN_API_URL}/simulations/qc-{i}" for i in range(4)]

    def _handler(method: str, url: str, kw: dict[str, Any]) -> _FakeResponse:
        if method == "POST" and url == f"{BRAIN_API_URL}/simulations":
            return _FakeResponse(201, headers={"Location": parent_url, "x-ratelimit-remaining": "3333"})
        if method == "GET" and url == parent_url:
            return _FakeResponse(200, {"children": children})
        if method == "GET" and url in children:
            return _FakeResponse(200, {"alpha": None, "status": "ERROR", "message": "mock"})
        if method == "GET" and url.startswith(f"{BRAIN_API_URL}/alphas/"):
            return _FakeResponse(200, {"id": "x", "is": {"checks": []}})
        raise AssertionError(f"Unexpected call {method} {url}")

    st = StorageManager(db_path=tmp_path / "snap.db")
    adapter = WQBAdapter(
        data_dir=tmp_path, session=_FakeSession(_handler), storage=st, legacy_root=tmp_path,
    )
    adapter.http._sleep = lambda _s: None
    settings = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="INDUSTRY")
    adapter.submit_multi_simulation(["rank(a)", "rank(b)", "rank(c)", "rank(d)"], settings)

    assert adapter.last_quota_snapshot is not None
    assert adapter.last_quota_snapshot["remaining"] == 3333
    guard = QuotaGuard(st, load_settings())
    assert guard.server_remaining() == 3333


def test_margin_missing_is_needs_evidence_not_zero(tmp_path: Path) -> None:
    """A NULL margin is missing evidence; a measured 0.0 is valid evidence."""
    without_margin = evaluate_evidence_completeness(
        checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
        yearly_stats=[{"year": 2024, "pnl": 10.0}],
        self_corr=0.1,
        prod_corr=0.4,
        margin_bps=None,
    )
    assert without_margin["complete"] is False
    assert "margin" in without_margin["missing"]

    measured_zero = evaluate_evidence_completeness(
        checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
        yearly_stats=[{"year": 2024, "pnl": 10.0}],
        self_corr=0.1,
        prod_corr=0.4,
        margin_bps=0.0,
    )
    assert measured_zero["complete"] is True

    # Legacy callers that never passed margin stay complete (no silent regression).
    legacy = evaluate_evidence_completeness(
        checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
        yearly_stats=[{"year": 2024, "pnl": 10.0}],
        self_corr=0.1,
        prod_corr=0.4,
    )
    assert legacy["complete"] is True

    # A candidate with no platform margin is demoted out of Tier A and blocked at submit.
    st = StorageManager(db_path=tmp_path / "m1.db")
    _mk_fields(st, ["f1", "f2"])
    _insert_alpha(st, "NO_MARGIN", "rank(f1)", sharpe=2.3, prod_corr=0.30, margin_bps=None,
                  pnl=_pnl_curve([0.01 + (i % 5) * 0.002 for i in range(80)]))
    _insert_alpha(st, "HAS_MARGIN", "rank(f2)", sharpe=2.2, prod_corr=0.30, margin_bps=25.0,
                  pnl=_pnl_curve([0.008 + (i % 7) * 0.0015 for i in range(80)]))
    res = _pr.rank_payout(st, region="DEU", cfg=load_settings(), top_n=4)
    tier_a_ids = {r["alpha_id"] for r in res["scored"] if r["tier"] == "A"}
    assert "HAS_MARGIN" in tier_a_ids
    assert "NO_MARGIN" not in tier_a_ids
    bad = next(r for r in res["scored"] if r["alpha_id"] == "NO_MARGIN")
    assert "missing_margin_evidence" in bad["demote_reasons"]

    ok, errs, _ = _sub.preflight_check_alpha(st, "NO_MARGIN", cfg=load_settings())
    assert ok is False
    assert any("MISSING_EVIDENCE" in e and "margin" in e for e in errs)
    _, bypass_errs, _ = _sub.preflight_check_alpha(
        st, "NO_MARGIN", cfg=load_settings(), bypass_genius_gate=True
    )
    assert not any("MISSING_EVIDENCE" in e for e in bypass_errs)

def test_a2_prod_corr_snapshot_goes_stale(tmp_path: Path) -> None:
    """A2: a ProdCorr from another day is no longer evidence (KB 44790178030487)."""
    from wqb_harness.core.corr_policy import is_prod_corr_fresh

    cfg = load_settings()
    # rank_payout calls the policy without a clock override, so the fixtures must be
    # relative to real wall-clock time, not a fixed placeholder date.
    now = datetime.now(timezone.utc)
    fresh_at = (now - timedelta(hours=2)).isoformat()
    stale_at = (now - timedelta(hours=30)).isoformat()

    assert is_prod_corr_fresh(0.55, fresh_at, cfg, now=now) is True
    assert is_prod_corr_fresh(0.55, stale_at, cfg, now=now) is False
    assert is_prod_corr_fresh(0.55, None, cfg, now=now) is False
    assert is_prod_corr_fresh(None, fresh_at, cfg, now=now) is False

    # TTL is configurable; 0 disables ageing (old permanent semantics).
    no_ttl = {**cfg, "correlation": {**cfg.get("correlation", {}), "prod_corr_ttl_hours": 0}}
    assert is_prod_corr_fresh(0.55, stale_at, no_ttl, now=now) is True

    # A stale PC must NOT promote a candidate into Tier A.
    st = StorageManager(db_path=tmp_path / "a2.db")
    _mk_fields(st, ["f1", "f2"])
    _insert_alpha(st, "STALE_PC", "rank(f1)", sharpe=2.4, prod_corr=0.30, margin_bps=30.0,
                  pnl=_pnl_curve([0.01 + (i % 5) * 0.002 for i in range(80)]))
    _insert_alpha(st, "FRESH_PC", "rank(f2)", sharpe=2.2, prod_corr=0.30, margin_bps=30.0,
                  pnl=_pnl_curve([0.008 + (i % 7) * 0.0015 for i in range(80)]))
    with st._connect() as conn:
        conn.execute(
            "UPDATE alphas_record SET prod_corr_at = ? WHERE alpha_id = 'STALE_PC'",
            (stale_at,),
        )
        conn.execute(
            "UPDATE alphas_record SET prod_corr_at = ? WHERE alpha_id = 'FRESH_PC'",
            (fresh_at,),
        )
    res = _pr.rank_payout(st, region="DEU", cfg=cfg, top_n=4)
    tier_a = {r["alpha_id"] for r in res["scored"] if r["tier"] == "A"}
    assert "FRESH_PC" in tier_a
    assert "STALE_PC" not in tier_a
    stale_rec = next(r for r in res["scored"] if r["alpha_id"] == "STALE_PC")
    assert any("stale_prod_corr" in x for x in stale_rec["demote_reasons"])


def test_b_family_strategy_thresholds_are_wired(tmp_path: Path) -> None:
    """B: editing family_strategy must actually change behaviour."""
    from wqb_harness.core.corr_policy import (
        pc_hard_max,
        pc_ideal_max,
        replacement_triggers,
        self_corr_hard_max,
    )
    from wqb_harness.pipelines.payout_ranker import compute_payout_score

    cfg = load_settings()
    assert pc_hard_max(cfg) == pytest.approx(float(cfg["family_strategy"]["pc_hard_max"]))
    assert pc_ideal_max(cfg) == pytest.approx(float(cfg["family_strategy"]["pc_ideal_max"]))
    assert self_corr_hard_max(cfg) == pytest.approx(
        float(cfg["family_strategy"]["self_corr_hard_max"])
    )
    trg = replacement_triggers(cfg)
    assert trg["pc_drift_above"] == pytest.approx(0.68)

    common = dict(
        sharpe=2.0, fitness=1.5, margin_bps=25.0, prod_corr=0.50,
        portfolio_delta_sharpe=0.05, is_atom=False, pyramid_mult=1.0,
    )
    default_score = compute_payout_score(**common)
    tight = compute_payout_score(**common, pc_ideal_max=0.30, pc_hard_max=0.50)
    assert tight != default_score, "PC band must come from config, not a literal"
    # A tighter band can only reduce (never inflate) the correlation term.
    assert tight < default_score


def test_a1_submit_ledger_counts_slots_and_caps_preflight(tmp_path: Path) -> None:
    """A1: 4 regular slots per day, ambiguous events still consume a slot."""
    st = StorageManager(db_path=tmp_path / "a1.db")
    cfg = load_settings()
    day = "2026-12-03"

    assert st.submission_slots_used(region="DEU", quota_date=day) == 0
    st.record_submission(alpha_id="A", region="DEU", quota_date=day, outcome="SUBMITTED")
    st.record_submission(alpha_id="B", region="DEU", quota_date=day, outcome="AMBIGUOUS")
    st.record_submission(alpha_id="C", region="DEU", quota_date=day, outcome="FAILED")
    # FAILED never burned a slot; SUBMITTED + AMBIGUOUS did.
    assert st.submission_slots_used(region="DEU", quota_date=day) == 2
    # Super slots are counted separately.
    st.record_submission(alpha_id="S", region="DEU", quota_date=day, slot_kind="SUPER")
    assert st.submission_slots_used(region="DEU", quota_date=day) == 2
    assert st.submission_slots_used(region="DEU", quota_date=day, slot_kind="SUPER") == 1

    rows = st.submit_ledger_rows(region="DEU", quota_date=day)
    assert len(rows) == 4



def test_poll_backoff_caps_request_storm() -> None:
    """KB 44315363826071: a flat 1s poll is a self-inflicted request storm."""
    from wqb_harness.core.http_client import _POLL_RAMP, RetryPolicy
    from wqb_harness.tests.test_http_client import FakeResponse, FakeSession

    sleeps: list[float] = []
    script = [FakeResponse(200, {"status": "RUNNING"}) for _ in range(8)]
    client = BrainHttp(
        session_factory=lambda: FakeSession(script),
        policy=RetryPolicy(max_attempts=1),
        cfg={"http": {}},
        sleep_fn=sleeps.append,
    )
    with pytest.raises(WQBPollTimeoutError):
        client.poll("/progress", max_wait_s=5.0, done=lambda r: False)

    assert sleeps == list(_POLL_RAMP[: len(sleeps)]), sleeps
    assert sleeps[0] == pytest.approx(1.0)
    assert max(sleeps) > 1.0, sleeps


def test_poll_obeys_retry_after_when_larger() -> None:
    """A platform Retry-After hint must win over the local ramp."""
    from wqb_harness.core.http_client import RetryPolicy
    from wqb_harness.tests.test_http_client import FakeResponse, FakeSession

    sleeps: list[float] = []
    script = [FakeResponse(200, {"status": "RUNNING"}, headers={"Retry-After": "30"}) for _ in range(4)]
    client = BrainHttp(
        session_factory=lambda: FakeSession(script),
        policy=RetryPolicy(max_attempts=1),
        cfg={"http": {}},
        sleep_fn=sleeps.append,
    )
    # max_wait_s is smaller than one Retry-After, so the first wait already exceeds the
    # budget: the point is that the 30s hint is respected, not the local 1s ramp.
    with pytest.raises(WQBPollTimeoutError):
        client.poll("/progress", max_wait_s=70.0, done=lambda r: False)
    assert sleeps == [pytest.approx(30.0), pytest.approx(30.0)], sleeps


def test_work_queue_claims_each_index_once(tmp_path: Path) -> None:
    """KB 29411257264023: workers claim work instead of owning a fixed shard."""
    import threading

    from wqb_harness.pipelines.wave_executor import WorkQueue

    wq = WorkQueue(tmp_path / "claim.txt", 20)
    claimed: list[int] = []
    lock = threading.Lock()

    def _worker() -> None:
        while True:
            idx = wq.claim()
            if idx is None:
                return
            with lock:
                claimed.append(idx)

    threads = [threading.Thread(target=_worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(claimed) == list(range(20)), "every index claimed exactly once"
    assert wq.claim() is None, "queue stays drained"


def test_batches_group_by_field_and_stage() -> None:
    """KB 35026543165335: same field/stage in one batch is ~3x faster."""
    from wqb_harness.core.models import SimSettings
    from wqb_harness.pipelines.payout_common import _stage_profile, pack_exact_batches

    settings = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY")
    assert _stage_profile("rank(ts_mean(f_a, 5))")[0] == 1
    assert _stage_profile("group_neutralize(rank(f_b), industry)")[0] == 2

    exprs = [
        "rank(ts_mean(f_a, 5))",
        "group_neutralize(rank(ts_rank(f_b, 20)), industry)",
        "rank(ts_mean(f_a, 10))",
        "group_neutralize(rank(ts_rank(f_b, 40)), industry)",
    ]
    batches, rem = pack_exact_batches(exprs, settings, "ds")
    # Each (stage, field-set) run stays in its own batch so the platform's field panel
    # is never reloaded mid-request; 4 expressions across 2 panels -> 2 legal 2-exp batches.
    assert rem == 0 and len(batches) == 2
    assert all(len(b["expressions"]) == 2 for b in batches)

    big = [f"rank(ts_mean(f_a, {w}))" for w in (5, 10, 20, 60)] + [
        f"group_neutralize(rank(ts_rank(f_b, {w})), industry)" for w in (5, 10, 20, 60)
    ]
    big_batches, rem2 = pack_exact_batches(big, settings, "ds")
    # 8 expressions at the default DEU batch size (10), split by field panel: two
    # field-pure batches of 4 instead of one mixed 8-expression request.
    assert rem2 == 0 and len(big_batches) == 2
    assert all(len(b["expressions"]) == 4 for b in big_batches)
    fields_per_batch = [
        {("f_a" if "f_a" in e else "f_b") for e in b["expressions"]} for b in big_batches
    ]
    assert all(len(f) == 1 for f in fields_per_batch), fields_per_batch