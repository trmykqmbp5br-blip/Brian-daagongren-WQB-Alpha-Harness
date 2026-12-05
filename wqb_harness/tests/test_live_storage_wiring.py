"""Regression: a live run must persist inflight batches so a timeout can resume."""
from __future__ import annotations

import json

import pytest

from wqb_harness.sim_runner import run_sim

# RA slot: must NOT be force-routable to PPA (Lesson 61 -> needs >3 non-group fields).
_EXPRS = [
    "add(add(rank(ts_backfill(fnd23_aor, 60)), rank(ts_backfill(fnd23_net_income, 60))),"
    " add(rank(ts_backfill(fnd23_tot_assets, 60)), rank(ts_backfill(fnd23_tot_revenue, 60))))",
    "add(add(rank(ts_backfill(fnd23_ebit, 60)), rank(ts_backfill(fnd23_capex, 60))),"
    " add(rank(ts_backfill(fnd23_tot_assets, 60)), rank(ts_backfill(fnd23_tot_revenue, 60))))",
]


class _Adapter:
    def submit_multi_simulation(self, expressions, settings):
        from wqb_harness.core.models import SimResult
        return [SimResult(alpha_id=f"A{i}", expression=e, settings=settings, checks=[],
                          pnl_series={"0": 0.0})
                for i, e in enumerate(expressions)]


def _cfg():
    cfg = {"simulation": {"min_batch_size": 2, "max_batch_size": 10,
                          "region": "EUR", "universe": "TOP800", "delay": 1},
           "regions": {"EUR": {"margin_min_bps": 10.0}}}
    return cfg


def test_live_without_db_still_builds_storage(tmp_path, monkeypatch):
    """No --db must not mean 'no storage': inflight resume depends on it."""
    import wqb_harness.core.storage as storage_mod

    seen = {}
    real = storage_mod.StorageManager

    def _spy(*a, **kw):
        seen["called"] = True
        return real(*a, **kw)

    monkeypatch.setattr(storage_mod, "StorageManager", _spy)

    draft = tmp_path / "d.json"
    draft.write_text(json.dumps({"settings": {"region": "EUR", "universe": "TOP800"},
                                 "expressions": _EXPRS}), encoding="utf-8")

    # Isolate the fingerprint store: these expressions may already be on record from
    # a real run, and a global-store hit would fail this test at precheck for reasons
    # that have nothing to do with storage wiring.
    # P0-1: a live run now projects into alphas_record, so this test must own its
    # ledger -- otherwise it writes EUR test alphas into the real state DB and the
    # NEXT run fails at precheck on its own duplicates. Copy the real DB (its field
    # catalogue must still resolve), then clear the alpha history.
    import sqlite3

    from wqb_harness.core.backup import backup_sqlite
    from wqb_harness.core.config import DEFAULT_DATA_DIR

    state_db = tmp_path / "state.db"
    src_db = DEFAULT_DATA_DIR / "wqb_state.db"
    if src_db.is_file():
        # Online backup API: a plain file copy of a WAL database can miss the rows
        # that are still only in the -wal sidecar.
        backup_sqlite(src_db, tmp_path, keep=1)
        copied = next(tmp_path.glob("wqb_state_*.db"))
        copied.replace(state_db)
        with sqlite3.connect(str(state_db)) as conn:
            conn.execute("DELETE FROM alphas_record")
            conn.execute("DELETE FROM submit_ledger")
            conn.commit()

    out = run_sim(tmp_path / "camp", draft, channel="RA", cfg=_cfg(),
                  adapter=_Adapter(), live=True,
                  db=state_db,
                  fingerprint_db=tmp_path / "fp.sqlite")
    assert out.get("stage") != "precheck", out
    assert out["ok"] is True
    assert seen.get("called") is True, "live run built no StorageManager"
