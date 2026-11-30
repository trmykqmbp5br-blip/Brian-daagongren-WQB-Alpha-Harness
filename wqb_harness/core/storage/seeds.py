"""T21: storage mixin - seeds."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.backup import backup_sqlite

from .schema import compute_alpha_md5, DuplicateBatchError, _parse_iso_datetime, _normalize_now


class SeedsMixin:
    """Mixin providing seeds storage operations."""

    def insert_seed_signal(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        category: str,
        dataset_id: str,
        expression: str,
        hypothesis: str,
        fields: list[str],
        economic_mechanism: str | None = None,
        negative_control: str | None = None,
        status: str = "PENDING",
    ) -> int:
        sql = """
        INSERT INTO seed_signals (
            region, delay, universe, category, dataset_id,
            expression, hypothesis, economic_mechanism, negative_control,
            fields_json, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        with self._connect() as conn:
            cur = conn.execute(
                sql,
                (
                    region.upper(),
                    int(delay),
                    universe.upper(),
                    category,
                    dataset_id,
                    expression,
                    hypothesis,
                    economic_mechanism,
                    negative_control,
                    json.dumps(fields, ensure_ascii=False),
                    status,
                ),
            )
            return int(cur.lastrowid)


    def fetch_pending_seeds(
        self,
        *,
        region: str,
        delay: int | None = None,
        universe: str | None = None,
        dataset_id: str | None = None,
        limit: int | None = None,
        status: str = "PENDING",
    ) -> list[dict[str, Any]]:
        """Fetch seed signals matching filters, ordered by least explored first."""
        sql = "SELECT * FROM seed_signals WHERE region = ? AND status = ?"
        params: list[Any] = [region.upper(), status]
        if delay is not None:
            sql += " AND delay = ?"
            params.append(int(delay))
        if universe is not None:
            sql += " AND universe = ?"
            params.append(universe.upper())
        if dataset_id is not None:
            sql += " AND dataset_id = ?"
            params.append(dataset_id)
        sql += " ORDER BY times_explored ASC, id ASC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


    def get_existing_seed_expressions(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
    ) -> set[str]:
        """Return normalized whitespace-stripped expressions already stored in ``seed_signals``."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT expression FROM seed_signals "
                "WHERE region = ? AND delay = ? AND universe = ? AND dataset_id = ?",
                (region.upper(), int(delay), universe.upper(), dataset_id),
            ).fetchall()
        return {re.sub(r"\s+", "", str(r["expression"])) for r in rows}


    def mark_seed_explored(
        self,
        seed_id: int,
        *,
        best_sharpe: float | None = None,
        status: str | None = None,
        increment_explored: bool = True,
    ) -> None:
        """Update exploration counter, best Sharpe, and optional status on a seed signal."""
        sets: list[str] = []
        params: list[Any] = []
        if increment_explored:
            sets.append("times_explored = times_explored + 1")
        if best_sharpe is not None:
            sets.append("best_sharpe = MAX(COALESCE(best_sharpe, -999999.0), ?)")
            params.append(float(best_sharpe))
        if status is not None:
            sets.append("status = ?")
            params.append(status)
        if not sets:
            return
        params.append(int(seed_id))
        with self._connect() as conn:
            conn.execute(f"UPDATE seed_signals SET {', '.join(sets)} WHERE id = ?", params)

