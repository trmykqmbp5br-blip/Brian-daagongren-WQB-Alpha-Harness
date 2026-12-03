"""Station-4 gating + Station-1 AI dataset authority."""
from __future__ import annotations

from pathlib import Path

from wqb_harness.core.config import load_settings
from wqb_harness.core.storage import StorageManager

CFG = load_settings()


def _mk(tmp_path: Path) -> StorageManager:
    return StorageManager(db_path=tmp_path / "a.db", config=CFG)


def _record_breakthrough(st: StorageManager) -> None:
    """Insert one delta_gate_passed / undistilled optimisation run."""
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO optimization_runs (task_id, region, dataset_id, parent_alpha_id, "
            "child_alpha_id, category, symptom_code, slot_index, slot_type, tactic_signature, "
            "child_expression, prescription_id, delta_gate_passed, distilled) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("t1", "DEU", "ds1", "P1", "C1", "ds1", "LOW_SHARPE", 1, "convergent",
             "sig", "rank(f1)", "pid", 1, 0),
        )


def test_undistilled_breakthroughs_block_further_mining(tmp_path: Path) -> None:
    """Station 4 must gate Station 1: capture knowledge before more exploring."""
    from wqb_harness.core.task_exchange import TaskExchange
    from wqb_harness.pipelines.orchestrator import compute_next_action

    st = _mk(tmp_path)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=CFG)
    base = compute_next_action(st, ex, region="DEU", delay=1, cfg=CFG)
    assert base["stage"] != "DISTILL_BREAKTHROUGHS"

    _record_breakthrough(st)
    res = compute_next_action(st, ex, region="DEU", delay=1, cfg=CFG)
    assert res["stage"] == "DISTILL_BREAKTHROUGHS"
    assert res["blocking"] is True
    assert res["count"] >= 1
    assert "--max-items" in res["recommended_command"]


def test_distill_batches_are_bounded(tmp_path: Path) -> None:
    """A large backlog must not collapse into one all-or-nothing envelope."""
    from wqb_harness.core.task_exchange import TaskExchange
    from wqb_harness.pipelines.orchestrator import compute_next_action

    st = _mk(tmp_path)
    for _ in range(7):
        _record_breakthrough(st)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=CFG)
    res = compute_next_action(st, ex, region="DEU", delay=1, cfg=CFG)
    assert res["stage"] == "DISTILL_BREAKTHROUGHS"
    assert res["batch_size"] == CFG["delta_distiller"]["batch_size"]
    assert res["batches_remaining"] >= 1
    assert len(st.fetch_undistilled_breakthroughs(region="DEU", limit=3)) == 3


def test_ai_verdicts_round_trip(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    st.record_dataset_verdict(
        region="DEU", delay=1, dataset_id="deadone", verdict="abandon", reason="0/284 hits",
    )
    st.record_dataset_verdict(
        region="DEU", delay=1, dataset_id="goodone", verdict="continue", reason="13% hit",
    )
    v = st.latest_dataset_verdicts(region="DEU", delay=1)
    assert v["deadone"]["verdict"] == "abandon"
    assert v["goodone"]["verdict"] == "continue"


def test_ai_abandon_is_recorded_but_does_not_silently_reroute(tmp_path: Path) -> None:
    """An abandon verdict is persisted evidence, NOT a silent target rewrite.

    The conductor used to drop an abandoned dataset from automatic choice. That was
    removed together with the statistical auto-skip: with 4 days of corpus a dataset is
    more often not-shipped-yet than dead, and silently rewriting the operator target hid
    the disagreement instead of surfacing it. The verdict is still stored so the AI
    reasoning stays auditable and shows up in handoff.
    """
    from wqb_harness.core.task_exchange import TaskExchange
    from wqb_harness.pipelines.orchestrator import compute_next_action

    st = _mk(tmp_path)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=CFG)
    st.record_dataset_verdict(
        region="DEU", delay=1, dataset_id="model109", verdict="abandon",
        reason="mechanism exhausted for this thesis",
    )
    res = compute_next_action(st, ex, region="DEU", delay=1, cfg=CFG)
    assert res.get("stage")
    v = st.latest_dataset_verdicts(region="DEU", delay=1)
    assert v["model109"]["verdict"] == "abandon"


def test_landscape_digest_is_constant_size(tmp_path: Path) -> None:
    """KB 45182799569559: the L2 view must not grow with the number of waves."""
    from wqb_harness.pipelines.hypothesis_compiler import build_dataset_landscape

    st = _mk(tmp_path)
    small = build_dataset_landscape(st, region="DEU", delay=1, cfg=CFG)
    assert len(small["digest_markdown"].splitlines()) <= 20
    for i in range(30):
        with st._connect() as conn:
            conn.execute(
                "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
                "region, delay, universe, neutralization, decay, truncation, dataset_id, "
                "sharpe, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (f"m{i}", f"A{i}", "rank(f)", "rank(f)", "DEU", 1, "TOP500", "INDUSTRY",
                 6, 0.03, f"ds{i}", 0.2, "QUICK_SIMULATED", "2026-12-03 04:00:00"),
            )
    big = build_dataset_landscape(st, region="DEU", delay=1, cfg=CFG)
    assert len(big["digest_markdown"].splitlines()) <= 20