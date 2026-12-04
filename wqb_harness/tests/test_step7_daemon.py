"""Step 7 acceptance: daemon dry-run + STOP + confirmation desk submit gate."""
import json

from wqb_harness.confirmation_desk import build_health_card
from wqb_harness.daemon_scheduler import build_goal, plan_slots, stop_requested


def test_daemon_dry_run_never_launches(tmp_path):
    stop = tmp_path / "STOP"
    plan = plan_slots(region="USA", stop_file=stop)
    assert plan["ok"] is True
    assert plan["mode"] == "DRY_RUN"
    assert plan["launched"] is False
    assert plan["inventory"] == "UNKNOWN"  # no fabricated all-clear
    assert plan["caps"] == {"regular": 4, "super": 1}
    assert "3+1" in plan["goal"] or "3+1" in build_goal(plan["gaps"])


def test_stop_file_circuit_breaker(tmp_path):
    stop = tmp_path / "STOP"
    assert stop_requested(stop) is False
    stop.write_text("halt", encoding="utf-8")
    assert stop_requested(stop) is True
    plan = plan_slots(stop_file=stop)
    assert plan["stopped"] is True and plan["ok"] is False
    assert plan["goal"] == ""


def test_confirmation_desk_disabled_without_skeptic_pass(tmp_path):
    camp = tmp_path / "camp"
    (camp / "audits").mkdir(parents=True)
    # No skeptic verdict file -> UNKNOWN -> submit disabled
    card = build_health_card("A1", camp)
    assert card["submit_enabled"] is False
    assert card["dimensions"]["skeptic"]["status"] == "UNKNOWN"


def test_confirmation_desk_enabled_only_when_all_pass(tmp_path):
    camp = tmp_path / "camp"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tfailure_reason\tprod_corr\n"
        "A1\tPASS\t\t0.42\n",
        encoding="utf-8",
    )
    (audits / "robust_A1.json").write_text(
        json.dumps({"verdict": "PASS", "missing_count": 0}), encoding="utf-8"
    )
    (audits / "skeptic_verdict_A1.json").write_text(
        json.dumps({"verdict": "PASS", "reasons": []}), encoding="utf-8"
    )
    card = build_health_card("A1", camp)
    assert card["submit_enabled"] is True
    assert all(d["status"] in {"PASS", "PROCEED"} for d in card["dimensions"].values())
