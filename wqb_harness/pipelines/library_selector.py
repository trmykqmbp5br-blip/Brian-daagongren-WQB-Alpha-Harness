"""Dataset / Library Selector (ZX39697 Post #4 + brain-data-scope + AEGIS health gates).

Ranks locally cached datasets (`datafields_cache` + `alphas_record` + `submitted_field_usage`)
by usable coverage, semantic domain richness, low consultant crowding, and historical
simulation yield — without spending any simulation quota.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.seed_generator import classify_field_semantic_domain

logger = logging.getLogger("wqb_harness.library_selector")


def score_datasets(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    universe: str | None = None,
    min_coverage: float = 0.50,
    cfg: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Rank cached datasets for a `(region, delay)` by research yield potential."""
    full_cfg = cfg if cfg is not None else load_settings()
    reg = region.upper()
    dly = int(delay)
    ban_days = int((full_cfg.get("anti_overfit_and_dedup") or {}).get("submitted_field_ban_days", 90))
    cutoff_iso = (datetime.now(timezone.utc) - timedelta(days=ban_days)).isoformat()
    max_zero_ratio = float((full_cfg.get("funnel_gates") or {}).get("dataset_max_zero_sharpe_ratio", 0.50))

    with storage._connect() as conn:
        banned_rows = conn.execute(
            "SELECT DISTINCT field_id FROM submitted_field_usage WHERE region = ? AND submitted_at >= ?",
            (reg, cutoff_iso),
        ).fetchall()
        banned_90d = {str(r[0]) for r in banned_rows if r[0]}

        if universe:
            f_rows = conn.execute(
                """
                SELECT dataset_id, field_id, field_type, coverage, description,
                       category, user_count, alpha_count, updated_at
                FROM datafields_cache
                WHERE region = ? AND delay = ? AND universe = ?
                """,
                (reg, dly, universe.upper()),
            ).fetchall()
        else:
            f_rows = conn.execute(
                """
                SELECT dataset_id, field_id, field_type, coverage, description,
                       category, user_count, alpha_count, updated_at
                FROM datafields_cache
                WHERE region = ? AND delay = ?
                """,
                (reg, dly),
            ).fetchall()

        hist_rows = conn.execute(
            """
            SELECT dataset_id,
                   COUNT(*) AS sims,
                   SUM(CASE WHEN fail_ra_count = 0 AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE') THEN 1 ELSE 0 END) AS zero_fail,
                   SUM(CASE WHEN ABS(COALESCE(sharpe, 0)) < 1e-9 THEN 1 ELSE 0 END) AS zero_sharpe,
                   MAX(COALESCE(sharpe, 0)) AS best_sharpe
            FROM alphas_record
            WHERE region = ? AND delay = ? AND dataset_id IS NOT NULL
            GROUP BY dataset_id
            """,
            (reg, dly),
        ).fetchall()

    hist_by_ds: dict[str, dict[str, Any]] = {}
    for ds_id, sims, zf, zs, best_sh in hist_rows:
        sims_i = int(sims or 0)
        zs_i = int(zs or 0)
        hist_by_ds[str(ds_id)] = {
            "sims": sims_i,
            "zero_fail": int(zf or 0),
            "zero_sharpe_ratio": (zs_i / sims_i) if sims_i > 0 else 0.0,
            "best_sharpe": float(best_sh or 0.0),
        }

    grouped: dict[str, dict[str, Any]] = {}
    for ds_id, fid, ftype, cov, desc, cat, ucnt, acnt, upd in f_rows:
        ds = str(ds_id)
        entry = grouped.setdefault(
            ds,
            {
                "dataset_id": ds,
                "category": str(cat or ""),
                "total_fields": 0,
                "usable_fields": 0,
                "vector_fields": 0,
                "domains": set(),
                "user_counts": [],
                "alpha_counts": [],
                "latest_updated_at": "",
            },
        )
        entry["total_fields"] += 1
        if str(ftype or "").upper() == "VECTOR":
            entry["vector_fields"] += 1
        if str(upd or "") > entry["latest_updated_at"]:
            entry["latest_updated_at"] = str(upd or "")
        if ucnt is not None:
            entry["user_counts"].append(float(ucnt))
        if acnt is not None:
            entry["alpha_counts"].append(float(acnt))

        cov_ok = cov is None or float(cov) >= float(min_coverage)
        desc_s = str(desc or "").strip()
        if str(fid) not in banned_90d and cov_ok and desc_s:
            entry["usable_fields"] += 1
            dom, _ = classify_field_semantic_domain({"id": fid, "description": desc_s})
            entry["domains"].add(dom)

    ranked: list[dict[str, Any]] = []
    for ds, entry in grouped.items():
        hist = hist_by_ds.get(ds, {"sims": 0, "zero_fail": 0, "zero_sharpe_ratio": 0.0, "best_sharpe": 0.0})
        usable = int(entry["usable_fields"])
        n_domains = len(entry["domains"])
        avg_users = sum(entry["user_counts"]) / len(entry["user_counts"]) if entry["user_counts"] else 0.0
        avg_alphas = sum(entry["alpha_counts"]) / len(entry["alpha_counts"]) if entry["alpha_counts"] else 0.0

        # AEGIS health circuit breaker: flag datasets with >=8 sims and >50% zero-Sharpe
        is_dead = hist["sims"] >= 8 and hist["zero_sharpe_ratio"] > max_zero_ratio
        health_status = "DEAD_OR_LOW_SIGNAL" if is_dead else ("TESTED" if hist["sims"] > 0 else "UNTAPPED")

        # Score favors rich usable fields & multi-domain structure; penalizes dead libs & extreme crowding
        richness = min(usable, 80) / 80.0
        diversity = min(n_domains, 6) / 6.0
        crowding_penalty = min(avg_alphas / 500.0, 0.35) + min(avg_users / 2000.0, 0.20)
        yield_bonus = 0.25 if hist["zero_fail"] > 0 else (0.15 if hist["sims"] == 0 else 0.0)
        dead_penalty = 0.80 if is_dead else 0.0
        score = round(max(0.0, 0.45 * richness + 0.35 * diversity + yield_bonus - crowding_penalty - dead_penalty), 4)

        ranked.append(
            {
                "dataset_id": ds,
                "category": entry["category"],
                "total_fields": entry["total_fields"],
                "usable_fields": usable,
                "vector_fields": entry["vector_fields"],
                "semantic_domains": n_domains,
                "avg_user_count": round(avg_users, 1),
                "avg_alpha_count": round(avg_alphas, 1),
                "hist_sims": hist["sims"],
                "hist_zero_fail": hist["zero_fail"],
                "hist_zero_sharpe_ratio": round(hist["zero_sharpe_ratio"], 3),
                "best_sharpe": round(hist["best_sharpe"], 2),
                "health_status": health_status,
                "library_score": score,
                "latest_updated_at": entry["latest_updated_at"],
            }
        )

    ranked.sort(key=lambda r: (r["health_status"] != "DEAD_OR_LOW_SIGNAL", r["library_score"], r["usable_fields"]), reverse=True)
    return ranked


def format_library_ranking_md(rows: list[dict[str, Any]], *, region: str, delay: int, top_n: int = 15) -> str:
    lines = [
        f"# Library Selection Brief ({region.upper()} / D{int(delay)})",
        "",
        "| # | Dataset | Category | Usable/Total | Domains | AvgUsers | AvgAlphas | HistSims(ZF) | BestSh | Health | Score |",
        "| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for idx, r in enumerate(rows[:top_n], 1):
        lines.append(
            f"| {idx} | `{r['dataset_id']}` | `{r['category'] or '-'}` | "
            f"{r['usable_fields']}/{r['total_fields']} | {r['semantic_domains']} | "
            f"{r['avg_user_count']:.0f} | {r['avg_alpha_count']:.0f} | "
            f"{r['hist_sims']}({r['hist_zero_fail']}) | {r['best_sharpe']:.2f} | "
            f"{r['health_status']} | **{r['library_score']:.3f}** |"
        )
    lines.append("")
    return "\n".join(lines)


__all__ = ["format_library_ranking_md", "score_datasets"]
