"""Regression: the field-catalogue guard must survive a real precheck call.

Two compounding bugs let a EUR-only field (`anl69_ltg_dif_best_eeps_nxt_yr`) pass
precheck on a GLB batch and then ERROR on the platform, cancelling all siblings:
  1. expression_gate only ran the catalogue check when `storage is None`, so the
     storage-injected path (what `wqb sim --live` uses for MD5 history) skipped it.
  2. ast_sandbox never forwarded `universe`, so the lookup queried universe="" and
     always found an empty scope -> "no catalogue" -> silently permissive.
"""
from __future__ import annotations

import json

import pytest

from wqb_harness.ast_sandbox import precheck_from_file
from wqb_harness.core.config import load_settings
from wqb_harness.core.expression_gate import check_expression

# Exists in EUR/TOP800, absent from GLB/TOPDIV3000.
_EUR_ONLY = ("group_zscore(subtract(ts_backfill(anl69_ltg_dif_best_eeps_nxt_yr, 252), "
             "ts_backfill(anl69_ltg_dif_best_eeps_cur_yr, 252)), country)")


def _has_catalogue(region: str, universe: str) -> bool:
    from wqb_harness.core.storage import StorageManager

    sm = StorageManager(config=load_settings())
    with sm._connect() as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS n, SUM(CASE WHEN is_complete=1 THEN 1 ELSE 0 END) AS ok "
            "FROM dataset_snapshots WHERE region=? AND universe=?",
            (region, universe),
        ).fetchone()
    return bool(n) and int(n["n"] or 0) > 0 and int(n["ok"] or 0) == int(n["n"])


def test_guard_fires_with_and_without_storage():
    """The storage-injected path used by --live must not bypass the catalogue."""
    if not _has_catalogue("GLB", "TOPDIV3000"):
        pytest.skip("GLB catalogue not synced in this workspace")
    from wqb_harness.core.storage import StorageManager

    cfg = load_settings()
    st = StorageManager(config=cfg)
    plain = check_expression(_EUR_ONLY, cfg=cfg, region="GLB", delay=1,
                             universe="TOPDIV3000", enforce_lesson61="off")
    withst = check_expression(_EUR_ONLY, cfg=cfg, region="GLB", delay=1,
                              universe="TOPDIV3000", storage=st,
                              enforce_lesson61="off")
    assert any("not in the synced catalogue" in e for e in plain.errors), plain.errors
    assert any("not in the synced catalogue" in e for e in withst.errors), withst.errors


def test_precheck_forwards_universe_so_the_guard_runs(tmp_path):
    """A wrong-region field must be rejected by precheck, not just by the gate."""
    if not _has_catalogue("GLB", "TOPDIV3000"):
        pytest.skip("GLB catalogue not synced in this workspace")
    draft = tmp_path / "d.json"
    draft.write_text(json.dumps({
        "settings": {"region": "GLB", "universe": "TOPDIV3000", "delay": 1},
        "expressions": [_EUR_ONLY],
    }), encoding="utf-8")
    rep = precheck_from_file(str(draft), channel="PPA",
                             fingerprint_db=tmp_path / "fp.sqlite")
    assert rep.rejected == 1
    assert any("not in the synced catalogue" in e for e in rep.items[0].errors)