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


# ---------------------------------------------------------------------------
# Spec 2026-12-03: remaining bugs (4A/5/6/7/8) — regression pins
# ---------------------------------------------------------------------------

def test_orchestrator_priority_final_audit_precedes_distill(tmp_path: Path) -> None:
    """FINAL_AUDIT must win over a distillation backlog (submission window is time-critical)."""
    from wqb_harness.core.task_exchange import TaskExchange
    from wqb_harness.pipelines.orchestrator import compute_next_action

    st = StorageManager(db_path=tmp_path / "state.db", config=CFG)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=CFG)
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
            "region, universe, delay, neutralization, decay, truncation, status) "
            "VALUES (?,?,?,?,'DEU','TOP500',1,'INDUSTRY',6,0.03,'PROMISING')",
            ("p1", "PA1", "rank(f1)", "rank(f1)"),
        )
        conn.execute(
            "INSERT INTO optimization_runs (task_id, region, dataset_id, parent_alpha_id, "
            "category, symptom_code, slot_index, slot_type, tactic_signature, child_expression, "
            "delta_gate_passed, distilled) "
            "VALUES ('t','DEU','model109','P1','model109','LOW_SHARPE',1,'convergent','sig','rank(f1)',1,0)"
        )
    res = compute_next_action(st, ex, region="DEU", delay=1, cfg=CFG)
    assert res["stage"] == "FINAL_AUDIT"
    assert "--dataset" in res["recommended_command"]


def test_orchestrator_two_quick_candidates_trigger_promote(tmp_path: Path) -> None:
    """min_batch comes from config (default 2), not the retired Exact-4 gate."""
    from wqb_harness.core.task_exchange import TaskExchange
    from wqb_harness.pipelines.orchestrator import compute_next_action

    cfg = json.loads(json.dumps(CFG))  # isolate from other tests mutating the shared CFG
    min_batch = bp.batch_bounds(cfg, "DEU")[0]
    assert min_batch == 2
    st = StorageManager(db_path=tmp_path / "state.db", config=cfg)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO dataset_snapshots (region,delay,universe,instrument_type,dataset_id,is_complete,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','model109',1,datetime('now'))"
        )
        conn.execute(
            "INSERT INTO datafields_cache "
            "(region,delay,universe,instrument_type,dataset_id,field_id,field_type,coverage,description,user_count,alpha_count,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','model109','f1','MATRIX',0.9,'Field 1',10,20,datetime('now'))"
        )
        for i in range(min_batch):
            conn.execute(
                "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
                "region, universe, delay, neutralization, decay, truncation, status, sharpe, fitness) "
                "VALUES (?,?,?,?,'DEU','TOP500',1,'INDUSTRY',6,0.03,'QUICK_CANDIDATE',1.5,1.1)",
                (f"q{i}", f"QC{i}", f"rank(f{i+1})", f"rank(f{i+1})"),
            )
    # Two candidates must be enough to reach the promotion gate. The old < 4 gate
    # skipped it entirely; now it is attempted and either promotes or records a summary.
    res = compute_next_action(st, ex, region="DEU", delay=1, dataset_id="model109", cfg=cfg)
    assert res["stage"] in {"PROMOTE_QUICK", "COMPILE_SEEDS", "PREPARE_HYPOTHESIS", "PREPARE_SEEDS"}
    if res["stage"] != "PROMOTE_QUICK":
        assert "unpromotable_quick_summary" in res or min_batch > 2


def test_orchestrator_sharpe_gate_uses_config(tmp_path: Path) -> None:
    """A 1.30-Sharpe parent is eligible when config min_parent_sharpe is 1.25."""
    from wqb_harness.core.task_exchange import TaskExchange
    from wqb_harness.pipelines.orchestrator import compute_next_action

    cfg = json.loads(json.dumps(CFG))
    cfg["symptom_optimizer"] = dict(cfg.get("symptom_optimizer") or {})
    cfg["symptom_optimizer"]["min_parent_sharpe"] = 1.25
    st = StorageManager(db_path=tmp_path / "state.db", config=cfg)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
            "region, universe, delay, neutralization, decay, truncation, sharpe, fail_ra_count, status) "
            "VALUES ('s','SA1','rank(f1)','rank(f1)','DEU','TOP500',1,'INDUSTRY',6,0.03,1.30,1,'EXPLORED')"
        )
    res = compute_next_action(st, ex, region="DEU", delay=1, cfg=cfg)
    assert res["stage"] in {"SYMPTOM_EVOLVE", "FINAL_AUDIT", "SYNC_FIELDS"}


