"""Tests for operator count limits (>20 ceiling), unlanded script fixes, and mining-brief."""
from __future__ import annotations

import json
from pathlib import Path

from wqb_harness.core.ast_corrector import count_total_operators, estimate_operator_count
from wqb_harness.core.expression_gate import GateConfig, check_expression
from wqb_harness.core.optimization_guard import check_candidate_optimization_guard
from wqb_harness.pipelines import auto_evolve_payout as evolve_mod
from wqb_harness.pipelines import payout_common as pc
from wqb_harness.pipelines import payout_ranker as pr
from wqb_harness.pipelines import wave_executor as we
from wqb_harness.pipelines.harness_cli import main as harness_main
from wqb_harness.tests.test_payout_workflow import CFG, _mkdb, _pnl, _seed_alpha, _seed_fields


def test_total_operator_ceiling_rejects_over_20_even_when_distinct_is_low() -> None:
    # 7 distinct operators, 28 total calls (replicates RR5bOZVa pattern)
    expr = (
        "winsorize(add(add(add(add(add("
        "ts_mean(rank(f1), 22), group_backfill(rank(f2), industry, 63)), "
        "multiply(0.6, ts_mean(subtract(rank(f3), rank(f4)), 10))), "
        "multiply(0.55, ts_mean(subtract(rank(f5), rank(f6)), 10))), "
        "multiply(0.5, ts_mean(rank(f7), 22))), "
        "multiply(0.45, ts_mean(subtract(rank(f8), rank(f9)), 10))), std=3)"
    )
    assert estimate_operator_count(expr) <= 12
    assert count_total_operators(expr) > 20
    gc = GateConfig(max_expression_chars=2000, validate_ast=True, validate_fields=False)
    res = check_expression(expr, cfg=CFG, gate_cfg=gc)
    assert not res.ok
    assert any("total operator count" in e for e in res.errors)

    ok_expr = "quantile(add(rank(ts_backfill(f1, 63)), rank(ts_backfill(f2, 63))), driver='gaussian')"
    assert count_total_operators(ok_expr) <= 20
    assert check_expression(ok_expr, cfg=CFG, gate_cfg=gc).ok


def test_expression_gate_rejects_bare_vector_field(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [("vec_f", "VECTOR", "ds1"), ("mat_f", "MATRIX", "ds1")])
    bad = check_expression("rank(ts_backfill(vec_f, 63))", storage=st, region="DEU", delay=1, cfg=CFG)
    assert not bad.ok
    assert any("VECTOR" in e for e in bad.errors)

    good = check_expression("rank(ts_backfill(vec_avg(vec_f), 63))", storage=st, region="DEU", delay=1, cfg=CFG)
    assert good.ok, good.errors


def test_optimization_guard_enforces_configured_total_operators() -> None:
    # 12 terms -> 12 rank + 12 ts_mean + 1 add = 25 calls (> cap 24).
    expr = "add(" + ", ".join(
        f"rank(ts_mean(f{i}, 5))" for i in range(1, 13)
    ) + ")"
    total_cap = int(CFG["anti_overfit_and_dedup"]["max_total_operator_count"])
    assert count_total_operators(expr) > total_cap
    passed, errors, _ = check_candidate_optimization_guard(
        parent_expr="rank(f1)",
        child_expr=expr,
        stage="optimize",
        parent_sharpe=1.6,
        parent_fitness=1.2,
        cfg=CFG,
    )
    assert not passed
    assert any("Total operator count" in e for e in errors)


def test_payout_common_record_rule_usage_works(tmp_path: Path) -> None:
    out = tmp_path / "rule_usage.json"
    p = pc.record_rule_usage(region="DEU", rules={"C_gaussian_pc": 2}, side_path=out)
    assert p.is_file()
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["DEU"]["C_gaussian_pc"] == 2


def test_run_wave_cli_dry_run_without_max_sims(tmp_path: Path) -> None:
    db = tmp_path / "dry.db"
    st = _mkdb(tmp_path, "dry.db")
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"), ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1")])
    wave_path = tmp_path / "wave.json"
    wave_path.write_text(
        json.dumps([
            {
                "dataset_id": "ds1",
                "settings": {"region": "DEU", "universe": "TOP500", "delay": 1, "neutralization": "INDUSTRY", "decay": 6, "truncation": 0.03},
                "expressions": ["rank(f1)", "rank(f2)", "rank(f3)", "rank(f4)"],
            }
        ]),
        encoding="utf-8",
    )
    rc = harness_main(["run-wave", "--dry-run", "--db-path", str(db), "--wave", str(wave_path)])
    assert rc == 0


