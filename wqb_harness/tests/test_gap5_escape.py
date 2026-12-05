"""Gap 5 regression tests: ladder escape counters + OS gap sense + resume planner."""
from __future__ import annotations

import json
from wqb_harness import state_gov
from wqb_harness.daemon_scheduler import (
    classify_alpha, os_gap_snapshot, plan_resume_after_abnormal_exit, build_goal,
)


def _camp(tmp_path):
    camp = tmp_path / "camp"
    camp.mkdir()
    doc = {"campaign": "camp", "alpha_index": {"rows": 0}, "do_not_reload": [], "extra": {}}
    (camp / "CURRENT.json").write_text(json.dumps(doc), encoding="utf-8")
    (camp / "context_capsule.json").write_text(
        json.dumps({"note": ["x"], "current_sha256": ""}), encoding="utf-8"
    )
    return camp


def test_escape_to_dual_ra_after_three_batches(tmp_path):
    """L7: atom_stuck_batches is now 3 - one neutralization/decay diagnosis round
    must be allowed BEFORE abandoning the Single-Dataset exemption."""
    camp = _camp(tmp_path)
    checks = [{"name": "LOW_2Y_SHARPE", "result": "WARNING"}]
    for _ in range(2):
        doc = state_gov.update_campaign_counters(
            camp, dataset="ds1", checks=checks, full_sharpe_ok=True,
            two_year_sharpe=0.4, full_gate_passed=False,
        )
    # Two stuck batches are no longer enough.
    assert doc["extra"]["atom_2y_stuck_batches"]["ds1"] == 2
    assert "ESCAPE_TO_DUAL_RA" not in doc["extra"].get("escape_directives", [])
    doc = state_gov.update_campaign_counters(
        camp, dataset="ds1", checks=checks, full_sharpe_ok=True,
        two_year_sharpe=0.4, full_gate_passed=False,
    )
    assert doc["extra"]["atom_2y_stuck_batches"]["ds1"] == 3
    assert "ESCAPE_TO_DUAL_RA" in doc["extra"]["escape_directives"]


def test_no_escape_when_ladder_present_or_2y_none(tmp_path):
    camp = _camp(tmp_path)
    doc = state_gov.update_campaign_counters(
        camp, dataset="ds1",
        checks=[{"name": "LOW_2Y_SHARPE", "result": "WARNING"},
                {"name": "IS_LADDER_SHARPE", "result": "WARNING"}],
        full_sharpe_ok=True, two_year_sharpe=0.4, full_gate_passed=True,
    )
    assert doc["extra"]["atom_2y_stuck_batches"]["ds1"] == 0
    doc2 = state_gov.update_campaign_counters(
        camp, dataset="ds2", checks=[{"name": "LOW_2Y_SHARPE", "result": "WARNING"}],
        full_sharpe_ok=True, two_year_sharpe=None, full_gate_passed=False,
    )
    assert doc2["extra"]["atom_2y_stuck_batches"]["ds2"] == 0


def test_tech_fail_excluded_from_counters(tmp_path):
    camp = _camp(tmp_path)
    doc = state_gov.update_campaign_counters(
        camp, dataset="ds1", checks=[{"name": "LOW_2Y_SHARPE", "result": "WARNING"}],
        full_sharpe_ok=True, two_year_sharpe=0.4, full_gate_passed=False,
        tech_fail=True,
    )
    assert doc["extra"]["atom_2y_stuck_batches"] == {}
    assert "escape_directives" not in doc["extra"]


def test_classifications_exact_ids():
    assert classify_alpha({"classifications": [{"id": "DATA_USAGE:SINGLE_DATA_SET"},
                                               {"id": "POWER_POOL:POWER_POOL_ELIGIBLE"}]}) == "ATOM_PPA"
    assert classify_alpha({"classifications": [{"id": "POWER_POOL:POWER_POOL_ELIGIBLE"}]}) == "PPA"
    assert classify_alpha({"classifications": [{"id": "REGULAR:REGULAR"}]}) == "REGULAR"
    # Tag-like strings must NOT be treated as classifications.
    assert classify_alpha({"tags": ["powerpoolselected"]}) == "UNKNOWN"


def test_os_gap_snapshot_recovery_priority():
    alphas = [{"region": "USA", "delay": 1, "classifications": [{"id": "REGULAR:REGULAR"}]},
              {"region": "USA", "delay": 1, "classifications": [{"id": "REGULAR:REGULAR"}]}]
    snap = os_gap_snapshot(alphas)
    assert snap["S_A"] == 0.0 and snap["atom_recovery_priority"] is True
    goal = build_goal({"regular": 1, "super": 0, "atom_recovery_priority": True})
    assert "ATOM_RECOVERY_PRIORITY" in goal


def test_resume_planner_cap_and_cooldown(tmp_path):
    a = plan_resume_after_abnormal_exit(returncode=1, state_dir=tmp_path)
    b = plan_resume_after_abnormal_exit(returncode=1, state_dir=tmp_path)
    assert a["resume"] is True and b["resume"] is False
    assert b["reason"] == "cooldown active"
    assert plan_resume_after_abnormal_exit(returncode=0, state_dir=tmp_path)["resume"] is False
