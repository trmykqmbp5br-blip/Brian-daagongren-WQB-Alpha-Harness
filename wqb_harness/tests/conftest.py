"""Shared test isolation for the harness test suite.

Two pieces of production state are PROCESS-WIDE by design and therefore leak
between tests unless redirected:

  * the shared 429 throttle file (``.state/concurrency_state.json``) - a test that
    demotes the pool to 1 slot would otherwise make every later test start demoted;
  * nothing else yet - add here rather than sprinkling fixtures.
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolated_concurrency_state(tmp_path, monkeypatch):
    """Point the shared throttle state at a per-test file (never the repo .state).

    R4 made the concurrency controller share its throttle level across processes.
    That is exactly right in production and exactly wrong in a test suite: one
    simulated 429 would demote every subsequent test to a single slot.
    """
    from wqb_harness.core import concurrency as _conc

    state = tmp_path / "concurrency_state.json"
    monkeypatch.setattr(_conc, "_state_path", lambda: state)
    return state
