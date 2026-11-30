"""T21: storage mixin - fields."""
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


class FieldsMixin:
    """Mixin providing fields storage operations."""

    def record_submitted_field_usage(
        self,
        *,
        region: str,
        field_ids: Iterable[str],
        alpha_id: str,
        submitted_at: str,
    ) -> int:
        rows = [(region.upper(), fid, alpha_id, submitted_at) for fid in field_ids if fid]
        if not rows:
            return 0
        with self._connect() as conn:
            cur = conn.executemany(
                "INSERT OR IGNORE INTO submitted_field_usage (region, field_id, alpha_id, submitted_at) "
                "VALUES (?, ?, ?, ?)",
                rows,
            )
            return cur.rowcount


    def get_submitted_field_tiers(
        self,
        region: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Classify historical submitted fields into banned_90d, seen_fields (1-2), and heavy_fields (>=3)."""
        ban_days = int(self.cfg.get("anti_overfit_and_dedup", {}).get("submitted_field_ban_days", 90))
        ref_now = _normalize_now(now)
        cutoff = ref_now - timedelta(days=ban_days)

        with self._connect() as conn:
            rows = conn.execute(
                "SELECT field_id, submitted_at FROM submitted_field_usage WHERE region = ?",
                (region.upper(),),
            ).fetchall()

        total_counts: dict[str, int] = {}
        banned_90d: set[str] = set()

        for row in rows:
            fid = row["field_id"]
            total_counts[fid] = total_counts.get(fid, 0) + 1
            try:
                sub_dt = _parse_iso_datetime(row["submitted_at"])
            except ValueError:
                continue
            if sub_dt >= cutoff:
                banned_90d.add(fid)

        seen_fields: dict[str, int] = {}
        heavy_fields: dict[str, int] = {}

        for fid, count in total_counts.items():
            if count >= 3:
                heavy_fields[fid] = count
            elif fid not in banned_90d and 1 <= count <= 2:
                seen_fields[fid] = count

        return {
            "banned_90d": banned_90d,
            "seen_fields": seen_fields,
            "heavy_fields": heavy_fields,
        }


    def check_fields_allowed(
        self,
        fields: Iterable[str],
        region: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Validate candidate fields against the 90-day submitted field ban and usage tiers."""
        tiers = self.get_submitted_field_tiers(region, now=now)
        field_list = sorted(set(fields))

        banned = [f for f in field_list if f in tiers["banned_90d"]]
        seen = {f: tiers["seen_fields"][f] for f in field_list if f in tiers["seen_fields"]}
        heavy = {f: tiers["heavy_fields"][f] for f in field_list if f in tiers["heavy_fields"]}

        reasons: list[str] = []
        if banned:
            reasons.append(f"Fields banned within rolling 90-day window: {', '.join(banned)}")

        return {
            "allowed": len(banned) == 0,
            "banned_fields": banned,
            "seen_fields": seen,
            "heavy_fields": heavy,
            "uses_seen_field": bool(seen or heavy),
            "reasons": reasons,
        }

