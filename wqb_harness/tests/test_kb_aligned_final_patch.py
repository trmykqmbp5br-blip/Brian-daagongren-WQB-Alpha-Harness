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


def test_v5_investability_not_reported_is_exempt_not_blocking():
    """The platform's silent investability block must NOT block end-gate."""
    sim = _sim(yearly_stats=_yearly(5), sharpe=2.0, checks=[])
    out = end_gate(sim, channel="RA")
    assert out["verdict"] == "PASS", out
    assert out["investability"]["status"] == "IC_NOT_REPORTED"
    assert out["investability"]["verdict"] == "PASS"


def test_v5_ic_retention_warn_threshold_is_region_banded():
    """ASI/JPN with maxTrade=OFF keep 0.70; USA/EUR/GLB drop to 0.50."""
    from wqb_harness.core.models import SimSettings

    # retention 0.60  -> WARN in ASI (band 0.70) but PASS in USA (band 0.50)
    checks = [{"name": "INVESTABILITY_CONSTRAINED", "result": "FAIL", "value": 0.60}]
    asia = _sim(yearly_stats=_yearly(5), sharpe=1.0, checks=checks,
                settings=SimSettings(region="ASI", max_trade="OFF"))
    usa = _sim(yearly_stats=_yearly(5), sharpe=1.0, checks=checks,
               settings=SimSettings(region="USA", max_trade="OFF"))
    ia = end_gate(asia, channel="RA")["investability"]
    iu = end_gate(usa, channel="RA")["investability"]
    assert ia["verdict"] == "WARN" and ia["retention_warn_threshold"] == 0.70
    assert iu["verdict"] == "PASS" and iu["retention_warn_threshold"] == 0.50

    # ASI with maxTrade=ON falls back to the standard 0.50 band.
    asia_on = _sim(yearly_stats=_yearly(5), sharpe=1.0, checks=checks,
                   settings=SimSettings(region="ASI", max_trade="ON"))
    assert end_gate(asia_on, channel="RA")["investability"]["verdict"] == "PASS"


def test_v5_end_gate_unknown_sources_excludes_ic_not_reported():
    """IC_NOT_REPORTED alone must never appear as an UNKNOWN source."""
    sim = _sim(yearly_stats=_yearly(5), sharpe=2.0, checks=[])
    out = end_gate(sim, channel="RA")
    assert out["verdict"] == "PASS"
    assert out["unknown_sources"] == []

    # Missing yearly_stats is the real UNKNOWN driver.
    no_stats = _sim(yearly_stats=None, sharpe=2.0, checks=[])
    out2 = end_gate(no_stats, channel="RA")
    assert out2["verdict"] == "UNKNOWN"
    assert "missing_yearly_stats" in out2["unknown_sources"]


def test_v5_investability_blocks_only_on_a_real_low_reading():
    """CLOSE only when the platform actually returned a low IC sharpe."""
    # Real low reading via the explicit platform block (not the checks list).
    sim = _sim(
        yearly_stats=_yearly(5), sharpe=4.55, checks=[],
        investability_constrained={"result": "FAIL", "sharpe": 0.40},
    )
    out = end_gate(sim, channel="RA")
    assert out["verdict"] == "CLOSE"
    assert out["investability"]["status"] == "IC_MEASURED"
    assert out["investability"]["ic_sharpe"] == 0.40


def test_v5_investability_not_reported_is_unknown_not_pass():
    sim = _sim(yearly_stats=_yearly(5), sharpe=2.0, checks=[])
    out = end_gate(sim, channel="RA")
    assert out["investability"]["status"] == "IC_NOT_REPORTED"
    # Silence is an exemption, not a pass-by-inference or a manufactured warning.
    assert out["investability"]["verdict"] == "PASS"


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



# ---------------------------------------------------------------------------
# V7 (revision 2, §2.1/§2.2): the four-pool budget, batch-level round caps and
# the anti-spin brake. Raising a track from 100 to 400 legs is only safe if the
# counters that stop a spinning track actually count BATCHES, not rows.
# ---------------------------------------------------------------------------
def test_v7_four_pool_budget_values():
    """400 / 80 / 16 / 8, with repair rounds and polish legs agreeing."""
    cfg = load_settings()
    sim = cfg["simulation"]
    assert sim["default_track_max_legs"] == 400
    assert sim["audit_reserve_legs"] == 80
    assert sim["default_max_polish_legs_per_seed"] == 16
    assert sim["default_max_diagnose_legs_per_seed"] == 8
    eg = cfg["expression_gate"]
    # 2 rounds x 8 expressions IS the 16-leg polish cap. They used to disagree
    # (3 rounds x 8 = 24 legs), so the leg wall always fired first.
    assert eg["precheck_repair_max_rounds"] == 2
    assert eg["precheck_diagnose_max_variants"] == 8


def _ledger(camp: Path, rows: list[tuple[str, str, str, str]]) -> None:
    """rows = (alpha_id, batch, mode, next_action)."""
    header = "alpha_id\texpression\tsharpe\tparent_alpha_id\tmode\tbatch\tnext_action\n"
    body = "".join(
        f"{aid}\trank(close)\t1.10\t{'' if aid == 'P1' else 'P1'}\t{mode}\t{b}\t{act}\n"
        for aid, b, mode, act in rows
    )
    (camp / "alpha-index.tsv").write_text(header + body, encoding="utf-8")


def test_v7_one_repair_batch_is_one_round_not_eight(tmp_path):
    """8 rows of a single repair batch must NOT exhaust a 2-round cap."""
    camp = tmp_path / "c"
    camp.mkdir()
    _ledger(camp, [("P1", "1", "explore", "NEXT_ROUND_REPAIR")]
            + [(f"C{i}", "2", "repair", "DROP_WEAK") for i in range(8)])
    cfg = load_settings()
    errors = _repair_mode_errors(
        {"parent_alpha_id": "P1", "channel": "RA", "settings": {"delay": 1}},
        cfg, camp,
    )
    # One round spent, cap is 2 -> the SECOND surgery is still legal.
    assert not any("round cap" in e or "REPAIR_EXHAUSTED" in e for e in errors), errors


