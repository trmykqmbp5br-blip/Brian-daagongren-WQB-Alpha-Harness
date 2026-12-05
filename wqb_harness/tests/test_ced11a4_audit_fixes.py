"""Regression tests for the 11 ced11a4-audit fixes."""
from __future__ import annotations

import json
from pathlib import Path

from wqb_harness import state_gov
from wqb_harness.core.corr_policy import should_skip_platform_pc
from wqb_harness.core.precheck_token import issue_token, verify_token
from wqb_harness.daemon_scheduler import os_gap_snapshot
from wqb_harness.pipelines.alpha_submitter import pure_ppa_cap_blocked


def _camp(tmp_path):
    camp = tmp_path / "camp"
    camp.mkdir()
    doc = {"campaign": "camp", "alpha_index": {"rows": 1}, "do_not_reload": ["batches/"], "extra": {}}
    (camp / "CURRENT.json").write_text(json.dumps(doc), encoding="utf-8")
    (camp / "context_capsule.json").write_text(
        json.dumps({"note": ["x"], "current_sha256": ""}), encoding="utf-8")
    return camp


def test_h01_current_hash_verifies():
    camp = _camp(Path(__file__).parent / "_tmp_h01") if False else _camp(_tmp_path())
    state_gov.update_campaign_counters(
        camp, dataset="ds", checks=[{"name": "LOW_2Y_SHARPE", "result": "WARNING"}],
        full_sharpe_ok=True, two_year_sharpe=0.4, full_gate_passed=False)
    assert state_gov.verify_current(camp)["ok"] is True


def _tmp_path():
    import tempfile
    return Path(tempfile.mkdtemp(prefix="wqb_h01_"))


def test_h02_triangle_any():
    assert should_skip_platform_pc([0.8, 0.6], 0.70) is True
    assert should_skip_platform_pc([0.6, 0.5], 0.70) is False


def test_h03_no_hardcoded_year_stale():
    from wqb_harness.core.models import SimResult
    from wqb_harness.quality_gate import end_gate
    dates = [f"2023-01-{d+1:02d}" for d in range(30)]
    sim = SimResult(alpha_id="A1", expression="rank(close)",
                    settings=SimResult.model_fields["settings"].annotation(),
                    # V5: 5 real years, because a shorter history is now its OWN
                    # rejection (SHORT_HISTORY_REJECT). The rule under test here is
                    # that the tail is judged by FLAT DAYS, not by "2026 - last_year".
                    yearly_stats=[{"year": y, "sharpe": 2.0} for y in range(2019, 2024)],
                    pnl_series={d: float(i) for i, d in enumerate(dates)})
    out = end_gate(sim)
    assert out["verdict"] != "CLOSE"  # the 2023 IS table must not be killed


def test_h04_token_replay_and_live(monkeypatch, tmp_path):
    import wqb_harness.core.precheck_token as pt
    monkeypatch.setattr(pt, "_SECRET_PATH", tmp_path / "secret")
    monkeypatch.setattr(pt, "_TOKENS", tmp_path / "tokens")
    d = tmp_path / "d.json"
    d.write_text('{"expressions": ["rank(close)"]}', encoding="utf-8")
    tok = issue_token(d, channel="RA", verdict={"ok": True})
    assert verify_token(tok, d, channel="RA")[0] is True
    assert verify_token(tok, d, channel="RA")[0] is False  # replay rejected


def test_h05_precheck_draft_settings():
    from wqb_harness.ast_sandbox import _fingerprint_settings
    from wqb_harness.sim_runner import _settings_from_draft
    cfg = {"simulation": {"region": "USA", "delay": 1}}
    draft = {"settings": {"region": "DEU", "delay": 0}}
    a = _fingerprint_settings(cfg, draft)
    b = _settings_from_draft(draft, cfg)
    assert a.region == b.region == "DEU" and a.delay == b.delay == 0


