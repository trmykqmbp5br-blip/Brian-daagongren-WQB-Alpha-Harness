"""Step 4 acceptance: non-compensatory funnel + robustness audit."""
import json

import pytest

from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.quality_gate import end_gate, prodcorr, screen
from wqb_harness.robustness_audit import (
    audit,
    build_decay_batch,
    build_neighbor_grid,
    build_triple_batch,
    decay_variant_key,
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


def test_screen_channel_specific_failed_determination():
    """ATOM exempts IS_LADDER WARNING but LOW_2Y stays strict; PPA ignores RA SUBMISSION_LIMIT."""
    checks = [
        {"name": "IS_LADDER_SHARPE", "result": "WARNING"},
        {"name": "LOW_2Y_SHARPE", "result": "WARNING"},
    ]
    sim = SimResult(alpha_id="ATOM1", expression="rank(close)", settings=S,
                    pnl_series=_healthy_pnls(), checks=checks)
    ra = screen([sim], channel="RA")
    atom = screen([sim], channel="ATOM")
    assert "IS_LADDER_SHARPE" in ra["evidence_rows"][0]["failed_checks"]
    assert "IS_LADDER_SHARPE" not in atom["evidence_rows"][0]["failed_checks"]
    assert "IS_LADDER_SHARPE" in atom["evidence_rows"][0]["diagnostic_checks"]
    # LOW_2Y_SHARPE is strict on ATOM -> both channels still reject.
    assert "LOW_2Y_SHARPE" in atom["evidence_rows"][0]["failed_checks"]
    assert ra["verdict"] == atom["verdict"] == "REJECT"

    ppa_checks = [{"name": "SUBMISSION_LIMIT", "result": "WARNING"}]
    ppa_sim = SimResult(alpha_id="PPA1", expression="rank(close)", settings=S,
                        pnl_series=_healthy_pnls(), checks=ppa_checks,
                        # §2.1: a PPA verdict needs the platform eligibility fact.
                        classifications=[{"group": "POWER_POOL",
                                          "value": "POWER_POOL_ELIGIBLE"}])
    ra_ppa = screen([ppa_sim], channel="RA")
    ppa = screen([ppa_sim], channel="PPA")
    assert "SUBMISSION_LIMIT" in ra_ppa["evidence_rows"][0]["failed_checks"]
    assert ppa["evidence_rows"][0]["fail_count"] == 0
    assert ppa["verdict"] == "PASS"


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


def test_prodcorr_none_is_unknown_without_tier():
    """prod_corr=None stays UNKNOWN and never raises / fabricates a tier."""
    sim = SimResult(alpha_id="X", expression="rank(close)", settings=S)
    out = prodcorr(sim, prod_corr=None)
    assert out["verdict"] == "UNKNOWN"
    assert "pc_tier" not in out
    assert "pc_action" not in out


@pytest.mark.parametrize("pc,verdict,tier,action", [
    (0.62, "PASS", "PASS", "PROCEED_SUBMIT_PIPELINE"),
    (0.73, "REJECT", "NEAR_LINE_MICRO", "MICRO_DECORR_OR_1_CLUSTER_BACKUP"),
    (0.77, "REJECT", "MID_CROWDED", "SWAP_FIELD_AND_STRUCTURE_OR_1_BACKUP"),
    (0.82, "REJECT", "HIGH_CROWDED", "KILL_CLUSTER_SWAP_FIELD_OR_DATASET"),
    (0.88, "REJECT", "SATURATED_DEAD", "ABANDON_FIELD_SWITCH_DATASET_OR_REGION"),
])
def test_prodcorr_tier_routing(pc, verdict, tier, action):
    """Five deterministic PC tiers; verdict is strictly < 0.70 regardless of tier."""
    sim = SimResult(alpha_id="X", expression="rank(close)", settings=S)
    out = prodcorr(sim, prod_corr=pc)
    assert out["verdict"] == verdict
    assert out["pc_tier"] == tier
    assert out["pc_action"] == action
    assert out["prod_corr"] == pc


def test_end_gate_marks_signal_expired_2y():
    """Full Sharpe 3.0 vs recent 2Y 0.9 (>2x) must flag the mechanism as expired."""
    sim = SimResult(
        alpha_id="EXPIRED", expression="rank(close)", settings=S,
        sharpe=3.0,
        yearly_stats=[{"year": 2023, "sharpe": 0.9}, {"year": 2024, "sharpe": 0.9}],
    )
    out = end_gate(sim)
    assert out["diagnostics"].get("signal_expired_2y") is True
    assert any("SIGNAL_EXPIRED_2Y" in w for w in out["diagnostics"].get("warnings", []))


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


def test_neighbor_grid_preserves_field_digits_and_minus_one():
    """Regression: window +/-1 must not corrupt model110 or the -1 sentinel."""
    expr = "trade_when(ts_delta(close, 1) > 0, group_rank(model110, industry), -1)"
    variants = build_neighbor_grid(expr)
    assert variants  # window 1 detected
    for v in variants:
        assert "model110" in v, v          # field-name digits intact
        assert v.endswith(", -1)"), v       # keep-position sentinel intact
        assert "model120" not in v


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


def test_decay_batch_keys_are_unique(tmp_path):
    """Regression: the 4 decay cliff points get distinct Sharpe/evidence keys."""
    expr = "rank(close)"
    batch = build_decay_batch(expr)
    keys = [d["key"] for d in batch]
    assert len(set(keys)) == 4
    for d in (0, 3, 9, 20):
        assert decay_variant_key(expr, d) in keys
    # Audit records each decay point independently in evidence_rows.
    camp = tmp_path / "camp"
    camp.mkdir()
    result = audit("A2", expr, campaign_dir=camp, orig_sharpe=1.5)
    decay_rows = [
        r for r in json.loads((camp / "audits" / "robust_A2.json").read_text(encoding="utf-8"))["evidence_rows"]
        if "[decay=" in r["variant"]
    ]
    assert len(decay_rows) == 4
    assert len({r["variant"] for r in decay_rows}) == 4


def test_missing_data_never_passes():
    """Regression: screen/end_gate return UNKNOWN (not PASS) when evidence is missing."""
    # screen: missing pnl+checks, no rejection -> UNKNOWN
    incomplete = SimResult(alpha_id="M", expression="rank(close)", settings=S)
    sres = screen([incomplete])
    assert sres["verdict"] == "UNKNOWN" and sres["missing_count"] >= 1
    # end_gate: missing yearly_stats -> UNKNOWN
    eres = end_gate(incomplete)
    assert eres["verdict"] == "UNKNOWN" and eres["missing_count"] >= 1