def test_v7_two_rounds_with_no_progress_is_repair_exhausted(tmp_path):
    camp = tmp_path / "c"
    camp.mkdir()
    _ledger(camp, [("P1", "1", "explore", "NEXT_ROUND_DIAGNOSE")]
            + [(f"C{i}", "2", "repair", "DROP_WEAK") for i in range(4)]
            + [(f"D{i}", "3", "repair", "DROP_HARD") for i in range(4)])
    cfg = load_settings()
    errors = _repair_mode_errors(
        {"parent_alpha_id": "P1", "channel": "RA", "settings": {"delay": 1}},
        cfg, camp,
    )
    assert any("REPAIR_EXHAUSTED" in e for e in errors), errors
    # The message must say what to DO, not merely that a number was reached.
    msg = " ".join(errors)
    assert "explore" in msg or "skeleton" in msg


def test_v7_a_productive_parent_is_capped_but_not_declared_dead(tmp_path):
    camp = tmp_path / "c"
    camp.mkdir()
    _ledger(camp, [("P1", "1", "explore", "NEXT_ROUND_REPAIR")]
            + [(f"C{i}", "2", "repair", "NEXT_ROUND_REPAIR") for i in range(4)]
            + [(f"D{i}", "3", "repair", "PROMOTE_FULL") for i in range(4)])
    cfg = load_settings()
    errors = _repair_mode_errors(
        {"parent_alpha_id": "P1", "channel": "RA", "settings": {"delay": 1}},
        cfg, camp,
    )
    # 2 rounds spent -> hard stop, but the parent produced a promotable child, so
    # calling it exhausted would throw that child away.
    assert any("round cap" in e for e in errors), errors
    assert not any("REPAIR_EXHAUSTED" in e for e in errors), errors


def test_v7_batch_column_is_in_the_ledger():
    from wqb_harness.ledger_digest import INDEX_COLUMNS

    assert "batch" in INDEX_COLUMNS


def test_v7_stall_warn_and_force_pivot(tmp_path):
    from wqb_harness.brief import _stall_brake

    cfg = load_settings()
    warn_n = int(cfg["escape_ladder"]["stall_warn_batches"])
    pivot_n = int(cfg["escape_ladder"]["stall_pivot_batches"])
    assert warn_n < pivot_n

    def _camp_with(name: str, actions: list[str]) -> Path:
        camp = tmp_path / name
        camp.mkdir()
        _ledger(camp, [("P1", str(i + 1), "explore", a) for i, a in enumerate(actions)])
        return camp

    stalled = _camp_with("stalled", ["DROP_HARD"] * warn_n)
    assert any("STALL_WARN" in a for a in _stall_brake(stalled)), _stall_brake(stalled)
    pivoted = _camp_with("pivoted", ["DROP_HARD"] * pivot_n)
    assert any("FORCE_PIVOT" in a for a in _stall_brake(pivoted)), _stall_brake(pivoted)
    # A productive batch RESETS the streak: only the current dry spell counts.
    mixed = _camp_with(
        "mixed", ["DROP_HARD"] * (pivot_n - 1) + ["PROMOTE_FULL"] + ["DROP_HARD"],
    )
    assert _stall_brake(mixed) == [], _stall_brake(mixed)

# ---------------------------------------------------------------------------
# V8 (operator rule): the UNCONFIRMED middle state and its two boundaries.
#   1. screen() keeps it flowing, but names it PENDING_REVIEW (never a PASS).
#   2. end_gate / the confirm desk are FAIL-CLOSED on it - no green button.
# ---------------------------------------------------------------------------
PPC_PASS = [{"name": "POWER_POOL_CORRELATION", "result": "PASS", "value": 0.31}]


def _unconfirmed_ppa(**kw):
    head = dict(
        alpha_id="UNC", sharpe=1.9, fitness=1.1, turnover=0.2, margin_bps=25.0,
        settings=SimSettings(simulation_mode="FULL"), checks=list(PPC_PASS),
    )
    head.update(kw)
    return _sim(**head)


def test_v8_unconfirmed_keeps_flowing_but_is_named(tmp_path):
    """Boundary 1: no REJECT - but PENDING_REVIEW, so nobody reads it as cleared."""
    out = screen([_unconfirmed_ppa()], channel="PPA")
    assert out["verdict"] != "REJECT"
    assert not any(
        "UNVERIFIED_PPA_ELIGIBILITY" in " ".join(r["reasons"])
        for r in out["rejected"]
    )
    row = out["evidence_rows"][0]
    assert row["ppa_eligibility"]["status"] == "UNCONFIRMED"
    assert row["ppa_eligibility"]["confirmed"] is False
    assert row.get("ppa_pending_review") is True
    assert row.get("next_action") == "REFETCH_ALPHA_DETAIL"
    assert [p["alpha_id"] for p in out["pending_review"]] == ["UNC"]


def test_v8_unconfirmed_never_greens_the_exit():
    """Boundary 2: end_gate is UNKNOWN (never PASS) while membership is unproven."""
    out = end_gate(_unconfirmed_ppa(yearly_stats=_yearly(5)), channel="PPA")
    assert out["verdict"] == "UNKNOWN", out
    assert out["ppa_eligibility"]["confirmed"] is False


def test_v8_confirmed_passes_the_exit():
    sim = _unconfirmed_ppa(
        alpha_id="OK", yearly_stats=_yearly(5),
        classifications=[{"group": "POWER_POOL", "value": "POWER_POOL_ELIGIBLE"}],
    )
    out = end_gate(sim, channel="PPA")
    assert out["ppa_eligibility"]["confirmed"] is True
    assert out["verdict"] == "PASS", out


def test_v8_pending_correlation_blocks_confirmation():
    """A name WITHOUT a terminal correlation row is still not proof."""
    from wqb_harness.quality_gate import ppa_eligibility

    sim = _sim(
        settings=SimSettings(simulation_mode="FULL"),
        classifications=[{"group": "POWER_POOL", "value": "POWER_POOL_ELIGIBLE"}],
        checks=[{"name": "POWER_POOL_CORRELATION", "result": "PENDING"}],
    )
    out = ppa_eligibility(sim)
    assert out["status"] == "ELIGIBLE"          # the platform DID name it
    assert out["confirmed"] is False            # but the gate has not finished


