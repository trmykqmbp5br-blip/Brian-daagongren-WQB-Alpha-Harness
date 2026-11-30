"""T18 adaptive allocator tests (offline)."""
from __future__ import annotations

import random
from pathlib import Path

from wqb_harness.core.config import load_settings
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.allocator import Allocator


def test_thompson_prefers_high_success_arm(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "state.db")
    cfg = load_settings()
    cfg["allocator"]["explore_ratio"] = 0.0
    alloc = Allocator(st, cfg, rng=random.Random(42))
    arms = ["USA/1/TOP3000/A", "USA/1/TOP3000/B"]
    from wqb_harness.core.models import SimResult, SimSettings
    s = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")
    for i in range(40):
        aid = "A%d" % i
        st.record_sim_result(SimResult(alpha_id=aid, expression="rank(a%d)" % i, settings=s, sharpe=1.5), dataset_id="A")
        st.update_alpha_score(aid, type("R", (), {"delta_sharpe": 1.0, "score": 1.0, "max_corr": 0.0, "version": "v1"})())
    picks = [alloc.choose(arms) for _ in range(50)]
    assert picks.count("USA/1/TOP3000/A") > 30


def test_explore_ratio(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "state.db")
    cfg = load_settings()
    cfg["allocator"]["explore_ratio"] = 1.0
    alloc = Allocator(st, cfg, rng=random.Random(7))
    assert alloc.choose(["USA/1/TOP3000/A"]) == "USA/1/TOP3000/A"
