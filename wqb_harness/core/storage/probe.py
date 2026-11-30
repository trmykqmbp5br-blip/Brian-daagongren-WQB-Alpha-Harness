"""T21: storage mixin - probe."""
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


class ProbeMixin:
    """Mixin providing probe storage operations."""

    def upsert_field_probe_profile(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        field_id: str,
        base_coverage: float | None,
        nonzero_coverage: float | None,
        update_frequency: str,
        bounds_gt1_ratio: float | None = None,
        probe_details: dict[str, Any] | None = None,
    ) -> None:
        sql = """
        INSERT INTO field_probe_profiles (
            region, delay, universe, dataset_id, field_id,
            base_coverage, nonzero_coverage, update_frequency, bounds_gt1_ratio,
            probe_details_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(region, delay, universe, dataset_id, field_id) DO UPDATE SET
            base_coverage = excluded.base_coverage,
            nonzero_coverage = excluded.nonzero_coverage,
            update_frequency = excluded.update_frequency,
            bounds_gt1_ratio = excluded.bounds_gt1_ratio,
            probe_details_json = excluded.probe_details_json,
            updated_at = CURRENT_TIMESTAMP
        """
        with self._connect() as conn:
            conn.execute(
                sql,
                (
                    region.upper(),
                    int(delay),
                    universe.upper(),
                    dataset_id,
                    field_id,
                    base_coverage,
                    nonzero_coverage,
                    update_frequency,
                    bounds_gt1_ratio,
                    json.dumps(probe_details or {}, ensure_ascii=False),
                ),
            )


    def get_field_probe_profiles(
        self,
        *,
        region: str,
        dataset_id: str | None = None,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM field_probe_profiles WHERE region = ?"
        params: list[Any] = [region.upper()]
        if dataset_id:
            sql += " AND dataset_id = ?"
            params.append(dataset_id)
        sql += " ORDER BY field_id ASC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

