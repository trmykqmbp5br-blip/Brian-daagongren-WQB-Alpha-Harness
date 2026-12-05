"""V1-V6 acceptance matrix for the KB-aligned gate/routing refactor.

Each test encodes ONE row of the acceptance matrix in
`Wqb Harness Kb Aligned Final Patch.md` so a future refactor cannot quietly undo
the fix:

  V1  a `<` inside trade_when is a REAL operator (less / greater / ...), not the
      synthetic "compare" token that used to be rejected as a hallucination.
  V2  a QUICK + PPA report with a platform RA LOW_SHARPE=FAIL is ROUTED, not REJECTed.
  V3  precheck --mode repair issues a token at a 16.8% gap, and a correlated batch
      is de-duplicated before the next round.
  V4  --max-legs never ratchets a track cap down; rollover-round carries the history.
  V5  end_gate blocks short history and IC collapse; the three QUICK-tier
      thresholds and the USA margin floor are the values the docs claim.
  V6  _run_chunks_parallel reports the account NAME in `pool`.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wqb_harness.ast_sandbox import _repair_mode_errors, precheck_batch
from wqb_harness.core.ast_corrector import (
    check_same_axis_neutralization,
    extract_identifiers,
    load_operator_whitelist,
    repair_and_validate,
)
from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.gates import classify_next_round_action, evaluate_genius_net_impact
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.quality_gate import end_gate, screen
from wqb_harness.sim_runner import _enforce_track_budget, _run_chunks_parallel

REGISTRY = DEFAULT_DATA_DIR / "operators_registry.json"


def _healthy_pnls(days: int = 400) -> dict[str, float]:
    from datetime import date, timedelta

    start = date(2020, 1, 1)
    return {
        (start + timedelta(days=i)).isoformat(): float(i) * 0.7 + (i % 7) * 0.3
        for i in range(days)
    }


def _sim(**kw) -> SimResult:
    base: dict = {
        "alpha_id": "A1",
        "expression": "rank(close)",
        "settings": SimSettings(),
        "pnl_series": _healthy_pnls(),
    }
    base.update(kw)
    return SimResult(**base)


# ---------------------------------------------------------------------------
# V1: comparison operators are real registry operators
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("symbol", "expected"),
    [("<", "less"), ("<=", "less_equal"), (">", "greater"),
     (">=", "greater_equal"), ("==", "equal"), ("!=", "not_equal")],
)
def test_v1_comparison_maps_to_real_operator(symbol, expected):
    expr = f"trade_when(rank(close) {symbol} 0.5, rank(returns), -1)"
    ops, _fields = extract_identifiers(expr)
    assert expected in ops
    # The synthetic token that made every gate look hallucinated must be gone.
    assert "compare" not in ops
    whitelist = load_operator_whitelist(REGISTRY)
    assert not (ops - whitelist), f"unknown operators: {sorted(ops - whitelist)}"


def test_v1_gate_expression_passes_the_real_precheck():
    ok = repair_and_validate(
        "trade_when(rank(close) < 0.5, rank(returns), -1)",
        operators_registry_path=REGISTRY,
        validate_signatures=True,
    )
    assert ok.valid is True, ok.errors


def test_v1_ternary_expression_operator_set():
    expr = "x = rank(close); y = (x > 0.5 && volume > 0) ? ts_avg(x, window=5) : -x; y"
    ok = repair_and_validate(expr, operators_registry_path=REGISTRY,
                             validate_signatures=False)
    assert ok.valid is True, ok.errors
    assert ok.used_operators == {"rank", "ts_mean", "greater", "and"}


# ---------------------------------------------------------------------------
# V2: QUICK + PPA is a ROUTING question, not a death sentence
# ---------------------------------------------------------------------------
QUICK_RA_FAIL_CHECKS = [
    # The platform grades a QUICK report against RA standards even on a PPA slot.
    {"name": "LOW_SHARPE", "result": "FAIL", "limit": 1.25, "value": 1.43},
    {"name": "CONCENTRATED_WEIGHT", "result": "WARNING", "limit": 0.1, "value": 0.2917},
    {"name": "LOW_2Y_SHARPE", "result": "PASS", "limit": 0.5, "value": 1.0},
]


def test_v2_quick_ppa_low_sharpe_is_routed_not_rejected():
    sim = _sim(alpha_id="PPA1", sharpe=1.43, fitness=0.85, turnover=0.2,
               margin_bps=20.0,
               settings=SimSettings(region="USA", delay=1, simulation_mode="QUICK"),
               checks=QUICK_RA_FAIL_CHECKS)
    # QUICK cannot prove the theme rows, so the batch verdict is UNKNOWN - but the
    # alpha itself must NOT be listed as rejected on the platform's RA opinion.
    out = screen([sim], channel="PPA")
    assert out["verdict"] != "REJECT"
    rejected_ids = {r["alpha_id"] for r in out["rejected"]}
    assert "PPA1" not in rejected_ids or all(
        "UNVERIFIED_REQUIRED_CHECKS" in " ".join(r["reasons"])
        for r in out["rejected"] if r["alpha_id"] == "PPA1"
    )


def test_v2_quick_full_theme_report_routes_to_promote():
    checks = list(QUICK_RA_FAIL_CHECKS) + [
        {"name": "MATCHES_THEMES", "result": "PASS", "themes": [{"id": "t", "name": "x"}]},
        {"name": "MATCHES_PYRAMID", "result": "PASS", "effective": 1},
    ]
    sim = _sim(alpha_id="PPA2", sharpe=1.43, fitness=0.85, turnover=0.2,
               margin_bps=20.0,
               settings=SimSettings(region="USA", delay=1, simulation_mode="QUICK"),
               checks=checks)
    out = screen([sim], channel="PPA")
    assert out["verdict"] == "ROUTE", out
    assert [r["next_action"] for r in out["routed"]] == ["PROMOTE_FULL"]


def test_v2_full_report_is_still_judged_strictly():
    sim = _sim(alpha_id="FULL1", sharpe=0.80, fitness=0.85, turnover=0.2,
               margin_bps=20.0,
               settings=SimSettings(region="USA", delay=1, simulation_mode="FULL"),
               checks=[{"name": "LOW_SHARPE", "result": "FAIL", "value": 0.8}])
    out = screen([sim], channel="RA")
    assert out["verdict"] == "REJECT"
    assert "FULL1" in {r["alpha_id"] for r in out["rejected"]}


def test_v2_structural_fails_still_die_on_quick():
    """A QUICK report is lenient about HEADROOM, never about structural damage."""
    cases = [
        ("UNITS", 1.0, 0.20),
        # 90% in one position is not a tilt, it is the position.
        ("CONCENTRATED_WEIGHT", 90.0, 0.20),
        # 0.9% turnover: the alpha does not trade (the value is a FRACTION, matching
        # the platform's is.turnover scale, and the hard floor is 1%).
        ("LOW_TURNOVER", 0.009, 0.009),
    ]
    for name, value, turnover in cases:
        sim = _sim(alpha_id="X", sharpe=1.9, fitness=1.1, turnover=turnover,
                   margin_bps=25.0,
                   settings=SimSettings(simulation_mode="QUICK"),
                   checks=[{"name": name, "result": "FAIL", "value": value}])
        out = screen([sim], channel="RA")
        assert out["verdict"] == "REJECT", name


def test_v2_moderate_concentration_routes_instead_of_dying():
    """29% concentration is a fixable PPA tilt, not a death sentence.

    Run on RA so the PPA theme rows are not required - the point of this test is the
    concentration VALUE, not the QUICK/P PA theme-evidence gap (covered above).
    """
    sim = _sim(alpha_id="TILT", sharpe=1.43, fitness=0.85, turnover=0.2,
               margin_bps=20.0,
               settings=SimSettings(simulation_mode="QUICK"),
               checks=[{"name": "CONCENTRATED_WEIGHT", "result": "WARNING",
                        "value": 29.17}])
    out = screen([sim], channel="RA")
    assert out["verdict"] != "REJECT"
    assert "TILT" not in {r["alpha_id"] for r in out["rejected"]}
    # 29% is inside the band, so the alpha is routed (not silently promoted).
    assert out["verdict"] == "ROUTE"
    assert [r["next_action"] for r in out["routed"]] == ["PROMOTE_FULL"]


# ---------------------------------------------------------------------------
# V3: repair near-gate + de-duplication
# ---------------------------------------------------------------------------
def _camp_with_parent(tmp_path: Path, sharpe: str) -> Path:
    camp = tmp_path / "camp"
    camp.mkdir()
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\texpression\tsharpe\tmode\tparent_alpha_id\n"
        f"P1\trank(close)\t{sharpe}\texplore\t\n",
        encoding="utf-8",
    )
    return camp


def test_v3_repair_gap_of_16_8_percent_is_allowed(tmp_path):
    """1.04 against the 1.25 RA line is 16.8% short - the seed repair exists for."""
    camp = _camp_with_parent(tmp_path, "1.04")
    cfg = load_settings()
    errors = _repair_mode_errors(
        {"parent_alpha_id": "P1", "channel": "RA", "settings": {"delay": 1}}, cfg, camp,
    )
    assert not any("near-gate" in e for e in errors), errors


def test_v3_repair_beyond_the_band_still_refuses(tmp_path):
    camp = _camp_with_parent(tmp_path, "0.75")
    cfg = load_settings()
    errors = _repair_mode_errors(
        {"parent_alpha_id": "P1", "channel": "RA", "settings": {"delay": 1}}, cfg, camp,
    )
    assert any("near-gate" in e for e in errors), errors


def test_v3_force_repair_downgrades_to_a_warning(tmp_path):
    camp = _camp_with_parent(tmp_path, "0.75")
    cfg = load_settings()
    warnings: list[str] = []
    errors = _repair_mode_errors(
        {"parent_alpha_id": "P1", "channel": "RA", "settings": {"delay": 1},
         "symptom": "LOW_2Y_SHARPE"}, cfg, camp, warnings=warnings,
    )
    assert not any("near-gate" in e for e in errors), errors
    assert any("FORCED_REPAIR_GAP" in w for w in warnings), warnings


def test_v3_next_round_actions_are_the_five_tiers():
    cases = [
        (2.0, 1.0, "PROMOTE_FULL"),
        (0.90, 0.60, "NEXT_ROUND_REPAIR"),
        (0.70, 0.50, "NEXT_ROUND_DIAGNOSE"),
        (0.50, 0.30, "DROP_WEAK"),
    ]
    for sharpe, fitness, expected in cases:
        out = classify_next_round_action(_sim(sharpe=sharpe, fitness=fitness))
        assert out["next_action"] == expected, (sharpe, fitness, out)


def test_v3_strong_negative_is_a_flip_candidate():
    out = classify_next_round_action(_sim(sharpe=-0.95, fitness=-0.4))
    assert out["next_action"] == "NEXT_ROUND_DIAGNOSE"
    assert out["flip_candidate"] is True


def test_v3_high_sharpe_low_fitness_is_diagnosed_not_repaired():
    out = classify_next_round_action(_sim(sharpe=1.05, fitness=0.30))
    assert out["next_action"] == "NEXT_ROUND_DIAGNOSE"
    assert any("fitness" in r for r in out["reasons"])


def test_v3_precheck_batch_reports_batch_errors_on_stdout(tmp_path, capsys):
    from wqb_harness.cli import main

    draft = tmp_path / "d.json"
    # Four structurally identical window-only variants: the explore diversity gate
    # refuses the BATCH while every single expression is individually valid.
    draft.write_text(json.dumps({"expressions": [
        f"ts_rank(rank(close), {w})" for w in (5, 6, 7, 8)
    ]}), encoding="utf-8")
    camp = tmp_path / "camp"
    camp.mkdir()
    rc = main(["precheck", "--draft", str(draft), "--mode", "explore",
               "--campaign", str(camp)])
    out = capsys.readouterr().out
    assert rc == 1
    # The reason must be visible WITHOUT --json.
    assert "BATCH-REJECT" in out or "REJECT #" in out, out
    assert "ok=False" in out


# ---------------------------------------------------------------------------
# V4: budget ratchet + rollover-round
# ---------------------------------------------------------------------------
def test_v4_max_legs_never_ratchets_the_track_cap(tmp_path):
    camp = tmp_path / "c"
    camp.mkdir()
    _enforce_track_budget(camp, 1, max_legs=100, cfg={})
    # A one-off --max-legs 8 must NOT permanently shrink the track cap.
    _enforce_track_budget(camp, 1, max_legs=8, cfg={})
    budget = json.loads((camp / "CURRENT.json").read_text(encoding="utf-8"))
    assert budget["extra"]["budget"]["max_legs"] == 100


def test_v4_batch_ceiling_still_caps_the_single_batch(tmp_path):
    camp = tmp_path / "c"
    camp.mkdir()
    _enforce_track_budget(camp, 1, max_legs=100, cfg={})
    res = _enforce_track_budget(camp, 9, max_legs=8, cfg={})
    assert res["ok"] is False
    assert res["code"] == "BATCH_CEILING_EXCEEDED"


def test_v4_rollover_round_archives_and_reissues(tmp_path):
    from wqb_harness.state_gov import rollover_round, verify_current

    camp = tmp_path / "c"
    camp.mkdir()
    _enforce_track_budget(camp, 1, max_legs=100, cfg={})
    # `_enforce_track_budget` only CHECKS the budget; the runner increments it after
    # a live chunk. Write the spent count the way a real campaign would.
    doc = json.loads((camp / "CURRENT.json").read_text(encoding="utf-8"))
    doc["extra"]["budget"]["used_legs"] = 40
    (camp / "CURRENT.json").write_text(json.dumps(doc), encoding="utf-8")
    out = rollover_round(camp, max_legs=60)
    assert out["ok"], out
    assert out["round_id"] == 2
    assert out["used_legs"] == 0
    assert out["prior_rounds_used_legs"][0]["used_legs"] == 40
    assert verify_current(camp)["ok"] is True


def test_v4_rollover_refuses_on_a_fresh_round(tmp_path):
    from wqb_harness.state_gov import rollover_round

    camp = tmp_path / "c"
    camp.mkdir()
    _enforce_track_budget(camp, 0, max_legs=100, cfg={})
    out = rollover_round(camp)
    assert out["ok"] is False


# ---------------------------------------------------------------------------
# V5: end_gate history / IC, and the config literals the docs cite
# ---------------------------------------------------------------------------
def _yearly(count: int, sharpe: float = 2.0) -> list[dict]:
    return [{"year": 2018 + i, "sharpe": sharpe, "pnl": 0.01} for i in range(count)]


def test_v5_short_history_is_rejected():
    sim = _sim(yearly_stats=_yearly(3), sharpe=2.0)
    out = end_gate(sim, channel="RA")
    assert out["verdict"] == "CLOSE"
    assert out["end_segment_health"]["short_history"] is True


def test_v5_five_valid_years_pass():
    sim = _sim(yearly_stats=_yearly(5), sharpe=2.0)
    out = end_gate(sim, channel="RA")
    assert out["verdict"] == "PASS", out["end_segment_health"]["reasons"]


def test_v5_investability_collapse_closes():
    checks = [{"name": "INVESTABILITY_CONSTRAINED", "result": "FAIL", "value": 0.40}]
    sim = _sim(yearly_stats=_yearly(5), sharpe=4.55, checks=checks)
    out = end_gate(sim, channel="RA")
    assert out["verdict"] == "CLOSE"
    assert out["investability"]["verdict"] == "CLOSE"


def test_v5_investability_not_reported_is_unknown_not_pass():
    sim = _sim(yearly_stats=_yearly(5), sharpe=2.0, checks=[])
    out = end_gate(sim, channel="RA")
    assert out["investability"]["status"] == "IC_NOT_REPORTED"
    # It must not silently manufacture a warning either.
    assert out["investability"]["verdict"] == "UNKNOWN"


def test_v5_quick_tiers_share_one_number():
    """candidate_min_sharpe / quick_parent_min_sharpe / hit_sharpe are ONE number.

    They used to be 0.95 / 0.90 / 1.25, so an alpha could be a "candidate" to one
    stage and invisible to the next. They live in three different config blocks, so
    the test asserts the VALUES agree rather than that the keys share a parent.
    """
    cfg = load_settings()
    cand = cfg["quick_mode"]["candidate_min_sharpe"]
    parent = cfg["symptom_optimizer"]["quick_parent_min_sharpe"]
    hit = cfg["dataset_report"]["hit_sharpe"]
    assert cand == parent == hit == 0.80, (cand, parent, hit)


def test_v5_usa_margin_floor_and_calmar():
    cfg = load_settings()
    assert cfg["regions"]["USA"]["margin_min_bps"] == 8.0
    assert cfg["income_quality_gate"]["min_ret_dd_ratio"] == 0.80


def test_v5_ppa_thin_margin_is_a_tag_decision_not_a_veto():
    # USA hard floor 8 -> PPA tag floor max(5, 4) = 5. A 4 bps alpha is vetoed on RA
    # but only WARNED on PPA: it can still be submitted, just without the tag.
    ra = evaluate_genius_net_impact("rank(f1)", delay=1, margin_bps=4.0,
                                    turnover=0.20, region="USA", channel="RA")
    ppa = evaluate_genius_net_impact("rank(f1)", delay=1, margin_bps=4.0,
                                     turnover=0.20, region="USA", channel="PPA")
    assert any("LOW_FEE_CUSHION" in v for v in ra["vetoes"])
    assert not any("LOW_FEE_CUSHION" in v for v in ppa["vetoes"])
    assert any("SUBMIT_WITHOUT_PPA_TAG" in w for w in ppa["warnings"])


def test_v5_ppa_margin_above_tag_floor_is_clean():
    """6 bps clears the USA PPA tag floor (5), so neither a veto nor a warning."""
    ppa = evaluate_genius_net_impact("rank(f1)", delay=1, margin_bps=6.0,
                                     turnover=0.20, region="USA", channel="PPA")
    assert not ppa["vetoes"]
    assert not any("SUBMIT_WITHOUT_PPA_TAG" in w for w in ppa["warnings"])


def test_v5_margin_floor_is_region_specific():
    # 9 bps clears the USA floor (8) but not the DEU floor (15).
    usa = evaluate_genius_net_impact("rank(f1)", delay=1, margin_bps=9.0,
                                     turnover=0.20, region="USA")
    deu = evaluate_genius_net_impact("rank(f1)", delay=1, margin_bps=9.0,
                                     turnover=0.20, region="DEU")
    assert not any("LOW_FEE_CUSHION" in v for v in usa["vetoes"])
    assert any("LOW_FEE_CUSHION" in v for v in deu["vetoes"])


# ---------------------------------------------------------------------------
# V6: the concurrency pool field is the account NAME
# ---------------------------------------------------------------------------
def test_v6_pool_field_is_the_account_name(tmp_path):
    """The `pool` field must be the ACCOUNT name, not a ThreadPoolExecutor repr.

    `_run_chunks_parallel` used to bind the executor to a variable called `pool`,
    shadowing the `pool: str = "discovery"` parameter. Every caller that recorded the
    returned row therefore wrote "<concurrent.futures.thread.ThreadPoolExecutor
    object at 0x...>" into its ledger as the account name.
    """
    camp = tmp_path / "c"
    (camp / "batches").mkdir(parents=True)
    out = _run_chunks_parallel(
        chunks=[["rank(close)"]],
        submit=lambda chunk: [_sim(alpha_id="A1")],
        persist=lambda results, partial: None,
        all_results=[],
        camp=camp,
        raw_path=camp / "batches" / "batch_001_results.json",
        batches_dir=camp / "batches",
        batch_no=1,
        channel="RA",
        mode="explore",
        adapter=object(),
        parallelism=1,
        pool="audit",
    )
    assert out["pool"] == "audit"
    assert "ThreadPoolExecutor" not in str(out["pool"])


# ---------------------------------------------------------------------------
# Guard rail: the constitution still fits
# ---------------------------------------------------------------------------
def test_constitution_headroom():
    root = Path(__file__).resolve().parent.parent.parent
    size = (root / "AGENTS.md").stat().st_size
    assert size <= 18_432
    assert 18_432 - size >= 1_024, "AGENTS.md headroom < 1KB"


# ---------------------------------------------------------------------------
# §2.1 (this revision): PPA eligibility is classifications, never MATCHES_THEMES
# ---------------------------------------------------------------------------
def test_ppa_eligibility_reads_classifications_not_the_theme_row():
    from wqb_harness.quality_gate import ppa_eligibility

    theme_only = _sim(
        checks=[{"name": "MATCHES_THEMES", "result": "PASS"}],
        settings=SimSettings(simulation_mode="FULL"),
    )
    assert ppa_eligibility(theme_only)["status"] == "UNKNOWN"

    stated = _sim(
        checks=[{"name": "MATCHES_THEMES", "result": "PASS"}],
        settings=SimSettings(simulation_mode="FULL"),
        classifications=[{"group": "POWER_POOL", "value": "POWER_POOL_ELIGIBLE"}],
    )
    out = ppa_eligibility(stated)
    assert out["status"] == "ELIGIBLE"
    assert out["eligible"] is True


def test_ppa_eligibility_detects_the_atom_dual():
    from wqb_harness.quality_gate import ppa_eligibility

    dual = _sim(
        settings=SimSettings(simulation_mode="FULL"),
        classifications=[
            {"group": "POWER_POOL", "value": "POWER_POOL_ELIGIBLE"},
            {"group": "DATA_USAGE", "value": "SINGLE_DATA_SET"},
        ],
    )
    assert ppa_eligibility(dual)["atom_dual"] is True


def test_full_ppa_without_classifications_is_never_a_pass():
    sim = _sim(alpha_id="NOCLASS", sharpe=1.9, fitness=1.1, turnover=0.2,
               margin_bps=25.0,
               settings=SimSettings(simulation_mode="FULL"),
               checks=[{"name": "LOW_SHARPE", "result": "PASS"}])
    out = screen([sim], channel="PPA")
    assert out["verdict"] != "PASS"
    assert any("UNVERIFIED_PPA_ELIGIBILITY" in " ".join(r["reasons"])
               for r in out["rejected"])


def test_full_ppa_explicitly_not_eligible_is_rejected():
    sim = _sim(alpha_id="NOTELIG", sharpe=1.9, fitness=1.1, turnover=0.2,
               margin_bps=25.0,
               settings=SimSettings(simulation_mode="FULL"),
               checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
               classifications=[{"group": "REGULAR", "value": "REGULAR"}])
    out = screen([sim], channel="PPA")
    assert out["verdict"] == "REJECT"
    assert any("PPA_NOT_ELIGIBLE" in " ".join(r["reasons"]) for r in out["rejected"])


# ---------------------------------------------------------------------------
# §2.2 (this revision): big-dome decay + RN weak warning
# ---------------------------------------------------------------------------
def test_dome_decay_closes_but_a_single_bad_year_does_not():
    dome = _sim(sharpe=1.5, yearly_stats=[
        {"year": 2019, "sharpe": 2.2}, {"year": 2020, "sharpe": 2.0},
        {"year": 2021, "sharpe": 1.6}, {"year": 2022, "sharpe": 1.2},
        {"year": 2023, "sharpe": 0.4},
    ])
    out = end_gate(dome, channel="RA")
    assert out["verdict"] == "CLOSE"
    assert out["end_segment_health"]["dome_decline"] is True

    noisy = _sim(sharpe=2.0, yearly_stats=[
        {"year": 2019, "sharpe": 2.3}, {"year": 2020, "sharpe": 0.9},
        {"year": 2021, "sharpe": 2.2}, {"year": 2022, "sharpe": 1.1},
        {"year": 2023, "sharpe": 2.1},
    ])
    out2 = end_gate(noisy, channel="RA")
    assert out2["end_segment_health"]["dome_decline"] is False


def test_rn_weak_is_reported_separately_from_ic():
    sim = _sim(sharpe=2.0, yearly_stats=_yearly(5),
               checks=[
                   {"name": "INVESTABILITY_CONSTRAINED", "result": "PASS", "value": 1.8},
                   {"name": "RISK_NEUTRALIZED_SHARPE", "result": "WARNING", "value": 0.30},
               ])
    out = end_gate(sim, channel="RA")
    assert out["investability"]["rn_weak"] is True
    assert any("RN_WEAK_WARN" in r for r in out["investability"]["reasons"])



def test_atom_uses_the_ra_promote_line_not_a_discounted_one():
    """`×0.68` discounts the FAIL limit a single-dataset alpha may translate, not
    the line it must clear. A 0.90/0.55 ATOM alpha must still be REPAIRED."""
    out = classify_next_round_action(_sim(sharpe=0.90, fitness=0.55), channel="ATOM")
    assert out["next_action"] == "NEXT_ROUND_REPAIR", out
    line = out_out = classify_next_round_action(_sim(sharpe=1.30, fitness=0.80),
                                                channel="ATOM")
    assert line["next_action"] == "PROMOTE_FULL", out_out

