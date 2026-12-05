"""Cognitive-logic refactor (L1-L7): rules test matrix from the review document.

Each test pins the EXACT behaviour the seven logic contradictions broke:

  L1  search-phase Lesson 61 tagging (no junk-field padding)
  L2  QUICK -> FULL promotion (mode-aware fingerprint)
  L3  signed rank_score + operator-topology skeleton + flip candidates
  L4  diagnose / robust mode boundaries
  L5  Calmar income gate / mean-based end gate / local decay platform
  L6  Zero-IS skeptic pack (formula in, IS magnitudes out)
  L7  dataset-scoped cooldown / channel bucket targets / dual budgets
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wqb_harness.ast_sandbox import _check_channel, precheck_batch
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.optimization_guard import (
    expression_structural_skeleton,
    expression_topology_skeleton,
)
from wqb_harness.quality_gate import end_gate
from wqb_harness.robustness_audit import decay_grid_for


def _fp(tmp_path: Path, name: str = "fp") -> str:
    return str(tmp_path / f"{name}.sqlite")


def _single(expr: str = "ts_rank(close, 20)") -> str:
    return f"-1 * ({expr})"


# --- L1: Lesson 61 is a route TAG during search ---------------------------

def test_search_phase_tags_instead_of_blocking():
    """A 1-field / 2-op skeleton is legal during search and only TAGGED."""
    expr = "ts_rank(close, 20)"
    errors, warnings, hint = _check_channel(expr, "RA", delay=1, mode="explore")
    assert errors == []
    assert hint == "PPA_NATIVE_SHAPE"
    assert any("Lesson 61" in w for w in warnings)
    # The PPA lane keeps its platform-hard ceiling at all times.
    wide = "rank(add(add(add(close, open), high), low))"
    ppa_errors, _w, _h = _check_channel(wide, "PPA", delay=1, mode="explore")
    assert ppa_errors
    # A verify-time mode still adjudicates the route as before.
    late_errors, _wl, _hl = _check_channel(expr, "RA", delay=1, mode="verify")
    assert late_errors


def test_verified_skeleton_passes_explore_precheck(tmp_path):
    """Clean single-dataset skeletons must survive an RA explore precheck."""
    report = precheck_batch(
        {"expressions": ["ts_rank(ts_delta(close, 20), 60)"]},
        channel="RA", cfg={}, mode="explore",
        fingerprint_db=_fp(tmp_path, "l1"),
    )
    item = report.items[0]
    assert not any("Lesson 61" in e for e in item.errors)
    assert item.route_hint == "PPA_NATIVE_SHAPE"


# --- L2: QUICK -> FULL promotion -----------------------------------------

def test_quick_then_full_upgrade_is_allowed(tmp_path):
    expr = "rank(ts_delta(close, 7)) + rank(ts_mean(volume, 30))"
    fp = _fp(tmp_path, "l2")
    first = precheck_batch(
        {"expressions": [expr]}, channel="RA", cfg={}, mode="explore",
        fingerprint_db=fp, persist=True, sim_mode="QUICK",
    )
    assert first.items[0].ok is True

    # Same expression again as QUICK -> duplicate.
    dup = precheck_batch(
        {"expressions": [expr]}, channel="RA", cfg={}, mode="explore",
        fingerprint_db=fp, sim_mode="QUICK",
    )
    assert any("Duplicate" in e for e in dup.items[0].errors)

    # FULL is the LEGAL promotion path, and records the upgrade.
    up = precheck_batch(
        {"expressions": [expr]}, channel="RA", cfg={}, mode="explore",
        fingerprint_db=fp, persist=True, sim_mode="FULL",
    )
    assert up.items[0].ok is True
    assert any("Upgrading prior QUICK" in w for w in up.items[0].warnings)

    # A second FULL is a genuine duplicate.
    again = precheck_batch(
        {"expressions": [expr]}, channel="RA", cfg={}, mode="explore",
        fingerprint_db=fp, sim_mode="FULL",
    )
    assert any("Duplicate FULL" in e for e in again.items[0].errors)


# --- L3: signed weight, topology skeleton, flip candidates ---------------

def test_negative_alpha_never_scores_positive():
    from wqb_harness.ledger_digest import _rank_score

    assert float(_rank_score({"sharpe": -3.02, "fitness": -1.32})) < 0
    assert float(_rank_score({"sharpe": -1.18, "fitness": -0.34})) < 0
    assert float(_rank_score({"sharpe": 2.41, "fitness": 1.32})) > 0


def test_negative_alpha_is_a_flip_candidate_not_a_recommendation():
    from wqb_harness.core.expr_shape import compute_memory_landscape

    rows = [
        {"alpha_id": "TOXIC", "expression": "ts_av_diff(ts_min_max_diff(spread, 252), 252)",
         "sharpe": "-3.02", "fitness": "-1.32", "rank_score": "-3.9864", "dataset": "glb"},
        {"alpha_id": "GOOD", "expression": "ts_rank(close, 20)",
         "sharpe": "1.9", "fitness": "1.1", "rank_score": "2.09", "dataset": "glb"},
    ]
    land = compute_memory_landscape(rows, channel="RA", dataset_id="glb")
    assert [m["alpha_id"] for m in land["memory_top"]] == ["GOOD"]
    assert [f["alpha_id"] for f in land["flip_candidates"]] == ["TOXIC"]


def test_topology_skeleton_collapses_field_swaps():
    a = "ts_av_diff(ts_min_max_diff(spread, 252), 252)"
    b = "ts_av_diff(ts_min_max_diff(close, 252), 252)"
    assert expression_topology_skeleton(a) == expression_topology_skeleton(b)
    assert expression_structural_skeleton(a) != expression_structural_skeleton(b)


def test_repeated_topology_trips_the_hot_skeleton_cap():
    from wqb_harness.core.optimization_guard import evaluate_explore_batch_diversity

    # Same topology, four different fields: the old skeleton saw four novelties.
    exprs = [
        f"ts_av_diff(ts_min_max_diff({f}, 252), 252)"
        for f in ("spread", "close", "vwap", "returns")
    ]
    land_hot = {
        expression_topology_skeleton(exprs[0]): 4,
    }
    res = evaluate_explore_batch_diversity(
        exprs, hot_skeleton_counts=land_hot, min_distinct_themes=0,
    )
    assert res["ok"] is False
    assert any("reused" in e for e in res["errors"])


# --- L4: mode boundaries -------------------------------------------------

def test_diagnose_accepts_ugly_but_promising_parents(tmp_path):
    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True)
    (camp / "batches" / "batch_001_results.json").write_text(json.dumps({
        "results": [{
            "alpha_id": "P1", "expression": "rank(ts_delta(close, 20))",
            "settings": {"region": "USA", "delay": 1, "universe": "TOP3000",
                         "neutralization": "SUBINDUSTRY", "decay": 0},
        }],
    }), encoding="utf-8")
    # A Sharpe -1.60 parent is legal to diagnose; the batch flips ONE axis.
    draft = {
        "parent_alpha_id": "P1",
        "settings": {"region": "USA", "delay": 1, "universe": "TOP3000",
                     "neutralization": "SUBINDUSTRY", "decay": 0},
        "expressions": ["-1 * (rank(ts_delta(close, 20)))"],
    }
    report = precheck_batch(
        draft, channel="RA", cfg={}, mode="diagnose",
        fingerprint_db=_fp(tmp_path, "l4"), campaign_dir=camp,
    )
    assert not any("multiple axes" in e for e in report.batch_errors), report.batch_errors


def test_diagnose_rejects_multi_axis_change(tmp_path):
    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True)
    (camp / "batches" / "batch_001_results.json").write_text(json.dumps({
        "results": [{
            "alpha_id": "P1", "expression": "rank(ts_delta(close, 20))",
            "settings": {"region": "USA", "delay": 1, "universe": "TOP3000",
                         "neutralization": "SUBINDUSTRY", "decay": 0},
        }],
    }), encoding="utf-8")
    draft = {
        "parent_alpha_id": "P1",
        "settings": {"region": "USA", "delay": 1, "universe": "TOP3000",
                     "neutralization": "INDUSTRY", "decay": 9},
        "expressions": ["ts_zscore(ts_delta(returns, 5))"],
    }
    report = precheck_batch(
        draft, channel="RA", cfg={}, mode="diagnose",
        fingerprint_db=_fp(tmp_path, "l4b"), campaign_dir=camp,
    )
    assert any("multiple axes" in e for e in report.batch_errors)


def test_robust_mode_allows_neighbours_and_blocks_foreign_formulas(tmp_path):
    from wqb_harness.robustness_audit import build_neighbor_grid

    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True)
    expr = "ts_rank(close, 20)"
    (camp / "batches" / "batch_001_results.json").write_text(json.dumps({
        "results": [{
            "alpha_id": "P1", "expression": expr,
            "settings": {"region": "USA", "delay": 1, "universe": "TOP3000",
                         "neutralization": "SUBINDUSTRY", "decay": 0},
        }],
    }), encoding="utf-8")
    allowed = build_neighbor_grid(expr)
    ok_report = precheck_batch(
        {"parent_alpha_id": "P1", "expressions": allowed[:2]},
        channel="RA", cfg={}, mode="robust",
        fingerprint_db=_fp(tmp_path, "l4c"), campaign_dir=camp,
    )
    assert not any("deterministic audit variants" in e for e in ok_report.batch_errors)
    assert not any(
        "finetune" in e.lower() for i in ok_report.items for e in i.errors
    )

    bad = precheck_batch(
        {"parent_alpha_id": "P1", "expressions": ["ts_zscore(volume, 99)"]},
        channel="RA", cfg={}, mode="robust",
        fingerprint_db=_fp(tmp_path, "l4d"), campaign_dir=camp,
    )
    assert any("deterministic audit variants" in e for e in bad.batch_errors)


# --- L5: quantitative-finance corrections --------------------------------

def test_low_vol_ballast_and_attacker_both_pass_income_gate():
    from wqb_harness.core.gates import evaluate_income_quality

    s = SimSettings(region="USA", universe="TOP3000")
    ballast = SimResult(
        alpha_id="B", expression="rank(close)", settings=s,
        returns=0.04, drawdown=0.015, turnover=0.029, margin_bps=40,
    )
    attacker = SimResult(
        alpha_id="A", expression="rank(close)", settings=s,
        returns=0.25, drawdown=0.11, turnover=0.35, margin_bps=25,
    )
    zombie = SimResult(
        alpha_id="Z", expression="rank(close)", settings=s,
        returns=0.01, drawdown=0.02, turnover=0.005, margin_bps=5,
    )
    assert evaluate_income_quality(ballast)["passed"] is True
    assert evaluate_income_quality(attacker)["passed"] is True
    assert evaluate_income_quality(zombie)["passed"] is False


def test_end_gate_uses_mean_not_every_year():
    s = SimSettings(region="USA", universe="TOP3000", delay=1)

    def _sim(sharpes):
        # V5: min_valid_years=5, so the fixture spans 5 years. The RULE under test is
        # the recent-3Y MEAN, not the year count - a 3-year fixture would now trip
        # SHORT_HISTORY_REJECT before the mean rule was ever evaluated.
        return SimResult(
            alpha_id="X", expression="rank(close)", settings=s,
            yearly_stats=[
                {"year": 2020 + i, "sharpe": sh, "pnl": 0.01}
                for i, sh in enumerate(sharpes)
            ],
        )

    # Ordinary annual noise around a genuine 2.0 signal: PASS.
    ok = end_gate(_sim([2.2, 2.4, 2.3, 1.25, 2.1]), channel="RA")
    assert ok["verdict"] == "PASS", ok["end_segment_health"]["reasons"]
    # A genuinely losing recent year: CLOSE.
    bad = end_gate(_sim([2.2, 2.4, 2.3, -0.3, 1.8]), channel="RA")
    assert bad["verdict"] == "CLOSE"
    # V5: fewer than min_valid_years real years cannot support a submission claim,
    # however good they look.
    short = end_gate(_sim([2.3, 1.25, 2.1]), channel="RA")
    assert short["verdict"] == "CLOSE"
    assert short["end_segment_health"]["short_history"] is True


def test_decay_grid_never_forces_zero_for_slow_factors():
    assert 0 not in decay_grid_for(66)
    assert 66 in decay_grid_for(66)
    assert decay_grid_for(0) == (0, 2, 5, 10)
    assert 0 in decay_grid_for(2)


# --- L6: Zero-IS skeptic pack -------------------------------------------

def test_skeptic_pack_carries_formula_and_hides_is_magnitudes():
    from wqb_harness.skeptic_gate import pack_skeptic

    pack = pack_skeptic(
        "A1",
        checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
        pnl_verdict={"yearly_stats": [{"year": 2024, "sharpe": 2.9}]},
        expression="ts_rank(close, 20)",
        settings={"region": "USA", "delay": 1, "decay": 0},
        field_descriptions={"close": {"id": "close", "type": "MATRIX"}},
        complexity={"distinct_ops": 1, "fields": 1},
        blind_summary={"base_gate_passed": True},
        self_corr=0.3, prod_corr=0.4, margin_bps=20,
    )
    assert pack["expression"] == "ts_rank(close, 20)"
    assert pack["settings"]["decay"] == 0
    assert pack["field_descriptions"]["close"]["type"] == "MATRIX"
    assert "2.9" not in json.dumps(pack["blind_summary"])
    assert "IS Sharpe" in pack["instruction"] or "Zero-IS" in pack["instruction"]


def test_skeptic_rejects_identifier_free_risks():
    from wqb_harness.skeptic_gate import validate_verdict

    pack = {
        "alpha_id": "A1",
        "expression": "ts_rank(close, 20)",
        "checks": [],
        "evidence_completeness": {"complete": True},
        "pack_sha256": "h",
    }
    vacuous = {
        "pack_sha256": "h", "verdict": "PROCEED",
        "risks": ["宏观环境可能变化", "市场结构可能不同"],
    }
    assert validate_verdict(vacuous, pack=pack)["verdict"] == "REJECT"
    concrete = {
        "pack_sha256": "h", "verdict": "PROCEED",
        "risks": [
            "close 是价格水平量而非收益率，量纲不匹配",
            "ts_rank(close, 20) 与已有 rank(close) 因子算子冗余",
        ],
    }
    assert validate_verdict(concrete, pack=pack)["verdict"] == "PASS"


# --- L7: cooldown scope, channel buckets, dual budgets -------------------

def test_cooldown_is_dataset_scoped():
    from wqb_harness.core.expr_shape import compute_memory_landscape

    # 2-3f/ts/grp+xsec is a LEGAL RA target bucket, so it can be cooled down.
    expr = "group_rank(ts_rank(close, 20), subindustry) - zscore(volume)"
    rows = [
        {"alpha_id": f"A{i}", "expression": expr,
         "sharpe": "-0.4", "fitness": "-0.2", "gate_status": "REJECT", "dataset": "oldDS"}
        for i in range(14)
    ]
    on_old = compute_memory_landscape(rows, dataset_id="oldDS")
    assert on_old["cooldown_buckets"]
    # A FRESH dataset must not inherit that cooldown.
    on_new = compute_memory_landscape(rows, dataset_id="newDS")
    assert on_new["cooldown_buckets"] == []


def test_ppa_bucket_targets_exclude_wide_fields():
    from wqb_harness.core.expr_shape import expected_buckets_for_channel

    ppa = expected_buckets_for_channel("PPA")
    assert ppa
    assert not any(b.startswith(("4-5f", "6f")) for b in ppa)
    ra = expected_buckets_for_channel("RA")
    assert any(b.startswith("4-5f") for b in ra)


def test_audit_reserve_survives_discovery_exhaustion(tmp_path):
    import hashlib

    from wqb_harness.sim_runner import run_sim

    camp = tmp_path / "camp"
    camp.mkdir()
    doc = {
        "campaign": camp.name, "alpha_index": {}, "do_not_reload": [],
        "extra": {"budget": {"max_legs": 2, "used_legs": 2,
                             "audit_max_legs": 30, "audit_used_legs": 0}},
    }
    body = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)
    doc["sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    (camp / "CURRENT.json").write_text(
        json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8"
    )

    expr = "rank(ts_delta(close, 5)) + rank(ts_mean(volume, 20)) + rank(ts_std_dev(high, 10))"

    # Discovery pool is full -> blocked.
    blocked = run_sim(
        camp, _draft(camp, expr, upgrade=False), channel="RA", live=False,
        mode="explore", fingerprint_db=_fp(tmp_path, "l7"),
        cfg=_cfg(),
    )
    assert blocked.get("code") == "TRACK_BUDGET_EXHAUSTED"
    assert blocked.get("pool") == "discovery"

    # The SAME run marked as a promotion draws on the audit reserve -> allowed.
    promoted = run_sim(
        camp, _draft(camp, expr, upgrade=True), channel="RA", live=False,
        mode="repair", fingerprint_db=_fp(tmp_path, "l7b"),
        cfg=_cfg(),
    )
    assert promoted.get("ok") is True, promoted
    assert promoted.get("pool") == "audit"


def _draft(camp: Path, expr: str, *, upgrade: bool) -> Path:
    payload = {
        "settings": {"region": "USA", "delay": 1, "universe": "TOP3000"},
        "expressions": [expr],
    }
    if upgrade:
        payload["upgrade_full"] = True
        payload["parent_alpha_id"] = "P1"
    path = camp / f"draft_{int(upgrade)}.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _cfg() -> dict:
    from wqb_harness.core.config import load_settings

    cfg = load_settings()
    cfg["simulation"] = {**dict(cfg.get("simulation") or {}), "default_batch_size": 2,
                         "min_batch_size": 1, "max_batch_size": 10}
    return cfg
