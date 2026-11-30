"""T21: storage mixin - official."""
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


class OfficialLimitsMixin:
    """Mixin providing official storage operations."""

    def upsert_official_check_limits(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        checks: list[dict[str, Any]] | None,
    ) -> None:
        """T07: persist name/limit pairs observed in platform checks."""
        if not checks:
            return
        rows: list[tuple[str, int, str, str, float]] = []
        for chk in checks:
            if not isinstance(chk, dict):
                continue
            name = str(chk.get("name") or "").strip().upper()
            limit = chk.get("limit")
            if not name or limit is None:
                continue
            try:
                rows.append((region.upper(), int(delay), universe.upper(), name, float(limit)))
            except (TypeError, ValueError):
                continue
        if not rows:
            return
        with self._connect() as conn:
            conn.executemany(
                "INSERT INTO official_check_limits (region, delay, universe, check_name, limit_value, last_seen_at) "
                "VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP) "
                "ON CONFLICT(region, delay, universe, check_name) DO UPDATE SET "
                "limit_value = excluded.limit_value, last_seen_at = CURRENT_TIMESTAMP",
                rows,
            )


    def get_official_limit(
        self, region: str, delay: int, universe: str, name: str, fallback: float
    ) -> float:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT limit_value FROM official_check_limits "
                "WHERE region = ? AND delay = ? AND universe = ? AND check_name = ?",
                (region.upper(), int(delay), universe.upper(), str(name).upper()),
            ).fetchone()
        return float(row["limit_value"]) if row else float(fallback)

