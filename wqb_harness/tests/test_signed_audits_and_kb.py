"""Phase 2 T2.3/T2.4: signed audits + kb_append provenance tests."""
from __future__ import annotations

import json

import pytest

from wqb_harness import state_gov
from wqb_harness.core.task_exchange import verify_signed_audit, write_signed_audit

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

def test_signed_audit_roundtrip_and_tamper(tmp_path):
    p = tmp_path / "audits" / "screen_A1.json"
    write_signed_audit(p, {"alpha_id": "A1", "verdict": "PASS", "nested": {"x": 1}})
    ok, payload, reason = verify_signed_audit(p)
    assert ok and reason == "ok"
    assert payload["verdict"] == "PASS"
    # Tamper one byte.
    obj = json.loads(p.read_text(encoding="utf-8"))
    obj["nested"]["x"] = 2
    p.write_text(json.dumps(obj, sort_keys=True), encoding="utf-8")
    ok2, payload2, reason2 = verify_signed_audit(p)
    assert not ok2 and payload2 is None and reason2 == "audit_hmac_mismatch"


def test_kb_append_verified_skeletons_rejects_unsigned(tmp_path, monkeypatch):
    # V6: no hand-filled fail_count/pc; needs a signed health card at campaign.
    camp = tmp_path / "campaign"
    (camp / "audits").mkdir(parents=True)
    rec = {
        "alpha_id": "A1",
        "campaign_dir": str(camp),
        "expression": "rank(close)",
        "note": "promote",
        "fail_count": 0,
        "pc": 0.1,
    }
    monkeypatch.setattr(state_gov, "SKELETONS_FILE", tmp_path / "verified_skeletons.md")
    # No signed screen audit -> card submit_enabled False -> reject.
    assert state_gov.kb_append("verified-skeletons", rec) == 1
    assert not (tmp_path / "verified_skeletons.md").exists()


def test_kb_append_verified_skeletons_rejects_duplicate(tmp_path, monkeypatch):
    # Two appends of the same skeleton must be rejected the second time.
    from wqb_harness.confirmation_desk import build_health_card  # noqa: F401
    from wqb_harness.core.task_exchange import write_signed_audit

    camp = tmp_path / "campaign"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    base = {"alpha_id": "A1", "verdict": "PASS", "max_corr": 0.31,
            "prod_corr": 0.30, "missing_count": 0}
    for name in ("screen_A1.json", "end-gate_A1.json", "selfcorr_A1.json",
                 "prodcorr_A1.json", "robust_A1.json"):
        write_signed_audit(audits / name, dict(base))
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tlocal_sc\tend_gate\n"
        "A1\tPASS\t0.30\t0.31\tPASS\n", encoding="utf-8",
    )
    _fake_signed_skeptic(camp)
    dest = tmp_path / "verified_skeletons.md"
    monkeypatch.setattr(state_gov, "SKELETONS_FILE", dest)
    assert build_health_card("A1", camp)["submit_enabled"] is True
    rec = {"alpha_id": "A1", "campaign_dir": str(camp),
           "expression": "rank(close)", "note": "p1"}
    assert state_gov.kb_append("verified-skeletons", rec) == 0
    assert dest.exists()
    assert state_gov.kb_append("verified-skeletons", rec) == 1
