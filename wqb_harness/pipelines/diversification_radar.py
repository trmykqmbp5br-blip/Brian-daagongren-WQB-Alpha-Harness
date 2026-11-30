"""T16: diversification radar — scores targets by portfolio gap, correlation, hit rate."""
from __future__ import annotations

from typing import Any

from wqb_harness.core.storage import StorageManager


class DiversificationRadar:
    def __init__(self, storage: StorageManager, cfg: dict[str, Any]) -> None:
        self.storage = storage
        self.cfg = cfg

    def _os_counts(self) -> dict[tuple[str, str], int]:
        with self.storage._connect() as conn:
            rows = conn.execute(
                "SELECT a.region, a.dataset_id, COUNT(*) AS n FROM os_alphas_pnl o "
                "LEFT JOIN alphas_record a ON a.alpha_id = o.alpha_id GROUP BY a.region, a.dataset_id"
            ).fetchall()
        return {(str(r["region"]), str(r["dataset_id"])): int(r["n"]) for r in rows}

    def _target_stats(self, region: str, dataset: str) -> tuple[float, float]:
        with self.storage._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n, "
                "SUM(CASE WHEN status='PROMISING' THEN 1 ELSE 0 END) AS hits, "
                "AVG(portfolio_max_corr) AS avg_corr FROM alphas_record "
                "WHERE region = ? AND dataset_id = ?",
                (region, dataset),
            ).fetchone()
        if not row:
            return 0.0, 0.3
        n = int(row["n"] or 0)
        hits = int(row["hits"] or 0)
        corr = float(row["avg_corr"]) if row["avg_corr"] is not None else 0.3
        return (hits + 1) / (n + 4), corr

    def target_score(self, target: str) -> float:
        parts = target.split("/")
        if len(parts) < 4:
            return 0.0
        region, _delay, _universe, dataset = parts[0], parts[1], parts[2], parts[3]
        counts = self._os_counts()
        gap = 1.0 / (1.0 + counts.get((region, dataset), 0))
        hit, corr_pen = self._target_stats(region, dataset)
        pyramid = float(self.cfg.get("radar", {}).get("pyramid_weight", 0.1))
        return gap * (1.0 - corr_pen) * hit * (1.0 + pyramid)

    def next_targets(self, k: int = 3) -> list[str]:
        targets = list(self.cfg.get("radar", {}).get("candidate_targets", []))
        if not targets:
            targets = list(self.cfg.get("daemon", {}).get("default_targets", []))
        scored = [(self.target_score(str(t)), str(t)) for t in targets]
        scored.sort(key=lambda x: x[0], reverse=True)
        return [t for _, t in scored[:k]]

    def report(self) -> str:
        lines = ["# 分散化雷达（T16）", ""]
        for target in self.next_targets(k=10):
            lines.append(f"- {target}: {self.target_score(target):.4f}")
        return "\n".join(lines)
