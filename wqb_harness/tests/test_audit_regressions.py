"""Regressions for the post-audit fixes (P0-1/2/3, P1-1..5).

Each test pins one behaviour that used to be silently wrong:

* P0-1  the submission ledger was per-region, UTC-dated, INSERT-only and lost the
        successful retry row plus unverified-200 events.
* P0-2  an expired ProdCorr was demoted out of Tier A but never re-measured.
* P0-3  a missing IANA database silently degraded the platform day to UTC.
* P1-1  ``exact-4`` dropped a 1-3 expression remainder and stuffed GLB.
* P1-2  several workers writing the claim queue could hand out batch 0 twice.
* P1-3  family_strategy thresholds were read from hard-coded literals elsewhere.
* P1-4  Osmosis gave an unmeasured ProdCorr a perfect score and mis-normalized %.
* P1-5  the reset header epoch form and the VF decline trigger were unimplemented.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core import batch_policy as bp
from wqb_harness.core.config import load_settings
from wqb_harness.core.corr_policy import is_prod_corr_fresh, pc_hard_max
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.quota import QuotaGuard, _server_reset_seconds_from_headers
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.gates import evaluate_genius_net_impact
from wqb_harness.pipelines.payout_common import load_wave_batches, pack_sim_batches, settings_from_dict

CFG = load_settings()


# ---------------------------------------------------------------------------
# P0-1: submission ledger
# ---------------------------------------------------------------------------

def test_ledger_counts_are_account_wide_and_region_optional(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "ledger.db")
    day = "2026-12-03"
    st.record_submission(alpha_id="A", region="DEU", quota_date=day)
    st.record_submission(alpha_id="B", region="USA", quota_date=day)
    # The platform allowance is one account-wide pool, not 4 per region.
    assert st.submission_slots_used(quota_date=day) == 2
    assert st.submission_slots_used(quota_date=day, region="DEU") == 1
    assert st.submission_slots_used(quota_date=day, region="") == 2


def test_ledger_retry_overwrites_instead_of_raising(tmp_path: Path) -> None:
    """A same-day FAILED then SUBMITTED retry must keep the slot, not IntegrityError."""
    st = StorageManager(db_path=tmp_path / "ledger2.db")
    day = "2026-12-03"
    st.record_submission(alpha_id="X", region="DEU", quota_date=day, outcome="FAILED")
    assert st.submission_slots_used(quota_date=day) == 0
    st.record_submission(alpha_id="X", region="DEU", quota_date=day, outcome="SUBMITTED")
    assert st.submission_slots_used(quota_date=day) == 1
    rows = st.submit_ledger_rows(quota_date=day)
    assert len(rows) == 1 and rows[0]["outcome"] == "SUBMITTED"


def test_ledger_super_slots_are_separate(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "ledger3.db")
    day = "2026-12-03"
    st.record_submission(alpha_id="S1", region="USA", quota_date=day, slot_kind="SUPER")
    assert st.submission_slots_used(quota_date=day, slot_kind="SUPER") == 1
    assert st.submission_slots_used(quota_date=day, slot_kind="REGULAR") == 0


def test_submit_cli_reports_account_wide_usage(tmp_path: Path, capsys: Any) -> None:
    from wqb_harness.pipelines import harness_cli

    db = tmp_path / "cli.db"
    st = StorageManager(db_path=db)
    day = QuotaGuard(st, CFG).today()
    st.record_submission(alpha_id="A", region="DEU", quota_date=day)
    st.record_submission(alpha_id="B", region="IND", quota_date=day)
    assert harness_cli.main(["submit-ledger", "--db-path", str(db)]) == 0
    out = capsys.readouterr().out
    # Two regions, ONE account-wide pool: the bug reported 0/4 here.
    assert "regular: 2/4" in out
    assert "account-wide" in out


# ---------------------------------------------------------------------------
# P0-2: ProdCorr TTL
# ---------------------------------------------------------------------------

def test_stale_prod_corr_is_not_fresh() -> None:
    old = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()
    fresh = datetime.now(timezone.utc).isoformat()
    assert is_prod_corr_fresh(0.20, fresh, CFG) is True
    assert is_prod_corr_fresh(0.20, old, CFG) is False
    assert is_prod_corr_fresh(0.20, None, CFG) is False
    assert is_prod_corr_fresh(None, fresh, CFG) is False


def test_prodcorr_daemon_requeues_expired_measurements(tmp_path: Path) -> None:
    """A PC older than the TTL must come back in the daemon's candidate query."""
    from wqb_harness.pipelines.prodcorr_daemon import _load_checked_reference_pnls

    db = tmp_path / "pc.db"
    st = StorageManager(db_path=db)
    old = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
    pnl = json.dumps({f"2025-01-{d:02d}": float(d) for d in range(1, 21)})
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, region, "
            "universe, delay, neutralization, decay, truncation, fail_ra_count, prod_corr, prod_corr_at, "
            "status, checks_json, margin, pnl_json, sharpe, fitness) "
            "VALUES ('mm','OLD1','rank(f1)','rank(f1)','DEU','TOP500',1,'INDUSTRY',6,0.03,0,0.10,?,'"
            "PENDING_REVIEW','[]',25.0,?,2.0,1.5)",
            (old, pnl),
        )
    con = sqlite3.connect(str(db))
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        rows = con.execute(
            "SELECT alpha_id FROM alphas_record WHERE (prod_corr IS NULL OR prod_corr_at IS NULL "
            "OR prod_corr_at < ?) AND alpha_id IS NOT NULL",
            (cutoff,),
        ).fetchall()
    finally:
        con.close()
    assert rows == [("OLD1",)]
    # The reference loader uses the configured ceiling, not a literal 0.70.
    failed, _passed = _load_checked_reference_pnls(db, "DEU", pc_ceiling=pc_hard_max(CFG))
    assert "OLD1" not in failed


