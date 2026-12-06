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
