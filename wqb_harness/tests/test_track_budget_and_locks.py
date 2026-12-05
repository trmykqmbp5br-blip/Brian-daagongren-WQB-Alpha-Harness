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