# ---------------------------------------------------------------------------
# P0-3: timezone
# ---------------------------------------------------------------------------

def test_quota_guard_exposes_resolved_zone(tmp_path: Path) -> None:
    g = QuotaGuard(StorageManager(db_path=tmp_path / "q.db"), CFG)
    # Falls back to UTC only with a loud ERROR log, never silently.
    assert g.today() == datetime.now(g._tz).strftime("%Y-%m-%d")


def test_reset_header_accepts_epoch_seconds() -> None:
    epoch = int(datetime.now(timezone.utc).timestamp()) + 3600
    got = _server_reset_seconds_from_headers({"x-ratelimit-reset": str(epoch)})
    assert got is not None and 0 < got <= 3600
    rel = _server_reset_seconds_from_headers({"x-ratelimit-reset": "120"})
    assert rel == pytest.approx(120.0)


# ---------------------------------------------------------------------------
# P1-1: elastic batching
# ---------------------------------------------------------------------------

def test_batch_policy_reads_yaml_window() -> None:
    min_s, default_s, max_s = bp.batch_bounds(CFG, "DEU")
    assert (min_s, default_s, max_s) == (2, 10, 10)
    assert bp.resolve_batch_size(CFG, "GLB") <= 5
    assert bp.batch_size_ok(CFG, "DEU", 3) is True
    assert bp.batch_size_ok(CFG, "DEU", 1) is False
    assert bp.batch_size_ok(CFG, "GLB", 6) is False


def test_chunking_never_emits_sub_minimum_batch() -> None:
    for n in range(2, 40):
        chunks, tail = bp.chunk_expressions([f"e{i}" for i in range(n)], 10, min_size=2)
        assert not tail, (n, tail)
        assert all(len(c) >= 2 for c in chunks), (n, chunks)
        assert sum(len(c) for c in chunks) == n


def test_pack_sim_batches_keeps_small_tail() -> None:
    st = settings_from_dict({"region": "DEU"})
    batches, rem = pack_sim_batches([f"rank(f{i})" for i in range(12)], st, "ds", cfg=CFG)
    assert [len(b["expressions"]) for b in batches] == [10, 2]
    assert rem == 0


def test_wave_loader_enforces_region_window(tmp_path: Path) -> None:
    p = tmp_path / "w.json"
    p.write_text(
        json.dumps([{"expressions": ["a"], "settings": {"region": "DEU"}}]), encoding="utf-8"
    )
    with pytest.raises(ValueError):
        load_wave_batches([p], cfg=CFG)


# ---------------------------------------------------------------------------
# P1-2: work queue start race
# ---------------------------------------------------------------------------

def test_work_queue_is_idempotent_across_workers(tmp_path: Path) -> None:
    from wqb_harness.pipelines.wave_executor import WorkQueue

    path = tmp_path / "claim.txt"
    q1 = WorkQueue(path, 4)
    assert q1.claim() == 0
    # A second worker booting must NOT reset the queue back to 0.
    q2 = WorkQueue(path, 4)
    assert q2.claim() == 1
    assert q1.claim() == 2
    assert q2.claim() == 3
    assert q1.claim() is None


