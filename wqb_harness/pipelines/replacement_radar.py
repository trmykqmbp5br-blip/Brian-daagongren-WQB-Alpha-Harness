"""B: live-alpha replacement trigger (family_strategy.replacement_triggers).

``settings.yaml`` has advertised ``pc_drift_above`` / ``vf_decline_consecutive_periods``
since day one, but nothing ever read them: once an alpha was submitted, its ProdCorr
was never looked at again. This module closes that loop - it re-reads the platform's
current ProdCorr for ACTIVE alphas and flags the ones that drifted past the
threshold, so the harness finally proposes replacements instead of silently
accumulating correlated, decaying inventory (KB 42451774058007 / 44790178030487).

P1-5: the second trigger is now live too. ``vf_decline_consecutive_periods`` looks at
the stored yearly fitness series and flags an alpha whose last N periods each fell.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable

from wqb_harness.core.config import load_settings
from wqb_harness.core.corr_policy import replacement_triggers
from wqb_harness.core.storage import StorageManager

logger = logging.getLogger("wqb_harness.replacement_radar")


def _yearly_fitness_values(raw: Any) -> list[float]:
    """Extract the ordered yearly fitness series from ``yearly_stats_json``."""
    if not raw:
        return []
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    points: list[tuple[int, float]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        val = item.get("fitness")
        if val is None:
            continue
        try:
            fit = float(val)
        except (TypeError, ValueError):
            continue
        year_raw = item.get("year")
        try:
            year = int(year_raw)
        except (TypeError, ValueError):
            year = 0
        points.append((year, fit))
    points.sort(key=lambda kv: kv[0])
    return [fit for _year, fit in points]


def _consecutive_declines(values: list[float]) -> int:
    """Length of the trailing run of strictly consecutive declines."""
    run = 0
    for idx in range(len(values) - 1, 0, -1):
        if values[idx] < values[idx - 1]:
            run += 1
        else:
            break
    return run


def scan_pc_drift(
    storage: StorageManager,
    *,
    region: str,
    fetch_prod_corr: Callable[[str], float],
    cfg: dict[str, Any] | None = None,
    limit: int = 20,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Re-measure ProdCorr for live alphas and flag drift / decay past the triggers."""
    full_cfg = cfg if cfg is not None else load_settings()
    triggers = replacement_triggers(full_cfg)
    drift_threshold = float(triggers["pc_drift_above"])
    decline_periods = int(triggers["vf_decline_consecutive_periods"])
    region_u = str(region or "").upper()

    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT alpha_id, prod_corr, prod_corr_at, sharpe, yearly_stats_json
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
    vf_flagged = 0
    for aid, stored_pc, stored_at, sharpe, yearly_raw in rows:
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
        fit_series = _yearly_fitness_values(yearly_raw)
        decline_run = _consecutive_declines(fit_series)
        record = {
            "alpha_id": s_aid,
            "stored_prod_corr": (float(stored_pc) if stored_pc is not None else None),
            "current_prod_corr": round(current, 4),
            "prod_corr_at": str(stored_at) if stored_at else None,
            "sharpe": float(sharpe or 0.0),
            "vf_yearly_fitness": [round(v, 4) for v in fit_series],
            "vf_decline_periods": decline_run,
        }
        triggers_hit: list[str] = []
        if current >= drift_threshold:
            triggers_hit.append(f"pc_drift_above:{drift_threshold:g}")
        if decline_periods > 0 and decline_run >= decline_periods:
            triggers_hit.append(f"vf_decline:{decline_run}>={decline_periods}")
            vf_flagged += 1
        if triggers_hit:
            record["triggers"] = triggers_hit
            record["trigger"] = "; ".join(triggers_hit)
            record["recommendation"] = (
                "PC 已漂到阈值以上：按 KB 12 把武器从字段层/算子层换血，不要继续在参数层微调"
                if current >= drift_threshold
                else f"VF 连续 {decline_run} 期下滑：按 KB 12 评估换血或降低该 alpha 的 Osmosis 权重"
            )
            flagged.append(record)
        checked.append(record)

    return {
        "region": region_u,
        "drift_threshold": drift_threshold,
        "vf_decline_periods": decline_periods,
        "checked": len(checked),
        "flagged": len(flagged),
        "vf_flagged": vf_flagged,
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
        f"- Drift threshold (PC): `{result['drift_threshold']:g}`"
        f" | VF decline periods: `{result.get('vf_decline_periods', 0)}`",
        f"- Re-checked: `{result['checked']}` | Flagged: `{result['flagged']}` "
        f"| Errors: `{result['errors']}`",
        "",
    ]
    reps = result.get("replacements") or []
    if not reps:
        lines.append("No live alpha tripped a replacement trigger.")
        return "\n".join(lines) + "\n"
    lines.extend([
        "| Alpha ID | Stored PC | Current PC | Sharpe | VF decline | Triggers | Recommendation |",
        "| :--- | ---: | ---: | ---: | ---: | :--- | :--- |",
    ])
    for r in reps:
        stored = r["stored_prod_corr"]
        stored_s = f"{stored:.4f}" if stored is not None else "-"
        triggers_txt = ", ".join(r.get("triggers") or [r.get("trigger", "")])
        lines.append(
            f"| `{r['alpha_id']}` | {stored_s} | **{r['current_prod_corr']:.4f}** "
            f"| {r['sharpe']:.2f} | {r.get('vf_decline_periods', 0)} "
            f"| {triggers_txt} | {r['recommendation']} |"
        )
    return "\n".join(lines) + "\n"