def test_station1_abandon_records_preferred_verdict(tmp_path: Path) -> None:
    """Both abandon and preferred_dataset must persist as structured verdicts."""
    import inspect

    from wqb_harness.pipelines import hypothesis_compiler as hc

    src = inspect.getsource(hc.ingest_hypothesis_task)
    assert 'verdict="preferred"' in src
    assert 'reason=f"preferred over {requested_ds}:' in src
    assert "recommended_ds" not in src  # the old dead variable is gone


def test_stations_inject_kb_pyramid_in_envelope_context(tmp_path: Path) -> None:
    """Symptom optimizer and distiller now embed rulebooks for the embedded AI."""
    import inspect

    from wqb_harness.pipelines import delta_distiller, symptom_optimizer

    for mod in (symptom_optimizer, delta_distiller):
        src = inspect.getsource(mod)
        assert "build_pyramid_context(" in src
        assert "query_hint=" in src
    # The distiller must use a real delay source, not hard-code 1.
    assert "envelope_delay" in inspect.getsource(delta_distiller.DeltaDistillerPipeline.prepare_distill)


def test_prepare_audit_payload_has_ablation_hint_and_prompt() -> None:
    """Station 3 receives pre-computed compression evidence and is told to use it."""
    import inspect

    from wqb_harness.pipelines.cli import audit

    src = inspect.getsource(audit.handle_prepare_audit)
    assert '"ablation_hint": ablation_hint' in src
    assert "compress_expression(" in src
    assert "lossless_compressed simplifies the expression" in src


def test_station1_prompt_prioritizes_clean_signals() -> None:
    """The contradictory Lesson-61 phrase must be replaced, not merely deleted."""
    from wqb_harness.pipelines.auto_task_runner import _system_prompt_for

    prompt = _system_prompt_for("hypothesis_spec")
    assert "prioritize clean 2-5 op signals" in prompt
    assert "do NOT pad ops for Lesson 61 during QUICK exploration" in prompt
    assert "obey Lesson 61 slot constraints" not in prompt


# ---------------------------------------------------------------------------
# Follow-ups from deliberately NOT reintroducing Task 4B (dataset auto-skip)
# ---------------------------------------------------------------------------

def test_handoff_surfaces_ai_dataset_verdicts(tmp_path: Path) -> None:
    """Handoff must show the auditable abandon/preferred evidence to the operator."""
    from wqb_harness.pipelines.handoff import build_handoff_summary, format_handoff_md

    st = StorageManager(db_path=tmp_path / "state.db", config=CFG)
    st.record_dataset_verdict(
        region="DEU", delay=1, dataset_id="model109", verdict="abandon", reason="no yield",
    )
    st.record_dataset_verdict(
        region="DEU", delay=1, dataset_id="model26", verdict="preferred", reason="better yield",
    )
    summary = build_handoff_summary(st, region="DEU", delay=1, cfg=CFG)
    verdicts = summary["dataset_verdicts"]
    assert verdicts["model109"]["verdict"] == "abandon"
    assert verdicts["model26"]["verdict"] == "preferred"
    md = format_handoff_md(summary)
    assert "AI Dataset Verdicts" in md
    assert "model109" in md and "abandon" in md


def test_orchestrator_warns_on_auto_selected_abandoned_dataset(tmp_path: Path) -> None:
    """A non-blocking warning prevents silent unattended-loop spin; no reroute."""
    from wqb_harness.core.task_exchange import TaskExchange
    from wqb_harness.pipelines.orchestrator import compute_next_action

    cfg = json.loads(json.dumps(CFG))
    cfg["radar"] = dict(cfg.get("radar") or {})
    cfg["radar"]["candidate_targets"] = ["DEU/1/TOP500/model109"]
    st = StorageManager(db_path=tmp_path / "state.db", config=cfg)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)
    st.record_dataset_verdict(
        region="DEU", delay=1, dataset_id="model109", verdict="abandon", reason="exhausted",
    )
    res = compute_next_action(st, ex, region="DEU", delay=1, cfg=cfg)
    assert "warning" in res
    assert "abandon" in res["warning"]

    # Explicit --dataset is authoritative: never warn/override an operator choice.
    res2 = compute_next_action(
        st, ex, region="DEU", delay=1, dataset_id="model109", cfg=cfg,
    )
    assert "warning" not in res2

