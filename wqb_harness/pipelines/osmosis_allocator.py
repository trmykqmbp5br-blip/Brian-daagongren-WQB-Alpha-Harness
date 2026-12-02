"""A6: Osmosis points allocation pipeline.

``gates.largest_remainder_allocate`` implemented the Hamilton allocator (Post
45271583845783 / 44817604341527) but had no production caller - it existed only as a
definition plus one unit test, so 100,000-point Osmosis splits were still done by hand.
This module is the missing caller: it scores live alphas, allocates the points, and
renders a Markdown report ready to paste into the platform.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.corr_policy import pc_hard_max
from wqb_harness.core.gates import largest_remainder_allocate
from wqb_harness.core.op_compressor import measure_expression_complexity
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.payout_common import normalize_margin_bps

logger = logging.getLogger("wqb_harness.osmosis_allocator")


def score_osmosis_targets(
    storage: StorageManager,
    *,
    region: str,
    cfg: dict[str, Any] | None = None,
    limit: int = 50,
) -> dict[str, float]:
    """Score submitted/approved alphas for Osmosis point weighting.

    Weight = quality (Sharpe x Fitness) x fee cushion (margin) x operator-count
    efficiency. The operator term matters because Osmosis points are diluted by the
    Genius tie-breaker's ``Avg distinct Operators`` (KB Post 45271583845783).
    """
    full_cfg = cfg if cfg is not None else load_settings()
    osm_cfg = full_cfg.get("osmosis") or {}
    min_sharpe = float(osm_cfg.get("min_sharpe", 1.25))
    region_u = str(region or "").upper()
    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT alpha_id, expression, sharpe, fitness, margin, prod_corr, turnover
            FROM alphas_record
            WHERE region = ?
              AND alpha_id IS NOT NULL
              AND status IN ('APPROVED', 'SUBMITTED')
              AND COALESCE(sharpe, 0) >= ?
            ORDER BY COALESCE(sharpe, 0) * COALESCE(fitness, 0) DESC
            LIMIT ?
            """,
            (region_u, min_sharpe, int(limit)),
        ).fetchall()

    scores: dict[str, float] = {}
    # P1-4: the platform hard ceiling comes from family_strategy.pc_hard_max, so the
    # Osmosis weighting cannot silently disagree with the submission gate.
    ceiling = pc_hard_max(full_cfg)
    # An unmeasured ProdCorr is MISSING EVIDENCE, not a perfect 0.0. Paying it the full
    # correlation weight favours exactly the alphas nobody has vetted yet.
    pc_missing_discount = float(osm_cfg.get("pc_missing_discount", 0.5))
    for aid, expr, sh, fit, mgn, pc, tvr in rows:
        quality = max(0.0, float(sh or 0.0)) * max(0.0, float(fit or 0.0))
        if quality <= 0.0:
            continue
        margin_bps = normalize_margin_bps(mgn)
        cushion = min(max(margin_bps, 0.0), 45.0) / 45.0
        # Fewer distinct operators -> less Genius dilution -> higher point efficiency.
        try:
            ops = int(measure_expression_complexity(str(expr or "")).genius_distinct_ops)
        except Exception:
            ops = 1
        op_eff = 1.0 / max(1.0, float(ops) / 8.0)
        if pc is None:
            pc_term = max(0.0, min(1.0, pc_missing_discount))
        elif ceiling > 0.0:
            pc_term = min(1.0, max(0.0, (ceiling - float(pc)) / ceiling))
        else:  # pragma: no cover - misconfiguration
            pc_term = 0.0
        # P1-4: turnover arrives as a FRACTION (0.15) on the platform but can be stored as
        # a PERCENT (15.0). Without normalization a 15% alpha scored 0.40/15 = 0.027 and
        # its Osmosis weight collapsed to almost nothing.
        tvr = float(tvr or 0.0)
        if tvr > 2.0:
            tvr = tvr / 100.0
        tvr_term = 1.0 if tvr <= 0.0 else min(1.0, max(0.0, 0.40 / tvr))
        scores[str(aid)] = round(
            quality * (0.40 + 0.60 * cushion) * op_eff * pc_term * tvr_term, 6
        )
    return scores


def plan_osmosis_allocation(
    storage: StorageManager,
    *,
    region: str,
    cfg: dict[str, Any] | None = None,
    total: int | None = None,
    min_pts: int | None = None,
    max_items: int | None = None,
) -> dict[str, Any]:
    """Allocate the Osmosis point budget across scored alphas (A6)."""
    full_cfg = cfg if cfg is not None else load_settings()
    osm_cfg = full_cfg.get("osmosis") or {}
    budget = int(total if total is not None else osm_cfg.get("total_points", 100_000))
    floor_pts = int(min_pts if min_pts is not None else osm_cfg.get("min_points", 1_000))
    cap_items = max_items if max_items is not None else osm_cfg.get("max_items")
    scores = score_osmosis_targets(storage, region=region, cfg=full_cfg)
    alloc = largest_remainder_allocate(
        scores, total=budget, min_pts=floor_pts, max_items=cap_items
    )
    ranked = sorted(alloc.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "region": str(region).upper(),
        "total_points": budget,
        "allocated_points": sum(alloc.values()),
        "targets": len(alloc),
        "scores": scores,
        "allocation": dict(ranked),
        "report": format_osmosis_md(str(region).upper(), budget, scores, dict(ranked)),
    }


def format_osmosis_md(
    region: str,
    total: int,
    scores: dict[str, float],
    allocation: dict[str, int],
) -> str:
    """Render the allocation as a Markdown table for the platform UI."""
    lines = [
        f"# {region} Osmosis Allocation ({total:,} pts)",
        "",
        f"- Targets: `{len(allocation)}` | Allocated: `{sum(allocation.values()):,}` pts",
        "",
        "| # | Alpha ID | Score | Points | Share |",
        "| :---: | :--- | ---: | ---: | ---: |",
    ]
    for idx, (aid, pts) in enumerate(allocation.items(), 1):
        share = (pts / total * 100.0) if total else 0.0
        score = scores.get(aid, 0.0)
        lines.append(f"| {idx} | `{aid}` | {score:.4f} | {pts:,} | {share:.1f}% |")
    lines.append("")
    return "\n".join(lines)


def plan_osmosis_to_file(
    storage: StorageManager,
    *,
    region: str = "USA",
    cfg: dict[str, Any] | None = None,
    total: int | None = None,
    write_report: str | Path | None = None,
) -> dict[str, Any]:
    """Plan and optionally persist the Osmosis report."""
    res = plan_osmosis_allocation(storage, region=region, cfg=cfg, total=total)
    if write_report:
        p = Path(write_report)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(res["report"], encoding="utf-8")
        res["report_path"] = str(p)
    return res