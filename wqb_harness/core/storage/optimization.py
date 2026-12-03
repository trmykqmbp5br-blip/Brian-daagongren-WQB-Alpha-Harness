"""T21: storage mixin - optimization."""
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


class OptimizationMixin:
    """Mixin providing optimization storage operations."""

    def fetch_alphas_by_tier(
        self,
        *,
        region: str,
        dataset_id: str | None = None,
        tier: int | None = None,
        exclude_tiers: Iterable[int] | None = None,
        statuses: Iterable[str] | None = None,
        min_sharpe: float | None = None,
        min_fitness: float | None = None,
        min_margin_bps: float | None = None,
        max_fail_ra: int | None = None,
        unaudited_only: bool = False,
    ) -> list[dict[str, Any]]:
        """Query ``alphas_record`` filtered by region, dataset, tier, status, and metric floors."""
        sql = "SELECT * FROM alphas_record WHERE region = ?"
        params: list[Any] = [region.upper()]
        if dataset_id is not None:
            sql += " AND dataset_id = ?"
            params.append(dataset_id)
        if tier is not None:
            sql += " AND tier = ?"
            params.append(int(tier))
        if exclude_tiers:
            ex = [int(t) for t in exclude_tiers]
            sql += f" AND tier NOT IN ({','.join('?' for _ in ex)})"
            params.extend(ex)
        if statuses:
            st = list(statuses)
            sql += f" AND status IN ({','.join('?' for _ in st)})"
            params.extend(st)
        if min_sharpe is not None:
            sql += " AND sharpe IS NOT NULL AND sharpe >= ?"
            params.append(float(min_sharpe))
        if min_fitness is not None:
            sql += " AND fitness IS NOT NULL AND fitness >= ?"
            params.append(float(min_fitness))
        if min_margin_bps is not None:
            sql += " AND margin IS NOT NULL AND margin >= ?"
            params.append(float(min_margin_bps))
        if max_fail_ra is not None:
            sql += " AND fail_ra_count <= ?"
            params.append(int(max_fail_ra))
        if unaudited_only:
            sql += (
                " AND status NOT IN ('BLUE', 'SUBMITTED', 'APPROVED', 'REJECTED', "
                "'REJECTED_BY_USER', 'ERROR', 'PENDING_REVIEW', 'QUICK_SIMULATED', 'QUICK_CANDIDATE', 'QUICK_PROMOTED') "
                "AND (long_count IS NULL OR COALESCE(long_count, 0) + COALESCE(short_count, 0) >= 50) "
                "AND review_json IS NULL"
            )
        sql += " ORDER BY COALESCE(sharpe, -999999.0) DESC, id ASC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


    def update_alpha_audit_result(
        self,
        *,
        alpha_id: str | None = None,
        md5_hash: str | None = None,
        status: str | None = None,
        self_corr: float | None = None,
        prod_corr: float | None = None,
        rank_sign_ratio: float | None = None,
        review_json: str | None = None,
    ) -> int:
        """Update audit metrics, status, and AI review JSON for an alpha record."""
        if not alpha_id and not md5_hash:
            raise ValueError("Either alpha_id or md5_hash must be provided")
        sets: list[str] = []
        params: list[Any] = []
        if status is not None:
            sets.append("status = ?")
            params.append(status)
        if self_corr is not None:
            sets.append("self_corr = ?")
            params.append(float(self_corr))
        if prod_corr is not None:
            sets.append("prod_corr = ?")
            params.append(float(prod_corr))
        if rank_sign_ratio is not None:
            sets.append("rank_sign_ratio = ?")
            params.append(float(rank_sign_ratio))
        if review_json is not None:
            sets.append("review_json = ?")
            params.append(review_json)
        if not sets:
            return 0
        where_col = "md5_hash" if md5_hash else "alpha_id"
        params.append(md5_hash if md5_hash else alpha_id)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE alphas_record SET {', '.join(sets)} WHERE {where_col} = ?",
                params,
            )
            return cur.rowcount


    def sample_evolution_context(
        self,
        region: str,
        *,
        top_k: int = 5,
        random_k: int = 20,
    ) -> dict[str, list[dict[str, Any]]]:
        """Return Top-K benchmark alphas + Random-K potential history for Phase 3 single-step evolution."""
        with self._connect() as conn:
            top_rows = conn.execute(
                "SELECT * FROM alphas_record WHERE region = ? AND sharpe IS NOT NULL "
                "AND status NOT IN ('REJECTED', 'ERROR', 'QUICK_PROMOTED') "
                "AND (long_count IS NULL OR COALESCE(long_count, 0) + COALESCE(short_count, 0) >= 50) "
                "ORDER BY sharpe DESC LIMIT ?",
                (region.upper(), int(top_k)),
            ).fetchall()
            top_ids = [r["id"] for r in top_rows]

            if top_ids:
                placeholders = ",".join("?" for _ in top_ids)
                rand_rows = conn.execute(
                    f"SELECT * FROM alphas_record WHERE region = ? AND sharpe IS NOT NULL "
                    f"AND status NOT IN ('REJECTED', 'ERROR', 'QUICK_PROMOTED') "
                    f"AND (long_count IS NULL OR COALESCE(long_count, 0) + COALESCE(short_count, 0) >= 50) "
                    f"AND id NOT IN ({placeholders}) ORDER BY RANDOM() LIMIT ?",
                    [region.upper(), *top_ids, int(random_k)],
                ).fetchall()
            else:
                rand_rows = conn.execute(
                    "SELECT * FROM alphas_record WHERE region = ? AND sharpe IS NOT NULL "
                    "AND status NOT IN ('REJECTED', 'ERROR', 'QUICK_PROMOTED') "
                    "AND (long_count IS NULL OR COALESCE(long_count, 0) + COALESCE(short_count, 0) >= 50) "
                    "ORDER BY RANDOM() LIMIT ?",
                    (region.upper(), int(random_k)),
                ).fetchall()

        return {
            "top_benchmarks": [dict(r) for r in top_rows],
            "random_history": [dict(r) for r in rand_rows],
        }


    def get_alpha_by_id(self, alpha_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM alphas_record WHERE alpha_id = ? ORDER BY id DESC LIMIT 1",
                (alpha_id,),
            ).fetchone()
        return dict(row) if row is not None else None


    def count_optimization_rounds(self, parent_alpha_id: str) -> int:
        """Count distinct optimization tasks (rounds) already executed for a parent alpha."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(DISTINCT task_id) AS cnt FROM optimization_runs WHERE parent_alpha_id = ?",
                (parent_alpha_id,),
            ).fetchone()
        return int(row["cnt"]) if row is not None else 0


    def record_optimization_run(
        self,
        *,
        task_id: str,
        region: str,
        category: str,
        dataset_id: str,
        parent_alpha_id: str,
        symptom_code: str,
        slot_index: int,
        slot_type: str,
        prescription_id: str | None,
        tactic_signature: str,
        child_expression: str,
        child_alpha_id: str | None,
        parent_sharpe: float | None,
        child_sharpe: float | None,
        parent_margin_bps: float | None,
        child_margin_bps: float | None,
        parent_fail_ra_count: int | None,
        child_fail_ra_count: int | None,
        parent_self_corr: float | None,
        child_self_corr: float | None,
        delta_gate_passed: bool = False,
        distilled: bool = False,
    ) -> int:
        delta_sharpe = (
            round(float(child_sharpe) - float(parent_sharpe), 6)
            if child_sharpe is not None and parent_sharpe is not None
            else None
        )
        delta_margin = (
            round(float(child_margin_bps) - float(parent_margin_bps), 6)
            if child_margin_bps is not None and parent_margin_bps is not None
            else None
        )
        ra_cleared = (
            1
            if (parent_fail_ra_count is not None and parent_fail_ra_count > 0 and child_fail_ra_count == 0)
            else 0
        )
        sql = """
        INSERT INTO optimization_runs (
            task_id, region, category, dataset_id, parent_alpha_id, symptom_code,
            slot_index, slot_type, prescription_id, tactic_signature,
            child_expression, child_alpha_id,
            parent_sharpe, child_sharpe, delta_sharpe,
            parent_margin_bps, child_margin_bps, delta_margin_bps,
            parent_fail_ra_count, child_fail_ra_count, ra_cleared,
            parent_self_corr, child_self_corr,
            delta_gate_passed, distilled
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            task_id,
            region.upper(),
            category,
            dataset_id,
            parent_alpha_id,
            symptom_code.upper(),
            int(slot_index),
            slot_type,
            prescription_id,
            tactic_signature,
            child_expression,
            child_alpha_id,
            parent_sharpe,
            child_sharpe,
            delta_sharpe,
            parent_margin_bps,
            child_margin_bps,
            delta_margin,
            parent_fail_ra_count,
            child_fail_ra_count,
            ra_cleared,
            parent_self_corr,
            child_self_corr,
            1 if delta_gate_passed else 0,
            1 if distilled else 0,
        )
        with self._connect() as conn:
            cur = conn.execute(sql, params)
            return int(cur.lastrowid)


    def fetch_undistilled_breakthroughs(
        self,
        *,
        region: str | None = None,
        dataset_id: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch optimization runs that passed Delta Gate and have not yet been distilled.

        ``limit`` caps one distillation round. Batching matters: a single envelope
        carrying every breakthrough (56 were found in the 2026-12-03 audit) becomes an
        all-or-nothing task - if it is never completed, nothing is learned at all.
        """
        sql = "SELECT * FROM optimization_runs WHERE delta_gate_passed = 1 AND distilled = 0"
        params: list[Any] = []
        if region:
            sql += " AND region = ?"
            params.append(region.upper())
        if dataset_id:
            sql += " AND dataset_id = ?"
            params.append(dataset_id)
        sql += " ORDER BY id ASC"
        if limit is not None and int(limit) > 0:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


    def mark_optimization_runs_distilled(self, run_ids: Iterable[int]) -> int:
        ids = [int(i) for i in run_ids]
        if not ids:
            return 0
        placeholders = ",".join("?" for _ in ids)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE optimization_runs SET distilled = 1 WHERE id IN ({placeholders})",
                ids,
            )
            return cur.rowcount


    def update_blocker_streak(
        self,
        *,
        region: str,
        category: str,
        dataset_id: str,
        symptom_code: str,
        tactic_signature: str,
        failed: bool,
        evidence: str = "",
        parent_alpha_id: str | None = None,
    ) -> dict[str, Any]:
        """Increment or reset fail_count & distinct_parents in ``blocker_streaks`` and return the updated row."""
        reg = region.upper()
        sym = symptom_code.upper()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM blocker_streaks WHERE region = ? AND category = ? AND dataset_id = ? "
                "AND symptom_code = ? AND tactic_signature = ?",
                (reg, category, dataset_id, sym, tactic_signature),
            ).fetchone()

            if existing is None:
                new_count = 1 if failed else 0
                parents_set = {str(parent_alpha_id)} if (failed and parent_alpha_id) else set()
                parents_json = json.dumps(sorted(parents_set), ensure_ascii=False)
                conn.execute(
                    "INSERT INTO blocker_streaks "
                    "(region, category, dataset_id, symptom_code, tactic_signature, fail_count, distinct_parents_json, last_evidence, promoted_to_blocker) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (reg, category, dataset_id, sym, tactic_signature, new_count, parents_json, evidence),
                )
            else:
                if failed:
                    new_count = int(existing["fail_count"]) + 1
                    try:
                        prev_parents = set(json.loads(existing["distinct_parents_json"] or "[]"))
                    except Exception:
                        prev_parents = set()
                    if parent_alpha_id:
                        prev_parents.add(str(parent_alpha_id))
                    parents_json = json.dumps(sorted(prev_parents), ensure_ascii=False)
                else:
                    new_count = 0
                    parents_json = "[]"
                conn.execute(
                    "UPDATE blocker_streaks SET fail_count = ?, distinct_parents_json = ?, "
                    "last_evidence = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (new_count, parents_json, evidence, int(existing["id"])),
                )

            row = conn.execute(
                "SELECT * FROM blocker_streaks WHERE region = ? AND category = ? AND dataset_id = ? "
                "AND symptom_code = ? AND tactic_signature = ?",
                (reg, category, dataset_id, sym, tactic_signature),
            ).fetchone()
        out = dict(row)
        try:
            out["distinct_parents"] = json.loads(out.get("distinct_parents_json") or "[]")
        except Exception:
            out["distinct_parents"] = []
        out["distinct_parent_count"] = len(out["distinct_parents"])
        return out


    def count_distinct_positive_parents(
        self,
        *,
        region: str,
        symptom_code: str,
        tactic_signature: str,
    ) -> int:
        """Count distinct parent alphas where a tactic passed the Delta Gate."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(DISTINCT parent_alpha_id) AS cnt FROM optimization_runs "
                "WHERE region = ? AND symptom_code = ? AND tactic_signature = ? AND delta_gate_passed = 1",
                (region.upper(), symptom_code.upper(), tactic_signature),
            ).fetchone()
        return int(row["cnt"]) if row is not None else 0


    def mark_blocker_promoted(self, streak_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE blocker_streaks SET promoted_to_blocker = 1, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (int(streak_id),),
            )

