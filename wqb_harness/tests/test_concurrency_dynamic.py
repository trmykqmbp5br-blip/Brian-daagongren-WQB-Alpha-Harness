"""Dynamic concurrency controller - transcribed from KB 39224259294999.

The reference posts are recorded in core/concurrency.py; this file pins the state
machine so a future refactor cannot quietly revert it to a fixed static number.
"""
from __future__ import annotations

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.concurrency import (
    DynamicConcurrencyController,
    backoff_delay,
    controller_from_cfg,
    request_jitter_delay,
)

CFG = load_settings()


def test_starts_at_three_and_caps_at_eight() -> None:
    c = DynamicConcurrencyController()
    assert c.get_current_concurrent() == 3
    assert c.max_concurrent == 8
    assert c.min_concurrent == 1


def test_five_successes_promote_one_slot() -> None:
    c = DynamicConcurrencyController(success_to_promote=5)
    for _ in range(4):
        assert c.record_success() == 3
    assert c.record_success() == 4       # 5th success -> 4
    assert c.success_count == 0          # streak reset
    for _ in range(5):
        c.record_success()
    assert c.get_current_concurrent() == 5


def test_success_never_exceeds_max() -> None:
    c = DynamicConcurrencyController(success_to_promote=1)
    for _ in range(50):
        c.record_success()
    assert c.get_current_concurrent() == c.max_concurrent == 8


def test_failure_resets_streak_without_promoting() -> None:
    c = DynamicConcurrencyController(success_to_promote=2)
    c.record_success()
    c.record_failure_429()
    assert c.success_count == 0
    assert c.get_current_concurrent() == 1   # 429 collapses to floor


def test_429_collapses_to_floor_and_returns_exponential_wait() -> None:
    c = DynamicConcurrencyController(first_429_wait=100, max_wait=600)
    for _ in range(5):
        c.record_success()                   # 3 -> 4
    assert c.get_current_concurrent() == 4
    wait0 = c.record_failure_429(retry_count=0)
    assert wait0 == 100
    assert c.get_current_concurrent() == 1
    assert c.total_429 == 1
    wait1 = c.record_failure_429(retry_count=1)
    assert wait1 == 200
    assert c.record_failure_429(retry_count=10) == 600   # capped


def test_header_throttling_thresholds() -> None:
    c = DynamicConcurrencyController(success_to_promote=1)
    for _ in range(5):
        c.record_success()                   # up to 8
    assert c.get_current_concurrent() == 8
    c.update_from_response_header(30)
    assert c.get_current_concurrent() == 8   # >20: unchanged
    c.update_from_response_header(20)
    assert c.get_current_concurrent() == 7   # <=20: -1
    c.update_from_response_header(10)
    assert c.get_current_concurrent() == 6   # <=10: -1 (not floor in this impl)
    assert c.last_remaining == 10


def test_header_ignores_missing_value() -> None:
    c = DynamicConcurrencyController()
    level = c.get_current_concurrent()
    c.update_from_response_header(None)
    assert c.get_current_concurrent() == level


def test_backoff_has_jitter_upper_bound() -> None:
    for attempt in range(4):
        for _ in range(20):
            d = backoff_delay(attempt, base_delay=1, max_delay=60)
            assert 0 <= d <= 60
    # no-jitter path is deterministic
    assert backoff_delay(2, base_delay=1, jitter=False) == 4.0


def test_request_jitter_stays_in_range() -> None:
    for _ in range(100):
        d = request_jitter_delay(0.1, 0.3)
        assert 0.1 <= d <= 0.3


def test_controller_from_cfg_reads_settings() -> None:
    c = controller_from_cfg(CFG)
    assert c.max_concurrent == CFG["simulation"]["dynamic_concurrency"]["max_concurrent"]
    assert c.get_current_concurrent() == CFG["simulation"]["dynamic_concurrency"]["initial_concurrent"]


def test_glb_gets_lower_ceiling() -> None:
    regular = controller_from_cfg(CFG)
    glb = controller_from_cfg(CFG, region="GLB")
    assert regular.max_concurrent == 8
    assert glb.max_concurrent == 4


def test_reset_keeps_learned_ceiling() -> None:
    c = DynamicConcurrencyController(success_to_promote=1)
    for _ in range(3):
        c.record_success()
    assert c.get_current_concurrent() == 6
    c.reset()
    assert c.success_count == 0
    assert c.get_current_concurrent() == 6   # learned concurrency is kept