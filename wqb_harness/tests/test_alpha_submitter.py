"""Tests for explicitly-authorized alpha submission (`submit-alpha`) with separation of privilege."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.wqb_adapter import WQBAdapter
from wqb_harness.pipelines import alpha_submitter as sub
from wqb_harness.pipelines.harness_cli import main as harness_main
from wqb_harness.tests.test_payout_workflow import CFG, _mkdb, _pnl, _seed_alpha, _seed_fields


def test_wqb_adapter_remains_submission_free() -> None:
    assert not hasattr(WQBAdapter, "submit_alpha")


def test_submit_requires_explicit_authorization(tmp_path: Path) -> None:
    db = tmp_path / "sub.db"
    st = _mkdb(tmp_path, "sub.db")
    with pytest.raises(PermissionError, match="Explicit user authorization required"):
        sub.submit_authorized_alphas(None, st, ["A1"], authorized=False, dry_run=False, cfg=CFG)

    rc = harness_main(["submit-alpha", "--db-path", str(db), "--alpha-ids", "A1"])
    assert rc == 2


def test_preflight_blocks_quick_ra_fail_pc_and_over20_ops(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1")])

    # 1. QUICK_CANDIDATE blocked
    q_set = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=6, truncation=0.03, simulation_mode="QUICK")
    st.record_sim_result(
        SimResult(alpha_id="Q1", expression="rank(f1)", settings=q_set, sharpe=2.0, fitness=1.5, margin_bps=25.0),
        dataset_id="ds1", fail_ra_count=0, status="QUICK_CANDIDATE", tier=1, prod_corr=0.45,
    )
    ok_q, errs_q, _ = sub.preflight_check_alpha(st, "Q1", cfg=CFG)
    assert not ok_q and any("QUICK mode" in e for e in errs_q)

    # 2. fail_ra_count > 0 blocked
    f_set = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=6, truncation=0.03, simulation_mode="FULL")
    st.record_sim_result(
        SimResult(alpha_id="RA_FAIL", expression="rank(f1)", settings=f_set, sharpe=2.0, fitness=1.5, margin_bps=25.0),
        dataset_id="ds1", fail_ra_count=1, status="SIMULATED", tier=1, prod_corr=0.45,
    )
    ok_ra, errs_ra, _ = sub.preflight_check_alpha(st, "RA_FAIL", cfg=CFG)
    assert not ok_ra and any("fail_ra_count" in e for e in errs_ra)

    # 3. prod_corr >= 0.70 or None blocked
    _seed_alpha(st, "PC_HIGH", "rank(f1)", sharpe=2.0, prod_corr=0.72, pnl=_pnl(seed=1))
    ok_pc, errs_pc, _ = sub.preflight_check_alpha(st, "PC_HIGH", cfg=CFG)
    assert not ok_pc and any("prod_corr" in e for e in errs_pc)

    # 4. >20 total operators blocked
    heavy_expr = (
        "add(add(add(add(add(add(add("
        "rank(ts_mean(f1, 5)), rank(ts_mean(f2, 5))), "
        "rank(ts_mean(f1, 10))), rank(ts_mean(f2, 10))), "
        "rank(ts_mean(f1, 20))), rank(ts_mean(f2, 20))), "
        "rank(ts_mean(f1, 60))), rank(ts_mean(f2, 60)))"
    )
    _seed_alpha(st, "OP23", heavy_expr, sharpe=2.0, prod_corr=0.45, pnl=_pnl(seed=2))
    ok_op, errs_op, _ = sub.preflight_check_alpha(st, "OP23", cfg=CFG)
    assert not ok_op and any("total operator count" in e for e in errs_op)


def test_authorized_submit_verifies_active_and_records_90d_ban(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "live_sub.db"
    st = _mkdb(tmp_path, "live_sub.db")
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1")])
    _seed_alpha(st, "OK_ALPHA", "add(rank(f1), rank(f2))", sharpe=2.1, prod_corr=0.50, pnl=_pnl(seed=3))

    # Dry-run CLI preflight succeeds
    rc_dry = harness_main(["submit-alpha", "--dry-run", "--db-path", str(db), "--alpha-ids", "OK_ALPHA"])
    assert rc_dry == 0

    class _MockAdapter:
        http = object()
        def _ensure_session(self) -> None:
            return None

    monkeypatch.setattr(sub, "submit_alpha_request", lambda http, aid: {"alpha_id": aid, "http_status": 201, "payload": {"status": "ACTIVE"}})
    from wqb_harness.pipelines.verify_active import VerifyResult
    monkeypatch.setattr(sub, "verify_alpha", lambda adapter, aid: VerifyResult(alpha_id=aid, platform_status="ACTIVE", is_active=True))

    outcomes = sub.submit_authorized_alphas(_MockAdapter(), st, ["OK_ALPHA"], authorized=True, cfg=CFG)
    assert len(outcomes) == 1
    out = outcomes[0]
    assert out.submitted is True
    assert out.verified_active is True
    assert out.platform_status == "ACTIVE"
    assert set(out.recorded_fields) == {"f1", "f2"}

    # DB status updated to APPROVED and 90-day field ban now blocks f1/f2
    with st._connect() as conn:
        status = conn.execute("SELECT status FROM alphas_record WHERE alpha_id = 'OK_ALPHA'").fetchone()[0]
    assert status == "APPROVED"
    ban = st.check_fields_allowed(["f1", "f2"], region="DEU")
    assert not ban["allowed"]
    assert set(ban["banned_fields"]) == {"f1", "f2"}
