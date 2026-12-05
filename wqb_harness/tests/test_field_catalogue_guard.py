"""Regression: offline field-catalogue validation must not invent FAILs.

Two measured bugs this covers:
  1. `wqb precheck` passed field validation only an injected `storage`, so the plain
     CLI path never checked field names at all - a typo'd EUR field sailed through,
     burned a simulation slot, and only failed on the platform ~30 min later.
  2. A naive catalogue check flags REAL fields whenever the sync is partial. A
     non-compensatory gate must never manufacture a failure out of missing evidence.
"""
from __future__ import annotations

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.expression_gate import check_expression

_EXPR = ("add(rank(ts_backfill(fnd23_aor, 60)), rank(ts_backfill(nonsense_xyz, 60)))")


def _gate(region, universe):
    cfg = load_settings()
    return check_expression(_EXPR, cfg=cfg, region=region, delay=1,
                            universe=universe, enforce_lesson61="off")


def test_no_catalogue_means_no_field_error():
    """Unknown scope stays silent rather than guessing.

    Use a synthetic region that live mining can never populate (DEU/TOP500
    is a real sync target and may be fully cached at runtime).
    """
    assert _gate("ZZZ", "NOPE").errors == []


def test_partial_catalogue_does_not_flag_real_fields():
    """An incomplete snapshot must never turn a real field into a FAIL."""
    from wqb_harness.core.storage import StorageManager

    sm = StorageManager(config=load_settings())
    complete = sm._connect().__enter__().execute(
        "SELECT COUNT(*) AS n, SUM(CASE WHEN is_complete = 1 THEN 1 ELSE 0 END) AS ok "
        "FROM dataset_snapshots WHERE region = 'EUR' AND universe = 'TOP800'"
    ).fetchone()
    if int(complete["n"] or 0) > 0 and int(complete["ok"] or 0) == int(complete["n"]):
        pytest.skip("EUR/TOP800 catalogue is fully synced; partial case not reproducible")
    # Only assert when the scope is genuinely unsynced at runtime.
    assert _gate("EUR", "TOP800").errors == []


def test_complete_catalogue_catches_a_typo(tmp_path, monkeypatch):
    """With a complete snapshot, an unknown field IS an error."""
    from wqb_harness.core import storage as storage_mod

    sm = storage_mod.StorageManager(config=load_settings(), db_path=tmp_path / "s.db")
    sm.upsert_datafields_cache(
        region="XXX", delay=1, universe="TOP1", dataset_id="d1",
        fields=[{"id": "fnd23_aor", "type": "MATRIX"}, {"id": "real_field", "type": "MATRIX"}],
        expected_count=2,
    )
    monkeypatch.setattr(storage_mod, "StorageManager", lambda *a, **kw: sm)

    cfg = load_settings()
    got = check_expression(_EXPR, cfg=cfg, region="XXX", delay=1,
                           universe="TOP1", enforce_lesson61="off")
    assert any("not in the synced catalogue" in e for e in got.errors), got.errors
    assert any("nonsense_xyz" in e for e in got.errors)
    assert not any("fnd23_aor" in e for e in got.errors), "real field wrongly flagged"