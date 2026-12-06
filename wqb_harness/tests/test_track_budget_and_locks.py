"""§5.3: track budget + concurrency safety tests."""
from __future__ import annotations

import json
import threading
import time

import pytest

from wqb_harness.core.sim_slot_semaphore import SimSlotSemaphore
from wqb_harness.sim_runner import (
    TRACK_BUDGET_EXHAUSTED, _read_budget, _write_budget, run_sim,
)


def _draft(path, expressions):
    path.write_text(json.dumps({"expressions": expressions}), encoding="utf-8")


def test_budget_exhausted_fails_closed_without_network(tmp_path):
    class _Boom:
        def submit_multi_simulation(self, *a, **kw):
            raise AssertionError("must not call adapter when budget exhausted")

    camp = tmp_path / "c"
    camp.mkdir()
    draft = tmp_path / "d.json"
    _draft(draft, ["rank(close) + rank(volume)", "rank(close) - rank(volume)"])
    _write_budget(camp, {"max_legs": 2, "used_legs": 2, "max_polish_legs_per_seed": 8})
    result = run_sim(camp, draft, adapter=_Boom(), live=True)
    assert result["stage"] == "budget"
    assert result["code"] == TRACK_BUDGET_EXHAUSTED


def test_glb_two_workers_do_not_deadlock(tmp_path):
    sem = SimSlotSemaphore(max_slots=2, token_dir=tmp_path / "slots")
    barrier = threading.Barrier(2, timeout=5)
    results = []

    def worker():
        barrier.wait()
        with sem.slots(2, timeout_s=2) as got:
            results.append(len(got))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=8)
    assert not any(t.is_alive() for t in threads), "GLB two-slot deadlock"
    assert sorted(results) in ([0, 2], [2, 2])


def test_budget_roundtrip_in_current(tmp_path):
    _write_budget(tmp_path, {"max_legs": 25, "used_legs": 3})
    assert _read_budget(tmp_path)["used_legs"] == 3
    doc = json.loads((tmp_path / "CURRENT.json").read_text(encoding="utf-8"))
    assert len(doc["sha256"]) == 64


def test_probe_cumulative_cap_rejects_second_batch(tmp_path):
    """Same campaign: probe total <=2 legs; the 3rd is rejected, no adapter call."""
    class _Boom:
        def submit_multi_simulation(self, *a, **kw):
            raise AssertionError("must not call adapter when probe cap exhausted")

    camp = tmp_path / "probe_c"
    camp.mkdir()
    draft = tmp_path / "probe_d.json"
    _draft(draft, ["rank(close)", "rank(volume)"])
    # first probe batch already used all 2 legs
    _write_budget(camp, {"max_legs": 100, "used_legs": 2, "probe_legs": 2,
                         "max_probe_legs": 2, "max_polish_legs_per_seed": 8})
    result = run_sim(camp, draft, adapter=_Boom(), live=True, mode="probe")
    assert result["stage"] == "budget"
    assert result["code"] == "PROBE_LEGS_EXHAUSTED"
    assert result["probe_legs"] == 2 and result["probe_cap"] == 2
    assert "--mode explore" in result["next_action"]
    assert "--mode diagnose" in result["next_action"]


def test_probe_cap_allows_first_batch_within_limit(tmp_path):
    """A first probe batch of <=2 legs is allowed through the probe gate."""
    class _Noop:
        def submit_multi_simulation(self, *a, **kw):
            return []

    camp = tmp_path / "probe_ok"
    camp.mkdir()
    draft = tmp_path / "probe_ok_d.json"
    _draft(draft, ["rank(close)"])
    _write_budget(camp, {"max_legs": 100, "used_legs": 0, "probe_legs": 0,
                         "max_probe_legs": 2, "max_polish_legs_per_seed": 8})
    result = run_sim(camp, draft, adapter=_Noop(), live=True, mode="probe")
    # It may fail later (precheck/submit) but MUST NOT be rejected by the probe cap.
    assert not (result.get("code") == "PROBE_LEGS_EXHAUSTED")


def test_rollover_round_keeps_probe_ledger_campaign_wide(tmp_path):
    """rollover-round archives per-round legs but never recharges the probe cap."""
    from wqb_harness.state_gov import rollover_round

    camp = tmp_path / "rollover_probe"
    camp.mkdir()
    _write_budget(camp, {"max_legs": 100, "used_legs": 3, "probe_legs": 2,
                         "max_probe_legs": 2, "max_polish_legs_per_seed": 8})
    r = rollover_round(camp)
    assert r["ok"] is True
    after = _read_budget(camp)
    assert after["used_legs"] == 0          # per-round counter reset
    assert after["probe_legs"] == 2         # campaign-wide probe fact preserved


def test_sim_requires_explicit_live_or_dry_run(tmp_path, capsys):
    """Neither --live nor --dry-run -> exit 2, no silent DryRun fallback."""
    from wqb_harness.cli import main
    draft = tmp_path / "d.json"
    _draft(draft, ["rank(close)"])
    rc = main(["sim", "--campaign", str(tmp_path / "c"), "--draft", str(draft)])
    assert rc == 2
    assert "exactly one of --live or --dry-run" in capsys.readouterr().err


def test_sim_rejects_both_live_and_dry_run(tmp_path, capsys):
    from wqb_harness.cli import main
    draft = tmp_path / "d.json"
    _draft(draft, ["rank(close)"])
    rc = main(["sim", "--campaign", str(tmp_path / "c"), "--draft", str(draft),
               "--live", "--dry-run"])
    assert rc == 2
    assert "exactly one of --live or --dry-run" in capsys.readouterr().err


def test_dry_run_refused_when_campaign_has_real_records(tmp_path):
    """Synthetic DRY* must never be written into a live campaign ledger."""
    from wqb_harness.sim_runner import run_sim

    camp = tmp_path / "real_campaign"
    (camp / "batches").mkdir(parents=True)
    # A real (non-DRY) alpha id in alpha-index.tsv marks this campaign as live.
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tsharpe\nREAL12345\t1.5\n", encoding="utf-8"
    )
    draft = tmp_path / "d.json"
    _draft(draft, ["rank(close)"])

    class _Boom:
        def submit_multi_simulation(self, *a, **kw):
            raise AssertionError("adapter must not be called on isolation rejection")

    result = run_sim(camp, draft, adapter=_Boom(), live=False)
    assert result["ok"] is False
    assert result["code"] == "DRY_RUN_IN_LIVE_CAMPAIGN"

def test_probe_with_parent_alpha_id_is_exempt_from_probe_cap(tmp_path):
    """probe + --parent-alpha-id is a controlled canary, not a diversity bypass."""
    class _Boom:
        def submit_multi_simulation(self, *a, **kw):
            return []

    camp = tmp_path / "probe_parent"
    camp.mkdir()
    draft = tmp_path / "probe_parent_d.json"
    draft.write_text(json.dumps({
        "expressions": ["rank(close)", "rank(volume)"],
        "parent_alpha_id": "PARENT123",
    }), encoding="utf-8")
    # probe ledger already exhausted -> a plain probe would be rejected
    _write_budget(camp, {"max_legs": 100, "used_legs": 2, "probe_legs": 2,
                         "max_probe_legs": 2, "max_polish_legs_per_seed": 8})
    result = run_sim(camp, draft, adapter=_Boom(), live=True, mode="probe")
    assert result.get("code") != "PROBE_LEGS_EXHAUSTED", result
