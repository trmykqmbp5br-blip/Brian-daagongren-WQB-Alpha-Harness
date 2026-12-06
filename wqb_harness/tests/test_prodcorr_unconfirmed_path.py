"""Regression: UNCONFIRMED PPA must still allow prodcorr --live + refresh."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wqb_harness import cli
from wqb_harness.core.task_exchange import write_signed_audit


def _camp(tmp_path: Path, *, end_gate: dict) -> Path:
    camp = tmp_path / "camp"
    (camp / "audits").mkdir(parents=True)
    write_signed_audit(
        camp / "audits" / "selfcorr_P1.json",
        {"alpha_id": "P1", "verdict": "PASS", "max_corr": 0.10},
    )
    write_signed_audit(camp / "audits" / "end-gate_P1.json", end_gate)
    return camp


def _stub_live(monkeypatch: pytest.MonkeyPatch, refreshed: dict | None = None):
    """Stub auth + WQBAdapter so no platform call leaves the test."""
    import wqb_harness.core.auth as auth_mod
    import wqb_harness.core.wqb_adapter as adapter_mod
    import wqb_harness.confirmation_desk as desk_mod

    monkeypatch.setattr(auth_mod, "create_session_cached", lambda _cfg: None)

    class _Adapter:
        def check_prod_correlation(self, *a, **kw):
            return 0.31

        def check_power_pool_correlation(self, *a, **kw):
            return 0.22

    monkeypatch.setattr(adapter_mod, "WQBAdapter", lambda config=None, session=None: _Adapter())
    seen: dict = {}

    def _refresh(alpha_id, camp, *, cfg=None, adapter=None):
        seen["called"] = True
        seen["alpha_id"] = alpha_id
        return refreshed or {"status": "ELIGIBLE", "confirmed": True}

    monkeypatch.setattr(desk_mod, "refresh_ppa_eligibility", _refresh)
    return seen


def test_prodcorr_live_passes_when_only_unconfirmed_ppa_blocks(tmp_path, monkeypatch):
    """End-gate UNKNOWN caused ONLY by PPA UNCONFIRMED must not block PC quota."""
    camp = _camp(tmp_path, end_gate={
        "alpha_id": "P1", "verdict": "UNKNOWN",
        "ppa_eligibility_verdict": "UNKNOWN",
        "unknown_sources": ["ppa_unconfirmed"],
        "recent_2y_decay": False,
    })
    seen = _stub_live(monkeypatch)
    rc = cli.main([
        "gate", "prodcorr", "--alpha-id", "P1", "--campaign", str(camp),
        "--live", "--channel", "PPA",
    ])
    assert rc == 0, f"prodcorr --live should proceed on UNCONFIRMED-only UNKNOWN, rc={rc}"
    assert seen.get("called") is True, "refresh_ppa_eligibility must run after the platform calls"


def test_prodcorr_live_still_blocks_on_non_ppa_unknown(tmp_path, monkeypatch, capsys):
    """A missing-yearly-stats UNKNOWN must still refuse PC quota."""
    camp = _camp(tmp_path, end_gate={
        "alpha_id": "P1", "verdict": "UNKNOWN",
        "ppa_eligibility_verdict": "UNKNOWN",
        "unknown_sources": ["missing_yearly_stats", "ppa_unconfirmed"],
    })
    seen = _stub_live(monkeypatch)
    rc = cli.main([
        "gate", "prodcorr", "--alpha-id", "P1", "--campaign", str(camp),
        "--live", "--channel", "PPA",
    ])
    assert rc == 1
    assert "refusing PC quota" in capsys.readouterr().err
    assert seen.get("called") is not True


def test_prodcorr_refresh_is_skipped_for_non_ppa(tmp_path, monkeypatch):
    """RA channel must not trigger the PPA refresh."""
    camp = _camp(tmp_path, end_gate={"alpha_id": "P1", "verdict": "PASS"})
    seen = _stub_live(monkeypatch)
    rc = cli.main([
        "gate", "prodcorr", "--alpha-id", "P1", "--campaign", str(camp), "--live",
    ])
    assert rc == 0
    assert seen.get("called") is not True


# --- Terminal-state refresh, plan-B bounds, and state-machine alignment --------

def test_only_unconfirmed_unknown_passes_strictly(tmp_path, monkeypatch, capsys):
    """Only EXACT ['ppa_unconfirmed'] on the PPA channel may proceed."""
    # Missing yearly stats alongside PPA must still refuse.
    camp = _camp(tmp_path, end_gate={
        "alpha_id": "P1", "verdict": "UNKNOWN",
        "ppa_eligibility_verdict": "UNKNOWN",
        "unknown_sources": ["missing_yearly_stats", "ppa_unconfirmed"],
    })
    _stub_live(monkeypatch)
    rc = cli.main([
        "gate", "prodcorr", "--alpha-id", "P1", "--campaign", str(camp),
        "--live", "--channel", "PPA",
    ])
    assert rc == 1
    # CLOSE must always refuse.
    camp2 = _camp(tmp_path / "c2", end_gate={
        "alpha_id": "P1", "verdict": "CLOSE", "unknown_sources": [],
    })
    _stub_live(monkeypatch)
    rc2 = cli.main([
        "gate", "prodcorr", "--alpha-id", "P1", "--campaign", str(camp2),
        "--live", "--channel", "PPA",
    ])
    assert rc2 == 1


def test_skeptic_passes_before_prodcorr_but_submit_stays_dark(tmp_path):
    """Pre-PC blind review may PASS with corr PENDING; pc_sc still blocks submit."""
    from wqb_harness.skeptic_gate import (
        pack_skeptic, validate_verdict, write_evidence_document,
    )
    from wqb_harness.confirmation_desk import build_health_card

    camp = _camp(tmp_path, end_gate={"alpha_id": "P1", "verdict": "PASS"})
    checks = [
        {"name": "PROD_CORRELATION", "result": "PENDING"},
        {"name": "POWER_POOL_CORRELATION", "result": "PENDING"},
        {"name": "SELF_CORRELATION", "result": "PENDING"},
        {"name": "LOW_SHARPE", "result": "PASS"},
    ]
    pack = pack_skeptic(
        "P1", campaign_dir=camp, checks=checks,
        pnl_verdict={"yearly_stats": [{"year": 2024, "pnl": 1.0, "sharpe": 1.5}]},
        self_corr=None, prod_corr=None, margin_bps=15.0,
    )
    write_evidence_document(
        "P1", campaigns_dir=camp, checks=checks,
        yearly_stats=[{"year": 2024, "pnl": 1.0, "sharpe": 1.5}],
        self_corr=None, prod_corr=None, power_pool_corr=None, margin_bps=15.0,
        evidence={"complete": True, "missing": []},
        pack_sha256=pack["pack_sha256"], expression="rank(close)",
    )
    raw = {"pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
           "economic_direction": "test", "risks": [
               "close 价格字段与 rank 算子的量纲需核对",
               "rank 在 boundary 处理上可能引入偏差",
           ]}
    out = validate_verdict(raw, pack=pack, campaign_dir=camp)
    assert out["verdict"] == "PASS", out["reasons"]

    # No signed pc_sc / ppa evidence yet -> submit button stays dark.
    card = build_health_card("P1", camp)
    assert card["submit_enabled"] is False


def test_refresh_triggers_check_when_ppa_correlation_pending(tmp_path, monkeypatch):
    """A PENDING PPC must hit /check once, then re-read /alphas/{id} before signing."""
    from wqb_harness import confirmation_desk as desk

    camp = _camp(tmp_path, end_gate={"alpha_id": "P1", "verdict": "PASS"})
    pending = {"id": "P1", "regular": {"code": "rank(close)"},
               "is": {"checks": [{"name": "POWER_POOL_CORRELATION",
                                  "result": "PENDING"}]}}
    settled = {"id": "P1", "regular": {"code": "rank(close)"},
               "is": {"checks": [{"name": "POWER_POOL_CORRELATION",
                                  "result": "PASS"}]}}
    reads = []

    class _Adapter:
        http = object()

    def _fake_detail(http, aid):
        reads.append(aid)
        return pending if len(reads) == 1 else settled

    calls = []
    monkeypatch.setattr("wqb_harness.core.brain_api.get_simulation_result_json", _fake_detail)
    monkeypatch.setattr("wqb_harness.core.brain_api.get_alpha_check",
                        lambda http, aid, **kw: calls.append(aid))
    out = desk.refresh_ppa_eligibility("P1", camp, cfg={}, adapter=_Adapter())
    assert calls == ["P1"], "PENDING PPC must trigger /check exactly once"
    assert len(reads) == 2, "must re-read /alphas/{id} after the check"
    assert out.get("check_triggered") is True


def test_refresh_confirmed_flips_end_gate_and_ppa_to_pass(tmp_path):
    """A refreshed CONFIRMED sidecar turns both dimensions PASS."""
    from wqb_harness.confirmation_desk import _end_gate_dimension, _ppa_dimension
    from wqb_harness.core.task_exchange import write_signed_audit

    camp = _camp(tmp_path, end_gate={
        "alpha_id": "P1", "verdict": "UNKNOWN",
        "unknown_sources": ["ppa_unconfirmed"],
    })
    write_signed_audit(camp / "audits" / "ppa_eligibility_P1.json", {
        "alpha_id": "P1", "channel": "PPA", "refreshed": True,
        "status": "ELIGIBLE", "confirmed": True,
        "classifications": [{"group": "POWER_POOL", "value": "POWER_POOL_ELIGIBLE"}],
    })
    eg = _end_gate_dimension({}, "P1", camp)
    ppa = _ppa_dimension({"channel": "PPA"}, "P1", camp)
    assert eg["status"] == "PASS" and eg["evidence"]["ppa_refreshed_confirmed"] is True
    assert ppa["status"] == "PASS"


def test_hard_reject_never_downgrades_to_pending_review(tmp_path, monkeypatch):
    """NOT_ELIGIBLE / FAIL must REJECT even in a verified-empty region."""
    from wqb_harness.confirmation_desk import _end_gate_dimension, _ppa_dimension
    import wqb_harness.state_gov as sg
    from wqb_harness.core.task_exchange import write_signed_audit

    monkeypatch.setattr(sg, "os_book_verified_empty", lambda region: True)
    camp = _camp(tmp_path, end_gate={
        "alpha_id": "P1", "verdict": "UNKNOWN",
        "unknown_sources": ["ppa_unconfirmed"],
    })
    write_signed_audit(camp / "audits" / "ppa_eligibility_P1.json", {
        "alpha_id": "P1", "channel": "PPA", "refreshed": True,
        "status": "NOT_ELIGIBLE", "confirmed": False,
        "power_pool_correlation": "FAIL",
    })
    assert _end_gate_dimension({}, "P1", camp)["status"] == "REJECT"
    assert _ppa_dimension({"channel": "PPA", "region": "GLB"}, "P1", camp)["status"] == "REJECT"


def test_plan_b_pending_review_requires_all_four_conditions(tmp_path, monkeypatch):
    """PENDING_REVIEW only with refreshed + UNCONFIRMED + PENDING + empty region."""
    from wqb_harness.confirmation_desk import _ppa_dimension
    import wqb_harness.state_gov as sg
    from wqb_harness.core.task_exchange import write_signed_audit

    monkeypatch.setattr(sg, "os_book_verified_empty", lambda region: region == "GLB")
    camp = _camp(tmp_path, end_gate={"alpha_id": "P1", "verdict": "PASS"})
    side = {
        "alpha_id": "P1", "channel": "PPA", "refreshed": True,
        "status": "UNCONFIRMED", "confirmed": False,
        "power_pool_correlation": "PENDING",
    }
    write_signed_audit(camp / "audits" / "ppa_eligibility_P1.json", side)
    good = _ppa_dimension({"channel": "PPA", "region": "GLB"}, "P1", camp)
    assert good["status"] == "PENDING_REVIEW"
    assert any("人工" in str(r) for r in good["evidence"]["reasons"])

    # refreshed=False -> UNKNOWN
    write_signed_audit(camp / "audits" / "ppa_eligibility_P1.json", {**side, "refreshed": False})
    assert _ppa_dimension({"channel": "PPA", "region": "GLB"}, "P1", camp)["status"] == "UNKNOWN"
    # Non-empty region -> UNKNOWN
    write_signed_audit(camp / "audits" / "ppa_eligibility_P1.json", side)
    assert _ppa_dimension({"channel": "PPA", "region": "USA"}, "P1", camp)["status"] == "UNKNOWN"
