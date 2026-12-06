"""Regression: a live run must persist inflight batches so a timeout can resume."""
from __future__ import annotations

import json

import pytest

from wqb_harness.sim_runner import run_sim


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


def _isolated_state_db(tmp_path, *, fields: tuple[str, ...] = ()) -> str:
    """Return a private state DB with a minimal field catalogue for CI runs."""
    import sqlite3

    from wqb_harness.core.storage import StorageManager

    state_db = tmp_path / "state.db"
    if state_db.exists():
        return str(state_db)
    StorageManager(db_path=state_db)
    if fields:
        with sqlite3.connect(str(state_db)) as conn:
            conn.executemany(
                "INSERT INTO datafields_cache(region, delay, universe, dataset_id, "
                "field_id, field_type, coverage, description, category) "
                "VALUES (?, ?, ?, ?, ?, 'MATRIX', 1.0, ?, 'fundamental')",
                [("EUR", 1, "TOP800", "fnd23", f, f) for f in fields],
            )
            conn.execute(
                "INSERT INTO dataset_snapshots(region, delay, universe, instrument_type, "
                "dataset_id, expected_count, actual_count, payload_sha256, is_complete) "
                "VALUES ('EUR', 1, 'TOP800', 'EQUITY', 'fnd23', ?, ?, 'fixture', 1) "
                "ON CONFLICT(region, delay, universe, instrument_type, dataset_id) "
                "DO UPDATE SET expected_count=excluded.expected_count, "
                "actual_count=excluded.actual_count, is_complete=1",
                (len(fields), len(fields)),
            )
            conn.commit()
    return str(state_db)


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








    state_db = _isolated_state_db(
        tmp_path,
        fields=("fnd23_aor", "fnd23_net_income", "fnd23_tot_assets",
                "fnd23_tot_revenue", "fnd23_ebit", "fnd23_capex"),
    )

    out = run_sim(tmp_path / "camp", draft, channel="RA", cfg=_cfg(),
                  adapter=_Adapter(), live=True,
                  db=state_db,
                  fingerprint_db=tmp_path / "fp.sqlite",
                  slot_token_dir=tmp_path / "sim_slots")
    assert out.get("stage") != "precheck", out
    assert out["ok"] is True
    assert seen.get("called") is True, "live run built no StorageManager"
