# Step 8C acceptance: official snapshot migration + dynamic decay fallback.
from __future__ import annotations

from wqb_harness.core.ast_corrector import repair_expression
from wqb_harness.core.expression_gate import check_expression
from wqb_harness.migrate import (
    _load_official_region_options,
    migrate_settings,
)


def test_official_snapshot_indexed():
    opts = _load_official_region_options()
    assert opts[("USA", 1)]["universe"][0] == "TOP3000"
    assert "TOP2500" in opts[("EUR", 1)]["universe"]
    assert opts[("ASI", 1)]["universe"][0] == "MINVOL1M"
    assert opts[("DEU", 1)]["universe"] == ["TOP500"]


def test_migrate_universe_falls_back_to_official_defaults():
    src = {"region": "USA", "universe": "TOP3000", "delay": 1,
           "neutralization": "STATISTICAL", "decay": 0, "truncation": 0.08}
    eur = migrate_settings(src, "EUR")
    assert eur["universe"] == "TOP2500"
    assert eur["gaps"]["universe"]["requested"] == "TOP3000"
    assert eur["universe_source"] == "snapshot"
    deu = migrate_settings(src, "DEU")
    assert deu["universe"] == "TOP500"
    gbr = migrate_settings(src, "GBR")
    assert gbr["universe"] == "TOP700"
    asi = migrate_settings(src, "ASI")
    assert asi["universe"] == "MINVOL1M"
    assert asi["max_trade"] == "ON"


def test_migrate_keeps_legal_universe_without_gap():
    src = {"region": "USA", "universe": "TOP3000", "delay": 1,
           "neutralization": "STATISTICAL"}
    usa = migrate_settings(src, "USA")
    assert usa["universe"] == "TOP3000"
    assert "universe" not in usa["gaps"]


def test_decay_exponential_dynamic_fallback():
    repaired, changes = repair_expression("ts_decay_exponential(close, d=10)")
    # P0-4: ts_decay_exp_window is now an official registry entry, so the alias
    # resolves to the real operator. The ts_decay_linear downgrade remains the
    # fallback when the registry lacks it (covered by _downgrade_decay_exp_to_linear).
    assert "ts_decay_exp_window(close, 10)" in repaired, repaired
    assert any("ts_decay_exp_window" in c for c in changes), changes
    g = check_expression("ts_decay_exponential(close, d=10)", cfg={})
    assert g.ok, g.errors
