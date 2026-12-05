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
    pack = {"alpha_id": "A1", "pack_sha256": "deadbeef"}
    (camp / "audits" / "skeptic_pack_A1.json").write_text(json.dumps(pack), encoding="utf-8")
    (camp / "audits" / "skeptic_verdict_A1.json").write_text(
        json.dumps({"verdict": "PASS", "signed_by": "VALIDATE_VERDICT",
                    "pack_sha256": "deadbeef"}), encoding="utf-8"
    )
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
    # Platform checks come from the raw SimResult, never from evidence_rows.
    assert [c["name"] for c in pack["checks"]] == ["LOW_SHARPE", "UNITS"]
    assert pack["margin_bps"] == pytest.approx(18.5)
    assert pack["pnl_verdict"]["yearly_stats"][0]["year"] == 2024
    assert pack["channel"] == "PPA"
    assert pack["power_pool_corr"] == pytest.approx(0.21)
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
    card = build_health_card("A1", camp)
    cmd = card["next_cmd"]
    # Nothing was measured yet: the desk must name the measurement to run, and the
    # PPA lane must be spelled out (it uses the 0.50 Power-Pool ceiling, not 0.70).
    assert card["submit_enabled"] is False
    assert cmd.startswith("uv run wqb gate ")
    assert "--alpha-id A1" in cmd
    assert "--channel PPA" in cmd
