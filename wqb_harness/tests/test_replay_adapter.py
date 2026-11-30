"""T19 replay adapter tests (offline)."""
from __future__ import annotations

from pathlib import Path

from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.replay_adapter import ReplayWQBAdapter
from wqb_harness.core.storage import StorageManager


def test_replay_hit_and_reproducible_synthetic(tmp_path: Path) -> None:
    src = tmp_path / "wqb_state.db"
    st = StorageManager(db_path=src)
    s = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")
    st.record_sim_result(SimResult(alpha_id="REAL1", expression="rank(a)", settings=s, sharpe=2.0), dataset_id="d")
    a = ReplayWQBAdapter(src, config=load_settings())
    b = ReplayWQBAdapter(src, config=load_settings())
    r1 = a.submit_multi_simulation(["rank(a)"], s)
    r2 = b.submit_multi_simulation(["rank(a)"], s)
    assert r1[0].alpha_id == "REAL1" and r1[0].sharpe == 2.0
    # unknown expression -> deterministic synthetic
    u1 = a.submit_multi_simulation(["rank(unknown)"], s)
    u2 = b.submit_multi_simulation(["rank(unknown)"], s)
    assert u1[0].alpha_id == u2[0].alpha_id


def test_dry_run_adapter_reexport() -> None:
    from wqb_harness.core.dry_run_adapter import DryRunWQBAdapter
    assert DryRunWQBAdapter is not None
