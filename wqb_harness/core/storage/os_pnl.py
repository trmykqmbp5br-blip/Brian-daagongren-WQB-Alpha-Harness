"""T21: storage mixin - os_pnl."""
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


class OsPnlMixin:
    """Mixin providing os_pnl storage operations."""

    def upsert_os_alpha_pnl(
        self,
        *,
        alpha_id: str,
        region: str,
        universe: str,
        delay: int,
        expression: str,
        submitted_at: str,
        pnl_series: dict[str, float],
        alpha_type: str = "REGULAR",
    ) -> None:
        sql = """
        INSERT INTO os_alphas_pnl (
            alpha_id, region, universe, delay, expression, submitted_at, pnl_json, alpha_type, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(alpha_id) DO UPDATE SET
            region = excluded.region,
            universe = excluded.universe,
            delay = excluded.delay,
            expression = excluded.expression,
            submitted_at = excluded.submitted_at,
            pnl_json = excluded.pnl_json,
            alpha_type = excluded.alpha_type,
            updated_at = CURRENT_TIMESTAMP
        """
        with self._connect() as conn:
            conn.execute(
                sql,
                (
                    alpha_id,
                    region.upper(),
                    universe.upper(),
                    int(delay),
                    expression,
                    submitted_at,
                    json.dumps(pnl_series, sort_keys=True),
                    str(alpha_type or "REGULAR").upper(),
                ),
            )


    def get_os_alpha_ids(self, region: str) -> set[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT alpha_id FROM os_alphas_pnl WHERE region = ?",
                (region.upper(),),
            ).fetchall()
        return {row["alpha_id"] for row in rows}


    def get_os_alpha_timestamps(self, region: str) -> dict[str, str]:
        """Return ``{alpha_id: updated_at}`` for cached OS alphas in ``region``."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT alpha_id, updated_at FROM os_alphas_pnl WHERE region = ?",
                (region.upper(),),
            ).fetchall()
        return {row["alpha_id"]: str(row["updated_at"] or "") for row in rows}


    def get_os_pnls(self, region: str, delay: int | None = None) -> dict[str, dict[str, float]]:
        sql = "SELECT alpha_id, pnl_json FROM os_alphas_pnl WHERE region = ?"
        params: list[Any] = [region.upper()]
        if delay is not None:
            sql += " AND delay = ?"
            params.append(int(delay))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return {row["alpha_id"]: json.loads(row["pnl_json"]) for row in rows}


    def get_all_os_pnls(self) -> dict[str, dict[str, float]]:
        """Return OS cumulative PnL for all regions (T05 all_regions baseline)."""
        with self._connect() as conn:
            rows = conn.execute("SELECT alpha_id, pnl_json FROM os_alphas_pnl").fetchall()
        return {row["alpha_id"]: json.loads(row["pnl_json"]) for row in rows}


    def get_ppa_pnls(self, region: str) -> dict[str, dict[str, float]]:
        """Return OS cumulative PnL for PowerPool alphas in ``region`` (for local PPAC checks)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT alpha_id, pnl_json FROM os_alphas_pnl "
                "WHERE region = ? AND UPPER(COALESCE(alpha_type, 'REGULAR')) IN ('POWER_POOL', 'PPA')",
                (region.upper(),),
            ).fetchall()
        return {row["alpha_id"]: json.loads(row["pnl_json"]) for row in rows}


    def update_alpha_score(self, alpha_id: str, result: Any) -> None:
        """Persist T05 portfolio score columns for an alpha record (idempotent)."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE alphas_record SET portfolio_delta_sharpe = ?, portfolio_score = ?, "
                "portfolio_max_corr = ?, score_version = ?, scored_at = CURRENT_TIMESTAMP "
                "WHERE alpha_id = ?",
                (
                    getattr(result, "delta_sharpe", None),
                    getattr(result, "score", None),
                    getattr(result, "max_corr", None),
                    getattr(result, "version", "v1"),
                    alpha_id,
                ),
            )


    def _family_for(
        self,
        tier: int,
        dataset_id: str | None,
        seed_id: int | None,
        parent_alpha_id: str | None,
        canonical_expr: str | None = None,
    ) -> str:
        if parent_alpha_id:
            with self._connect() as conn:
                found = conn.execute(
                    "SELECT family_id FROM alphas_record WHERE alpha_id = ?", (parent_alpha_id,)
                ).fetchone()
            if found and found["family_id"]:
                return str(found["family_id"])
        if seed_id is not None:
            return "seed:" + str(seed_id)
        if canonical_expr:
            try:
                from wqb_harness.core.ast_corrector import extract_identifiers
                _, flds = extract_identifiers(canonical_expr)
            except Exception:
                tokens = set(re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b", canonical_expr))
                flds = {t for t in tokens if t not in {"rank", "zscore", "quantile", "winsorize", "hump", "reverse", "add", "subtract", "multiply", "divide", "industry", "subindustry", "sector", "country", "market", "nan", "gaussian", "cauchy", "uniform"}}
            if flds:
                sig = hashlib.md5(",".join(sorted(flds)).encode("utf-8")).hexdigest()[:8]
                return f"fam:{dataset_id or 'ds'}:{sig}"
        if tier == 0:
            return "seed:" + str(seed_id or dataset_id or "tier0")
        return "seed:" + str(seed_id or parent_alpha_id or dataset_id or "unknown")