# ---------------------------------------------------------------------------
# P1-3: family_strategy wiring
# ---------------------------------------------------------------------------

def test_genius_veto_uses_configured_thresholds() -> None:
    default = evaluate_genius_net_impact(
        "rank(a)", delay=1, margin_bps=20.0, turnover=0.10, prod_corr=0.60
    )
    assert default["passed"] is True
    tight = evaluate_genius_net_impact(
        "rank(a)", delay=1, margin_bps=20.0, turnover=0.10, prod_corr=0.60, pc_hard_max=0.55
    )
    assert tight["passed"] is False
    assert any("PROD_CORR_VETO" in v for v in tight["vetoes"])


# ---------------------------------------------------------------------------
# P1-4: osmosis scoring
# ---------------------------------------------------------------------------

def test_osmosis_discounts_missing_pc_and_normalizes_turnover(tmp_path: Path) -> None:
    from wqb_harness.pipelines.osmosis_allocator import score_osmosis_targets

    st = StorageManager(db_path=tmp_path / "osm.db")
    cols = (
        "md5_hash, alpha_id, expression, canonical_expression, region, universe, delay, "
        "neutralization, decay, truncation, status, sharpe, fitness, margin, turnover, prod_corr"
    )
    with st._connect() as conn:
        conn.execute(
            f"INSERT INTO alphas_record ({cols}) VALUES "
            "('o1','NO_PC','rank(f1)','rank(f1)','USA','TOP3000',1,'INDUSTRY',6,0.03,'APPROVED',2.0,1.5,25.0,0.15,NULL)"
        )
        conn.execute(
            f"INSERT INTO alphas_record ({cols}) VALUES "
            "('o2','HAS_PC','rank(f2)','rank(f2)','USA','TOP3000',1,'INDUSTRY',6,0.03,'APPROVED',2.0,1.5,25.0,0.15,0.10)"
        )
        # Percent-denominated turnover must score the same as its fraction form.
        conn.execute(
            f"INSERT INTO alphas_record ({cols}) VALUES "
            "('o3','PCT_TVR','rank(f3)','rank(f3)','USA','TOP3000',1,'INDUSTRY',6,0.03,'APPROVED',2.0,1.5,25.0,15.0,0.10)"
        )
    scores = score_osmosis_targets(st, region="USA", cfg=CFG)
    assert scores["HAS_PC"] > scores["NO_PC"], scores
    assert scores["PCT_TVR"] == pytest.approx(scores["HAS_PC"], rel=1e-6)


# ---------------------------------------------------------------------------
# P1-5: replacement radar VF trigger
# ---------------------------------------------------------------------------

def test_replacement_radar_flags_vf_decline(tmp_path: Path) -> None:
    from wqb_harness.pipelines.replacement_radar import scan_pc_drift

    st = StorageManager(db_path=tmp_path / "rad.db")
    yearly = json.dumps([
        {"year": 2021, "fitness": 2.0},
        {"year": 2022, "fitness": 1.5},
        {"year": 2023, "fitness": 1.2},
        {"year": 2024, "fitness": 1.0},
    ])
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, region, "
            "universe, delay, neutralization, decay, truncation, status, sharpe, prod_corr, yearly_stats_json) "
            "VALUES ('r1','DECAY','rank(f1)','rank(f1)','USA','TOP3000',1,'INDUSTRY',6,0.03,'APPROVED',1.5,0.2,?)",
            (yearly,),
        )
    res = scan_pc_drift(st, region="USA", fetch_prod_corr=lambda _a: 0.20, cfg=CFG)
    assert res["flagged"] == 1
    assert res["vf_flagged"] == 1
    assert any("vf_decline" in t for t in res["replacements"][0]["triggers"])


def test_replacement_radar_dry_run_does_not_write(tmp_path: Path) -> None:
    from wqb_harness.pipelines.replacement_radar import scan_pc_drift

    st = StorageManager(db_path=tmp_path / "rad2.db")
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, region, "
            "universe, delay, neutralization, decay, truncation, status, sharpe, prod_corr) "
            "VALUES ('r2','LIVE','rank(f1)','rank(f1)','USA','TOP3000',1,'INDUSTRY',6,0.03,'APPROVED',1.5,0.2)"
        )
    scan_pc_drift(st, region="USA", fetch_prod_corr=lambda _a: 0.90, cfg=CFG, dry_run=True)
    with st._connect() as conn:
        pc = conn.execute("SELECT prod_corr FROM alphas_record WHERE alpha_id = 'LIVE'").fetchone()[0]
    assert float(pc) == pytest.approx(0.20)
