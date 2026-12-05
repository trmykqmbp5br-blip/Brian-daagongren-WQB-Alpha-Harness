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


    # --- P0-1: campaign <-> alphas_record bridge -----------------------------
    # SimRunner/gates/review write campaign facts on disk; the Web desk and the
    # submit preflight read alphas_record. Without a single writer bridging the
    # two, the desk was permanently empty and every live submit died on
    # "prod_corr is stale or missing". These methods are that bridge.

    # Never let a bridge write resurrect or downgrade a record that already left
    # the review stage.
    _FROZEN_STATUSES = ("SUBMITTED", "ACTIVE", "OS", "APPROVED", "BLUE")

    def upsert_campaign_candidate(
        self,
        alpha_id: str,
        *,
        campaign_dir: str | Path | None = None,
        expression: str = "",
        region: str = "USA",
        delay: int = 1,
        universe: str = "TOP3000",
        metrics: dict[str, Any] | None = None,
        status: str = "PENDING_REVIEW",
        prod_corr: float | None = None,
        prod_corr_at: str | None = None,
        self_corr: float | None = None,
        power_pool_corr: float | None = None,
        channel: str | None = None,
        dataset_id: str | None = None,
        simulation_mode: str | None = None,
    ) -> str:
        """Idempotently project one campaign candidate into alphas_record.

        Keyed by the canonical MD5 of (expression, settings), exactly like
        record_sim_result, so re-running a gate updates the same row instead of
        creating a second copy of the alpha. A record that already reached
        SUBMITTED/ACTIVE/OS (or was human-approved) is NEVER touched.
        """
        from wqb_harness.core.models import SimSettings

        from .schema import compute_alpha_md5

        if not alpha_id:
            raise ValueError("upsert_campaign_candidate requires alpha_id")
        m = dict(metrics or {})
        settings = SimSettings(
            region=str(region or "USA").upper(),
            universe=str(universe or "TOP3000").upper(),
            delay=int(delay if delay is not None else 1),
        )
        md5_hash = compute_alpha_md5(expression or "", settings)
        frozen = ",".join("?" for _ in self._FROZEN_STATUSES)
        stamp = _normalize_now(None).isoformat()
        sql = (
            "INSERT INTO alphas_record ("
            " md5_hash, alpha_id, expression, canonical_expression,"
            " region, universe, delay, neutralization, decay, truncation, max_trade,"
            " dataset_id, sharpe, fitness, turnover, margin, long_count, short_count,"
            " fail_ra_count, self_corr, prod_corr, self_corr_at, prod_corr_at,"
            " status, tier, campaign_dir, channel, power_pool_corr, simulation_mode"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
            " ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(md5_hash) DO UPDATE SET"
            "  alpha_id = COALESCE(excluded.alpha_id, alphas_record.alpha_id),"
            "  campaign_dir = COALESCE(excluded.campaign_dir, alphas_record.campaign_dir),"
            "  channel = COALESCE(excluded.channel, alphas_record.channel),"
            "  sharpe = COALESCE(excluded.sharpe, alphas_record.sharpe),"
            "  fitness = COALESCE(excluded.fitness, alphas_record.fitness),"
            "  turnover = COALESCE(excluded.turnover, alphas_record.turnover),"
            "  margin = COALESCE(excluded.margin, alphas_record.margin),"
            "  dataset_id = COALESCE(excluded.dataset_id, alphas_record.dataset_id),"
            "  self_corr = COALESCE(excluded.self_corr, alphas_record.self_corr),"
            "  self_corr_at = COALESCE(excluded.self_corr_at, alphas_record.self_corr_at),"
            "  prod_corr = COALESCE(excluded.prod_corr, alphas_record.prod_corr),"
            "  prod_corr_at = COALESCE(excluded.prod_corr_at, alphas_record.prod_corr_at),"
            "  power_pool_corr = COALESCE(excluded.power_pool_corr, alphas_record.power_pool_corr),"
            "  status = CASE WHEN alphas_record.status = 'PENDING_REVIEW'"
            " AND excluded.status = 'SIMULATED' THEN alphas_record.status"
            " ELSE excluded.status END,"
            # R1: FULL always supersedes QUICK, and a QUICK projection never
            # downgrades a row that already has a FULL measurement.
            "  simulation_mode = CASE WHEN excluded.simulation_mode = 'FULL'"
            " THEN 'FULL' ELSE COALESCE(alphas_record.simulation_mode, 'FULL') END"
            f" WHERE alphas_record.status NOT IN ({frozen})"
        )
        params = [
            md5_hash, str(alpha_id), expression or "", expression or "",
            settings.region, settings.universe, settings.delay,
            settings.neutralization, settings.decay, round(float(settings.truncation), 4),
            settings.max_trade, dataset_id,
            m.get("sharpe"), m.get("fitness"), m.get("turnover"), m.get("margin_bps"),
            m.get("long_count"), m.get("short_count"), 0,
            self_corr, prod_corr,
            stamp if self_corr is not None else None,
            prod_corr_at or (stamp if prod_corr is not None else None),
            str(status or "PENDING_REVIEW").upper(), 0,
            str(campaign_dir) if campaign_dir else None,
            str(channel).upper() if channel else None,
            power_pool_corr,
            str(simulation_mode or "FULL").strip().upper(),
            *self._FROZEN_STATUSES,
        ]
        with self._connect() as conn:
            conn.execute(sql, params)
        return md5_hash

    def update_alpha_corr(
        self,
        alpha_id: str,
        *,
        prod_corr: float | None = None,
        prod_corr_at: str | None = None,
        power_pool_corr: float | None = None,
        channel: str | None = None,
    ) -> int:
        """Stamp measured correlation numbers onto an existing record.

        prod_corr_at is written ONLY together with a fresh measurement: the submit
        preflight rejects a value whose timestamp is missing or stale, so
        refreshing the clock without a new number would be a silent bypass.
        """
        sets: list[str] = []
        params: list[Any] = []
        if prod_corr is not None:
            sets.append("prod_corr = ?")
            params.append(float(prod_corr))
            sets.append("prod_corr_at = ?")
            params.append(str(prod_corr_at or _normalize_now(None).isoformat()))
        if power_pool_corr is not None:
            sets.append("power_pool_corr = ?")
            params.append(float(power_pool_corr))
        if channel:
            sets.append("channel = ?")
            params.append(str(channel).upper())
        if not sets:
            return 0
        params.append(str(alpha_id))
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE alphas_record SET " + ", ".join(sets) + " WHERE alpha_id = ?",
                params,
            )
            return int(cur.rowcount or 0)

    def get_alpha_record(self, alpha_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM alphas_record WHERE alpha_id = ? ORDER BY id DESC LIMIT 1",
                (str(alpha_id),),
            ).fetchone()
        return dict(row) if row else None

    def record_review_decision(self, alpha_id: str, decision: str, reason: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO review_decisions (alpha_id, decision, reason) VALUES (?, ?, ?)",
                (alpha_id, decision, reason),
            )

