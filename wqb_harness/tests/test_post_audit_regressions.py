"""Regressions for the post-fix audit (5 new bugs introduced by the Exact-4 removal).

Each test pins one defect reported in the post-fix review:

  Bug 1  ingest_evolve_task referenced ``min_batch_size`` that only existed in
         build_evolve_wave -> NameError on any Rule A/B candidate.
  Bug 2  web/server.py called ``logger.warning`` with no module logger -> the
         exception handler raised NameError and the endpoint returned 500.
  Bug 3  Rule C packed a whole mother's slot set into ONE batch, so a GLB 6+2
         (8 slots) exceeded the GLB cap of 5 and was rejected downstream.
  Bug 4  the SelfCorr veto used the advisory strict line (0.45) in the ranker while
         the submitter fell back to 0.70 - ranking and submission disagreed.
  Bug 5  chunk_expressions could emit a length-1 batch, or loop forever, when the
         requested size was below the floor.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core import batch_policy as bp
from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager

CFG = load_settings()


# ---------------------------------------------------------------------------
# Bug 5: chunk_expressions invariants
# ---------------------------------------------------------------------------

def test_chunk_never_emits_sub_minimum_batch() -> None:
    """Bug 5: size=2 with 3 items must not produce a length-1 batch."""
    groups, tail = bp.chunk_expressions(["a", "b", "c"], 2, min_size=2)
    assert groups == [["a", "b"]]
    assert tail == ["c"]


@pytest.mark.parametrize("size", [1, 2, 3])
@pytest.mark.parametrize("floor", [2, 3])
@pytest.mark.parametrize("n", [2, 3, 4, 5, 7, 11, 13])
def test_chunk_size_below_floor_is_safe(size: int, floor: int, n: int) -> None:
    """Bug 5: a size below the floor must neither loop forever nor emit singles."""
    exprs = [f"e{i}" for i in range(n)]
    groups, tail = bp.chunk_expressions(exprs, size, min_size=floor)
    assert all(len(g) >= floor for g in groups), groups
    assert sum(len(g) for g in groups) + len(tail) == n
    assert len(tail) < floor


def test_chunk_absorbs_tail_instead_of_dropping() -> None:
    groups, tail = bp.chunk_expressions([f"e{i}" for i in range(11)], 10, min_size=2)
    assert [len(g) for g in groups] == [9, 2]
    assert tail == []


# ---------------------------------------------------------------------------
# Bug 1: ingest_evolve_task must not NameError on Rule A/B candidates
# ---------------------------------------------------------------------------

def test_ingest_evolve_task_defines_min_batch_size() -> None:
    """Bug 1: the name used to live only in build_evolve_wave."""
    import inspect

    from wqb_harness.pipelines import auto_evolve_payout as aep

    src = inspect.getsource(aep.ingest_evolve_task)
    assert "min_batch_size = batch_bounds(full_cfg, reg_u)[0]" in src
    # The A/B packer must be the one that consumes it.
    assert "chunk_expressions(" in src


# ---------------------------------------------------------------------------
# Bug 3: GLB Rule C must split 8 slots into 5 + 3
# ---------------------------------------------------------------------------

def _glb_slot_split() -> list[list[int]]:
    c_min, c_default, c_max = bp.batch_bounds(CFG, "GLB")
    size = max(c_min, min(c_default, c_max))
    groups, tail = bp.chunk_expressions(list(range(8)), size, min_size=c_min)
    assert tail == []
    return groups


def test_glb_rule_c_split_is_five_plus_three() -> None:
    """Bug 3: a GLB 6+2 prescription is 8 slots but GLB caps a task at 5."""
    groups = _glb_slot_split()
    assert [len(g) for g in groups] == [5, 3]
    # Every piece must survive the loader's own validation.
    for group in groups:
        assert BP_OK("GLB", len(group))


def BP_OK(region: str, n: int) -> bool:
    return bp.batch_size_ok(CFG, region, n)


def test_non_glb_rule_c_keeps_eight_slots_together() -> None:
    c_min, c_default, c_max = bp.batch_bounds(CFG, "DEU")
    size = max(c_min, min(c_default, c_max))
    groups, tail = bp.chunk_expressions(list(range(8)), size, min_size=c_min)
    assert tail == []
    assert [len(g) for g in groups] == [8]


# ---------------------------------------------------------------------------
# Bug 4: SelfCorr band (0.45 advisory, 0.50 hard)
# ---------------------------------------------------------------------------

def _insert_alpha(st: StorageManager, alpha_id: str, *, self_corr: float) -> None:
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
            "region, universe, delay, neutralization, decay, truncation, fail_ra_count, "
            "prod_corr, prod_corr_at, status, checks_json, margin, self_corr) "
            "VALUES (?,?,?,?,'DEU','TOP500',1,'INDUSTRY',6,0.03,0,0.20,"
            "strftime('%Y-%m-%dT%H:%M:%S+00:00','now'),'PENDING_REVIEW','[]',25.0,?)",
            (f"m{alpha_id}", alpha_id, "rank(close)", "rank(close)", self_corr),
        )


def test_self_corr_in_advisory_band_is_not_vetoed(tmp_path: Path) -> None:
    """Bug 4: 0.48 sits between the advisory 0.45 and the hard 0.50 -> admissible."""
    from wqb_harness.core.corr_policy import self_corr_hard_max, self_corr_strict_max
    from wqb_harness.pipelines.payout_ranker import rank_payout

    hard = self_corr_hard_max(CFG)
    strict = self_corr_strict_max(CFG)
    band = (strict + hard) / 2.0
    assert strict < band < hard

    st = StorageManager(db_path=tmp_path / "sc.db")
    _insert_alpha(st, "BAND", self_corr=band)
    res = rank_payout(st, region="DEU", cfg=CFG, top_n=4)

    rec = next(r for r in res["scored"] if r["alpha_id"] == "BAND")
    assert not any("SELF_CORR_VETO" in reason for reason in rec["demote_reasons"]), rec["demote_reasons"]
    assert rec["tier"] == "A"
    # Still surfaced as an advisory, just never as a veto.
    assert any("strict_band" in w for w in rec.get("warnings") or [])


def test_self_corr_above_hard_ceiling_still_vetoed(tmp_path: Path) -> None:
    from wqb_harness.core.corr_policy import self_corr_hard_max
    from wqb_harness.pipelines.payout_ranker import rank_payout

    st = StorageManager(db_path=tmp_path / "sc2.db")
    _insert_alpha(st, "OVER", self_corr=self_corr_hard_max(CFG) + 0.02)
    res = rank_payout(st, region="DEU", cfg=CFG, top_n=4)
    rec = next(r for r in res["scored"] if r["alpha_id"] == "OVER")
    assert any("SELF_CORR_VETO" in reason for reason in rec["demote_reasons"])
    assert rec["tier"] != "A"


def test_submitter_and_ranker_agree_on_the_self_corr_ceiling() -> None:
    """Bug 4: the submitter omitted the threshold and fell back to 0.70."""
    import inspect

    from wqb_harness.pipelines import alpha_submitter as sub

    src = inspect.getsource(sub.preflight_check_alpha)
    assert "self_corr_hard_max=self_corr_ceiling" in src
    assert "self_corr_ceiling = self_corr_hard_max(full_cfg)" in src


# ---------------------------------------------------------------------------
# Bug 2: web server logger
# ---------------------------------------------------------------------------

def test_web_server_defines_a_logger() -> None:
    """Bug 2: the failure paths called logger.warning with no logger defined."""
    from wqb_harness.web import server

    assert hasattr(server, "logger")
    assert server.logger.name == "wqb_harness.web_server"
    # And the two failure branches still route through it.
    import inspect

    src = inspect.getsource(server)
    assert 'logger.warning("[Web] Auto-auth failed' in src
    assert 'logger.warning("[Web] dataset catalogue fetch failed' in src


# ---------------------------------------------------------------------------
# Extra: offline adapter must mirror the live adapter contract
# ---------------------------------------------------------------------------

def test_dry_run_adapter_matches_live_batch_window_and_blue_signature(tmp_path: Path) -> None:
    from wqb_harness.pipelines.run_phase2 import DryRunWQBAdapter

    adapter = DryRunWQBAdapter(data_dir=tmp_path, config=CFG)
    settings = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY")

    # 3 expressions is inside the live 2..10 window, so the dry run must accept it.
    assert len(adapter.submit_multi_simulation(["rank(f1)", "rank(f2)", "rank(f3)"], settings)) == 3

    with pytest.raises(ValueError):
        adapter.submit_multi_simulation(["rank(f1)"], settings)

    # Keyword must exist or a live-shaped test dies with TypeError.
    assert adapter.mark_alpha_blue("X", "d", i_authorize_color_write=True) is True