def test_settings_from_draft_keeps_simulation_mode():
    """A draft asking for QUICK must not be silently simulated as FULL.

    Regression: _settings_from_draft only forwarded region/universe/delay/
    neutralization/decay/truncation/max_trade, so SimSettings fell back to its
    FULL default and every live batch burned full-simulation quota.
    """
    from wqb_harness.sim_runner import _settings_from_draft

    cfg = {"simulation": {"default_mode": "QUICK"}}
    quick = _settings_from_draft(
        {"settings": {"region": "EUR", "dr": 1, "simulation_mode": "QUICK"}}, cfg)
    assert quick.simulation_mode == "QUICK"
    assert quick.to_wqb_payload()["simulationMode"] == "QUICK"
    assert quick.to_wqb_payload()["visualization"] is False

    # cfg fallback: no per-draft override still honours simulation.default_mode.
    assert _settings_from_draft({"settings": {"region": "EUR"}}, cfg).simulation_mode == "QUICK"

    full = _settings_from_draft(
        {"settings": {"region": "EUR", "simulation_mode": "FULL"}}, cfg)
    assert full.simulation_mode == "FULL"
    assert full.to_wqb_payload()["simulationMode"] == "FULL"


def test_m01_sp_not_constant():
    alphas = [{"region": "USA", "delay": 1, "category": "m", "classifications": [{"id": "REGULAR:REGULAR"}]}]
    snap = os_gap_snapshot(alphas)
    assert snap["P"] == 1 and snap["P_max"] > 1 and snap["S_P"] < 1.0


def test_m02_pure_ppa_region_and_regular():
    classes = {"A": {"POWER_POOL:POWER_POOL_ELIGIBLE", "REGULAR:REGULAR"}}
    assert pure_ppa_cap_blocked(classes) is False
    # P2-3: the cap is 10, so exactly 10 is legal (9 submitted + 1 in this batch).
    exactly_cap = {f"P{i}": {"POWER_POOL:POWER_POOL_ELIGIBLE"} for i in range(10)}
    assert pure_ppa_cap_blocked(exactly_cap) is False
    over_cap = {f"P{i}": {"POWER_POOL:POWER_POOL_ELIGIBLE"} for i in range(11)}
    assert pure_ppa_cap_blocked(over_cap) is True


def test_m03_cooldown_reset_and_legs(tmp_path):
    camp = _camp(tmp_path)
    doc = state_gov.update_campaign_counters(
        camp, dataset="ds", checks=[], full_sharpe_ok=False, two_year_sharpe=None,
        full_gate_passed=False, leg_count=8)
    assert doc["extra"]["cooldown_rotation"]["ds:legs"] == 8
    doc2 = state_gov.update_campaign_counters(
        camp, dataset="ds", checks=[], full_sharpe_ok=True, two_year_sharpe=None,
        full_gate_passed=True)
    assert doc2["extra"]["cooldown_rotation"]["ds:legs"] == 0
    assert doc2["extra"]["cooldown_rotation"]["ds:zero_batches"] == 0


def test_m04_canonical_size_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(state_gov, "CANONICAL_DIR", tmp_path)
    monkeypatch.setattr(state_gov, "CANONICAL_MAX_BYTES", 100)
    rec = {"fail_count": 0, "pc": 0.5, "note": "x" * 200, "filename": "big.md"}
    assert state_gov.kb_append("canonical", rec) == 1
    assert not (tmp_path / "big.md").exists()


def test_m05_kb_get_by_item_id():
    from wqb_harness.core.kb_store import KBStore
    kb = KBStore()
    try:
        out = kb.read_community_item_slice("no-such-id")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown item must fail closed")


def test_m06_wheels_wired():
    from wqb_harness import quality_gate as qg
    assert hasattr(qg, "pc_preflight") and "pc_preflight" in qg.__all__
    src = Path("wqb_harness/core/wqb_adapter.py").read_text(encoding="utf-8")
    assert "record_latency(elapsed" in src
    rob = Path("wqb_harness/robustness_audit.py").read_text(encoding="utf-8")
    assert "neighbor_ok" in rob and "decay_ok" in rob
    web = Path("wqb_harness/web/server.py").read_text(encoding="utf-8")
    assert "submit_authorized_alphas" in web
