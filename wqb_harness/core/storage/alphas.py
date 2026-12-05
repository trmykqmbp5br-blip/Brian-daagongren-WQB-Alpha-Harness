"""T21: storage mixin - alphas."""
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


def _now_iso() -> str:
    """UTC ISO-8601 timestamp used for correlation observation stamps (A2)."""
    return datetime.now(timezone.utc).isoformat()


class AlphasMixin:
    """Mixin providing alphas storage operations."""

    def record_sim_result(
        self,
        result: SimResult,
        *,
        canonical_expression: str | None = None,
        dataset_id: str | None = None,
        seed_id: int | None = None,
        parent_alpha_id: str | None = None,
        parent_alpha_ids: list[str] | None = None,
        fail_ra_count: int = 0,
        self_corr: float | None = None,
        prod_corr: float | None = None,
        status: str = "SIMULATED",
        tier: int = 0,
        review_json: str | None = None,
        rank_sign_ratio: float | None = None,
        family_id: str | None = None,
        template_id: str | None = None,
        slot_type: str | None = None,
        dsr: float | None = None,
    ) -> str:
        """Insert or update a simulation record keyed by canonical MD5 hash."""
        canonical = canonical_expression or result.expression
        md5_hash = compute_alpha_md5(canonical, result.settings)
        checks_json = json.dumps(result.checks, ensure_ascii=False) if result.checks is not None else None
        yearly_json = (
            json.dumps(result.yearly_stats, ensure_ascii=False)
            if result.yearly_stats is not None
            else None
        )
        eff_parent_id = parent_alpha_id or (str(parent_alpha_ids[0]) if parent_alpha_ids else None)
        parent_ids_json = (
            json.dumps([str(p) for p in parent_alpha_ids], ensure_ascii=False)
            if parent_alpha_ids
            else None
        )
        eff_family_id = family_id or self._family_for(tier, dataset_id, seed_id, eff_parent_id, canonical)
        eff_slot_type = str(slot_type or "RA").upper()
        # A2: stamp only the correlation values that actually arrive in THIS write, so an
        # observation time can never be refreshed without a new measurement.
        self_corr_at_val = _now_iso() if self_corr is not None else None
        prod_corr_at_val = _now_iso() if prod_corr is not None else None

        sql = """
        INSERT INTO alphas_record (
            md5_hash, alpha_id, expression, canonical_expression,
            region, universe, delay, neutralization, decay, truncation, max_trade,
            dataset_id, seed_id, parent_alpha_id, parent_alpha_ids_json,
            sharpe, fitness, turnover, margin, long_count, short_count,
            fail_ra_count, self_corr, prod_corr, self_corr_at, prod_corr_at,
            status, checks_json, yearly_stats_json,
            tier, review_json, rank_sign_ratio, pnl_json, family_id, template_id, slot_type, dsr,
            simulation_mode
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(md5_hash) DO UPDATE SET
            alpha_id = COALESCE(excluded.alpha_id, alphas_record.alpha_id),
            sharpe = COALESCE(excluded.sharpe, alphas_record.sharpe),
            fitness = COALESCE(excluded.fitness, alphas_record.fitness),
            turnover = COALESCE(excluded.turnover, alphas_record.turnover),
            margin = COALESCE(excluded.margin, alphas_record.margin),
            long_count = COALESCE(excluded.long_count, alphas_record.long_count),
            short_count = COALESCE(excluded.short_count, alphas_record.short_count),
            fail_ra_count = excluded.fail_ra_count,
            self_corr = COALESCE(excluded.self_corr, alphas_record.self_corr),
            prod_corr = COALESCE(excluded.prod_corr, alphas_record.prod_corr),
            self_corr_at = COALESCE(excluded.self_corr_at, alphas_record.self_corr_at),
            prod_corr_at = COALESCE(excluded.prod_corr_at, alphas_record.prod_corr_at),
            status = excluded.status,
            checks_json = COALESCE(excluded.checks_json, alphas_record.checks_json),
            yearly_stats_json = COALESCE(excluded.yearly_stats_json, alphas_record.yearly_stats_json),
            tier = excluded.tier,
            review_json = COALESCE(excluded.review_json, alphas_record.review_json),
            rank_sign_ratio = COALESCE(excluded.rank_sign_ratio, alphas_record.rank_sign_ratio),
            pnl_json = COALESCE(excluded.pnl_json, alphas_record.pnl_json),
            parent_alpha_ids_json = COALESCE(excluded.parent_alpha_ids_json, alphas_record.parent_alpha_ids_json),
            family_id = COALESCE(excluded.family_id, alphas_record.family_id),
            template_id = COALESCE(excluded.template_id, alphas_record.template_id),
            slot_type = COALESCE(excluded.slot_type, alphas_record.slot_type),
            dsr = COALESCE(excluded.dsr, alphas_record.dsr),
            simulation_mode = CASE
                WHEN excluded.simulation_mode = 'FULL' THEN 'FULL'
                ELSE COALESCE(alphas_record.simulation_mode, 'FULL') END
        """
        params = (
            md5_hash,
            result.alpha_id,
            result.expression,
            canonical,
            result.settings.region,
            result.settings.universe,
            result.settings.delay,
            result.settings.neutralization,
            result.settings.decay,
            round(float(result.settings.truncation), 4),
            result.settings.max_trade,
            dataset_id,
            seed_id,
            eff_parent_id,
            parent_ids_json,
            result.sharpe,
            result.fitness,
            result.turnover,
            result.margin_bps,
            result.long_count,
            result.short_count,
            int(fail_ra_count),
            self_corr,
            prod_corr,
            self_corr_at_val,
            prod_corr_at_val,
            status,
            checks_json,
            yearly_json,
            int(tier),
            review_json,
            rank_sign_ratio,
            json.dumps(result.pnl_series, ensure_ascii=False) if result.pnl_series else None,
            eff_family_id,
            template_id,
            eff_slot_type,
            dsr,
            str(getattr(result.settings, "simulation_mode", "") or "FULL").strip().upper(),
        )
        with self._connect() as conn:
            conn.execute(sql, params)
        self.upsert_official_check_limits(
            region=result.settings.region,
            delay=result.settings.delay,
            universe=result.settings.universe,
            checks=result.checks,
        )
        return md5_hash


    def get_existing_md5_modes(self, md5_hashes: Iterable[str]) -> dict[str, str]:
        """R1: map every KNOWN md5 -> the STRONGEST simulation mode on record.

        A row that ran FULL reports FULL even if a QUICK run happened first (the
        column keeps the stronger value on conflict), so the caller only has to
        answer one question: "has this exact expression already been simulated at
        FULL quality?" Anything weaker is promotable exactly once.
        """
        hashes = [h for h in dict.fromkeys(md5_hashes) if h]
        if not hashes:
            return {}
        placeholders = ",".join("?" for _ in hashes)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT md5_hash, COALESCE(simulation_mode, 'FULL') AS mode "
                f"FROM alphas_record WHERE md5_hash IN ({placeholders})",
                hashes,
            ).fetchall()
        return {
            str(row["md5_hash"]): str(row["mode"] or "FULL").strip().upper()
            for row in rows
        }

    def get_existing_md5_set(self, md5_hashes: Iterable[str]) -> set[str]:
        hashes = list(set(md5_hashes))
        if not hashes:
            return set()
        placeholders = ",".join("?" for _ in hashes)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT md5_hash FROM alphas_record WHERE md5_hash IN ({placeholders})",
                hashes,
            ).fetchall()
        return {row["md5_hash"] for row in rows}


    def get_alpha_by_md5(self, md5_hash: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM alphas_record WHERE md5_hash = ?", (md5_hash,)).fetchone()
        return dict(row) if row is not None else None


    def filter_batch_duplicates(
        self,
        candidates: list[AlphaCandidate],
    ) -> tuple[list[AlphaCandidate], list[dict[str, Any]]]:
        """Filter out candidates whose MD5 fingerprint already exists in history or earlier in the batch.

        Raises:
            DuplicateBatchError: When duplicate count exceeds ``max_duplicates_per_batch``.
        """
        max_dups = int(self.cfg.get("anti_overfit_and_dedup", {}).get("max_duplicates_per_batch", 2))
        if not candidates:
            return [], []

        candidate_hashes = [compute_alpha_md5(c.expression, c.settings) for c in candidates]
        placeholders = ",".join("?" for _ in candidate_hashes)

        existing_map: dict[str, dict[str, Any]] = {}
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT md5_hash, alpha_id, expression, canonical_expression, sharpe, status "
                f"FROM alphas_record WHERE md5_hash IN ({placeholders})",
                candidate_hashes,
            ).fetchall()
            for row in rows:
                existing_map[row["md5_hash"]] = dict(row)

        fresh: list[AlphaCandidate] = []
        duplicates: list[dict[str, Any]] = []
        seen_in_batch: dict[str, AlphaCandidate] = {}

        for cand, md5_hash in zip(candidates, candidate_hashes):
            if md5_hash in existing_map:
                rec = dict(existing_map[md5_hash])
                rec["source"] = "history"
                duplicates.append(rec)
            elif md5_hash in seen_in_batch:
                duplicates.append(
                    {
                        "md5_hash": md5_hash,
                        "alpha_id": None,
                        "expression": cand.expression,
                        "canonical_expression": seen_in_batch[md5_hash].expression,
                        "sharpe": None,
                        "status": "IN_BATCH_DUPLICATE",
                        "source": "batch",
                    }
                )
            else:
                seen_in_batch[md5_hash] = cand
                fresh.append(cand)

        if len(duplicates) > max_dups:
            summary_lines = [
                f"- expr={d.get('expression')} | alpha_id={d.get('alpha_id')} | sharpe={d.get('sharpe')}"
                for d in duplicates
            ]
            msg = (
                f"Batch rejected: {len(duplicates)} duplicate candidates exceeded "
                f"max_duplicates_per_batch={max_dups}.\nMatched historical records:\n"
                + "\n".join(summary_lines)
            )
            raise DuplicateBatchError(msg, duplicates=duplicates)

        return fresh, duplicates

