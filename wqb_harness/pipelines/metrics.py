"""T14: funnel and ROI metrics aggregated from existing tables (no new event tables)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from wqb_harness.core.storage import StorageManager


def _since(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=int(days))).isoformat()


def daily_funnel(storage: StorageManager, days: int = 30) -> list[dict[str, Any]]:
    with storage._connect() as conn:
        rows = conn.execute(
            "SELECT substr(created_at,1,10) AS day, COUNT(*) AS sims, "
            "SUM(CASE WHEN alpha_id IS NOT NULL THEN 1 ELSE 0 END) AS with_result, "
            "SUM(CASE WHEN status='PROMISING' THEN 1 ELSE 0 END) AS promising, "
            "SUM(CASE WHEN status='PENDING_REVIEW' THEN 1 ELSE 0 END) AS pending_review, "
            "SUM(CASE WHEN status='APPROVED' THEN 1 ELSE 0 END) AS approved, "
            "SUM(CASE WHEN status='APPROVED' THEN COALESCE(portfolio_delta_sharpe,0) ELSE 0 END) AS approved_delta "
            "FROM alphas_record WHERE created_at >= ? GROUP BY day ORDER BY day",
            (_since(days),),
        ).fetchall()
    return [dict(r) for r in rows]


def roi_per_100_sims(storage: StorageManager, days: int = 30) -> list[dict[str, Any]]:
    rows = daily_funnel(storage, days)
    out: list[dict[str, Any]] = []
    for r in rows:
        sims = int(r["sims"] or 0)
        delta = float(r["approved_delta"] or 0.0)
        out.append({"day": r["day"], "roi_per_100": round(delta / sims * 100, 4) if sims else 0.0})
    return out


def by_dataset(storage: StorageManager, days: int = 30) -> list[dict[str, Any]]:
    with storage._connect() as conn:
        rows = conn.execute(
            "SELECT dataset_id, COUNT(*) AS sims, "
            "SUM(CASE WHEN status='PROMISING' THEN 1 ELSE 0 END) AS promising, "
            "AVG(portfolio_score) AS avg_score FROM alphas_record "
            "WHERE created_at >= ? GROUP BY dataset_id ORDER BY sims DESC",
            (_since(days),),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        sims = int(d["sims"] or 0)
        d["promising_rate"] = round(float(d["promising"] or 0) / sims, 4) if sims else 0.0
        out.append(d)
    return out


def by_tier(storage: StorageManager, days: int = 30) -> list[dict[str, Any]]:
    with storage._connect() as conn:
        rows = conn.execute(
            "SELECT tier, COUNT(*) AS sims, "
            "SUM(CASE WHEN status='PROMISING' THEN 1 ELSE 0 END) AS promising, "
            "AVG(portfolio_score) AS avg_score FROM alphas_record "
            "WHERE created_at >= ? GROUP BY tier ORDER BY tier",
            (_since(days),),
        ).fetchall()
    return [dict(r) for r in rows]


def by_tactic(storage: StorageManager, days: int = 30) -> list[dict[str, Any]]:
    with storage._connect() as conn:
        rows = conn.execute(
            "SELECT tactic_signature, COUNT(*) AS n, "
            "AVG(CAST(delta_gate_passed AS REAL)) AS gate_rate, "
            "AVG(delta_sharpe) AS avg_delta FROM optimization_runs "
            "WHERE created_at >= ? GROUP BY tactic_signature ORDER BY n DESC",
            (_since(days),),
        ).fetchall()
    return [dict(r) for r in rows]


def by_template(storage: StorageManager, days: int = 30) -> list[dict[str, Any]]:
    with storage._connect() as conn:
        rows = conn.execute(
            "SELECT template_id, COUNT(*) AS sims, "
            "SUM(CASE WHEN status='PROMISING' THEN 1 ELSE 0 END) AS promising, "
            "AVG(portfolio_score) AS avg_score FROM alphas_record "
            "WHERE created_at >= ? AND template_id IS NOT NULL GROUP BY template_id ORDER BY sims DESC",
            (_since(days),),
        ).fetchall()
    return [dict(r) for r in rows]
