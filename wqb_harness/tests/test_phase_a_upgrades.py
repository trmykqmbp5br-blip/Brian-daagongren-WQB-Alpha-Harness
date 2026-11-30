"""Unit tests for Phase A upgrades: dynamic official operator signatures, official settings,
in-flight simulation crash recovery, optimization guard, portfolio Compare, and anti-false-positive blockers."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core.ast_corrector import (
    estimate_operator_count,
    extract_temporal_windows,
    load_operator_signatures,
    repair_and_validate,
)
from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.gates import evaluate_complexity_and_recent_decay
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.local_corr import compute_portfolio_marginal_sharpe
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.official_settings import (
    OfficialSettingsError,
    filter_legal_neutralizations,
    validate_settings,
)
from wqb_harness.core.optimization_guard import (
    check_candidate_optimization_guard,
    extract_negative_signal_flips,
    is_pure_parameter_finetune,
)
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange
from wqb_harness.core.wqb_adapter import WQBAdapter
from wqb_harness.pipelines.delta_distiller import DeltaDistillerPipeline


def test_dynamic_official_operator_signatures_and_temporal_windows() -> None:
    reg_path = DEFAULT_DATA_DIR / "operators_registry.json"
    sigs = load_operator_signatures(reg_path)
    assert len(sigs) >= 80
    assert sigs["ts_mean"].min_args == 2
    assert sigs["max"].variadic is True
    assert "std" in sigs["winsorize"].optional_keywords

    # Missing required window arg -> rejected
    bad_arity = repair_and_validate("ts_mean(close)", operators_registry_path=reg_path)
    assert bad_arity.valid is False
    assert any("requires at least 2" in e for e in bad_arity.errors)

    # Hallucinated keyword arg -> rejected
    bad_kw = repair_and_validate("winsorize(close, bogus_kw=3)", operators_registry_path=reg_path)
    assert bad_kw.valid is False
    assert any("invalid keyword" in e for e in bad_kw.errors)

    # Scalar constant `+ 7` must NOT be mistaken for a temporal lookback window
    wins = extract_temporal_windows("ts_mean(close, 21) + 7", operators_registry_path=reg_path)
    assert wins == [21]
    assert estimate_operator_count("rank(ts_mean(close, 21) + 7)") == 3


def test_official_settings_validation_and_neutralization_filter() -> None:
    snap = DEFAULT_DATA_DIR / "sim_options_snapshot.json"
    if not snap.is_file():
        pytest.skip("sim_options_snapshot.json not present")

    filtered = filter_legal_neutralizations(
        ["SUBINDUSTRY", "CROWDING", "NON_EXISTENT_NEUT"],
        snap,
        region="USA",
        delay=1,
        universe="TOP3000",
    )
    assert "SUBINDUSTRY" in filtered
    assert "NON_EXISTENT_NEUT" not in filtered

    s = SimSettings(region="USA", delay=1, universe="TOP3000", neutralization="SUBINDUSTRY")
    validated = validate_settings(s.to_wqb_payload(), snap)
    assert validated["neutralization"] == "SUBINDUSTRY"

    bad = SimSettings(region="USA", delay=1, universe="TOP3000", neutralization="FAKE_AXIS")
    with pytest.raises(OfficialSettingsError):
        validate_settings(bad.to_wqb_payload(), snap)


def test_inflight_batch_crash_recovery_avoids_duplicate_post(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "state.db")

    class _FakeResp:
        def __init__(self, status_code: int, body: dict[str, Any], headers: dict[str, str] | None = None):
            self.status_code = status_code
            self._body = body
            self.headers = headers or {}
            self.text = "ok"

        def json(self) -> dict[str, Any]:
            return self._body

        def raise_for_status(self) -> None:
            return None

    class _FakeSession:
        def __init__(self) -> None:
            self.post_calls = 0
            self.get_calls = 0

        def post(self, url: str, json: Any = None, **kwargs: Any) -> _FakeResp:
            self.post_calls += 1
            return _FakeResp(201, {}, headers={"Location": "https://api.worldquantbrain.com/simulations/PARENT123"})

        def get(self, url: str, **kwargs: Any) -> _FakeResp:
            self.get_calls += 1
            if "PARENT123" in url:
                return _FakeResp(200, {"children": ["C1", "C2", "C3", "C4"]})
            if "/simulations/C" in url:
                cid = url.rsplit("/", 1)[-1]
                return _FakeResp(200, {"alpha": f"ALP_{cid}"})
            if "/recordsets/pnl" in url:
                return _FakeResp(200, {"2024-01-01": 0.0, "2024-01-02": 1.0})
            if "/recordsets/yearly-stats" in url:
                return _FakeResp(200, {"records": [[2024, 1.5]], "schema": {"properties": [{"name": "year"}, {"name": "sharpe"}]}})
            return _FakeResp(200, {"id": "ALP_X", "is": {"sharpe": 1.4, "fitness": 1.0, "turnover": 0.15, "margin": 0.0015, "checks": []}})

    sess = _FakeSession()
    adapter = WQBAdapter(data_dir=tmp_path, session=sess, storage=storage)
    adapter._ace_lib = None  # Use direct REST path to test raw POST/GET behavior

    exprs = ["rank(a)", "rank(b)", "rank(c)", "rank(d)"]
    settings = SimSettings(region="USA", delay=1, universe="TOP3000", neutralization="SUBINDUSTRY")

    # Pre-seed an IN_FLIGHT record simulating a prior crash right after POST returned Location
    import hashlib, json as _json, re as _re
    ident = _json.dumps(
        {"expressions": [_re.sub(r"\s+", "", e) for e in exprs], "settings": settings.to_wqb_payload()},
        sort_keys=True,
        ensure_ascii=False,
    )
    bhash = hashlib.sha256(ident.encode("utf-8")).hexdigest()
    storage.save_inflight_batch(
        batch_hash=bhash,
        location_url="https://api.worldquantbrain.com/simulations/PARENT123",
        expressions=exprs,
        settings_payload=settings.to_wqb_payload(),
    )

    results = adapter.submit_multi_simulation(exprs, settings)
    assert len(results) == 4
    # Crucial: zero POST calls because IN_FLIGHT Location URL was recovered via GET!
    assert sess.post_calls == 0
    assert storage.get_inflight_batch(bhash)["status"] == "COMPLETED"


def test_optimization_guard_stage_a_atom_lock_and_negative_flip() -> None:
    # Pure window tweak on weak parent (Sharpe 1.10 < 1.40) -> blocked in Stage A
    assert is_pure_parameter_finetune("ts_rank(rev / assets, 20)", "ts_rank(rev / assets, 60)") is True
    ok, errs, _ = check_candidate_optimization_guard(
        parent_expr="ts_rank(rev / assets, 20)",
        child_expr="ts_rank(rev / assets, 60)",
        parent_sharpe=1.10,
        parent_fitness=0.70,
        allowed_dataset_fields={"rev", "assets"},
    )
    assert ok is False
    assert any("Stage A forbids pure parameter fine-tuning" in e for e in errs)

    # Structural upgrade with cross-dataset field when ATOM lock is active -> blocked
    ok_atom, errs_atom, _ = check_candidate_optimization_guard(
        parent_expr="ts_rank(rev / assets, 20)",
        child_expr="winsorize(ts_rank(rev / assets, 20) + est_eps, std=3)",
        parent_sharpe=1.10,
        parent_fitness=0.70,
        allowed_dataset_fields={"rev", "assets"},
        atom_single_dataset_lock=True,
    )
    assert ok_atom is False
    assert any("ATOM single-dataset lock" in e for e in errs_atom)

    # Strong negative signal -> flipped automatically
    neg_sim = SimResult(
        alpha_id="NEG01",
        expression="ts_delta(rev, 5)",
        settings=SimSettings(),
        sharpe=-1.45,
        fitness=-0.75,
        checks=[{"name": "LOW_SHARPE", "result": "FAIL"}],
    )
    flips = extract_negative_signal_flips([neg_sim])
    assert len(flips) == 1
    assert flips[0]["flipped_expression"] == "reverse(ts_delta(rev, 5))"


def test_portfolio_marginal_sharpe_and_2y_decay_and_anti_false_positive_blocker(tmp_path: Path) -> None:
    os_pnls = {
        "OS1": {f"2024-01-{d:02d}": float(d * 1.0 + (d % 2) * 0.2) for d in range(1, 25)},
        "OS2": {f"2024-01-{d:02d}": float(d * 0.8 - (d % 3) * 0.1) for d in range(1, 25)},
    }
    # Complementary upward candidate PnL
    cand_pnl = {f"2024-01-{d:02d}": float(d * 1.5 + (d % 3) * 0.15) for d in range(1, 25)}
    cmp_res = compute_portfolio_marginal_sharpe(cand_pnl, os_pnls)
    assert cmp_res["os_count"] == 2
    assert cmp_res["delta_portfolio_sharpe"] is not None

    diag = evaluate_complexity_and_recent_decay(
        "ts_mean(close, 17)",
        yearly_stats=[{"year": 2022, "sharpe": 1.8}, {"year": 2023, "sharpe": -0.2}],
        turnover=0.28,
        overall_sharpe=1.3,
    )
    assert diag["recent_2y_decay"] is True
    assert any("17" in w for w in diag["warnings"])
    assert any("20%-40%" in w for w in diag["warnings"])

    # Anti-false-positive blocker: weak parent (<1.0) ignored, and single parent not promoted when min_distinct_parents=2
    storage = StorageManager(db_path=tmp_path / "state.db")
    kb = KBStore(kb_dir=tmp_path / "kb")
    distiller = DeltaDistillerPipeline(storage, kb, TaskExchange(tasks_dir=tmp_path / "tasks"))

    weak_parent_run = {
        "region": "USA",
        "category": "fundamental",
        "dataset_id": "fundamental6",
        "parent_alpha_id": "WEAK1",
        "child_alpha_id": "C1",
        "symptom_code": "LOW_MARGIN",
        "tactic_signature": "good_op_on_bad_parent",
        "parent_sharpe": 0.82,  # < 1.0 -> must NOT increment blocker streak
        "child_sharpe": 0.80,
        "parent_margin_bps": 8.0,
        "child_margin_bps": 7.8,
        "parent_fail_ra_count": 1,
        "child_fail_ra_count": 1,
        "parent_self_corr": 0.1,
        "child_self_corr": 0.1,
    }
    for _ in range(6):
        _, _, prom = distiller.evaluate_and_track_streak(weak_parent_run)
        assert prom is None
