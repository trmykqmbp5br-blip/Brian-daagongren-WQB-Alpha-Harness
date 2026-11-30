"""T16 diversification radar tests (offline)."""
from __future__ import annotations

from pathlib import Path

from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.diversification_radar import DiversificationRadar


def test_radar_prefers_underrepresented_dataset(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "state.db")
    cfg = load_settings()
    cfg["radar"]["candidate_targets"] = ["USA/1/TOP3000/A", "USA/1/TOP3000/B"]
    s = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")
    for i in range(5):
        aid = "OS%d" % i
        st.upsert_os_alpha_pnl(alpha_id=aid, region="USA", universe="TOP3000", delay=1,
                              expression="rank(x)", submitted_at="2025-01-01",
                              pnl_series={"2025-01-01": 100.0})
        st.record_sim_result(SimResult(alpha_id=aid, expression="rank(x)", settings=s), dataset_id="A")
    radar = DiversificationRadar(st, cfg)
    targets = radar.next_targets(2)
    assert targets[0] == "USA/1/TOP3000/B"