def test_v8_classification_display_name_also_counts():
    """The KB and the API both say "Power Pool Alpha"; the id is not the only spelling."""
    from wqb_harness.quality_gate import ppa_eligibility

    sim = _sim(
        settings=SimSettings(simulation_mode="FULL"),
        classifications=[{"group": "ALPHA_TYPE", "name": "Power Pool Alpha"}],
        checks=list(PPC_PASS),
    )
    out = ppa_eligibility(sim)
    assert out["eligible"] is True, out
    assert out["confirmed"] is True


def test_v8_ra_alpha_has_no_ppa_requirement(tmp_path):
    """The PPA dimension reads NOT_APPLICABLE off the PPA lane, not REJECT."""
    from wqb_harness.confirmation_desk import build_health_card

    camp = tmp_path / "camp"
    (camp / "audits").mkdir(parents=True)
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tchannel\nA1\tRA\n", encoding="utf-8",
    )
    card = build_health_card("A1", camp)
    assert card["dimensions"]["ppa"]["status"] == "NOT_APPLICABLE"


def test_v8_missing_ppa_audit_keeps_a_ppa_button_dark(tmp_path):
    """Fail-closed, and once everything else is green the hop is the REFRESH.

    Every other dimension is signed PASS here so the PPA lane is the ONLY thing
    left - otherwise the card correctly asks for the screen audit first and the
    test would be asserting about the wrong hop.
    """
    from wqb_harness.confirmation_desk import build_health_card
    from wqb_harness.core.task_exchange import write_signed_audit
    from wqb_harness.skeptic_gate import pack_skeptic, save_verdict, validate_verdict

    camp = tmp_path / "camp"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tchannel\tgate_status\tend_gate\tprod_corr\tlocal_sc\n"
        "A1\tPPA\tPASS\tPASS\t0.42\t0.30\n", encoding="utf-8",
    )
    base = {"alpha_id": "A1", "verdict": "PASS", "max_corr": 0.30,
            "prod_corr": 0.42, "channel": "PPA", "missing_count": 0}
    for name in ("screen_A1.json", "end-gate_A1.json", "selfcorr_A1.json",
                 "prodcorr_A1.json", "robust_A1.json"):
        payload = dict(base)
        if name == "prodcorr_A1.json":
            # The PPA lane needs the Power-Pool correlation too, otherwise pc_sc
            # asks for a MEASUREMENT and the card stops at that hop instead.
            payload["power_pool_corr"] = 0.31
        write_signed_audit(audits / name, payload)
    pack = pack_skeptic(
        "A1", campaign_dir=camp,
        checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
        pnl_verdict={"yearly_stats": [{"year": 2024, "pnl": 1.0}]},
        self_corr=0.30, prod_corr=0.42, margin_bps=20.0,
    )
    signed = validate_verdict(
        {"pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
         "risks": ["r1", "r2"]},
        pack=pack,
    )
    signed["pack_sha256"] = pack["pack_sha256"]
    save_verdict("A1", signed, campaign_dir=camp)

    card = build_health_card("A1", camp)
    assert card["dimensions"]["ppa"]["status"] == "UNKNOWN"
    assert card["submit_enabled"] is False
    # With every other dimension green, the ONLY remaining hop is the refresh.
    assert "--refresh-ppa" in str(card["next_cmd"]), card["next_cmd"]

# ---------------------------------------------------------------------------
# V9: three defects found by reviewing the '§6.3 single source of facts' claim.
# All three are the same shape - a rule that was documented in a comment but
# never actually enforced - so each test asserts the ENFORCEMENT, not the prose.
# ---------------------------------------------------------------------------
def test_v9_precheck_and_sim_agree_without_any_explicit_db_flag():
    """The exact drift the shared builder exists to prevent.

    `wqb precheck --mode explore` (no --history-db) used to skip the history store
    while `wqb sim --live` (no --db) opened the default wqb_state.db, so a draft
    could pass by hand and then be rejected as a duplicate inside sim.
    """
    from wqb_harness.sim_runner import build_precheck_kwargs

    draft = {"settings": {"region": "USA", "delay": 1, "universe": "TOP3000"},
             "expressions": ["rank(close)"]}
    cfg = load_settings()
    # Manual precheck: no db, no live flag - the MODE alone must force the store.
    manual = build_precheck_kwargs(draft, cfg=cfg, mode="explore")
    # sim --live: also no db.
    in_sim = build_precheck_kwargs(draft, cfg=cfg, live=True, mode="explore")
    assert manual["history_storage"] is not None, (
        "explore precheck skipped the history store: duplicates would be invisible"
    )
    assert in_sim["history_storage"] is not None
    # probe stays opt-in: a canary is EXPECTED to reproduce known work.
    assert build_precheck_kwargs(draft, cfg=cfg, mode="probe")["history_storage"] is None


def test_v9_sim_mode_override_reaches_the_dedup_key():
    """`wqb sim --sim-mode FULL` must precheck as FULL, not as the draft's QUICK.

    The override is applied to the batch's own SimSettings, so a precheck that
    still keyed on QUICK would dedup against the wrong scope entirely.
    """
    from wqb_harness.sim_runner import build_precheck_kwargs

    draft = {
        "settings": {"region": "USA", "delay": 1, "universe": "TOP3000",
                     "simulation_mode": "QUICK"},
        "expressions": ["rank(close)"],
    }
    cfg = load_settings()
    assert build_precheck_kwargs(draft, cfg=cfg)["sim_mode"] == "QUICK"
    assert build_precheck_kwargs(
        draft, cfg=cfg, sim_mode_override="FULL"
    )["sim_mode"] == "FULL"
    # A junk override must not silently rewrite the draft's mode either.
    assert build_precheck_kwargs(
        draft, cfg=cfg, sim_mode_override="nonsense"
    )["sim_mode"] == "QUICK"


def _camp_with_budget(tmp_path: Path, **budget) -> Path:
    import hashlib

    camp = tmp_path / "camp"
    camp.mkdir()
    doc = {
        "campaign": camp.name, "alpha_index": {}, "do_not_reload": [],
        "extra": {"budget": {"max_legs": 400, "used_legs": 0, **budget}},
    }
    body = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)
    doc["sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    (camp / "CURRENT.json").write_text(
        json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8",
    )
    return camp


