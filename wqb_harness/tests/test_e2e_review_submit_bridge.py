"""Step 1 regression matrix: review -> submit bridge, skeptic provenance, next_cmd.

Covers P0-1 (double-ledger split), P0-2 (skeptic pack provenance + exhaustion
contract) and P0-3 (confirmation desk state machine / terminal REJECT).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wqb_harness.confirmation_desk import build_health_card
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import write_signed_audit
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.skeptic_gate import pack_from_disk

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

def _cfg() -> dict:
    return {}


def _camp(tmp_path: Path) -> Path:
    camp = tmp_path / "camp"
    (camp / "audits").mkdir(parents=True, exist_ok=True)
    return camp


def _index(camp: Path, *rows: str, header: str | None = None) -> None:
    head = header or "alpha_id\texpression\tregion\tuniverse\tdelay\tsharpe\tfitness\tturnover\tmargin_bps\tprod_corr\tlocal_sc"
    (camp / "alpha-index.tsv").write_text("\n".join([head, *rows]) + "\n", encoding="utf-8")


def _signed(path: Path, payload: dict) -> None:
    write_signed_audit(path, payload)


# --- P0-1: the bridge ------------------------------------------------------

def test_upsert_campaign_candidate_is_idempotent_and_never_downgrades(tmp_path):
    st = StorageManager(db_path=tmp_path / "s.db")
    for _ in range(3):
        st.upsert_campaign_candidate(
            "A1", campaign_dir=str(tmp_path), expression="rank(close)",
            metrics={"sharpe": 1.9, "fitness": 1.1},
        )
    with st._connect() as conn:
        n = conn.execute("SELECT COUNT(*) AS n FROM alphas_record").fetchone()["n"]
    assert n == 1
    row = st.get_alpha_record("A1")
    assert row["status"] == "PENDING_REVIEW"
    assert row["campaign_dir"] == str(tmp_path)

    # A simulated projection must not undo the review queue position.
    st.upsert_campaign_candidate(
        "A1", campaign_dir=str(tmp_path), expression="rank(close)", status="SIMULATED",
    )
    assert st.get_alpha_record("A1")["status"] == "PENDING_REVIEW"

    # Once submitted, nothing may write it back into the queue.
    st.update_alpha_audit_result(alpha_id="A1", status="SUBMITTED")
    st.upsert_campaign_candidate(
        "A1", campaign_dir=str(tmp_path), expression="rank(close)",
    )
    assert st.get_alpha_record("A1")["status"] == "SUBMITTED"


def test_update_alpha_corr_stamps_fresh_pc(tmp_path):
    st = StorageManager(db_path=tmp_path / "s.db")
    st.upsert_campaign_candidate("A1", expression="rank(close)")
    assert st.update_alpha_corr("A1", prod_corr=0.31, power_pool_corr=0.22, channel="PPA") == 1
    row = st.get_alpha_record("A1")
    assert row["prod_corr"] == pytest.approx(0.31)
    assert row["prod_corr_at"]
    assert row["power_pool_corr"] == pytest.approx(0.22)
    assert row["channel"] == "PPA"


def test_review_queue_visible_after_green_card(tmp_path, monkeypatch):
    camp = _camp(tmp_path)
    _index(camp, "A1\trank(close)\tUSA\tTOP3000\t1\t1.9\t1.1\t0.2\t25\t0.42\t0.30")
    _signed(camp / "audits" / "screen_A1.json", {"verdict": "PASS", "alpha_id": "A1"})
    _signed(camp / "audits" / "end-gate_A1.json", {"verdict": "PASS", "alpha_id": "A1"})
    _signed(camp / "audits" / "selfcorr_A1.json", {"max_corr": 0.30, "alpha_id": "A1"})
    _signed(camp / "audits" / "prodcorr_A1.json",
            {"prod_corr": 0.42, "channel": "RA", "alpha_id": "A1"})
    _signed(camp / "audits" / "robust_A1.json", {"verdict": "PASS", "alpha_id": "A1"})
    _fake_signed_skeptic(camp, pack_sha="deadbeef")
    card = build_health_card("A1", camp)
    assert card["submit_enabled"] is True
    assert card["next_cmd"] == "READY_FOR_HUMAN_CONFIRM_DESK"


# --- P0-2: skeptic pack provenance ----------------------------------------

def test_pack_from_disk_reads_real_checks_and_margin(tmp_path):
    camp = _camp(tmp_path)
    checks = [{"name": "LOW_SHARPE", "result": "PASS"}, {"name": "UNITS", "result": "PENDING"}]
    batch = {
        "results": [{
            "alpha_id": "A1", "expression": "rank(close)",
            "settings": {"region": "USA", "universe": "TOP3000", "delay": 1},
            "checks": checks, "margin_bps": 18.5,
            "yearly_stats": [{"year": 2024, "sharpe": 1.6, "pnl": 0.1}],
        }],
    }
    (camp / "batches").mkdir(parents=True, exist_ok=True)
    (camp / "batches" / "batch_001_results.json").write_text(json.dumps(batch), encoding="utf-8")
    _signed(camp / "audits" / "screen_A1.json", {"verdict": "PASS", "alpha_id": "A1"})
    _signed(camp / "audits" / "end-gate_A1.json", {"verdict": "PASS", "alpha_id": "A1"})
    _signed(camp / "audits" / "selfcorr_A1.json", {"max_corr": 0.30})
    _signed(camp / "audits" / "prodcorr_A1.json",
            {"prod_corr": 0.42, "power_pool_corr": 0.21, "channel": "PPA"})

    pack = pack_from_disk("A1", camp)
    # R3: the platform checks / margin / correlation numbers are now in the SIGNED
    # evidence document; the reviewer payload only carries names and booleans.
    from wqb_harness.skeptic_gate import read_evidence_document

    evidence = read_evidence_document("A1", camp)
    assert [c["name"] for c in evidence["checks"]] == ["LOW_SHARPE", "UNITS"]
    assert evidence["margin_bps"] == pytest.approx(18.5)
    assert evidence["yearly_stats"][0]["year"] == 2024
    assert evidence["power_pool_corr"] == pytest.approx(0.21)
    assert evidence["pack_sha256"] == pack["pack_sha256"]
    # The reviewer payload keeps what it needs and loses every magnitude.
    assert pack["channel"] == "PPA"
    assert pack["check_states"] == {"LOW_SHARPE": "PASS", "UNITS": "PENDING"}
    assert pack["pending_checks"] == ["UNITS"]
    assert "margin_bps" not in pack and "prod_corr" not in pack
    assert "18.5" not in json.dumps(pack)
    # A PENDING platform check is missing evidence, never a pass.
    assert pack["evidence_completeness"]["complete"] is False


def test_exhaustion_requires_disk_legs(tmp_path):
    camp = _camp(tmp_path)
    _index(camp, header="alpha_id\texpression")
    from wqb_harness.state_gov import _exhaustion_from_index

    stats = _exhaustion_from_index(camp)
    assert stats["total_legs"] == 0
    assert stats["dataset"] == []


# --- P0-3: next_cmd state machine -----------------------------------------

def _green_base(camp: Path) -> None:
    _index(camp, "A1\trank(close)\tUSA\tTOP3000\t1\t1.9\t1.1\t0.2\t25\t0.42\t0.30")
    _signed(camp / "audits" / "screen_A1.json", {"verdict": "PASS", "alpha_id": "A1"})


def test_next_cmd_terminal_reject(tmp_path):
    camp = _camp(tmp_path)
    _green_base(camp)
    _signed(camp / "audits" / "end-gate_A1.json", {"verdict": "CLOSE", "alpha_id": "A1"})
    card = build_health_card("A1", camp)
    assert card["next_cmd"] == "STOP_REJECTED"
    assert card["submit_enabled"] is False


def test_next_cmd_commands_carry_alpha_id_and_channel(tmp_path):
    camp = _camp(tmp_path)
    _green_base(camp)
    _signed(camp / "audits" / "end-gate_A1.json", {"verdict": "PASS", "alpha_id": "A1"})
    _signed(camp / "audits" / "selfcorr_A1.json", {"max_corr": 0.30})
    _signed(camp / "audits" / "prodcorr_A1.json", {"prod_corr": 0.42, "channel": "PPA"})
    # New pre-PC order: robust + skeptic must be signed first, otherwise the
    # next_cmd is those steps (not prodcorr). Sign them so this test still
    # checks that the PPA prodcorr command carries the right channel.
    _signed(camp / "audits" / "robust_A1.json", {"verdict": "PASS"})
    _fake_signed_skeptic(camp)
    card = build_health_card("A1", camp)
    cmd = card["next_cmd"]
    # The desk must name the measurement to run, and the PPA lane must be spelled
    # out (it uses the 0.50 Power-Pool ceiling, not 0.70).
    assert card["submit_enabled"] is False
    assert cmd.startswith("uv run wqb gate ")
    assert "--alpha-id A1" in cmd
    assert "--channel PPA" in cmd
