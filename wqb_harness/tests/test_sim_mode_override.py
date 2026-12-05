"""Regression: --sim-mode must reach the SimSettings actually submitted."""
from __future__ import annotations

import json

from wqb_harness.sim_runner import run_sim


class _RecordingAdapter:
    def __init__(self):
        self.seen = []

    def submit_multi_simulation(self, expressions, settings):
        self.seen.append(settings.simulation_mode)
        from wqb_harness.core.models import SimResult
        return [SimResult(alpha_id=f"A{i}", expression=e, settings=settings,
                          sharpe=0.5, fitness=0.3, turnover=0.1, margin_bps=5.0,
                          checks=[], pnl_series={"0": 0.0})
                for i, e in enumerate(expressions)]


# Real fields: the field-catalogue guard (correctly) rejects placeholders like
# "rank(x)" once a region/universe catalogue is synced, so this test must use
# genuine ids or it would be measuring the guard instead of the mode plumbing.
_EXPRS = [
    "add(add(rank(ts_backfill(fnd23_aor, 60)), rank(ts_backfill(fnd23_net_income, 60))),"
    " add(rank(ts_backfill(fnd23_tot_assets, 60)), rank(ts_backfill(fnd23_tot_revenue, 60))))",
    "add(add(rank(ts_backfill(fnd23_ebit, 60)), rank(ts_backfill(fnd23_capex, 60))),"
    " add(rank(ts_backfill(fnd23_tot_assets, 60)), rank(ts_backfill(fnd23_tot_revenue, 60))))",
]


def _draft(tmp_path, settings):
    p = tmp_path / "draft.json"
    p.write_text(json.dumps({"settings": settings, "expressions": _EXPRS}),
                 encoding="utf-8")
    return p


def _cfg():
    return {"simulation": {"default_mode": "QUICK", "min_batch_size": 2,
                           "max_batch_size": 10},
            "regions": {"EUR": {"margin_min_bps": 10.0}}}


def test_cli_sim_mode_override_wins(tmp_path):
    """The flag must beat both the draft and simulation.default_mode."""
    # EUR/TOP800: fnd23_* are real EUR fields, so the catalogue guard (correctly)
    # stays out of the way and this test measures mode plumbing only.
    draft = _draft(tmp_path, {"region": "EUR", "universe": "TOP800",
                              "simulation_mode": "QUICK"})
    adapter = _RecordingAdapter()
    run_sim(tmp_path / "camp", draft, channel="RA", cfg=_cfg(), adapter=adapter,
            sim_mode="FULL", fingerprint_db=tmp_path / "fp.sqlite")
    assert adapter.seen == ["FULL"]


def test_draft_mode_used_when_no_override(tmp_path):
    draft = _draft(tmp_path, {"region": "EUR", "universe": "TOP800",
                              "simulation_mode": "FULL"})
    adapter = _RecordingAdapter()
    run_sim(tmp_path / "camp", draft, channel="RA", cfg=_cfg(), adapter=adapter,
            fingerprint_db=tmp_path / "fp.sqlite")
    assert adapter.seen == ["FULL"]
