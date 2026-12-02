"""Review-hardening tests: expression gate, symptom-driven evolve, custom templates,
Tier-A-only recommendation, PC failure cooldown, budget/semaphore invariants."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines import auto_evolve_payout as evolve_mod
from wqb_harness.pipelines import hypothesis_compiler as hc
from wqb_harness.pipelines import payout_ranker as pr
from wqb_harness.pipelines import wave_executor as we
from wqb_harness.tests.test_payout_workflow import (
    CFG, _mkdb, _seed_alpha, _seed_fields, _pnl, _spec,
)


# ---------------------------------------------------------------------------
# Review-hardening tests (property-style: every generator output passes the gate)
# ---------------------------------------------------------------------------

def test_expression_gate_hard_rules() -> None:
    from wqb_harness.core.expression_gate import (
        GateConfig, check_expression, count_group_backfill,
    )
    gc = GateConfig(validate_ast=False, validate_fields=False)
    assert count_group_backfill("group_backfill(a,1)+group_backfill(b,2)") == 2
    # group_backfill over budget
    r = check_expression("group_backfill(a,1)+group_backfill(b,2)+group_backfill(c,3)", gate_cfg=gc)
    assert not r.ok and any("group_backfill" in e for e in r.errors)
    # stacked weapon layer (winsorize over quantile)
    r = check_expression("winsorize(quantile(rank(f1), driver='gaussian'), std=3)", gate_cfg=gc)
    assert not r.ok and any("stacked" in e for e in r.errors)
    # single weapon is fine
    r = check_expression("quantile(rank(f1), driver='gaussian')", gate_cfg=gc)
    assert r.ok
    # length budget
    r = check_expression("rank(f1)" + "+rank(f2)" * 100, gate_cfg=gc)
    assert not r.ok and any("length" in e for e in r.errors)


def test_all_evolve_outputs_pass_expression_gate(tmp_path: Path) -> None:
    # property test (A7): no generator may emit an expression that the gate rejects.
    from wqb_harness.core.expression_gate import check_expression
    st = _mkdb(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds2"),
                       ("f3", "MATRIX", "ds3"),
                       ("global_institutional_preference_rank", "MATRIX", "ds9")])
    _seed_alpha(st, "NEG1", "rank(f1)", sharpe=-1.10, dataset="ds1")
    _seed_alpha(st, "HI1", "rank(f2)", sharpe=1.80, dataset="ds2", prod_corr=0.65)
    result = evolve_mod.evolve(st, region="DEU", max_batches=20)
    assert result["summary"]["batches"] >= 1
    for b in result["batches"]:
        for expr in b["expressions"]:
            gr = check_expression(
                expr, storage=st, region="DEU", delay=1, cfg=CFG,
            )
            assert gr.ok, (expr[:120], gr.errors)
        # lineage + real rule label; no mixed_evolve from blind packaging
        assert b.get("rule") and "mixed_evolve" not in str(b.get("rule"))
        assert "source_alpha_ids" in b, "lineage must be preserved"


def test_rule_c_symptom_mapping_and_family_quota(tmp_path: Path) -> None:
    # Rule C no longer blindly cross-products; YAML mapping + family cap + review summary.
    st = _mkdb(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("global_institutional_preference_rank", "MATRIX", "ds9")])
    for i in range(6):
        _seed_alpha(st, "HI" + str(i), "rank(f1)", sharpe=1.8 + i, dataset="ds1", prod_corr=None)
    review: list = []
    wcfg = evolve_mod.load_weapons_config()
    cands = evolve_mod.rule_c_kb_matrix(st, region="DEU", review_tasks=review, weapons_cfg=wcfg)
    assert review, "AI review summary must be emitted"
    assert all("suggested_tactics" in r for r in review)
    # family quota: at most max_parents_per_family parents from the same family
    max_parents = int(wcfg.get("max_parents_per_family", 2))
    parent_counts: dict[str, int] = {}
    for c in cands:
        for pid in c.get("parent_alpha_ids", []):
            parent_counts[pid] = parent_counts.get(pid, 0) + 1
    assert len(parent_counts) <= max_parents, (parent_counts, max_parents)
    # no stacked weapons in rule C output
    from wqb_harness.core.expression_gate import _count_weapon_layers
    for c in cands:
        assert _count_weapon_layers(c["expressions"][0]) < 2


def test_custom_template_expansion(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"),
                       ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1"), ("f5", "MATRIX", "ds1")])
    spec = {**_spec(),
            "templates": ["custom:term_spread"],
            "custom_templates": {"term_spread": {
                "template": "ts_delta({field:f1}, 22)",
                "fields": ["f1"],
            }}}
    types = hc.validate_fields(spec, st)
    exprs = hc._expand_template("custom:term_spread", spec, types)
    assert exprs and all("ts_delta" in e and "f1" in e for e in exprs)
    assert all("{field" not in e for e in exprs), "all placeholders must be expanded"
    # each expanded expression must pass the unified gate
    from wqb_harness.core.expression_gate import check_expression
    assert all(check_expression(e, storage=st, region="DEU", cfg=CFG).ok for e in exprs)


def test_ranker_recommends_tier_a_only(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_alpha(st, "A_OK", "rank(f1)", sharpe=2.0, prod_corr=0.50, pnl=_pnl(seed=3))
    _seed_alpha(st, "B_PENDING", "rank(f2)", sharpe=1.9, prod_corr=None, pnl=_pnl(seed=5))
    result = pr.rank_payout(st, region="DEU", cfg=CFG, top_n=8)
    selected_ids = {r["alpha_id"] for r in result["selected"]}
    assert "A_OK" in selected_ids
    assert "B_PENDING" not in selected_ids, "unverified Tier B must not be recommended"
    assert any(r["alpha_id"] == "B_PENDING" for r in result["tier_b_pending_pc"])


def test_prodcorr_failure_cooldown_and_backfill_default(tmp_path: Path) -> None:
    from wqb_harness.pipelines.prodcorr_daemon import FailureCooldown, load_known_prodcorr
    cd = FailureCooldown(tmp_path / "f.json", cooldown_s=3600)
    cd.mark_failed("X", now=1000.0)
    assert cd.is_cooling("X", now=1500.0)
    assert not cd.is_cooling("X", now=5000.0)
    assert load_known_prodcorr(), "known PC data file should load"


def test_run_wave_max_sims_validation(tmp_path: Path) -> None:
    # Budgets are counted in sims, so any positive integer is legal.
    assert we._validate_max_sims(7) == 7
    assert we._validate_max_sims(8) == 8
    with pytest.raises(ValueError, match="positive"):
        we._validate_max_sims(0)
    with pytest.raises(ValueError, match="positive"):
        we._validate_max_sims(-4)


def test_sim_slot_semaphore_caps_slots(tmp_path: Path) -> None:
    from wqb_harness.core.sim_slot_semaphore import SimSlotSemaphore
    sem = SimSlotSemaphore(max_slots=2, token_dir=tmp_path / "slots")
    t1 = sem.acquire(timeout_s=1)
    t2 = sem.acquire(timeout_s=1)
    t3 = sem.acquire(timeout_s=0.2, poll_s=0.05)
    assert t1 and t2 and t3 is None
    sem.release(t1)
    sem.release(t2)

def test_operator_contracts_close_placeholder_and_keyword_gaps() -> None:
    # 注册表把 ts_backfill(x, lookback=d) 的 d 当默认值，导致漏参数拦不住；
    # 关键字取值（driver/std）也从不在签名里校验。这两个盲区由 contracts 补齐。
    from wqb_harness.core.expression_gate import check_expression
    cfg = CFG
    must_pass = [
        "rank(ts_backfill(close, 63))",
        "rank(ts_backfill(close, lookback=63))",
        "quantile(close, driver='gaussian')",
        "quantile(close, driver='cauchy')",   # KB 实测合法
        "quantile(close, driver='uniform')",  # KB 实测合法
        "winsorize(close, std=4)",
        "trade_when(rank(close), close, nan)",
    ]
    must_fail = [
        "rank(ts_backfill(close))",             # 缺窗口（注册表盲区）
        "quantile(close, driver='bogus')",     # 非法 driver
        "quantile(close, 'bogus')",            # 位置传参的非法 driver
        "winsorize(close, std=0)",              # std 越界
        "trade_when(rank(close), close)",       # 少一个参数
        "rankx(close)",                         # 幻觉算子
        "rank(ts_backfill(close, 63)",          # 括号不匹配
    ]
    for expr in must_pass:
        g = check_expression(expr, cfg=cfg, region="DEU", delay=1)
        assert g.ok, (expr, g.errors)
    for expr in must_fail:
        g = check_expression(expr, cfg=cfg, region="DEU", delay=1)
        assert not g.ok, expr

def test_verify_active_parse_alpha_detail() -> None:
    from wqb_harness.pipelines.verify_active import parse_alpha_detail, VerifyResult
    # ACTIVE + all checks pass -> verified
    s, scf, failed = parse_alpha_detail({
        "status": "ACTIVE",
        "is": {"checks": [
            {"name": "LOW_SHARPE", "result": "PASS"},
            {"name": "SELF_CORRELATION", "result": "PASS"},
        ]},
    })
    assert s == "ACTIVE" and not scf and not failed
    r = VerifyResult("X", platform_status=s, is_active=(s=="ACTIVE"),
                     self_corr_failed=scf, failed_checks=failed)
    assert r.verified
    # ACTIVE but SELF_CORRELATION FAIL -> NOT verified (forum: stays UNSUBMITTED)
    s, scf, failed = parse_alpha_detail({
        "status": "ACTIVE",
        "is": {"checks": [{"name": "SELF_CORRELATION", "result": "FAIL"}]},
    })
    assert s == "ACTIVE" and scf and "SELF_CORRELATION" in failed
    r = VerifyResult("X", platform_status=s, is_active=(s=="ACTIVE"),
                     self_corr_failed=scf, failed_checks=failed)
    assert not r.verified
    # UNSUBMITTED -> not active
    s, scf, failed = parse_alpha_detail({"status": "UNSUBMITTED", "checks": []})
    assert s == "UNSUBMITTED" and not scf


def test_cli_registers_verify_active() -> None:
    from wqb_harness.pipelines.harness_cli import _build_parser
    help_text = _build_parser(16).format_help()
    assert "verify-active" in help_text


def test_prodcorr_daemon_self_corr_pre_pruning() -> None:
    from wqb_harness.pipelines.prodcorr_daemon import should_prune_candidate
    pnl_fail = _pnl(seed=11)
    pnl_dup_fail = dict(pnl_fail)
    pnl_ortho = _pnl(seed=77)
    # 1. Near-duplicate of a known PC >= 0.70 failure must be pruned
    pruned, reason = should_prune_candidate(
        {"alpha_id": "CAND1", "sharpe": 1.85, "pnl": pnl_dup_fail},
        failed_pnls={"FAIL_A": pnl_fail},
        passed_info={},
        prune_corr_threshold=0.85,
    )
    assert pruned and "PC-FAIL" in reason
    # 2. Near-duplicate of a superior PC < 0.70 pass must be pruned
    pruned2, reason2 = should_prune_candidate(
        {"alpha_id": "CAND2", "sharpe": 1.80, "pnl": pnl_dup_fail},
        failed_pnls={},
        passed_info={"PASS_TOP": (2.20, pnl_fail)},
        prune_corr_threshold=0.85,
    )
    assert pruned2 and "superior PC-PASS" in reason2
    # 3. Orthogonal candidate must NOT be pruned
    pruned3, _ = should_prune_candidate(
        {"alpha_id": "CAND3", "sharpe": 1.90, "pnl": pnl_ortho},
        failed_pnls={"FAIL_A": pnl_fail},
        passed_info={"PASS_TOP": (2.20, pnl_fail)},
        prune_corr_threshold=0.85,
    )
    assert not pruned3
