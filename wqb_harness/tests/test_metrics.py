"""T14 metrics aggregation tests (offline)."""
from __future__ import annotations

from pathlib import Path

from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.harness_cli import main as cli_main
from wqb_harness.pipelines.metrics import by_dataset, by_tier, daily_funnel, roi_per_100_sims


def _seed(tmp_path: Path) -> StorageManager:
    st = StorageManager(db_path=tmp_path / "state.db")
    s = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")
    for i, (aid, status) in enumerate([("A", "PROMISING"), ("B", "APPROVED"), ("C", "SIMULATED")]):
        st.record_sim_result(SimResult(alpha_id=aid, expression="rank(f%d)" % i, settings=s, sharpe=1.2), dataset_id="d%d" % (i % 2))
        st.update_alpha_audit_result(alpha_id=aid, status=status)
    st.update_alpha_score("B", type("R", (), {"delta_sharpe": 0.5, "score": 0.5, "max_corr": 0.0, "version": "v1"})())
    return st


def test_daily_funnel_and_roi(tmp_path: Path) -> None:
    st = _seed(tmp_path)
    rows = daily_funnel(st, days=30)
    assert rows and rows[0]["sims"] == 3
    assert rows[0]["promising"] >= 1
    roi = roi_per_100_sims(st, 30)
    assert roi and roi[0]["roi_per_100"] > 0


def test_by_dataset_and_tier(tmp_path: Path) -> None:
    st = _seed(tmp_path)
    ds = by_dataset(st, 30)
    assert len(ds) == 2
    tiers = by_tier(st, 30)
    assert tiers and tiers[0]["sims"] == 3


def test_metrics_cli(tmp_path: Path) -> None:
    db = tmp_path / "dry.db"
    code = cli_main(["metrics", "--dry-run", "--db-path", str(db), "--days", "7", "--json"])
    assert code == 0
