# Step 8A acceptance: outer-loop daemon slots + sim dry/live branch isolation.
from __future__ import annotations

import json

import pytest

from wqb_harness import daemon_scheduler
from wqb_harness.core.config import PACKAGE_ROOT


def _campaign(tmp_path, exprs=("ts_rank(close, 20)", "ts_rank(volume, 20)")):
    camp = tmp_path / "camp"
    camp.mkdir()
    draft = tmp_path / "draft.json"
    draft.write_text(json.dumps({"expressions": list(exprs)}), encoding="utf-8")
    return camp, draft


def test_stop_file_repo_root_and_goal_no_garble():
    assert daemon_scheduler.STOP_FILE == PACKAGE_ROOT.parent / ".state" / "STOP"
    goal = daemon_scheduler.build_goal({"regular": 2, "super": 0})
    assert "3+1" in goal and "槽位补缺" in goal
    assert "\ufffd" not in goal  # no mojibake replacement char


def test_plan_slots_without_storage_is_unknown():
    plan = daemon_scheduler.plan_slots(cfg={}, stop_file="/nonexistent/STOP")
    assert plan["inventory"] == "UNKNOWN"
    assert plan["gaps"] == {"regular": 4, "super": 1}
    assert plan["launched"] is False


def test_plan_slots_with_storage_reads_real_gaps(tmp_path):
    from wqb_harness.core.storage import StorageManager

    db = tmp_path / "state.db"
    st = StorageManager(db_path=db)
    # seed one consumed regular slot today via the real ledger
    st.record_submission(
        alpha_id="A1", region="USA", slot_kind="REGULAR", outcome="SUBMITTED",
    )
    plan = daemon_scheduler.plan_slots(
        cfg={}, stop_file="/nonexistent/STOP", storage=st,
    )
    assert plan["inventory"] == "LIVE_LEDGER"
    assert plan["used"]["regular"] >= 1
    assert plan["gaps"]["regular"] == 4 - plan["used"]["regular"]
    assert "ledger" in plan["reason"]


def test_sim_default_dryrun_never_builds_live_adapter(tmp_path, monkeypatch):
    from wqb_harness import sim_runner
    # Force the lazy DryRunWQBAdapter import to bind the REAL base class BEFORE
    # monkeypatching WQBAdapter (run_phase2 imports it by name at module load).
    import wqb_harness.pipelines.run_phase2  # noqa: F401

    camp, draft = _campaign(tmp_path)
    called = {"live": 0}

    class _FakeLive:
        def __init__(self, **kwargs):
            called["live"] += 1

    monkeypatch.setattr("wqb_harness.core.wqb_adapter.WQBAdapter", _FakeLive, raising=False)
    from wqb_harness.core.config import load_settings

    result = sim_runner.run_sim(
        camp, draft, channel="PPA", cfg=load_settings(),
        fingerprint_db=str(tmp_path / "fp.sqlite"),
    )
    assert result["ok"] is True
    assert result["mode"] == "DryRunWQBAdapter"
    assert called["live"] == 0


def test_sim_live_uses_keyword_wqb_adapter(tmp_path, monkeypatch):
    from wqb_harness import sim_runner
    from wqb_harness.core.models import SimResult, SimSettings

    camp, draft = _campaign(tmp_path)
    seen = {}

    class _FakeLive:
        def __init__(self, **kwargs):
            seen["kwargs"] = kwargs

        def submit_multi_simulation(self, expressions, settings):
            return [
                SimResult(alpha_id=f"L{i}", expression=e, settings=settings)
                for i, e in enumerate(expressions)
            ]

    monkeypatch.setattr("wqb_harness.core.wqb_adapter.WQBAdapter", _FakeLive, raising=False)
    monkeypatch.setattr(
        "wqb_harness.core.auth.create_session_cached", lambda cfg: object(), raising=False,
    )
    monkeypatch.setattr(
        "wqb_harness.core.auth.invalidate_session_cache", lambda: True, raising=False,
    )
    from wqb_harness.core.config import load_settings

    cfg = load_settings()
    # P0-1: a live run projects into alphas_record, so it must not touch the real
    # state DB. CI has no local catalogue either, so build the smallest complete
    # snapshot that lets these two expressions through precheck.
    import sqlite3

    from wqb_harness.core.storage import StorageManager

    state_db = tmp_path / "state.db"
    StorageManager(db_path=state_db)
    fields = ("close", "volume")
    with sqlite3.connect(str(state_db)) as conn:
        conn.executemany(
            "INSERT INTO datafields_cache(region, delay, universe, dataset_id, "
            "field_id, field_type, coverage, description, category) "
            "VALUES ('USA', 1, 'TOP3000', 'pv1', ?, 'MATRIX', 1.0, ?, 'price_volume')",
            [(f, f) for f in fields],
        )
        conn.execute(
            "INSERT INTO dataset_snapshots(region, delay, universe, instrument_type, "
            "dataset_id, expected_count, actual_count, payload_sha256, is_complete) "
            "VALUES ('USA', 1, 'TOP3000', 'EQUITY', 'pv1', ?, ?, 'fixture', 1)",
            (len(fields), len(fields)),
        )
        conn.commit()
    result = sim_runner.run_sim(
        camp, draft, channel="PPA", cfg=cfg, live=True,
        db=str(state_db),
        fingerprint_db=str(tmp_path / "fp2.sqlite"),
        slot_token_dir=tmp_path / "sim_slots",
    )
    assert result["ok"] is True
    assert result["mode"] == "_FakeLive"
    assert "config" in seen["kwargs"] and "storage" in seen["kwargs"]
    assert seen["kwargs"]["config"] == cfg
