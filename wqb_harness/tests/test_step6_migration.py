"""Step 6 acceptance: skeptic gate fail-closed + cross-region migration."""
import json

from wqb_harness.migrate import (
    MAX_TRADE_ON_REGIONS,
    migration_matrix,
    migrate_expression,
    migrate_settings,
)
from wqb_harness.skeptic_gate import pack_skeptic, validate_verdict


def _complete_bundle():
    return {
        "checks": [{"name": "LOW_SHARPE", "result": "PASS"}],
        "pnl_verdict": {"yearly_stats": [{"year": 2024, "pnl": 1.0}]},
        "self_corr": 0.3,
        "prod_corr": 0.4,
        "margin_bps": 20.0,
    }


def test_pending_pack_always_rejected(tmp_path):
    """① A fake PASS pack with a PENDING check must be REJECTed."""
    bundle = _complete_bundle()
    bundle["checks"].append({"name": "SUBMISSION_LIMIT", "result": "PENDING"})
    pack = pack_skeptic("A1", campaign_dir=tmp_path, **bundle)
    verdict = {
        "pack_sha256": pack["pack_sha256"],
        "verdict": "PROCEED",
        "risks": ["risk one", "risk two"],
    }
    result = validate_verdict(verdict, pack=pack)
    assert result["verdict"] == "REJECT"
    assert any("PENDING" in r for r in result["reasons"])
    assert (tmp_path / "audits" / "skeptic_pack_A1.json").is_file()


def test_proceed_pack_passes_with_two_risks():
    """A complete pack with PROCEED + 2 risks passes (hash-bound)."""
    pack = pack_skeptic("A2", **_complete_bundle())
    verdict = {
        "pack_sha256": pack["pack_sha256"],
        "verdict": "PROCEED",
        "risks": ["risk one", "risk two"],
    }
    assert validate_verdict(verdict, pack=pack)["verdict"] == "PASS"
    # Tampered hash -> REJECT (producer cannot rewrite)
    verdict["pack_sha256"] = "0" * 64
    assert validate_verdict(verdict, pack=pack)["verdict"] == "REJECT"


def test_pack_under_8kb():
    pack = pack_skeptic("A3", **_complete_bundle())
    assert len(json.dumps(pack).encode("utf-8")) <= 8 * 1024


def test_migration_matrix_legal_and_maxtrade():
    """② Dry-run matrix: ASI/MEA force maxTrade=ON; legal combos per region."""
    source = {
        "region": "USA", "universe": "TOP3000", "delay": 1,
        "neutralization": "STATISTICAL", "decay": 0, "truncation": 0.08,
    }
    matrix = migration_matrix(
        "A1", expression="group_rank(ts_delta(close, 20), industry)",
        source_settings=source, targets=["EUR", "ASI", "USA", "MEA", "GLB"],
    )
    assert matrix["mode"] == "DRY_RUN" and matrix["submitted"] is False
    rows = {r["target_region"]: r for r in matrix["rows"]}
    for region in MAX_TRADE_ON_REGIONS:
        assert rows[region]["settings"]["max_trade"] == "ON"
    assert rows["EUR"]["settings"]["max_trade"] == "OFF"
    assert rows["GLB"]["settings"]["neutralization"] in (
        "INDUSTRY", "SUBINDUSTRY", "COUNTRY", "SECTOR", "STATISTICAL"
    )
    assert rows["USA"]["settings"]["legal"] is True


def test_migration_uses_ast_not_regex():
    """AST field extraction must not treat `std` as a field (429 guard)."""
    info = migrate_expression(
        "winsorize(ts_zscore(close, 20), std=4)",
        target_region="EUR", available_fields={"close"},
    )
    assert "std" not in info["used_fields"]
    assert "close" in info["used_fields"]
    assert info["semantic_gaps"] == []


def test_illegal_neutralization_reports_gap():
    src = {"universe": "TOP3000", "delay": 1, "neutralization": "CROWDING"}
    r = migrate_settings(src, "EUR")
    assert r["legal"] is False
    assert "neutralization" in r["gaps"]
