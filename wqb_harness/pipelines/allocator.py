"""T18: adaptive quota allocation with Beta-Bernoulli Thompson sampling."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

from wqb_harness.core.storage import StorageManager


class Allocator:
    def __init__(self, storage: StorageManager, cfg: dict[str, Any], *, rng: random.Random | None = None) -> None:
        self.storage = storage
        self.cfg = cfg
        self.rng = rng or random.Random()
        cfg_a = cfg.get("allocator", {})
        self.window_days = int(cfg_a.get("window_days", 14))
        self.explore_ratio = float(cfg_a.get("explore_ratio", 0.15))

    def arms(self, candidates: list[str]) -> list[str]:
        return list(dict.fromkeys(candidates))

    def _beta_params(self, arm: str) -> tuple[float, float]:
        parts = arm.split("/")
        if len(parts) < 4:
            return 1.0, 1.0
        region, _delay, _universe, dataset = parts[0], parts[1], parts[2], parts[3]
        since = (datetime.now(timezone.utc) - timedelta(days=self.window_days)).isoformat()
        with self.storage._connect() as conn:
            rows = conn.execute(
                "SELECT portfolio_score FROM alphas_record "
                "WHERE region = ? AND dataset_id = ? AND created_at >= ?",
                (region, dataset, since),
            ).fetchall()
        alpha, beta = 1.0, 1.0
        min_score = float(self.cfg.get("portfolio_objective", {}).get("min_delta_for_promising", 0.0))
        for i in range(0, len(rows), 4):
            chunk = rows[i:i + 4]
            if any((r["portfolio_score"] or -1e9) > min_score for r in chunk):
                alpha += 1
            else:
                beta += 1
        return alpha, beta

    def choose(self, candidates: list[str]) -> str | None:
        arms = self.arms(candidates)
        if not arms:
            return None
        if self.rng.random() < self.explore_ratio:
            return self.rng.choice(arms)
        best_arm, best_sample = None, -1.0
        for arm in arms:
            a, b = self._beta_params(arm)
            sample = self.rng.betavariate(a, b)
            if sample > best_sample:
                best_sample, best_arm = sample, arm
        return best_arm
