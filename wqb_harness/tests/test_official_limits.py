"""T07 official threshold tests (offline)."""
from __future__ import annotations

from pathlib import Path

from wqb_harness.core.gates import passes_official_checks
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager


def _settings() -> SimSettings:
    return SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")


def test_passes_official_checks() -> None:
    ok, failed = passes_official_checks([
        {"name": "LOW_SHARPE", "result": "PASS"},
        {"name": "PROD_CORRELATION", "result": "PENDING"},
    ])
    assert ok and failed == []
    ok, failed = passes_official_checks([{"name": "HIGH_TURNOVER", "result": "FAIL"}])
    assert not ok and failed == ["HIGH_TURNOVER"]


def test_official_limits_upsert_and_fallback(tmp_path: Path) -> None:
    st = StorageManager(db_path=tmp_path / "state.db")
    assert st.get_official_limit("USA", 1, "TOP3000", "HIGH_TURNOVER", 0.40) == 0.40
    st.record_sim_result(
        SimResult(
            alpha_id="A1", expression="rank(x)", settings=_settings(), sharpe=1.5,
            checks=[{"name": "HIGH_TURNOVER", "result": "PASS", "limit": 0.7, "value": 0.3}],
        ),
        dataset_id="d",
    )
    assert st.get_official_limit("USA", 1, "TOP3000", "HIGH_TURNOVER", 0.40) == 0.7
    # idempotent upsert (latest limit wins)
    st.record_sim_result(
        SimResult(
            alpha_id="A2", expression="rank(y)", settings=_settings(), sharpe=1.5,
            checks=[{"name": "HIGH_TURNOVER", "result": "PASS", "limit": 0.65}],
        ),
        dataset_id="d",
    )
    assert st.get_official_limit("USA", 1, "TOP3000", "HIGH_TURNOVER", 0.40) == 0.65
