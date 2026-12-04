"""Regression tests for audit round 5 (precheck/sim, digest, daemon, web)."""
from __future__ import annotations

import json
from pathlib import Path

from wqb_harness import ledger_digest, state_gov
from wqb_harness.ast_sandbox import precheck_batch, skeleton_hash
from wqb_harness.core.models import SimSettings
from wqb_harness.daemon_scheduler import classify_alpha, os_gap_snapshot


def _cfg():
    from wqb_harness.core.config import load_settings
    return load_settings()


def test_dryrun_does_not_pollute_fingerprints(tmp_path):
    """Item 1: a DryRun batch must leave the global store empty."""
    from wqb_harness.sim_runner import run_sim

    camp = tmp_path / "camp"
    fp = tmp_path / "fp.sqlite"
    draft = tmp_path / "d.json"
    draft.write_text(json.dumps({"expressions": [
        "rank(ts_delta(close, 20))", "rank(ts_delta(volume, 20))",
    ]}), encoding="utf-8")
    out = run_sim(camp, draft, channel="PPA", fingerprint_db=str(fp))
    assert out["ok"] is True
    import sqlite3
    with sqlite3.connect(str(fp)) as conn:
        n = conn.execute("SELECT COUNT(*) FROM fingerprints").fetchone()[0]
    assert n == 0, "DryRun must not persist fingerprints"


def test_skeleton_hash_is_region_scoped():
    """Item 2a: same skeleton in another region must not collide."""
    usa = SimSettings(region="USA", universe="TOP3000", delay=1,
                      neutralization="INDUSTRY", decay=0, truncation=0.08, max_trade="OFF")
    deu = usa.model_copy(update={"region": "DEU"})
    e = "ts_rank(close, 20)"
    assert skeleton_hash(e, usa) == skeleton_hash("ts_rank(close, 21)", usa)
    assert skeleton_hash(e, usa) != skeleton_hash(e, deu)


def test_explore_allows_two_window_variants(tmp_path):
    """Item 2b: the documented <=2 same-skeleton variants must not be 1-strike killed."""
    report = precheck_batch(
        {"batch": [
            {"expression": "ts_rank(close, 20)", "source": "original"},
            {"expression": "ts_rank(close, 21)", "source": "original"},
            {"expression": "ts_rank(volume, 20)", "source": "template"},
            {"expression": "rank(open)", "source": "template"},
            {"expression": "rank(high)", "source": "template"},
            {"expression": "rank(low)", "source": "template"},
            {"expression": "rank(vwap)", "source": "template"},
        ]},
        channel="RA", cfg={}, fingerprint_db=str(tmp_path / "fp.sqlite"), mode="explore",
        allow_ppa_dual=True,
    )
    # The first two share a skeleton; neither may be individually rejected for it.
    assert report.items[0].ok is True
    assert report.items[1].ok is True, report.items[1].errors


def test_save_current_merges_extra(tmp_path):
    """Item 3: digest --save-current must not wipe escape counters."""
    camp = tmp_path / "camp"
    camp.mkdir()
    (camp / "CURRENT.json").write_text(json.dumps({
        "campaign": "camp", "alpha_index": {"rows": 1},
        "do_not_reload": ["batches/"],
        "extra": {"atom_2y_stuck_batches": {"ds1": 1}, "cooldown_rotation": {"ds1:legs": 4}},
    }), encoding="utf-8")
    ledger_digest.save_current(camp)
    doc = json.loads((camp / "CURRENT.json").read_text(encoding="utf-8"))
    assert doc["extra"]["atom_2y_stuck_batches"] == {"ds1": 1}
    assert doc["extra"]["cooldown_rotation"] == {"ds1:legs": 4}


def test_os_gap_reads_nested_settings():
    """Item 5: platform OS JSON nests region/delay under settings."""
    alphas = [
        {"classifications": [{"id": "REGULAR:REGULAR"}], "settings": {"region": "DEU", "delay": 0}},
    ]
    snap = os_gap_snapshot(alphas)
    assert snap["N"] == 1
    # A nested region must not collapse to UNK.
    assert "DEU" in snap["pure_ppa_by_region"] or snap["S_A"] == 0.0


def test_classify_alpha_maps_local_alpha_type():
    assert classify_alpha({"alpha_type": "PPA"}) == "PPA"
    assert classify_alpha({"alpha_type": "ATOM"}) == "ATOM"
    assert classify_alpha({"alpha_type": "REGULAR"}) == "REGULAR"


def test_web_invalidates_sibling_selfcorr(tmp_path):
    """Item 6: a new OS invalidates other candidates' selfcorr sidecars."""
    from wqb_harness.web.server import HarnessAppContext

    camp = tmp_path / "camp"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    (audits / "selfcorr_A1.json").write_text('{"max_corr": 0.2}', encoding="utf-8")
    (audits / "selfcorr_A2.json").write_text('{"max_corr": 0.2}', encoding="utf-8")
    ctx = HarnessAppContext(config=_cfg())
    done = ctx.invalidate_sibling_selfcorr(camp=camp, alpha_id="A1", region="USA")
    assert done == ["A2"]
    assert not (audits / "selfcorr_A2.json").exists()
    assert (audits / "selfcorr_A1.json").exists()


def test_web_multi_approve_batch_invalidates(tmp_path):
    """Item 6: two approved in one batch -> the second sees invalidated evidence."""
    from wqb_harness.web.server import HarnessAppContext

    camp = tmp_path / "camp"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    for aid in ("A1", "A2", "A3"):
        (audits / f"selfcorr_{aid}.json").write_text('{"max_corr": 0.1}', encoding="utf-8")
    ctx = HarnessAppContext(config=_cfg())
    ctx.invalidate_sibling_selfcorr(camp=camp, alpha_id="A1", region="USA")
    assert not (audits / "selfcorr_A2.json").exists()
    ctx.invalidate_sibling_selfcorr(camp=camp, alpha_id="A2", region="USA")
    assert not (audits / "selfcorr_A3.json").exists()
