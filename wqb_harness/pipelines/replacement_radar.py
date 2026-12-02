"""B: live-alpha replacement trigger (family_strategy.replacement_triggers).

``settings.yaml`` has advertised ``pc_drift_above`` / ``vf_decline_consecutive_periods``
since day one, but nothing ever read them: once an alpha was submitted, its ProdCorr
was never looked at again. This module closes that loop - it re-reads the platform's
current ProdCorr for ACTIVE alphas and flags the ones that drifted past the
threshold, so the harness finally proposes replacements instead of silently
accumulating correlated, decaying inventory (KB 42451774058007 / 44790178030487).
"""
from __future__ import annotations

import logging
from typing import Any, Callable

from wqb_harness.core.config import load_settings
from wqb_harness.core.corr_policy import replacement_triggers
from wqb_harness.core.storage import StorageManager

logger = logging.getLogger("wqb_harness.replacement_radar")


def scan_pc_drift(
    storage: StorageManager,
    *,
    region: str,
    fetch_prod_corr: Callable[[str], float],
    cfg: dict[str, Any] | None = None,
    limit: int = 20,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Re-measure ProdCorr for live alphas and flag drift past the trigger."""
    full_cfg = cfg if cfg is not None else load_settings()
    triggers = replacement_triggers(full_cfg)
    drift_threshold = float(triggers["pc_drift_above"])
    region_u = str(region or "").upper()

    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT alpha_id, prod_corr, prod_corr_at, sharpe
            FROM alphas_record
            WHERE region = ?
              AND status IN ('APPROVED', 'SUBMITTED')
              AND alpha_id IS NOT NULL
            ORDER BY COALESCE(prod_corr, 0) DESC
            LIMIT ?
            """,
            (region_u, int(limit)),
        ).fetchall()

    checked: list[dict[str, Any]] = []
    flagged: list[dict[str, Any]] = []
    errors = 0
    for aid, stored_pc, stored_at, sharpe in rows:
        s_aid = str(aid)
        try:
            current = float(fetch_prod_corr(s_aid))
        except Exception as exc:
            errors += 1
            logger.warning("[REPLACE] ProdCorr re-check failed for %s: %s", s_aid, exc)
            continue
        if not dry_run:
            with storage._connect() as conn:
                conn.execute(
                    "UPDATE alphas_record SET prod_corr = ?, prod_corr_at = CURRENT_TIMESTAMP "
                    "WHERE alpha_id = ?",
                    (current, s_aid),
                )
        record = {
            "alpha_id": s_aid,
            "stored_prod_corr": (float(stored_pc) if stored_pc is not None else None),
            "current_prod_corr": round(current, 4),
            "prod_corr_at": str(stored_at) if stored_at else None,
            "sharpe": float(sharpe or 0.0),
        }
        if current >= drift_threshold:
            record["trigger"] = f"pc_drift_above:{drift_threshold:g}"
            record["recommendation"] = (
                "PC 已漂到阈值以上：按 KB 12 把武器从字段层/算子层换血，"
                "不要继续在参数层微调"
            )
            flagged.append(record)
        checked.append(record)

    return {
        "region": region_u,
        "drift_threshold": drift_threshold,
        "checked": len(checked),
        "flagged": len(flagged),
        "errors": errors,
        "dry_run": bool(dry_run),
        "details": checked,
        "replacements": flagged,
    }


def format_replacement_md(result: dict[str, Any]) -> str:
    """Render the drift scan as Markdown."""
    lines = [
        f"# Replacement Radar ({result['region']})",
        "",
        f"- Drift threshold (PC): `{result['drift_threshold']:g}`",
        f"- Re-checked: `{result['checked']}` | Flagged: `{result['flagged']}` "
        f"| Errors: `{result['errors']}`",
        "",
    ]
    reps = result.get("replacements") or []
    if not reps:
        lines.append("No live alpha drifted past the ProdCorr trigger.")
        return "\n".join(lines) + "\n"
    lines.extend([
        "| Alpha ID | Stored PC | Current PC | Sharpe | Recommendation |",
        "| :--- | ---: | ---: | ---: | :--- |",
    ])
    for r in reps:
        stored = r["stored_prod_corr"]
        stored_s = f"{stored:.4f}" if stored is not None else "-"
        lines.append(
            f"| `{r['alpha_id']}` | {stored_s} | **{r['current_prod_corr']:.4f}** "
            f"| {r['sharpe']:.2f} | {r['recommendation']} |"
        )
    return "\n".join(lines) + "\n"