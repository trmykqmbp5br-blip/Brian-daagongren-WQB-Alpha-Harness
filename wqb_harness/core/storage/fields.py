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
        delay: int | None = None,
    ) -> int:
        clean_fids = sorted({str(fid).strip() for fid in field_ids if fid and str(fid).strip()})
        if not clean_fids:
            return 0
        n_fids = len(clean_fids)
        dly_val = int(delay) if delay is not None else None
        rows = [(region.upper(), fid, alpha_id, submitted_at, dly_val, n_fids) for fid in clean_fids]
        with self._connect() as conn:
            cur = conn.executemany(
                "INSERT INTO submitted_field_usage "
                "(region, field_id, alpha_id, submitted_at, delay, alpha_field_count) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(region, field_id, alpha_id) DO UPDATE SET "
                "delay = COALESCE(excluded.delay, submitted_field_usage.delay), "
                "alpha_field_count = COALESCE(excluded.alpha_field_count, submitted_field_usage.alpha_field_count)",
                rows,
            )
            return cur.rowcount

    def get_submitted_field_tiers(
        self,
        region: str,
        now: datetime | None = None,
        *,
        delay: int | None = None,
    ) -> dict[str, Any]:
        """Classify historical submitted fields into banned_90d, seen_fields (1-2), and heavy_fields (>=3)."""
        anti_cfg = self.cfg.get("anti_overfit_and_dedup", {})
        ban_days = int(anti_cfg.get("submitted_field_ban_days", 90))
        max_direct_ban_fields = int(anti_cfg.get("max_fields_for_direct_ban", 4))
        ref_now = _normalize_now(now)
        cutoff = ref_now - timedelta(days=ban_days)

        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT sfu.field_id, sfu.alpha_id, sfu.submitted_at,
                       COALESCE(sfu.delay, ar.delay, os.delay) AS eff_delay,
                       sfu.alpha_field_count
                FROM submitted_field_usage sfu
                LEFT JOIN (
                    SELECT alpha_id, MAX(delay) AS delay
                    FROM alphas_record
                    WHERE alpha_id IS NOT NULL
                    GROUP BY alpha_id
                ) ar ON ar.alpha_id = sfu.alpha_id
                LEFT JOIN os_alphas_pnl os ON os.alpha_id = sfu.alpha_id
                WHERE sfu.region = ?
                """,
                (region.upper(),),
            ).fetchall()

        alpha_field_counts: dict[str, int] = {}
        for row in rows:
            aid = str(row["alpha_id"] or "")
            if aid:
                alpha_field_counts[aid] = alpha_field_counts.get(aid, 0) + 1

        total_counts: dict[str, int] = {}
        recent_ban_weight: dict[str, float] = {}
        same_delay_focused_fields: set[str] = set()

        for row in rows:
            fid = row["field_id"]
            total_counts[fid] = total_counts.get(fid, 0) + 1
            row_delay = row["eff_delay"]
            stored_cnt = row["alpha_field_count"]
            aid = str(row["alpha_id"] or "")
            eff_cnt = (
                int(stored_cnt)
                if stored_cnt is not None and int(stored_cnt) > 0
                else alpha_field_counts.get(aid, 1)
            )
            if (delay is None or row_delay is None or int(row_delay) == int(delay)) and eff_cnt <= max_direct_ban_fields:
                same_delay_focused_fields.add(fid)

            try:
                sub_dt = _parse_iso_datetime(row["submitted_at"])
            except ValueError:
                continue
            if sub_dt < cutoff:
                continue

            if delay is not None and row_delay is not None and int(row_delay) != int(delay):
                # Cross-delay reuse is allowed by expression_gate and policed via strict SelfCorr <= 0.40
                continue

            ban_weight = 1.0 if eff_cnt <= max_direct_ban_fields else (1.0 / float(eff_cnt))
            recent_ban_weight[fid] = recent_ban_weight.get(fid, 0.0) + ban_weight

        banned_90d: set[str] = {fid for fid, w in recent_ban_weight.items() if w >= 1.0 - 1e-9}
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
            "same_delay_focused_fields": same_delay_focused_fields,
        }

    # ------------------------------------------------------------------
    # Station-1 AI dataset verdicts
    # ------------------------------------------------------------------
    def record_dataset_verdict(
        self,
        *,
        region: str,
        delay: int,
        dataset_id: str,
        verdict: str,
        reason: str = "",
        source: str = "station1_ai",
    ) -> None:
        """Append one AI dataset verdict (audit trail; never overwrites history)."""
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO dataset_verdicts (region, delay, dataset_id, verdict, reason, source) "
                    "VALUES (?,?,?,?,?,?)",
                    (str(region).upper(), int(delay), str(dataset_id),
                     str(verdict), str(reason)[:600], str(source)),
                )
        except Exception:  # pragma: no cover - verdict logging must never break a run
            pass

    def latest_dataset_verdicts(
        self,
        *,
        region: str,
        delay: int,
    ) -> dict[str, dict[str, Any]]:
        """Most recent verdict per dataset (used by the conductor to honour "abandon")."""
        out: dict[str, dict[str, Any]] = {}
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT dataset_id, verdict, reason, source, created_at FROM dataset_verdicts "
                    "WHERE region = ? AND delay = ? ORDER BY id ASC",
                    (str(region).upper(), int(delay)),
                ).fetchall()
        except Exception:  # pragma: no cover - old DB without the table
            return out
        for r in rows:
            out[str(r["dataset_id"])] = {
                "verdict": str(r["verdict"]),
                "reason": str(r["reason"] or ""),
                "source": str(r["source"] or ""),
                "created_at": str(r["created_at"] or ""),
            }
        return out

    def check_fields_allowed(
        self,
        fields: Iterable[str],
        region: str,
        now: datetime | None = None,
        *,
        delay: int | None = None,
    ) -> dict[str, Any]:
        """Validate candidate fields against the 90-day submitted field ban and usage tiers."""
        tiers = self.get_submitted_field_tiers(region, now=now, delay=delay)
        field_list = sorted(set(fields))

        banned = [f for f in field_list if f in tiers["banned_90d"]]
        seen = {f: tiers["seen_fields"][f] for f in field_list if f in tiers["seen_fields"]}
        heavy = {f: tiers["heavy_fields"][f] for f in field_list if f in tiers["heavy_fields"]}
        same_delay_focused = bool(set(field_list) & set(tiers.get("same_delay_focused_fields", set())))

        reasons: list[str] = []
        if banned:
            reasons.append(f"Fields banned within rolling 90-day window: {', '.join(banned)}")

        return {
            "allowed": len(banned) == 0,
            "banned_fields": banned,
            "seen_fields": seen,
            "heavy_fields": heavy,
            "uses_seen_field": bool(seen or heavy),
            "uses_same_delay_seen_field": same_delay_focused,
            "reasons": reasons,
        }

