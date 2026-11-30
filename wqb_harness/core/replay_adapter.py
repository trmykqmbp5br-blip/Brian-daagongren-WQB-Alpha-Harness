"""T19: replay adapter backed by a copied production DB (no network)."""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Any

from wqb_harness.core.backup import backup_sqlite
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.core.wqb_adapter import WQBAdapter


class ReplayWQBAdapter(WQBAdapter):
    """Replay real recorded candidates; synthesize missing ones deterministically."""

    def __init__(self, source_db: Path, *, seed: int = 20261130, **kwargs: Any) -> None:
        work = Path(source_db).parent / "replay_work"
        self._replay_db = backup_sqlite(Path(source_db), work, tag="replay") or Path(source_db)
        cfg = kwargs.pop("config", None) or {}
        super().__init__(data_dir=work, config=cfg, session=object())
        self.storage = StorageManager(db_path=self._replay_db, config=cfg)
        self._rng = random.Random(seed)
        self._seed = seed

    def authenticate(self, allow_interactive_persona: bool = False, **_kwargs: Any) -> bool:
        return True

    def submit_multi_simulation(
        self, expressions: list[str], settings: SimSettings, **_kwargs: Any
    ) -> list[SimResult]:
        out: list[SimResult] = []
        with self.storage._connect() as conn:
            rows = {r["md5_hash"]: dict(r) for r in conn.execute("SELECT * FROM alphas_record").fetchall()}
        for expr in expressions:
            h = compute_alpha_md5(expr, settings)
            row = rows.get(h)
            if row:
                out.append(self._row_to_result(row, expr, settings))
            else:
                pool = [r for r in rows.values() if r.get("dataset_id") == getattr(settings, "dataset_id", None) or True]
                template = self._rng.choice(pool) if pool else None
                synthetic = self._row_to_result(template or {}, expr, settings)
                out.append(synthetic)
        return out

    def _row_to_result(self, row: dict[str, Any], expr: str, settings: SimSettings) -> SimResult:
        pnl = json.loads(row.get("pnl_json") or "{}")
        return SimResult(
            alpha_id=row.get("alpha_id") or ("REPLAY" + hashlib.md5(expr.encode()).hexdigest()[:5].upper()),
            expression=expr,
            settings=settings,
            sharpe=row.get("sharpe"),
            fitness=row.get("fitness"),
            turnover=row.get("turnover"),
            margin_bps=row.get("margin"),
            checks=json.loads(row.get("checks_json") or "[]"),
            pnl_series=pnl,
            yearly_stats=json.loads(row.get("yearly_stats_json") or "[]") or None,
        )

    def get_alpha_pnl(self, alpha_id: str) -> dict[str, float]:
        with self.storage._connect() as conn:
            row = conn.execute("SELECT pnl_json FROM alphas_record WHERE alpha_id = ?", (alpha_id,)).fetchone()
        return json.loads(row["pnl_json"] or "{}") if row else {}

    def check_prod_correlation(self, alpha_id: str) -> float:
        with self.storage._connect() as conn:
            row = conn.execute("SELECT prod_corr FROM alphas_record WHERE alpha_id = ?", (alpha_id,)).fetchone()
        if row and row["prod_corr"] is not None:
            return float(row["prod_corr"])
        return 0.5

    def mark_alpha_blue(self, alpha_id: str, description: str) -> bool:
        return True
