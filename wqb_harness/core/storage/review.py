"""T21: storage mixin - review."""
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


class ReviewMixin:
    """Mixin providing review storage operations."""

    def list_pending_review(self, region: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM alphas_record WHERE status = 'PENDING_REVIEW'"
        params: list[Any] = []
        if region:
            sql += " AND region = ?"
            params.append(region.upper())
        sql += " ORDER BY COALESCE(portfolio_score, -999) DESC, id DESC"
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]


    def record_review_decision(self, alpha_id: str, decision: str, reason: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO review_decisions (alpha_id, decision, reason) VALUES (?, ?, ?)",
                (alpha_id, decision, reason),
            )

