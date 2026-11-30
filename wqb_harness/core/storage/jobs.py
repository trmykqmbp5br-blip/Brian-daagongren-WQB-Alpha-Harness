"""T21: storage mixin - jobs."""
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


class JobsMixin:
    """Mixin providing jobs storage operations."""

    def save_inflight_batch(
        self,
        *,
        batch_hash: str,
        location_url: str,
        expressions: list[str],
        settings_payload: dict[str, Any],
        status: str = "IN_FLIGHT",
    ) -> None:
        """Atomically persist `Location` URL immediately after `POST /simulations`."""
        sql = """
        INSERT INTO inflight_batches (
            batch_hash, location_url, expressions_json, settings_json, status, updated_at
        ) VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(batch_hash) DO UPDATE SET
            location_url = excluded.location_url,
            status = excluded.status,
            updated_at = CURRENT_TIMESTAMP
        """
        with self._connect() as conn:
            conn.execute(
                sql,
                (
                    batch_hash,
                    location_url,
                    json.dumps(expressions, ensure_ascii=False),
                    json.dumps(settings_payload, ensure_ascii=False, sort_keys=True),
                    status,
                ),
            )


    def get_inflight_batch(self, batch_hash: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM inflight_batches WHERE batch_hash = ?",
                (batch_hash,),
            ).fetchone()
        return dict(row) if row is not None else None


    def list_inflight_batches(self, *, status: str | None = "IN_FLIGHT") -> list[dict[str, Any]]:
        sql = "SELECT * FROM inflight_batches"
        params: list[Any] = []
        if status is not None:
            sql += " WHERE status = ?"
            params.append(status)
        sql += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


    def update_inflight_batch(
        self,
        batch_hash: str,
        *,
        status: str,
        children: list[str] | None = None,
        error_message: str | None = None,
    ) -> None:
        children_json = json.dumps(children, ensure_ascii=False) if children is not None else None
        with self._connect() as conn:
            conn.execute(
                "UPDATE inflight_batches SET status = ?, "
                "children_json = COALESCE(?, children_json), "
                "error_message = COALESCE(?, error_message), "
                "updated_at = CURRENT_TIMESTAMP WHERE batch_hash = ?",
                (status, children_json, error_message, batch_hash),
            )