def test_v9_diagnose_has_its_own_leg_account(tmp_path):
    """settings.yaml promises diagnose is counted separately from polish.

    Only the repair half was enforced, so a wide diagnostic sweep could eat the
    two surgeries the seed was saved for without tripping anything.
    """
    from wqb_harness.sim_runner import run_sim

    camp = _camp_with_budget(tmp_path, diagnose_legs_by_parent={"P1": 5})
    draft = camp / "draft.json"
    draft.write_text(json.dumps({
        "parent_alpha_id": "P1",
        "settings": {"region": "USA", "delay": 1, "universe": "TOP3000"},
        "expressions": [
            "rank(ts_delta(close, 5))", "rank(ts_mean(volume, 20))",
            "rank(ts_delta(close, 10))", "rank(ts_std_dev(returns, 20))",
        ],
    }), encoding="utf-8")
    out = run_sim(
        camp, draft, channel="RA", live=False, mode="diagnose",
        fingerprint_db=tmp_path / "fp.sqlite",
    )
    # 5 prior + 4 new > 8 = the diagnose cap.
    assert out["ok"] is False, out
    assert out.get("code") == "DIAGNOSE_LEGS_PER_SEED_EXCEEDED", out
    assert out.get("account") == "diagnose_legs_by_parent"
    assert out.get("prior_legs") == 5


def test_v9_repair_account_is_not_charged_by_diagnose(tmp_path):
    """The two accounts must not see each other's spending."""
    from wqb_harness.sim_runner import run_sim

    # A seed that already spent its full polish budget must still be diagnosable.
    camp = _camp_with_budget(
        tmp_path, polish_legs_by_parent={"P1": 16}, diagnose_legs_by_parent={},
    )
    draft = camp / "draft.json"
    draft.write_text(json.dumps({
        "parent_alpha_id": "P1",
        "settings": {"region": "USA", "delay": 1, "universe": "TOP3000"},
        "expressions": ["rank(ts_delta(close, 5))"],
    }), encoding="utf-8")
    out = run_sim(
        camp, draft, channel="RA", live=False, mode="diagnose",
        fingerprint_db=tmp_path / "fp.sqlite",
    )
    assert out.get("code") != "POLISH_LEGS_PER_SEED_EXCEEDED", out


def test_v9_rollover_archives_and_clears_both_leg_accounts(tmp_path):
    from wqb_harness.state_gov import rollover_round

    camp = _camp_with_budget(
        tmp_path, used_legs=40,
        polish_legs_by_parent={"P1": 16}, diagnose_legs_by_parent={"P2": 8},
    )
    out = rollover_round(camp)
    assert out["ok"], out
    doc = json.loads((camp / "CURRENT.json").read_text(encoding="utf-8"))
    budget = doc["extra"]["budget"]
    assert budget["polish_legs_by_parent"] == {}
    assert budget["diagnose_legs_by_parent"] == {}
    archived = budget["prior_rounds_used_legs"][-1]
    assert archived["polish_legs_by_parent"] == {"P1": 16}
    assert archived["diagnose_legs_by_parent"] == {"P2": 8}


def test_v9_end_gate_rejects_not_eligible_without_running_screen():
    """`wqb gate end-gate --channel PPA` is a supported entry point on its own.

    The gate excused NOT_ELIGIBLE on the grounds that screen() had "already
    rejected it", but nothing guarantees screen() ever ran - so a factor the
    platform explicitly refused pool entry came back PASS from the exit.
    """
    # NOT_ELIGIBLE means: the platform DID classify the alpha, and said REGULAR.
    # (A PASS correlation row alongside REGULAR would be UNCONFIRMED instead -
    # contradictory evidence, which correctly stays UNKNOWN.)
    sim = _sim(
        alpha_id="NOTELIG", sharpe=1.9, fitness=1.1, turnover=0.2, margin_bps=25.0,
        yearly_stats=_yearly(5),
        settings=SimSettings(simulation_mode="FULL"),
        classifications=[{"group": "REGULAR", "value": "REGULAR"}],
        checks=[{"name": "POWER_POOL_CORRELATION", "result": "FAIL", "value": 0.9}],
    )
    out = end_gate(sim, channel="PPA")
    assert out["ppa_eligibility"]["status"] == "NOT_ELIGIBLE", out["ppa_eligibility"]
    assert out["verdict"] == "CLOSE", out
    assert out["ppa_eligibility_verdict"] == "CLOSE"


def test_v9_end_gate_ra_lane_is_untouched_by_ppa_eligibility():
    """The fail-closed rule must not leak onto a channel that has no PPA gate."""
    sim = _sim(
        alpha_id="RA1", sharpe=1.9, fitness=1.1, turnover=0.2, margin_bps=25.0,
        yearly_stats=_yearly(5),
        classifications=[{"group": "REGULAR", "value": "REGULAR"}],
    )
    out = end_gate(sim, channel="RA")
    assert out["verdict"] == "PASS", out
    assert out["ppa_eligibility_verdict"] == "PASS"

def test_v9_repair_and_diagnose_caps_come_from_settings_not_a_hardcode(tmp_path):
    """Each mode must read ITS OWN cap key, resolved from settings.yaml.

    The budget stores the value under max_*, settings ships it under default_max_*.
    Reading the budget key out of settings finds nothing, which silently pinned the
    cap at a hardcoded fallback and ignored every settings edit.
    """
    from wqb_harness.sim_runner import run_sim

    cfg = load_settings()
    # Shrink the diagnose cap to 2 and prove a 4-leg batch is refused by THAT value.
    cfg = json.loads(json.dumps(cfg))
    cfg["simulation"]["default_max_diagnose_legs_per_seed"] = 2
    camp = _camp_with_budget(tmp_path, diagnose_legs_by_parent={})
    draft = camp / "draft.json"
    draft.write_text(json.dumps({
        "parent_alpha_id": "P1",
        "settings": {"region": "USA", "delay": 1, "universe": "TOP3000"},
        "expressions": [
            "rank(ts_delta(close, 5))", "rank(ts_mean(volume, 20))",
            "rank(ts_delta(close, 10))", "rank(ts_std_dev(returns, 20))",
        ],
    }), encoding="utf-8")
    out = run_sim(
        camp, draft, channel="RA", live=False, mode="diagnose",
        fingerprint_db=tmp_path / "fp.sqlite", cfg=cfg,
    )
    assert out.get("code") == "DIAGNOSE_LEGS_PER_SEED_EXCEEDED", out
    assert out.get("cap") == 2, out           # settings value, not a fallback