# ---------------------------------------------------------------------------
# GM/AEGIS rearchitecture spec: cold start, thresholds, handoff observability
# ---------------------------------------------------------------------------

def test_orchestrator_defaults_to_prepare_seeds_on_cold_start(tmp_path: Path) -> None:
    """Empty seed pool must emit PREPARE_SEEDS; hypothesis mode stays opt-in."""
    from wqb_harness.core.task_exchange import TaskExchange
    from wqb_harness.pipelines.orchestrator import compute_next_action

    cfg = json.loads(json.dumps(CFG))
    cfg.setdefault("harness", {})["default_discovery_mode"] = "seeds"
    st = StorageManager(db_path=tmp_path / "state.db", config=cfg)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO dataset_snapshots (region,delay,universe,instrument_type,dataset_id,is_complete,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','model109',1,datetime('now'))"
        )
        conn.execute(
            "INSERT INTO datafields_cache "
            "(region,delay,universe,instrument_type,dataset_id,field_id,field_type,coverage,description,user_count,alpha_count,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','model109','f1','MATRIX',0.9,'Field 1',10,20,datetime('now'))"
        )
    res = compute_next_action(st, ex, region="DEU", delay=1, dataset_id="model109", cfg=cfg)
    assert res["stage"] == "PREPARE_SEEDS"
    assert res["existing_seeds_count"] == 0
    assert "--dataset model109" in res["recommended_command"]

    cfg["harness"]["default_discovery_mode"] = "hypothesis"
    res2 = compute_next_action(st, ex, region="DEU", delay=1, dataset_id="model109", cfg=cfg)
    assert res2["stage"] == "PREPARE_HYPOTHESIS"


def test_evolve_parent_threshold_unified_between_orchestrator_and_prepare_evolve(tmp_path: Path) -> None:
    """A FULL sharpe=1.25 mother with RA fail is eligible in both places."""
    import inspect

    from wqb_harness.pipelines import auto_evolve_payout as aep

    src = inspect.getsource(aep.prepare_evolve_task)
    assert 'get("min_parent_sharpe", 1.20)' in src
    assert "COALESCE(sharpe, 0) >= ?" in src
    assert "QUICK_SIMULATED', 'QUICK_CANDIDATE" in src


def test_handoff_surfaces_dataset_verdicts_and_stale_distill_alert(tmp_path: Path) -> None:
    """Verdicts + stale distill backlog + low-signal datasets all visible."""
    from wqb_harness.pipelines.handoff import build_handoff_summary, format_handoff_md

    cfg = json.loads(json.dumps(CFG))
    st = StorageManager(db_path=tmp_path / "state.db", config=cfg)
    st.record_dataset_verdict(
        region="DEU", delay=1, dataset_id="model109", verdict="abandon", reason="no yield",
    )
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO optimization_runs (task_id, region, dataset_id, parent_alpha_id, "
            "category, symptom_code, slot_index, slot_type, tactic_signature, child_expression, "
            "delta_gate_passed, distilled, created_at) "
            "VALUES ('t','DEU','model109','P1','model109','LOW_SHARPE',1,'convergent','sig','rank(f1)',1,0,"
            "'2020-01-01 00:00:00')"
        )
        for i in range(20):
            conn.execute(
                "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
                "region, universe, delay, neutralization, decay, truncation, sharpe, status, dataset_id, created_at) "
                "VALUES (?,?,?,?,'DEU','TOP500',1,'INDUSTRY',6,0.03,0.0,'QUICK_SIMULATED','model109',datetime('now'))",
                (f"lo{i}", f"LO{i}", "rank(f1)", "rank(f1)"),
            )
    summary = build_handoff_summary(st, region="DEU", delay=1, cfg=cfg)
    assert summary["dataset_verdicts"]["model109"]["verdict"] == "abandon"
    assert summary["stale_breakthrough_alert"] is True
    assert any(d["dataset_id"] == "model109" for d in summary["low_signal_datasets"])
    md = format_handoff_md(summary)
    assert "AI Dataset Verdicts" in md and "[STALE" in md
    assert "Low-Signal Datasets (Early-Stop Advisory)" in md


def test_enhancer_imports_still_intact() -> None:
    """Marking enhancer.py LEGACY must not break its public imports."""
    from wqb_harness.pipelines.enhancer import SimBudgetTracker, TieredEnhancerPipeline

    assert SimBudgetTracker is not None and TieredEnhancerPipeline is not None

