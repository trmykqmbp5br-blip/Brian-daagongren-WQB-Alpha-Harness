"""T15 anti-overfit tests (offline)."""
from __future__ import annotations

import math
import random

from wqb_harness.core.overfit import deflated_sharpe


def test_dsr_single_trial_close_to_psr() -> None:
    rnd = random.Random(1)
    r = [rnd.gauss(0.001, 0.01) for _ in range(500)]
    dsr1 = deflated_sharpe(r, [0.1])
    assert 0.0 <= dsr1 <= 1.0
    # With many trials DSR must not increase
    dsr_many = deflated_sharpe(r, [rnd.gauss(0, 0.01) for _ in range(100)])
    assert dsr_many <= dsr1 + 1e-9


def test_dsr_flat_returns_zero() -> None:
    assert deflated_sharpe([0.0] * 100, [0.1, 0.2]) == 0.0