# ---------------------------------------------------------------------------
# V10 (revision 3): L1/L2/L3 exit ladder. Each layer must be enforced by CODE,
# because the whole point is that a spinning agent cannot talk its way past it.
# ---------------------------------------------------------------------------
def _ledger_at(camp: Path, rows: list[dict]) -> None:
    from wqb_harness.ledger_digest import INDEX_COLUMNS

    hdr = "\t".join(INDEX_COLUMNS)
    body = "\n".join(
        "\t".join(str(r.get(c, "")) for c in INDEX_COLUMNS) for r in rows
    )
    (camp / "alpha-index.tsv").write_text(hdr + "\n" + body + "\n", encoding="utf-8")


def test_v10_rotation_needs_coverage_not_just_row_count(tmp_path):
    """One axis x 25 legs is NOT exhaustion - that is one road with a wall."""
    from wqb_harness.brief import _rotation_check

    camp = tmp_path / "c"
    camp.mkdir()
    _ledger_at(camp, [
        {"alpha_id": f"A{i}", "expression": "rank(ts_delta(close,5))",
         "neutralization": "SUBINDUSTRY", "next_action": "DROP_WEAK",
         "batch": str(i // 8 + 1)}
        for i in range(25)
    ])
    alerts = _rotation_check(camp)
    assert alerts, "25 legs down one axis must at least say something"
    assert "NOT_READY_FOR_EXHAUSTION" in alerts[0], alerts
    assert "themes=0" in alerts[0] or "themes=" in alerts[0]


def test_v10_rotation_fires_once_the_space_is_covered(tmp_path):
    from wqb_harness.brief import _rotation_check

    camp = tmp_path / "c"
    camp.mkdir()
    exprs = [
        "rank(ts_delta(close,5))",
        "trade_when(rank(close)<0.5, rank(returns), -1)",
        "rank(ts_backfill(winsorize(close),20))",
    ]
    rows = [
        {"alpha_id": f"B{i}", "expression": exprs[i % 3],
         "neutralization": ["SUBINDUSTRY", "INDUSTRY"][i % 2],
         "next_action": "DROP_WEAK", "batch": str(i // 8 + 1)}
        for i in range(24)
    ]
    _ledger_at(camp, rows)
    alerts = _rotation_check(camp)
    assert any("FROZEN_READY" in a for a in alerts), alerts
    assert "themes / 2 neutralization" in alerts[0]


def test_v10_rotation_ignores_tech_fail_and_structural_rows(tmp_path):
    """Timeouts and UNITS kills never measured a direction, so they are not evidence."""
    from wqb_harness.core.dead_claim import coverage, evidential_rows

    camp = tmp_path / "c"
    camp.mkdir()
    _ledger_at(camp, [
        {"alpha_id": "T1", "expression": "rank(close)", "next_action": "DROP_WEAK",
         "failure_reason": "TECH_FAIL timeout", "batch": "1"},
        {"alpha_id": "T2", "expression": "rank(close)", "next_action": "DROP_HARD",
         "failure_reason": "UNITS", "batch": "1"},
        {"alpha_id": "T3", "expression": "rank(close)", "next_action": "DROP_WEAK",
         "batch": "2"},
    ])
    assert [r["alpha_id"] for r in evidential_rows(camp)] == ["T3"]
    assert coverage(camp)["sample_n"] == 1


def test_v10_force_pivot_freezes_the_axis_and_precheck_blocks_it(tmp_path):
    """L2 end-to-end: 5 stalled batches -> freeze -> precheck refuses that axis."""
    from wqb_harness.ast_sandbox import precheck_batch
    from wqb_harness.brief import _stall_brake
    from wqb_harness.core.axis_freeze import read_frozen

    camp = tmp_path / "c"
    camp.mkdir()
    _ledger_at(camp, [
        {"alpha_id": f"A{i}", "expression": "rank(ts_delta(close,5))",
         "neutralization": "SUBINDUSTRY", "next_action": "DROP_WEAK",
         "mode": "explore", "batch": str(i)}
        for i in range(1, 6)
    ])
    alerts = _stall_brake(camp)
    assert any("FORCE_PIVOT" in a for a in alerts), alerts
    assert read_frozen(camp), "FORCE_PIVOT must persist the freeze"

    # Same axis (only the window changed - the classic pseudo-mutation): blocked.
    same = {"settings": {"region": "USA", "delay": 1, "universe": "TOP3000",
                          "neutralization": "SUBINDUSTRY"},
            "expressions": ["rank(ts_delta(close,77))"]}
    report = precheck_batch(same, channel="RA", mode="explore", campaign_dir=camp,
                            fingerprint_db=tmp_path / "fp.sqlite")
    assert not report.ok
    assert any("axis FROZEN" in e for e in report.batch_errors), report.batch_errors

    # Changing the neutralisation lifts the freeze - the gate forbids tuning, not work.
    moved = {"settings": {"region": "USA", "delay": 1, "universe": "TOP3000",
                           "neutralization": "INDUSTRY"},
             "expressions": ["rank(ts_delta(close,77))"]}
    report2 = precheck_batch(moved, channel="RA", mode="explore", campaign_dir=camp,
                             fingerprint_db=tmp_path / "fp.sqlite")
    assert not any("axis FROZEN" in e for e in report2.batch_errors), report2.batch_errors


def test_sim_atomic_batch_claim_and_write_lock(tmp_path):
    """Batch numbers are O_EXCL-claimed (deleted files never reused)."""
    import json
    from wqb_harness.sim_runner import _campaign_write_lock, _claim_batch_no

    batches = tmp_path / "batches"
    assert _claim_batch_no(batches) == 1
    assert _claim_batch_no(batches) == 2
    # A genuinely completed batch 1 coexists with the IN_FLIGHT claim for it.
    (batches / "batch_001_results.json").write_text("{}", encoding="utf-8")
    assert _claim_batch_no(batches) == 3
    # Claim files record the atomic IN_FLIGHT state written before any POST.
    claim = json.loads((batches / "batch_003_claim.json").read_text(encoding="utf-8"))
    assert claim == {"status": "IN_FLIGHT", "batch": 3}
    # Deleting an old result must NOT make its number reusable.
    (batches / "batch_002_claim.json").unlink()
    assert _claim_batch_no(batches) == 4
    # The lock is held only around budget/index writes; verify clean
    # acquire/release for sequential (non-nested) use.
    with _campaign_write_lock(tmp_path):
        pass
    with _campaign_write_lock(tmp_path):
        pass


def test_selfcorr_empty_region_verified_vs_unknown():
    """A verified-empty region gets PASS/0.0; an unsynced book stays UNKNOWN."""
    from wqb_harness.quality_gate import selfcorr

    cand = _sim()
    pnls = {"OS1": _healthy_pnls(400)}
    # No candidate PnL -> always UNKNOWN, even when the book is verified empty.
    no_pnl = _sim(pnl_series={})
    assert selfcorr(no_pnl, {}, region_book_verified_empty=True)["verdict"] == "UNKNOWN"

    # Empty book WITHOUT proof -> fail-closed UNKNOWN.
    unknown = selfcorr(cand, {})
    assert unknown["verdict"] == "UNKNOWN"

    # Verified empty book -> deterministic PASS / 0.0 (empty correlation pool).
    passed = selfcorr(cand, {}, region_book_verified_empty=True)
    assert passed["verdict"] == "PASS"
    assert passed["max_corr"] == 0.0
    assert passed["min_corr"] == 0.0
    assert passed.get("source") == "local_empty_region_book"
    assert passed["missing_count"] == 0

    # A real OS book still takes the normal vectorized path.
    assert selfcorr(cand, pnls)["verdict"] in {"PASS", "REJECT"}


def test_v10_stall_target_axis_is_majority_non_frozen(tmp_path):
    """A mixed batch must freeze its dominant non-frozen axis, not the first
    axis alphabetically nor a stale frozen minority leg."""
    from wqb_harness.brief import _stall_brake
    from wqb_harness.core.axis import axis_key, axis_signature
    from wqb_harness.core.axis_freeze import freeze_axis, read_frozen

    camp = tmp_path / "c"
    camp.mkdir()
    # Pre-freeze one axis whose key sorts BEFORE the live majority axis.
    frozen_expr = "rank(ts_delta(close, 5))"     # field close, topology rank->ts_delta
    live_expr = "rank(ts_corr(volume, returns, 20))"
    frozen_sig = axis_signature(frozen_expr, {"neutralization": "SUBINDUSTRY"})
    freeze_axis(camp, frozen_sig, reason="pre-existing", batch_range="0", stall_batches=5)
    frozen_key = axis_key(frozen_sig)

    # Each batch: 3 legs on the live axis (majority) + 1 stale frozen leg.
    rows = []
    for b in range(1, 6):
        for i in range(3):
            rows.append({"alpha_id": f"L{b}_{i}", "expression": live_expr,
                         "neutralization": "INDUSTRY", "next_action": "DROP_WEAK",
                         "mode": "explore", "batch": str(b)})
        rows.append({"alpha_id": f"F{b}", "expression": frozen_expr,
                     "neutralization": "SUBINDUSTRY", "next_action": "DROP_WEAK",
                     "mode": "explore", "batch": str(b)})
    _ledger_at(camp, rows)
    alerts = _stall_brake(camp)
    assert any("FORCE_PIVOT" in a for a in alerts), alerts
    axes = read_frozen(camp)
    # Only the majority axis is newly frozen; no duplicate freeze of the old one.
    live_keys = {axis_key(axis_signature(live_expr, {"neutralization": "INDUSTRY"}))}
    assert any(a["key"] in live_keys for a in axes), (frozen_key, axes)
    assert len(axes) == 2, axes  # original frozen + majority, not the frozen minority


def test_v10_stall_streak_is_per_axis_not_campaign_global(tmp_path):
    """Pivoting to a fresh axis must give it a fresh 5-batch allowance.

    Regression: axis A stalls 5 batches and gets frozen; the miner pivots to
    axis B and its FIRST bad batch used to inherit the global streak (=6) and
    get frozen too, emptying the campaign before L3 coverage was possible.
    """
    from wqb_harness.brief import _stall_brake
    from wqb_harness.core.axis_freeze import read_frozen

    camp = tmp_path / "c"
    camp.mkdir()
    # Axis A: 5 stalled batches, all rank(ts_delta(close,...)) / SUBINDUSTRY.
    rows = [
        {"alpha_id": f"A{i}", "expression": "rank(ts_delta(close,5))",
         "neutralization": "SUBINDUSTRY", "next_action": "DROP_WEAK",
         "mode": "explore", "batch": str(i)}
        for i in range(1, 6)
    ]
    _ledger_at(camp, rows)
    alerts = _stall_brake(camp)
    assert any("FORCE_PIVOT" in a for a in alerts), alerts
    assert len(read_frozen(camp)) == 1

    # Miner honestly pivots to axis B (different field family AND skeleton) and
    # has ONE unproductive batch. It must NOT be frozen -- new axis, streak 0.
    rows.append({"alpha_id": "B1", "expression": "rank(ts_corr(volume, returns, 20))",
                 "neutralization": "INDUSTRY", "next_action": "DROP_WEAK",
                 "mode": "explore", "batch": "6"})
    _ledger_at(camp, rows)
    alerts = _stall_brake(camp)
    assert not any("FORCE_PIVOT" in a for a in alerts), alerts
    assert len(read_frozen(camp)) == 1, "fresh axis must not be frozen on batch 1"

    # Only after 5 stalled batches on axis B does it freeze too.
    for i in range(7, 11):
        rows.append({"alpha_id": f"B{i}", "expression": "rank(ts_corr(volume, returns, 20))",
                     "neutralization": "INDUSTRY", "next_action": "DROP_WEAK",
                     "mode": "explore", "batch": str(i)})
    _ledger_at(camp, rows)
    alerts = _stall_brake(camp)
    assert any("FORCE_PIVOT" in a for a in alerts), alerts
    assert len(read_frozen(camp)) == 2, "axis B freezes only after its own 5 stalls"


def test_v10_near_gate_repair_is_exempt_from_the_stall(tmp_path):
    """A live repair round is not a stall - freezing it would kill the best seed."""
    from wqb_harness.brief import _stall_brake

    camp = tmp_path / "c"
    camp.mkdir()
    rows = [{"alpha_id": "P1", "expression": "rank(close)", "mode": "explore",
             "next_action": "NEXT_ROUND_REPAIR", "batch": "1"}]
    # ONE repair batch (inside the 2-round budget) plus stalled explores: the parent
    # is still being worked, so this is not a stall.
    rows.append({"alpha_id": "C2", "parent_alpha_id": "P1",
                 "expression": "rank(close)", "mode": "repair",
                 "next_action": "DROP_WEAK", "batch": "2"})
    for i in range(3, 7):
        rows.append({"alpha_id": f"E{i}", "expression": "rank(close)",
                     "mode": "explore", "next_action": "DROP_WEAK",
                     "batch": str(i)})
    _ledger_at(camp, rows)
    assert _stall_brake(camp) == [], _stall_brake(camp)

    # Once the parent has burned BOTH rounds with nothing to show, it is exhausted and
    # the exemption must stop applying - otherwise a dead seed masks a dead axis.
    rows.append({"alpha_id": "C3", "parent_alpha_id": "P1",
                 "expression": "rank(close)", "mode": "repair",
                 "next_action": "DROP_WEAK", "batch": "3"})
    _ledger_at(camp, rows)
    assert _stall_brake(camp), "a parent past its round cap must not keep the axis open"


def test_v10_dead_claim_needs_all_three_gates(tmp_path):
    from wqb_harness.core.dead_claim import evaluate_dead_claim

    camp = tmp_path / "c"
    camp.mkdir()
    _ledger_at(camp, [{"alpha_id": "A1", "expression": "rank(close)",
                       "next_action": "DROP_WEAK", "batch": "1"}])
    out = evaluate_dead_claim(camp)
    assert out["ok"] is False
    joined = " ".join(out["gaps"])
    assert "sample_n" in joined and "themes" in joined
    assert "exhaustion PROCEED" in joined, joined
    assert "untested_paths" in joined, joined


def test_v10_kb_append_dead_paths_refuses_without_campaign_dir(tmp_path, monkeypatch):
    import wqb_harness.state_gov as sg

    dp = tmp_path / "dead-paths.md"
    dp.write_text("h\n", encoding="utf-8")
    monkeypatch.setattr(sg, "DEAD_PATHS_FILE", dp)
    rec = {"batch_id": "B1", "fail_label": "LOW_SHARPE", "fail_basis": "x", "sample_n": 2}
    assert sg.kb_append("dead-paths", rec) == 2
    assert dp.read_text(encoding="utf-8") == "h\n"


def test_v10_confirm_dead_is_the_only_way_to_flip_confirmed(tmp_path, monkeypatch):
    import wqb_harness.state_gov as sg

    dp = tmp_path / "dead-paths.md"
    dp.write_text(
        "- batch_id=B1 | fail_label=LOW_SHARPE | fail_basis=x | sample_n=20"
        " | confirmed=false | field_family=close\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sg, "DEAD_PATHS_FILE", dp)
    # Before confirmation it is a CANDIDATE, so precheck only warns.
    assert sg.dead_path_status(dp.read_text(encoding="utf-8").splitlines()[0]) == "FROZEN_CANDIDATE"
    assert sg.dead_path_hits(["rank(close)"]) == [("FROZEN_CANDIDATE", "close")]
    assert sg.confirm_dead(tmp_path, "B1") == 0
    line = dp.read_text(encoding="utf-8")
    assert "confirmed=true" in line
    assert sg.dead_path_hits(["rank(close)"]) == [("DEAD", "close")]


def test_v10_legacy_dead_rows_warn_but_do_not_block(tmp_path, monkeypatch):
    """A row predating the gate must not be enforced retroactively."""
    import wqb_harness.state_gov as sg

    dp = tmp_path / "dead-paths.md"
    dp.write_text(
        "- batch_id=OLD | fail_label=LOW_SHARPE | fail_basis=x | sample_n=20"
        " | field_family=close\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sg, "DEAD_PATHS_FILE", dp)
    assert sg.dead_path_status(dp.read_text(encoding="utf-8").splitlines()[0]) == "LEGACY"
    assert sg.dead_path_hits(["rank(close)"]) == [("LEGACY", "close")]

# ---------------------------------------------------------------------------
# V11: three defects that made GLB measurement and the whole robust stage
# unreachable. Each is a "hard-wired bound that is shorter than reality" bug, so
# each test asserts the BOUND, not just the happy path.
# ---------------------------------------------------------------------------
def test_v11_corr_polling_uses_the_whole_time_budget():
    """A GLB corr takes 30-120s; the old 4-attempt cap gave up after ~21s.

    Reproduces the reported failure: the platform keeps saying "still computing"
    past the old attempt cap, then answers. Polling must reach that answer.
    """
    from wqb_harness.core.brain_api import _poll_corr_endpoint

    class _Resp:
        def __init__(self, payload):
            self.text = json.dumps(payload)
            self.status_code = 200
            self.headers = {}
            self._p = payload

        def json(self):
            return self._p

    class _Http:
        def __init__(self, empty_calls):
            self.calls = 0
            self.empty_calls = empty_calls
            self.slept = 0.0

        def _sleep(self, secs):
            self.slept += secs

        def get(self, url, **kw):
            self.calls += 1
            if self.calls <= self.empty_calls:
                # Still-computing: explicit max:null with NO records key. A 200
                # carrying records=[] and max=null is now a SETTLED empty pool
                # (two reads settle it), so it cannot model "still computing".
                return _Resp({"schema": {"max": None}})
            return _Resp({"schema": {"max": 0.31}, "records": []})

    # 8 empty answers is well past the old max_retries=4: this is the exact case
    # that used to surface as NEEDS_EVIDENCE on a healthy GLB factor.
    http = _Http(empty_calls=8)
    out = _poll_corr_endpoint(http, "/alphas/X/correlations/self", max_wait_s=60.0)
    assert out["schema"]["max"] == 0.31
    assert http.calls == 9


def test_v11_corr_backoff_is_the_documented_curve():
    from wqb_harness.core.brain_api import CORR_BACKOFF_S

    assert CORR_BACKOFF_S == (2.0, 3.0, 5.0, 8.0, 10.0, 15.0)
    assert max(CORR_BACKOFF_S) <= 15.0, "single-layer backoff stays within the 10-min budget"


def test_v11_robust_accepts_a_decay_grid_point(tmp_path):
    """Every decay grid was rejected: `allowed` held "expr [decay=N]", compared to a
    BARE expression. Decay lives in settings, so the check must use settings.
    """
    from wqb_harness.ast_sandbox import _robust_mode_errors
    from wqb_harness.robustness_audit import build_decay_batch, decay_grid_for

    expr = "rank(ts_delta(close, 5))"
    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True)
    (camp / "batches" / "batch_001_results.json").write_text(json.dumps({
        "batch": 1, "results": [{
            "alpha_id": "P1", "expression": expr,
            "settings": {"region": "USA", "delay": 1, "decay": 6},
        }],
    }), encoding="utf-8")

    grid = decay_grid_for(6)
    point = grid[len(grid) // 2]
    draft = {
        "parent_alpha_id": "P1",
        "settings": {"region": "USA", "delay": 1, "decay": point},
        "expressions": [expr],
    }
    errors = _robust_mode_errors(draft, load_settings(), camp)
    assert not errors, errors


def test_v11_robust_still_rejects_a_foreign_expression_and_an_off_grid_decay(tmp_path):
    from wqb_harness.ast_sandbox import _robust_mode_errors
    from wqb_harness.robustness_audit import decay_grid_for

    expr = "rank(ts_delta(close, 5))"
    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True)
    (camp / "batches" / "batch_001_results.json").write_text(json.dumps({
        "batch": 1, "results": [{
            "alpha_id": "P1", "expression": expr,
            "settings": {"region": "USA", "delay": 1, "decay": 6},
        }],
    }), encoding="utf-8")
    cfg = load_settings()

    foreign = {"parent_alpha_id": "P1",
               "settings": {"region": "USA", "delay": 1},
               "expressions": ["rank(ts_mean(volume, 40))"]}
    assert _robust_mode_errors(foreign, cfg, camp), "robust must stay a closed set"

    # Bare parent expression, but a decay the platform will never be tested at.
    off = {"parent_alpha_id": "P1",
           "settings": {"region": "USA", "delay": 1, "decay": 999},
           "expressions": [expr]}
    errs = _robust_mode_errors(off, cfg, camp)
    assert errs and "decay=999" in errs[0], errs


def test_v11_robust_decay_points_may_submit_one_expression():
    """One settings block per multi-sim task means decay points cannot be packed."""
    from wqb_harness.core.batch_policy import chunk_expressions
    from wqb_harness.core.wqb_adapter import BatchSizeError, WQBAdapter

    # The ordinary packer still refuses a single expression...
    with pytest.raises(Exception):
        chunk_expressions(["rank(close)"], 10, min_size=2)[0][0]
    # ...and the adapter still refuses it unless the caller opted in.
    import inspect

    sig = inspect.signature(WQBAdapter.__init__)
    assert "allow_single_sim" in sig.parameters
    assert sig.parameters["allow_single_sim"].default is False, (
        "the single-sim window must be opt-in per construction, never a default"
    )
    assert BatchSizeError is not None

def test_v11_empty_selfcorr_payload_records_unknown_not_a_crash(tmp_path, monkeypatch, capsys):
    """The reported failure: empty /correlations payload -> no signed sidecar.

    parse_prod_corr_payload RAISES on an empty payload (by design). Uncaught, that
    aborted `gate selfcorr --live` before write_signed_audit ran, so the NEXT step
    failed with "selfcorr sidecar missing/unsigned" - reporting an unfinished
    measurement as an integrity violation, on a healthy GLB factor.
    """
    from wqb_harness import cli as cli_mod
    import wqb_harness.core.wqb_adapter as adapter_mod

    camp = tmp_path / "c"
    (camp / "batches").mkdir(parents=True)
    (camp / "batches" / "batch_001_results.json").write_text(json.dumps({
        "batch": 1, "results": [{
            "alpha_id": "G1", "expression": "rank(close)",
            "settings": {"region": "USA", "delay": 1, "universe": "TOP3000"},
            "sharpe": 1.9, "pnl_series": {"2024-01-01": 0.0, "2024-01-02": 1.0},
        }],
    }), encoding="utf-8")

    class _FakeAdapter:
        def __init__(self, *a, **kw):
            pass

        def check_self_correlation(self, alpha_id):
            # Exactly what the real parser does for an empty payload.
            raise ValueError("Empty production correlation DataFrame (NEEDS_EVIDENCE)")

    monkeypatch.setattr(adapter_mod, "WQBAdapter", _FakeAdapter)
    monkeypatch.setattr(cli_mod, "create_session_cached",
                        lambda *a, **kw: None, raising=False)
    import wqb_harness.core.auth as auth_mod

    monkeypatch.setattr(auth_mod, "create_session_cached", lambda *a, **kw: None)

    rc = cli_mod.main([
        "gate", "selfcorr", "--alpha-id", "G1", "--campaign", str(camp),
        "--channel", "RA", "--live",
    ])
    # The command must COMPLETE (with a non-PASS verdict), not blow up.
    assert rc in (0, 1), rc
    audit = camp / "audits" / "selfcorr_G1.json"
    assert audit.is_file(), "an empty payload must still leave a signed sidecar"
    from wqb_harness.core.task_exchange import verify_signed_audit

    ok, payload, why = verify_signed_audit(audit)
    assert ok, why
    assert str(payload.get("verdict")).upper() == "UNKNOWN"
    # And it must NOT carry a fabricated number.
    assert payload.get("max_corr") is None