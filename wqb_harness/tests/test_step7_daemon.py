"""Step 7 acceptance: daemon dry-run + STOP + confirmation desk submit gate."""
import json

from wqb_harness.confirmation_desk import build_health_card
from wqb_harness.core.task_exchange import write_signed_audit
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
    """All five dimensions PASS only with genuine signed evidence."""
    from wqb_harness.skeptic_gate import pack_skeptic, save_verdict, validate_verdict

    camp = tmp_path / "camp"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tfailure_reason\tprod_corr\tlocal_sc\tend_gate\n"
        "A1\tPASS\t\t0.42\t0.30\tPASS\n",
        encoding="utf-8",
    )
    base = {"alpha_id": "A1", "verdict": "PASS", "max_corr": 0.31,
            "prod_corr": 0.30, "missing_count": 0}
    for name in ("screen_A1.json", "end-gate_A1.json", "selfcorr_A1.json",
                 "prodcorr_A1.json", "robust_A1.json"):
        write_signed_audit(audits / name, dict(base))
    bundle = {
        "checks": [{"name": "LOW_SHARPE", "result": "PASS"}],
        "pnl_verdict": {"yearly_stats": [{"year": 2024, "pnl": 1.0}]},
        "self_corr": 0.30, "prod_corr": 0.42, "margin_bps": 20.0,
    }
    pack = pack_skeptic("A1", campaign_dir=camp, **bundle)
    raw = {"pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
           "risks": ["r1", "r2"]}
    signed = validate_verdict(raw, pack=pack)
    signed["pack_sha256"] = pack["pack_sha256"]
    save_verdict("A1", signed, campaign_dir=camp)
    card = build_health_card("A1", camp)
    assert card["submit_enabled"] is True, card["dimensions"]
    # This fixture is an RA alpha, so the PPA membership dimension is
    # NOT_APPLICABLE - there is nothing to confirm off the PPA lane. Every OTHER
    # dimension must still be an affirmative PASS.
    assert card["dimensions"]["ppa"]["status"] == "NOT_APPLICABLE"
    assert all(
        d["status"] in {"PASS", "PROCEED"}
        for name, d in card["dimensions"].items() if name != "ppa"
    )