# ---------------------------------------------------------------------------
# QUICK_AMPLIFY + handoff low-signal false-positive patch
# ---------------------------------------------------------------------------

def _pnl_for_amplify(days: int = 40, seed: int = 7) -> dict[str, float]:
    import math
    from datetime import date, timedelta

    out: dict[str, float] = {}
    cum = 0.0
    start = date(2025, 1, 1)
    for i in range(days):
        # Deterministic pseudo-random walk: different seeds give |corr| < 0.50.
        cum += (((i * (seed + 3)) % 11) - 5) * 0.07
        out[(start + timedelta(days=i)).isoformat()] = cum
    return out


def test_orchestrator_emits_quick_amplify_on_live_seeds(tmp_path: Path) -> None:
    """Three QUICK live seeds must trigger zero-LLM QUICK Rule A/B amplification.

    Rule B pairs seeds within a dataset; 3 seeds make 3 pair candidates, which
    clears the min_batch window. 2 seeds make only 1 candidate and cannot form a
    legal batch - the patch brief's "2 seeds" fixture was too small.
    """
    from wqb_harness.core.task_exchange import TaskExchange
    from wqb_harness.pipelines.orchestrator import compute_next_action

    cfg = json.loads(json.dumps(CFG))
    st = StorageManager(db_path=tmp_path / "state.db", config=cfg)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)
    settings = SimSettings(
        region="DEU", universe="TOP500", delay=1,
        neutralization="INDUSTRY", decay=6, truncation=0.03,
        simulation_mode="QUICK",
    )
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO dataset_snapshots (region,delay,universe,instrument_type,dataset_id,is_complete,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','model109',1,datetime('now'))"
        )
        for fid in ("f1", "f2", "f3", "f4"):
            conn.execute(
                "INSERT INTO datafields_cache "
                "(region,delay,universe,instrument_type,dataset_id,field_id,field_type,coverage,description,user_count,alpha_count,updated_at) "
                "VALUES('DEU',1,'TOP500','EQUITY','model109',?,'MATRIX',0.9,'field',10,20,datetime('now'))",
                (fid,),
            )
    for i, expr in enumerate(("rank(f1)", "rank(f2)", "rank(f4)")):
        st.record_sim_result(
            SimResult(
                alpha_id=f"LIVE{i}", expression=expr, settings=settings,
                sharpe=1.05, fitness=0.95, margin_bps=12.0,
                checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
                pnl_series=_pnl_for_amplify(seed=3 + i),
            ),
            dataset_id="model109", status="QUICK_SIMULATED",
        )
    res = compute_next_action(st, ex, region="DEU", delay=1, dataset_id="model109", cfg=cfg)
    assert res["stage"] == "QUICK_AMPLIFY"
    assert "evolve-payout" in res["recommended_command"]
    assert "--rules A,B --sim-mode QUICK" in res["recommended_command"]


def test_handoff_low_signal_excludes_productive_dataset_with_quick_candidates(tmp_path: Path) -> None:
    """Promoted QUICK_CANDIDATEs must count as signal, not be reported as low."""
    from wqb_harness.pipelines.handoff import build_handoff_summary

    st = StorageManager(db_path=tmp_path / "state.db", config=CFG)
    with st._connect() as conn:
        for i in range(20):
            conn.execute(
                "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
                "region, universe, delay, neutralization, decay, truncation, sharpe, status, dataset_id, created_at) "
                "VALUES (?,?,?,?,'DEU','TOP500',1,'INDUSTRY',6,0.03,0.30,'QUICK_SIMULATED','model109',datetime('now'))",
                (f"lo{i}", f"LO{i}", "rank(f1)", "rank(f1)"),
            )
        for i in range(3):
            conn.execute(
                "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
                "region, universe, delay, neutralization, decay, truncation, sharpe, status, dataset_id, created_at) "
                "VALUES (?,?,?,?,'DEU','TOP500',1,'INDUSTRY',6,0.03,1.80,'QUICK_CANDIDATE','model109',datetime('now'))",
                (f"hi{i}", f"HI{i}", "rank(f2)", "rank(f2)"),
            )
    summary = build_handoff_summary(st, region="DEU", delay=1, cfg=CFG)
    assert not any(d["dataset_id"] == "model109" for d in summary["low_signal_datasets"])



