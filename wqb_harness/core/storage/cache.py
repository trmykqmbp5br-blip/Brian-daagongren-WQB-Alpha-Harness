"""T21: storage mixin - cache."""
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


class CacheMixin:
    """Mixin providing cache storage operations."""

    def upsert_datafields_cache(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        fields: list[dict[str, Any]],
        instrument_type: str = "EQUITY",
        expected_count: int | None = None,
        payload_sha256: str | None = None,
    ) -> int:
        """Persist official dataset fields into ``datafields_cache`` and record snapshot integrity."""
        if not fields:
            return 0
        reg = region.upper()
        univ = universe.upper()
        inst = instrument_type.upper()
        d = int(delay)
        rows: list[tuple[Any, ...]] = []
        for f in fields:
            fid = str(f.get("id", "")).strip()
            if not fid:
                continue
            cat_val = f.get("category")
            cat_str = str(cat_val.get("id") or cat_val.get("name") or "") if isinstance(cat_val, dict) else str(cat_val or "")
            rows.append(
                (
                    reg,
                    d,
                    univ,
                    inst,
                    dataset_id,
                    fid,
                    str(f.get("type") or "MATRIX").upper(),
                    float(f["coverage"]) if f.get("coverage") is not None else None,
                    str(f.get("description") or ""),
                    cat_str,
                    int(f["userCount"]) if f.get("userCount") is not None else None,
                    int(f["alphaCount"]) if f.get("alphaCount") is not None else None,
                    float(f["pyramidMultiplier"]) if f.get("pyramidMultiplier") is not None else None,
                    json.dumps(f, ensure_ascii=False, default=str),
                )
            )
        if not rows:
            return 0
        sql = """
        INSERT INTO datafields_cache (
            region, delay, universe, instrument_type, dataset_id, field_id,
            field_type, coverage, description, category, user_count, alpha_count,
            pyramid_multiplier, raw_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(region, delay, universe, instrument_type, dataset_id, field_id) DO UPDATE SET
            field_type = excluded.field_type,
            coverage = excluded.coverage,
            description = excluded.description,
            category = excluded.category,
            user_count = excluded.user_count,
            alpha_count = excluded.alpha_count,
            pyramid_multiplier = excluded.pyramid_multiplier,
            raw_json = excluded.raw_json,
            updated_at = CURRENT_TIMESTAMP
        """
        sha = payload_sha256 or hashlib.sha256(
            json.dumps(sorted(str(r[5]) for r in rows), ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        exp_cnt = int(expected_count) if expected_count is not None else len(rows)
        is_comp = 1 if len(rows) >= exp_cnt else 0
        snap_sql = """
        INSERT INTO dataset_snapshots (
            region, delay, universe, instrument_type, dataset_id,
            expected_count, actual_count, payload_sha256, is_complete, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(region, delay, universe, instrument_type, dataset_id) DO UPDATE SET
            expected_count = excluded.expected_count,
            actual_count = excluded.actual_count,
            payload_sha256 = excluded.payload_sha256,
            is_complete = excluded.is_complete,
            updated_at = CURRENT_TIMESTAMP
        """
        with self._connect() as conn:
            conn.executemany(sql, rows)
            conn.execute(snap_sql, (reg, d, univ, inst, dataset_id, exp_cnt, len(rows), sha, is_comp))
        return len(rows)


    def get_cached_datafields(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        instrument_type: str = "EQUITY",
        data_type: str = "ALL",
        stale_days: int | None = None,
        now: datetime | None = None,
        require_complete: bool = True,
    ) -> list[dict[str, Any]]:
        """Read cached official fields from SQLite if present, complete, and within ``stale_days``."""
        max_days = (
            int(stale_days)
            if stale_days is not None
            else int(self.cfg.get("datafields_cache", {}).get("stale_days", 14))
        )
        reg = region.upper()
        dly = int(delay)
        univ = universe.upper()
        inst = instrument_type.upper()

        if require_complete:
            with self._connect() as conn:
                snap = conn.execute(
                    "SELECT is_complete FROM dataset_snapshots "
                    "WHERE region = ? AND delay = ? AND universe = ? AND instrument_type = ? AND dataset_id = ?",
                    (reg, dly, univ, inst, dataset_id),
                ).fetchone()
            if snap is not None and int(snap["is_complete"]) == 0:
                return []

        sql = (
            "SELECT * FROM datafields_cache "
            "WHERE region = ? AND delay = ? AND universe = ? AND instrument_type = ? AND dataset_id = ?"
        )
        params: list[Any] = [reg, dly, univ, inst, dataset_id]
        if data_type and data_type.upper() != "ALL":
            sql += " AND field_type = ?"
            params.append(data_type.upper())
        sql += " ORDER BY field_id ASC"

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        if not rows:
            return []

        if max_days > 0:
            ref_now = _normalize_now(now)
            cutoff = ref_now - timedelta(days=max_days)
            newest_str = max(str(r["updated_at"] or "") for r in rows)
            if newest_str:
                try:
                    if _parse_iso_datetime(newest_str) < cutoff:
                        return []
                except ValueError:
                    pass

        results: list[dict[str, Any]] = []
        for r in rows:
            raw_str = r["raw_json"]
            if raw_str:
                try:
                    parsed = json.loads(raw_str)
                    if isinstance(parsed, dict):
                        results.append(parsed)
                        continue
                except Exception:
                    pass
            results.append(
                {
                    "id": r["field_id"],
                    "type": r["field_type"],
                    "coverage": r["coverage"],
                    "description": r["description"],
                    "category": r["category"],
                    "userCount": r["user_count"],
                    "alphaCount": r["alpha_count"],
                    "pyramidMultiplier": r["pyramid_multiplier"],
                }
            )
        return results

