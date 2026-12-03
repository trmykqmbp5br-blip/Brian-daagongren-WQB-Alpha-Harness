"""Targeted regressions for concurrency + threshold bugfix (2026-12-03 audit).

Locks the five fixes from Wqb Harness Concurrency And Threshold Bugfix.md:
recoverable structural symptoms, tri-state CLI PPA, success->pool sync,
critical header collapse to floor, GLB slot cap.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from wqb_harness.core.config import load_settings
from wqb_harness.core.concurrency import DynamicConcurrencyController, controller_from_cfg
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines import harness_cli, quick_promoter as qp
from wqb_harness.pipelines import wave_executor as we
from wqb_harness.tests.test_payout_workflow import CFG, _seed_fields

CFG = load_settings()


# ---------------------------------------------------------------------------
# 1. Recoverable structural symptoms actually pass promotion translation.
# ---------------------------------------------------------------------------
def test_recoverable_structural_failures_are_allowed() -> None:
    base = dict(
        expr="rank(f1) + rank(f2) + rank(f3) + rank(f4)",
        cand_delay=1, sharpe=1.35, fitness=0.85, margin_bps=18.0,
        fail_cnt=1, allow_ppa=False, is_single_dataset=False,
        min_margin=15.0, qcfg=CFG.get("quick_mode") or {},
    )
    for symptom in ("HIGH_TURNOVER", "LOW_SUB_UNIVERSE_SHARPE", "LOW_ROBUST_UNIVERSE_SHARPE"):
        ok, reason = qp.translate_quick_to_full_readiness(
            **base, checks_raw=[{"name": symptom, "result": "FAIL"}],
        )
        assert ok is True, (symptom, reason)
        assert reason == "ra_recoverable"

    # Hard vetoes still hard.
    for symptom in ("CONCENTRATED_WEIGHT", "UNITS", "LOW_TURNOVER"):
        ok, reason = qp.translate_quick_to_full_readiness(
            **base, checks_raw=[{"name": symptom, "result": "FAIL"}],
        )
        assert ok is False, (symptom, reason)
        assert reason == "hard_structural_fail"


# ---------------------------------------------------------------------------
# 2. CLI promote-quick honours config default unless explicitly overridden.
# ---------------------------------------------------------------------------
def _seed_candidate(tmp_path: Path) -> Path:
    st = StorageManager(db_path=tmp_path / "p.db", config=CFG)
    _seed_fields(st, [("f1", "MATRIX", "ds1")])
    settings = SimSettings(region="DEU", delay=1, universe="TOP500",
                           neutralization="INDUSTRY", decay=4, truncation=0.03,
                           simulation_mode="QUICK")
    st.record_sim_result(
        SimResult(alpha_id="C1", expression="rank(f1)", settings=settings,
                  sharpe=1.35, fitness=0.85, margin_bps=25.0,
                  checks=[{"name": "LOW_SHARPE", "result": "PASS"}]),
        dataset_id="ds1", status="QUICK_CANDIDATE", tier=1,
    )
    return tmp_path / "p.db"


def _run_cli(db: Path, out: Path, *extra: str) -> dict:
    rc = harness_cli.main([
        "promote-quick", "--dry-run", "--db-path", str(db),
        "--region", "DEU", "--delay", "1", "--out", str(out), *extra,
    ])
    assert rc == 0
    return json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}


def test_cli_promote_quick_tristate_allow_ppa(tmp_path: Path, monkeypatch) -> None:
    """The CLI must pass None (config default) / True / False, never force False."""
    from wqb_harness.pipelines import quick_promoter as qp_mod

    seen: list[object] = []

    def _fake_promote(storage, **kwargs) -> dict:
        seen.append(kwargs.get("allow_ppa", "__absent__"))
        out = Path(kwargs["out_path"])
        out.write_text("[]", encoding="utf-8")
        return {"summary": {"tier": "FAKE"}}

    monkeypatch.setattr(qp_mod, "promote_quick_to_file", _fake_promote)
    db = tmp_path / "p.db"

    # 1. no flag -> None (so quick_promoter falls back to promote_allow_ppa_default)
    _run_cli(db, tmp_path / "o1.json")
    # 2. explicit enable -> True
    _run_cli(db, tmp_path / "o2.json", "--allow-ppa")
    # 3. explicit disable -> False
    _run_cli(db, tmp_path / "o3.json", "--no-allow-ppa")

    assert seen == [None, True, False], seen

    # And the promoter really honours the config default when it receives None.
    st = StorageManager(db_path=db, config=CFG)
    cfg = copy.deepcopy(CFG)
    cfg["quick_mode"]["promote_allow_ppa_default"] = True
    _seed_candidate(tmp_path)
    res = qp_mod.promote_quick_candidates(
        st, region="DEU", delay=1, allow_ppa=None, cfg=cfg,
    )
    assert res["summary"]["tier"] == "PPA_RELAXED"
    res_no = qp_mod.promote_quick_candidates(
        st, region="DEU", delay=1, allow_ppa=False, cfg=cfg,
    )
    assert res_no["summary"]["tier"] == "RA_STRICT"
# ---------------------------------------------------------------------------
# 3. record_success() syncs the pool limit immediately.
# ---------------------------------------------------------------------------
def test_success_syncs_pool_limit(tmp_path: Path) -> None:
    from wqb_harness.core.dry_run_adapter import DryRunWQBAdapter

    adapter = DryRunWQBAdapter(data_dir=tmp_path, config=CFG)
    assert adapter.sim_pool.limit == 3
    for _ in range(5):
        adapter.concurrency.record_success()
        adapter._sync_pool_limit()
    assert adapter.sim_pool.limit == 4


# ---------------------------------------------------------------------------
# 4. critical header remaining collapses to the floor.
# ---------------------------------------------------------------------------
def test_critical_header_collapses_to_floor() -> None:
    c = DynamicConcurrencyController(success_to_promote=1)
    for _ in range(5):
        c.record_success()
    assert c.get_current_concurrent() == 8
    c.update_from_response_header(10)
    assert c.get_current_concurrent() == 1


# ---------------------------------------------------------------------------
# 5. GLB waves cap concurrency to glb_max_concurrent even with --slots 8.
# ---------------------------------------------------------------------------
def test_glb_wave_caps_slots_to_four(tmp_path: Path, monkeypatch) -> None:
    from wqb_harness.core.models import SimResult

    batches = []
    for b in range(8):
        batches.append({
            "dataset_id": "ds",
            "settings": {"region": "GLB", "delay": 1, "universe": "TOP500",
                         "neutralization": "INDUSTRY", "decay": 3, "truncation": 0.03},
            "expressions": [f"rank(f{b}_{i})" for i in range(4)],
        })
    wave = tmp_path / "glb.json"
    wave.write_text(json.dumps(batches), encoding="utf-8")
    st = StorageManager(db_path=tmp_path / "g.db", config=CFG)
    _seed_fields(st, [(f"f{b}_{i}", "MATRIX", "ds") for b in range(8) for i in range(4)])

    class _Adapter:
        def __init__(self) -> None:
            from wqb_harness.core.concurrency import controller_from_cfg

            self.concurrency = controller_from_cfg(CFG, region="GLB")
            self.sim_pool = type("P", (), {"_cond": __import__("threading").Condition(),
                                            "_limit": 4, "_min": 1})()

        def _sync_pool_limit(self) -> None:
            pass

        def submit_multi_simulation(self, exprs, settings, **kwargs):
            return [SimResult(alpha_id=f"g{i}", expression=e, settings=settings,
                              sharpe=1.9, fitness=1.3, margin_bps=25.0,
                              checks=[{"name": "LOW_SHARPE", "result": "PASS"}])
                    for i, e in enumerate(exprs)]

    monkeypatch.setattr(we, "make_storage_and_adapter",
                        lambda cfg, dry_run, db_path=None: (st, _Adapter()))
    monkeypatch.setattr(we, "load_wave_batches", lambda paths, **kw: batches)

    summary = we.run_waves_parallel([wave], slots=8, dry_run=False,
                                    db_path=tmp_path / "g.db", config=CFG)
    assert summary["slots"] == 4


# ---------------------------------------------------------------------------
# 6. Lock order: sim_pool acquired BEFORE the cross-process global semaphore.
# ---------------------------------------------------------------------------
def test_sim_pool_acquired_before_global_slot(tmp_path: Path, monkeypatch) -> None:
    """An idle thread waiting on sim_pool must not hold a global file slot."""
    from wqb_harness.core.models import SimResult

    order: list[str] = []

    class _Pool:
        def __enter__(self):
            order.append("sim_pool")
            return self

        def __exit__(self, *_exc):
            return None

    class _Adapter:
        sim_pool = _Pool()

        def submit_multi_simulation(self, exprs, settings, **kwargs):
            return [SimResult(alpha_id=f"a{i}", expression=e, settings=settings,
                              sharpe=1.9, fitness=1.3, margin_bps=25.0,
                              checks=[{"name": "LOW_SHARPE", "result": "PASS"}])
                    for i, e in enumerate(exprs)]

    class _Sem:
        max_slots = 1

        def acquire(self, **kwargs):
            order.append("global_sem")
            return tmp_path / "slot.token"

        def release(self, token):
            pass

        def _live_tokens(self):
            return []

    st = StorageManager(db_path=tmp_path / "lock.db", config=CFG)
    _seed_fields(st, [("f1", "MATRIX", "ds"), ("f2", "MATRIX", "ds")])
    batches = [{
        "dataset_id": "ds",
        "settings": {"region": "DEU", "delay": 1, "universe": "TOP500",
                     "neutralization": "INDUSTRY", "decay": 3, "truncation": 0.03,
                     "simulation_mode": "QUICK"},
        "expressions": ["rank(f1)", "rank(f2)"],
    }]
    monkeypatch.setattr(we, "make_storage_and_adapter",
                        lambda cfg, dry_run, db_path=None: (st, _Adapter()))
    monkeypatch.setattr(we, "SimSlotSemaphore", lambda *a, **kw: _Sem())

    res = we.run_wave_batches(batches, dry_run=False, db_path=tmp_path / "lock.db",
                              config=CFG, global_slots=1)
    assert order[:2] == ["sim_pool", "global_sem"], order


# ---------------------------------------------------------------------------
# 7. Signal handlers installed on the main thread, not swallowed in workers.
# ---------------------------------------------------------------------------
def test_signal_handlers_installed_on_main_thread() -> None:
    we._SIGNAL_HANDLERS_INSTALLED = False
    we._install_signal_handlers()
    assert we._SIGNAL_HANDLERS_INSTALLED is True
    # Installing from a worker thread is a silent no-op (no exception, no flag change).
    import threading

    called: list[bool] = []
    t = threading.Thread(target=lambda: called.append(we._install_signal_handlers()))
    t.start()
    t.join()
    assert called == [None]
