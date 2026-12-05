"""Step 3 regression matrix: correlation policy, state governance, repair budget,
daemon noise reduction."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wqb_harness.core.corr_policy import evaluate_corr_gate
from wqb_harness import state_gov


# --- P1-2: one correlation policy ----------------------------------------

def test_ppa_uses_power_pool_ceiling_not_prod_corr():
    # Low PC, high PPAC -> REJECT on the PPA lane.
    gate = evaluate_corr_gate(channel="PPA", prod_corr=0.42, power_pool_corr=0.65,
                              self_corr=0.30)
    assert gate["status"] == "REJECT"
    assert any("power_pool_corr" in r for r in gate["reasons"])


def test_ppa_passes_when_both_ceilings_respected():
    gate = evaluate_corr_gate(channel="PPA", prod_corr=0.58, power_pool_corr=0.25,
                              self_corr=0.30)
    assert gate["status"] == "PASS"


def test_ppa_without_power_pool_evidence_is_not_a_pass():
    gate = evaluate_corr_gate(channel="PPA", prod_corr=0.20, power_pool_corr=None,
                              self_corr=0.10)
    assert gate["status"] == "REJECT"


def test_self_corr_boundary_is_strict():
    # 0.50 is exactly AT the ceiling: REJECT on every channel.
    for channel in ("RA", "ATOM", "PPA"):
        gate = evaluate_corr_gate(channel=channel, prod_corr=0.10,
                                  power_pool_corr=0.10, self_corr=0.50)
        assert gate["status"] == "REJECT", channel
    assert evaluate_corr_gate(channel="RA", prod_corr=0.10, self_corr=0.4999)["status"] == "PASS"


def test_ppac_threshold_comes_from_settings():
    from wqb_harness.core.config import load_settings

    cfg = load_settings()
    assert float(cfg["family_strategy"]["ppac_hard_max"]) == pytest.approx(0.50)


# --- P1-3: CURRENT.json verification -------------------------------------

def _write_current(camp: Path, **overrides) -> dict:
    import hashlib

    doc = {
        "campaign": camp.name,
        "alpha_index": {},
        "do_not_reload": [],
        "extra": {},
    }
    doc.update(overrides)
    body = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    doc["sha256"] = digest
    (camp / "CURRENT.json").write_text(
        json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8"
    )
    return doc


def test_empty_alpha_index_is_a_valid_current(tmp_path):
    camp = tmp_path / "camp"
    camp.mkdir()
    _write_current(camp)
    assert state_gov.verify_current(camp)["ok"] is True


def test_current_without_alpha_index_still_fails(tmp_path):
    camp = tmp_path / "camp"
    camp.mkdir()
    doc = _write_current(camp)
    doc.pop("alpha_index")
    import hashlib

    body = json.dumps({k: v for k, v in doc.items() if k != "sha256"},
                      ensure_ascii=False, sort_keys=True, indent=2)
    doc["sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    (camp / "CURRENT.json").write_text(
        json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8"
    )
    assert state_gov.verify_current(camp)["ok"] is False


def test_ledger_digest_delegates_to_state_gov(tmp_path):
    from wqb_harness import ledger_digest

    camp = tmp_path / "camp"
    camp.mkdir()
    _write_current(camp)
    assert ledger_digest.verify_current(camp) is True


# --- P1-4: repair caps ---------------------------------------------------

def test_index_columns_carry_lineage():
    from wqb_harness.ledger_digest import INDEX_COLUMNS

    assert "parent_alpha_id" in INDEX_COLUMNS
    assert "mode" in INDEX_COLUMNS
    assert "channel" in INDEX_COLUMNS


def test_repair_threshold_is_channel_specific(tmp_path, monkeypatch):
    from wqb_harness import ast_sandbox

    camp = tmp_path / "camp"
    camp.mkdir()
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\texpression\tsharpe\tmode\tparent_alpha_id\n"
        "P1\trank(close)\t1.20\texplore\t\n", encoding="utf-8",
    )
    cfg = {
        "expression_gate": {"precheck_repair_max_rounds": 99,
                            "precheck_repair_max_gap_pct": 10.0},
        "quick_mode": {"promote_ra_min_sharpe": 1.25,
                       "promote_ppa_min_sharpe": 1.15,
                       "promote_d0_ra_min_sharpe": 1.55},
    }
    # RA: 1.20 is 4% below 1.25 -> within the 10% band, no gap error.
    ra = ast_sandbox._repair_mode_errors(
        {"parent_alpha_id": "P1", "channel": "RA", "settings": {"delay": 1}}, cfg, camp,
    )
    assert not any("near-gate" in e for e in ra)
    # PPA: 1.20 is 4.3% below 1.15 -> ABOVE the line, also no error.
    ppa = ast_sandbox._repair_mode_errors(
        {"parent_alpha_id": "P1", "channel": "PPA", "settings": {"delay": 1}}, cfg, camp,
    )
    assert not any("near-gate" in e for e in ppa)


def test_polish_cap_accumulates_across_batches(tmp_path):
    from wqb_harness.sim_runner import run_sim

    camp = tmp_path / "camp"
    camp.mkdir()
    import hashlib

    doc = {
        "campaign": camp.name, "alpha_index": {}, "do_not_reload": [],
        "extra": {"budget": {"max_legs": 100, "used_legs": 0,
                             "max_polish_legs_per_seed": 2,
                             "polish_legs_by_parent": {"P1": 2}}},
    }
    body = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)
    doc["sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    (camp / "CURRENT.json").write_text(
        json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8"
    )

    draft = camp / "draft.json"
    draft.write_text(json.dumps({
        "parent_alpha_id": "P1",
        "settings": {"region": "USA", "delay": 1, "universe": "TOP3000"},
        "expressions": ["rank(ts_delta(close, 5)) + rank(ts_mean(volume, 20))"],
    }), encoding="utf-8")
    result = run_sim(
        camp, draft, channel="RA", live=False, mode="repair",
        fingerprint_db=tmp_path / "fp.sqlite",
    )
    assert result["ok"] is False
    assert result.get("code") == "POLISH_LEGS_PER_SEED_EXCEEDED"
    assert result.get("prior_polish_legs") == 2


# --- P1-7: field syncer cache short circuit -------------------------------

def test_field_syncer_skips_network_when_cache_fresh(tmp_path):
    from wqb_harness.core.storage import StorageManager
    from wqb_harness.pipelines.field_syncer import sync_target_fields

    st = StorageManager(db_path=tmp_path / "s.db")
    st.upsert_datafields_cache(
        region="USA", delay=1, universe="TOP3000", dataset_id="fundamental6",
        fields=[{"id": "close", "type": "MATRIX"}], expected_count=1,
    )

    class _NoNetwork:
        def _ensure_session(self):  # pragma: no cover - must not be called
            raise AssertionError("network session created on a fresh cache")

        @property
        def http(self):  # pragma: no cover - must not be called
            raise AssertionError("http client touched on a fresh cache")

    res = sync_target_fields(
        _NoNetwork(), st, region="USA", delay=1, universe="TOP3000",
        dataset_ids=["fundamental6"], skip_fresh=True, stale_days=7,
    )
    assert res["datasets_synced"] == 0
    assert res.get("network_calls") == 0


def test_field_syncer_explicit_stale_days_wins(tmp_path, monkeypatch):
    from wqb_harness.pipelines import field_syncer

    seen: dict[str, object] = {}

    def _fake_sync(adapter, storage, **kwargs):
        seen.update(kwargs)
        return {
            "target": kwargs.get("region"), "errors": [],
            "datasets_total": 0, "datasets_synced": 0,
            "skipped_fresh": 0, "fields_upserted": 0,
        }

    monkeypatch.setattr(field_syncer, "sync_target_fields", _fake_sync)
    field_syncer.sync_all_targets(
        object(), object(), targets=["USA/1/TOP3000"], stale_days=1,
        cfg={"datafields_cache": {"stale_days": 14}},
    )
    assert seen["stale_days"] == 1