def test_wave_executor_stops_when_quota_exhausted(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "live_sim.db"
    st = _mkdb(tmp_path, "live_sim.db")
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"), ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1")])

    class _DummyAdapter:
        def submit_multi_simulation(self, *args, **kwargs):
            raise AssertionError("Should not submit when quota exhausted")

    monkeypatch.setattr(we, "make_storage_and_adapter", lambda cfg, dry_run, db_path=None: (st, _DummyAdapter()))
    zero_quota_cfg = {**CFG, "quota": {**CFG.get("quota", {}), "daily_sim_limit": 0}}
    batches = [
        {
            "dataset_id": "ds1",
            "settings": {"region": "DEU", "universe": "TOP500", "delay": 1, "neutralization": "INDUSTRY", "decay": 6, "truncation": 0.03},
            "expressions": ["rank(f1)", "rank(f2)", "rank(f3)", "rank(f4)"],
        }
    ]
    res = we.run_wave_batches(batches, dry_run=False, db_path=db, config=zero_quota_cfg, global_slots=0)
    assert res["sims"] == 0
    assert any("quota" in e.lower() for e in res["errors"])


def test_rule_b_filters_high_corr_pairs(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds2")])
    shared_pnl = _pnl(seed=11)
    _seed_alpha(st, "A1", "rank(f1)", sharpe=1.2, dataset="ds1", pnl=shared_pnl)
    _seed_alpha(st, "A2", "rank(f2)", sharpe=1.3, dataset="ds2", pnl=shared_pnl)
    pairs = evolve_mod.rule_b_ortho_pairs(st, region="DEU", cfg=CFG)
    assert pairs == [], "Identical-PnL pair (corr=1.0) must be filtered out"


def test_prodcorr_daemon_family_representative_priority(tmp_path: Path) -> None:
    from wqb_harness.pipelines import prodcorr_daemon as pcd

    db = tmp_path / "pc.db"
    st = _mkdb(tmp_path, "pc.db")
    # ds1 already has a checked representative; ds2 does not
    _seed_alpha(st, "CHK1", "rank(f1)", sharpe=2.2, dataset="ds1", prod_corr=0.50, pnl=_pnl(seed=1))
    _seed_alpha(st, "CAND_DS1", "rank(f2)", sharpe=2.1, dataset="ds1", prod_corr=None, pnl=_pnl(seed=2))
    _seed_alpha(st, "CAND_DS2", "rank(f3)", sharpe=1.8, dataset="ds2", prod_corr=None, pnl=_pnl(seed=3))

    res = pcd.run_daemon(region="DEU", dry_run=True, db_path=db, max_checks=1, once=True)
    assert res["checked"] == 1
    assert res["results"][0]["alpha_id"] == "CAND_DS2"


def test_payout_ranker_atom_checks_datafields_cache(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds_a"), ("f2", "MATRIX", "ds_b")])
    _seed_alpha(st, "MULTI", "add(rank(f1), rank(f2))", sharpe=2.0, dataset="predictive_starmine", prod_corr=0.45, pnl=_pnl(seed=5))
    res = pr.rank_payout(st, region="DEU", cfg=CFG, top_n=4)
    assert res["scored"][0]["is_atom"] is False


def test_mining_brief_cli_dry_run(tmp_path: Path, capsys) -> None:
    db = tmp_path / "brief.db"
    st = _mkdb(tmp_path, "brief.db")
    _seed_fields(st, [("f1", "MATRIX", "ds1")])
    rc = harness_main(["mining-brief", "--dry-run", "--db-path", str(db), "--region", "DEU"])
    assert rc == 0
    out = capsys.readouterr().out
    total_cap = int(CFG["expression_gate"]["max_total_operators"])
    assert "max_total_operators" in out
    assert f"`{total_cap}`" in out
    assert "compile-spec" in out
