"""Step 4 acceptance: non-compensatory funnel + robustness audit."""
import json

from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.quality_gate import end_gate, prodcorr, screen
from wqb_harness.robustness_audit import (
    audit,
    build_decay_batch,
    build_neighbor_grid,
    build_triple_batch,
)

S = SimSettings(region="USA")


def _flatline_pnls():
    """'厂'-shape: one active day then 205 consecutive zero-return days."""
    from datetime import date, timedelta

    start = date(2020, 1, 1)
    pnl = {start.isoformat(): 100.0, (start + timedelta(days=1)).isoformat(): 101.0}
    for i in range(2, 207):
        pnl[(start + timedelta(days=i)).isoformat()] = 101.0
    return pnl


def _healthy_pnls():
    from datetime import date, timedelta

    start = date(2020, 1, 1)
    return {(start + timedelta(days=i)).isoformat(): float(100 + i) for i in range(60)}


def test_screen_blocks_flatline_pnl():
    """① '厂'-shape curve is 100% rejected with evidence_rows + missing_count."""
    bad = SimResult(
        alpha_id="FLAT", expression="rank(close)", settings=S,
        pnl_series=_flatline_pnls(), checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
    )
    good = SimResult(
        alpha_id="HEALTHY", expression="rank(volume)", settings=S,
        pnl_series=_healthy_pnls(), checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
    )
    result = screen([bad, good])
    assert result["verdict"] == "REJECT"
    assert "FLAT" in [r["alpha_id"] for r in result["rejected"]]
    assert "HEALTHY" in result["kept"]
    assert len(result["evidence_rows"]) == 2
    assert "missing_count" in result


def test_end_gate_closes_low_recent_sharpe():
    """② Recent-2Y Sharpe ~0 closes the alpha before spending PC."""
    sim = SimResult(
        alpha_id="LOW2Y", expression="rank(close)", settings=S,
        sharpe=1.2,
        yearly_stats=[{"year": 2023, "sharpe": -0.1}, {"year": 2024, "sharpe": 0.2}],
    )
    result = end_gate(sim)
    assert result["verdict"] == "CLOSE"
    assert result["recent_2y_decay"] is True
    assert result["evidence_rows"] and "missing_count" in result


def test_prodcorr_unknown_when_missing():
    """Empty ProdCorr -> UNKNOWN, never a pass."""
    sim = SimResult(alpha_id="X", expression="rank(close)", settings=S)
    assert prodcorr(sim)["verdict"] == "UNKNOWN"
    assert prodcorr(sim, prod_corr=0.5)["verdict"] == "PASS"


def test_neighbor_grid_and_triple():
    """③ A window-20 expression yields 19/21 neighbor variants; triple has 3 legs."""
    expr = "group_rank(ts_delta(close, 20), industry)"
    neighbors = build_neighbor_grid(expr)
    assert "group_rank(ts_delta(close, 19), industry)" in neighbors
    assert "group_rank(ts_delta(close, 21), industry)" in neighbors
    assert all("20" not in n for n in neighbors)
    assert [d["settings"]["decay"] for d in build_decay_batch(expr)] == [0, 3, 9, 20]
    triple = build_triple_batch(expr)
    assert len(triple) == 3
    assert any(t.startswith("winsorize(") for t in triple)
    assert all("0.5*" not in t and "0.5 *" not in t for t in triple)


def test_audit_persists_evidence(tmp_path):
    """④ Audit output carries evidence_rows/missing_count and lands on disk."""
    camp = tmp_path / "camp"
    camp.mkdir()
    expr = "group_rank(ts_delta(close, 20), industry)"
    result = audit("A1", expr, campaign_dir=camp, orig_sharpe=1.5)
    assert result["verdict"] == "UNKNOWN"  # no measured variants
    assert result["missing_count"] > 0
    payload = json.loads((camp / "audits" / "robust_A1.json").read_text(encoding="utf-8"))
    assert payload["evidence_rows"] and payload["missing_count"] == result["missing_count"]
