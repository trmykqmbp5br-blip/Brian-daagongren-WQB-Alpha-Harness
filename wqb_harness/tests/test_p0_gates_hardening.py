"""Phase 1 P0 hardening regression tests (V1/V2/V3/V5/V8)."""
from __future__ import annotations

import json

import pytest

from wqb_harness.cli import main
from wqb_harness.confirmation_desk import build_health_card
from wqb_harness.core.gates import evaluate_income_quality
from wqb_harness.sim_runner import _enforce_track_budget, run_sim

def _fake_signed_skeptic(camp, alpha: str = "A1", *, pack_sha: str = "xyz") -> None:
    """R3: a submit-enabled card needs a SIGNED verdict AND its evidence document.

    These fixtures used to write two UNSIGNED JSON files carrying
    signed_by="VALIDATE_VERDICT" and expect the submit button to light up - the
    exact hole the HMAC signature closes. Tests now produce what the Python
    runner produces, so a real regression still shows up as a red test.
    """
    from pathlib import Path as _P

    from wqb_harness.core.task_exchange import write_signed_audit as _wsa

    audits = _P(camp) / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    (audits / f"skeptic_pack_{alpha}.json").write_text(
        json.dumps({"alpha_id": alpha, "pack_sha256": pack_sha}), encoding="utf-8",
    )
    _wsa(audits / f"skeptic_verdict_{alpha}.json", {
        "alpha_id": alpha, "pack_sha256": pack_sha, "verdict": "PASS",
        "signed_by": "PYTHON_SKEPTIC_RUNNER", "mode": "readiness",
        "reasons": [], "evidence_rows": [], "missing_count": 0,
    })
    _wsa(audits / f"skeptic_evidence_{alpha}.json", {
        "alpha_id": alpha, "kind": "skeptic_evidence", "pack_sha256": pack_sha,
        "checks": [], "pending_checks": [],
        "evidence_completeness": {"complete": True, "missing": []},
    })

def _draft(tmp_path, n):
    p = tmp_path / "draft.json"
    p.write_text(
        json.dumps({"expressions": [f"rank(close) + rank(volume) + rank(returns) + rank(cap) + rank(low) + rank(high) + rank(open) + rank(vwap) + rank(volume) + rank(close) + rank(low) + rank(high) + rank(open) + rank(vwap) + rank(close) + rank(low)" for _ in range(n)]}),
        encoding="utf-8",
    )
    return p


def test_sim_live_probe_gt2_rejected(tmp_path, capsys):

    draft = _draft(tmp_path, 3)
    rc = main(["sim", "--campaign", str(tmp_path / "c"), "--draft", str(draft),
               "--live", "--mode", "probe", "--precheck-token", "fake"])
    assert rc == 1
    assert ">2 expressions" in capsys.readouterr().err


def test_precheck_probe_gt2_warns(tmp_path, capsys):

    draft = _draft(tmp_path, 3)
    main(["precheck", "--draft", str(draft), "--mode", "probe"])
    out = capsys.readouterr().out
    assert "WARN: probe token cannot be used for live multi-sim" in out


def test_budget_no_escalation_and_default_cap(tmp_path):

    camp = tmp_path / "c"
    camp.mkdir()
    _enforce_track_budget(camp, 1, max_legs=20, cfg={})
    res = _enforce_track_budget(camp, 1, max_legs=999, cfg={})
    assert res["ok"] is False
    assert res["code"] == "BUDGET_ESCALATION_FORBIDDEN"

    camp2 = tmp_path / "c2"
    camp2.mkdir()
    res2 = _enforce_track_budget(camp2, 1, max_legs=None, cfg={})
    assert res2["ok"] is True


    assert res2["max_legs"] == 100
    assert res2["pool"] == "discovery"


def test_signed_audit_tamper_disables_submit(tmp_path):

    from wqb_harness.core.task_exchange import write_signed_audit

    camp = tmp_path / "c"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    base = {
        "alpha_id": "A1", "verdict": "PASS", "max_corr": 0.31,
        "prod_corr": 0.30, "missing_count": 0,
    }
    for name in ("screen_A1.json", "end-gate_A1.json", "selfcorr_A1.json",
                 "prodcorr_A1.json", "robust_A1.json"):
        write_signed_audit(audits / name, dict(base))
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tlocal_sc\tend_gate\n"
        "A1\tPASS\t0.30\t0.31\tPASS\n", encoding="utf-8",
    )

    _fake_signed_skeptic(camp, pack_sha="abc")
    card = build_health_card("A1", camp)
    assert card["submit_enabled"] is True

    p = audits / "screen_A1.json"
    obj = json.loads(p.read_text(encoding="utf-8"))
    obj["verdict"] = "PASS"
    obj["injected"] = True
    p.write_text(json.dumps(obj), encoding="utf-8")
    assert build_health_card("A1", camp)["submit_enabled"] is False


def test_ppa_channel_pc_threshold(tmp_path):

    from wqb_harness.core.task_exchange import write_signed_audit

    camp = tmp_path / "c"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    write_signed_audit(audits / "screen_A1.json", {"alpha_id": "A1", "verdict": "PASS"})
    write_signed_audit(audits / "prodcorr_A1.json",
                       {"alpha_id": "A1", "channel": "PPA", "prod_corr": 0.62})
    write_signed_audit(audits / "selfcorr_A1.json", {"alpha_id": "A1", "max_corr": 0.31})
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tlocal_sc\tend_gate\n"
        "A1\tPASS\t0.62\t0.31\tPASS\n", encoding="utf-8",
    )
    card = build_health_card("A1", camp)
    assert card["dimensions"]["pc_sc"]["status"] == "REJECT"
    assert any("0.50" in str(r) for r in card["dimensions"]["pc_sc"]["evidence"]["reasons"])
