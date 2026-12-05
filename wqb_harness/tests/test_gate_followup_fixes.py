"""68ee2fa follow-up: gate fallback/limit enforcement + income proxy gate."""
from __future__ import annotations

import json

from wqb_harness.cli import main
from wqb_harness.core.gates import evaluate_income_quality
from wqb_harness.core.models import SimResult, SimSettings


def _campaign(tmp_path, *, alpha_id="A1", pnl=False):
    camp = tmp_path / "c"
    (camp / "batches").mkdir(parents=True)
    (camp / "audits").mkdir()
    rec = {
        "alpha_id": alpha_id,
        "expression": "rank(close)",
        "settings": {"region": "USA", "universe": "TOP3000", "delay": 1},
        "sharpe": 1.5,
        "fitness": 1.0,
        "turnover": 0.15,
        "margin_bps": 12.0,
        "returns": 0.09,
        "drawdown": 0.05,
    }
    if pnl:
        rec["pnl_series"] = {"2024-01-01": 0.0, "2024-01-02": 1.0}
    (camp / "batches" / "batch_001_results.json").write_text(
        json.dumps({"results": [rec]}), encoding="utf-8"
    )
    return camp


def test_selfcorr_alpha_id_only_resolves_batch_and_returns_2_when_missing(tmp_path, capsys):
    # Fix 1a: no --input + no --live must look up the batch SimResult.
    camp = _campaign(tmp_path, alpha_id="A1")
    rc = main(["gate", "selfcorr", "--alpha-id", "A1", "--campaign", str(camp)])
    capsys.readouterr()
    # A sim with no PnL series yields UNKNOWN from qg.selfcorr -> CLI exit 1,
    # crucially NOT an IndexError/uncaught crash (which would propagate).
    assert rc in (0, 1)

    rc2 = main(["gate", "selfcorr", "--alpha-id", "MISSING", "--campaign", str(camp)])
    err = capsys.readouterr().err
    assert rc2 == 2
    assert "not found in campaign batches" in err


def test_prodcorr_sidecar_accepts_self_corr_key(tmp_path, capsys):
    # Fix 1b: sidecar self_corr key is honored; high value blocks PC quota.
    camp = _campaign(tmp_path, alpha_id="A1")
    (camp / "audits" / "selfcorr_A1.json").write_text(
        json.dumps({"verdict": "REJECT", "self_corr": 0.61}), encoding="utf-8"
    )
    rc = main([
        "gate", "prodcorr", "--alpha-id", "A1", "--campaign", str(camp),
        "--live", "--prod-corr", "0.30",
    ])
    # SC preflight returns 1 before any network adapter is constructed.
    assert rc == 1
    assert "refusing PC quota" in capsys.readouterr().err


def test_income_proxy_enforces_margin_tvr_product():
    # Fix 2: returns=None + margin*turnover product below floor -> LOW_RETURNS.
    s = SimResult(
        alpha_id="P1", expression="rank(close)", settings=SimSettings(),
        pnl_series={"2024-01-01": 0.0, "2024-01-02": 1.0}, checks=[],
        returns=None, turnover=0.15, margin_bps=5.0,  # product = 5*15 = 75 < 100
    )
    r = evaluate_income_quality(s)
    assert "LOW_RETURNS" in r["hard_reasons"]
    assert not r["passed"]

    # Above the floor passes (product = 12*20 = 240).
    s2 = SimResult(
        alpha_id="P2", expression="rank(close)", settings=SimSettings(),
        pnl_series={"2024-01-01": 0.0, "2024-01-02": 1.0}, checks=[],
        returns=None, turnover=0.20, margin_bps=12.0, drawdown=0.05,
    )
    r2 = evaluate_income_quality(s2)
    assert "LOW_RETURNS" not in r2["hard_reasons"]
    assert r2["passed"]
