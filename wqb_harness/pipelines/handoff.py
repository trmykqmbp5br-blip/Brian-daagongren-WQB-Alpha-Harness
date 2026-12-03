"""Session Handoff & 3+1 Slot Allocation Summary (read-only).

Generates a compact structured summary (JSON + Markdown) of:
- Station-1 AI dataset verdicts (abandon / preferred / continue) as auditable evidence
- OS pool counts (total, regular, PPA) by region
- 30-day S_A / S_P / S_H scores and ATOM_RECOVERY_PRIORITY flag
- 3+1 slot recommendations (PPA, PURE_ATOM, PYRAMID_RA, SUPER_ALPHA)
- Funnel status counts (QUICK_CANDIDATE, PROMISING, PENDING_REVIEW, APPROVED)
- 2-batch ATOM escape datasets & ProdCorr crowded families
- Active inflight batches
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.quota import QuotaGuard
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.auto_evolve_payout import detect_atom_escape_datasets


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?",
        (name,),
    ).fetchone()
    return row is not None


def _compute_30d_metrics(storage: StorageManager, region: str) -> dict[str, float]:
    """Compute 30-day S_A, S_P, S_H metrics from submitted/approved records."""
    if hasattr(storage, "compute_30d_sa_sp_sh"):
        try:
            res = storage.compute_30d_sa_sp_sh(region=region)
            if isinstance(res, dict):
                return {
                    "S_A": float(res.get("S_A", 0.0)),
                    "S_P": float(res.get("S_P", 0.0)),
                    "S_H": float(res.get("S_H", 0.0)),
                }
        except Exception:
            pass

    cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    with storage._connect() as conn:
        rows = conn.execute(
            """
            SELECT slot_type, sharpe, status, created_at
            FROM alphas_record
            WHERE region = ? AND status IN ('APPROVED', 'SUBMITTED', 'ACTIVE')
              AND created_at >= ?
            """,
            (region, cutoff),
        ).fetchall()

    total = len(rows)
    if total == 0:
        return {"S_A": 0.0, "S_P": 0.0, "S_H": 0.0}

    atom_cnt = sum(1 for r in rows if str(r[0] or "").upper() in {"PURE_ATOM", "ATOM"})
    pyr_cnt = sum(1 for r in rows if str(r[0] or "").upper() in {"PYRAMID_RA", "PYRAMID"})
    high_cnt = sum(1 for r in rows if float(r[1] or 0.0) >= 2.0)
    return {
        "S_A": round(atom_cnt / total, 4),
        "S_P": round(pyr_cnt / total, 4),
        "S_H": round(high_cnt / total, 4),
    }


def _load_crowded_families(storage: StorageManager) -> list[str]:
    path = Path(storage.db_path).parent / "prodcorr_crowded_families.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [str(x) for x in data]
        if isinstance(data, dict):
            return [str(x) for x in data.get("crowded_families", [])]
    except Exception:
        pass
    return []


def build_handoff_summary(
    storage: StorageManager,
    *,
    region: str = "DEU",
    delay: int = 1,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Collect read-only handoff state across OS, funnel, slots, and inflight queues."""
    full_cfg = cfg if cfg is not None else load_settings()
    reg = region.upper()
    dly = int(delay)
    remaining_quota = QuotaGuard(storage, full_cfg).remaining_today()

    funnel_keys = ("QUICK_CANDIDATE", "PROMISING", "PENDING_REVIEW", "APPROVED")
    funnel_counts: dict[str, int] = {k: 0 for k in funnel_keys}
    os_counts = {"total": 0, "ppa": 0, "regular": 0}
    inflight_batches: list[dict[str, Any]] = []

    with storage._connect() as conn:
        for st_name in funnel_keys:
            row = conn.execute(
                "SELECT COUNT(*) FROM alphas_record WHERE region = ? AND delay = ? AND status = ?",
                (reg, dly, st_name),
            ).fetchone()
            funnel_counts[st_name] = int(row[0] or 0) if row else 0

        if _table_exists(conn, "os_alphas_pnl"):
            os_rows = conn.execute(
                "SELECT COALESCE(alpha_type, 'REGULAR') FROM os_alphas_pnl WHERE region = ?",
                (reg,),
            ).fetchall()
            os_counts["total"] = len(os_rows)
            # BUG-02: ``sync_os_alphas`` writes "POWER_POOL" (with underscore); the old
            # {"PPA", "POWERPOOL"} set never matched it, so PPA counts were always 0.
            os_counts["ppa"] = sum(
                1
                for r in os_rows
                if str(r[0] or "").upper().replace("-", "_").replace(" ", "_")
                in {"PPA", "POWERPOOL", "POWER_POOL"}
            )
            os_counts["regular"] = os_counts["total"] - os_counts["ppa"]

        if _table_exists(conn, "inflight_batches"):
            b_rows = conn.execute(
                """
                SELECT batch_hash, location_url, status, created_at
                FROM inflight_batches
                WHERE status NOT IN (
                    'DONE', 'COMPLETED', 'FAILED', 'CANCELLED', 'CANCELLED_TIMEOUT'
                )
                ORDER BY created_at DESC
                LIMIT 20
                """
            ).fetchall()
            inflight_batches = [
                {
                    "batch_id": r[0],
                    "location_url": r[1],
                    "status": r[2],
                    "created_at": r[3],
                }
                for r in b_rows
            ]

    scores_30d = _compute_30d_metrics(storage, reg)
    atom_recovery_priority = scores_30d["S_A"] < 0.50

    slot_recommendations = [
        {
            "slot": "PPA",
            "priority": "NORMAL",
            "constraint": "delay=1, unique_ops<=8, non_group_fields<=3 (KB 42973293006231)",
            "os_ppa_count": os_counts["ppa"],
        },
        {
            "slot": "PURE_ATOM",
            "priority": "ATOM_RECOVERY_PRIORITY" if atom_recovery_priority else "NORMAL",
            # Lesson 61 (KB 45027857179415): violating this force-routes the alpha to PPA
            # and yields HTTP 403 once the daily PPA quota is spent.
            "constraint": "unique_ops>8 or non_group_fields>3 on D1 (Lesson 61 / else HTTP 403)",
            "S_A": scores_30d["S_A"],
        },
        {
            "slot": "PYRAMID_RA",
            "priority": "NORMAL",
            "constraint": "unique_ops>8 or non_group_fields>3 on D1 (else HTTP 403); multi-dataset pyramid",
            "S_P": scores_30d["S_P"],
        },
        {
            "slot": "SUPER_ALPHA",
            "priority": "OPPORTUNISTIC",
            "constraint": "combine orthogonal ACTIVE regular alphas",
            "S_H": scores_30d["S_H"],
        },
    ]

    atom_escape = detect_atom_escape_datasets(storage, region=reg, delay=dly)
    crowded_families = _load_crowded_families(storage)
    breakthroughs = storage.fetch_undistilled_breakthroughs(region=reg)
    undistilled_cnt = len(breakthroughs)
    # Station-1 AI dataset verdicts are auditable evidence, not a routing override.
    # Surface them in handoff so the operator/AI can SEE the abandon decision and the
    # recommended next dataset without silently rewriting the target.
    dataset_verdicts = storage.latest_dataset_verdicts(region=reg, delay=dly)

    # Delta-Gate breakthrough backlog staleness: advisory only, never blocks.
    stale_h = float((full_cfg.get("delta_distiller") or {}).get("stale_alert_hours", 12.0))
    stale_breakthrough_age_h: float | None = None
    stale_breakthrough_alert = False
    if breakthroughs:
        try:
            oldest = str(breakthroughs[0].get("created_at") or "")
            stamp = datetime.fromisoformat(oldest.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            stale_breakthrough_age_h = round(
                (datetime.now(timezone.utc) - stamp).total_seconds() / 3600.0, 1
            )
            stale_breakthrough_alert = stale_breakthrough_age_h > stale_h
        except (ValueError, TypeError, KeyError):
            stale_breakthrough_age_h = None

    # AEGIS low-signal early-stop advisory: derived metrics, no new schema columns.
    # sims/zero_sharpe_ratio/max_abs_sharpe are computed by SQL, not stored.
    low_signal_datasets: list[dict[str, Any]] = []
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
        with storage._connect() as conn:
            rows = conn.execute(
                """
                SELECT dataset_id,
                       COUNT(*) AS sims,
                       SUM(CASE WHEN ABS(COALESCE(sharpe, 0)) < 1e-9 THEN 1 ELSE 0 END) * 1.0 / COUNT(*) AS zero_ratio,
                       MAX(ABS(COALESCE(sharpe, 0))) AS max_abs_sharpe
                FROM alphas_record
                WHERE region = ? AND delay = ?
                  AND status IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE', 'QUICK_PROMOTED')
                  AND created_at >= ?
                GROUP BY dataset_id
                HAVING COUNT(*) >= 20
                   AND (zero_ratio > 0.50 OR max_abs_sharpe < 0.80)
                ORDER BY sims DESC
                """,
                (reg, dly, cutoff),
            ).fetchall()
        low_signal_datasets = [
            {
                "dataset_id": str(r[0]),
                "sims": int(r[1]),
                "zero_sharpe_ratio": round(float(r[2] or 0.0), 3),
                "max_abs_sharpe": round(float(r[3] or 0.0), 3),
            }
            for r in rows
        ]
    except Exception:  # pragma: no cover - observability must never block handoff
        low_signal_datasets = []

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "region": reg,
        "delay": dly,
        "remaining_quota": int(remaining_quota),
        "os_counts": os_counts,
        "scores_30d": scores_30d,
        "atom_recovery_priority": atom_recovery_priority,
        "slot_recommendations": slot_recommendations,
        "funnel_counts": funnel_counts,
        "undistilled_breakthroughs_count": undistilled_cnt,
        "atom_escape_datasets": atom_escape,
        "crowded_families": crowded_families,
        "inflight_batches": inflight_batches,
        "dataset_verdicts": dataset_verdicts,
        "stale_breakthrough_alert": stale_breakthrough_alert,
        "stale_breakthrough_age_h": stale_breakthrough_age_h,
        "stale_alert_hours": stale_h,
        "low_signal_datasets": low_signal_datasets,
    }


def format_handoff_md(summary: dict[str, Any]) -> str:
    """Format handoff summary dict as concise Markdown."""
    os_c = summary.get("os_counts", {})
    sc = summary.get("scores_30d", {})
    fc = summary.get("funnel_counts", {})
    lines = [
        f"# WQB Mining Handoff ({summary.get('region')}/D{summary.get('delay')})",
        f"- Generated: `{summary.get('generated_at')}` | Remaining Quota: `{summary.get('remaining_quota')}`",
        f"- OS Pool: total={os_c.get('total', 0)} (regular={os_c.get('regular', 0)}, ppa={os_c.get('ppa', 0)})",
        f"- 30d Scores: S_A={sc.get('S_A', 0.0):.2f}, S_P={sc.get('S_P', 0.0):.2f}, S_H={sc.get('S_H', 0.0):.2f}"
        + (" **[ATOM_RECOVERY_PRIORITY]**" if summary.get("atom_recovery_priority") else ""),
        "",
        "## Funnel Status",
        f"- QUICK_CANDIDATE={fc.get('QUICK_CANDIDATE', 0)}, PROMISING={fc.get('PROMISING', 0)}, "
        f"PENDING_REVIEW={fc.get('PENDING_REVIEW', 0)}, APPROVED={fc.get('APPROVED', 0)}, "
        f"UNDISTILLED_BREAKTHROUGHS={summary.get('undistilled_breakthroughs_count', 0)}"
        + (
            f" **[STALE > {summary.get('stale_alert_hours', 12)}h"
            f" / {summary.get('stale_breakthrough_age_h')}h]**"
            if summary.get("stale_breakthrough_alert") else ""
        ),
        "",
        "## 3+1 Slot Recommendations",
    ]
    for rec in summary.get("slot_recommendations", []):
        lines.append(f"- `{rec['slot']}` [{rec['priority']}]: {rec['constraint']}")

    escape = summary.get("atom_escape_datasets", [])
    lines.append("")
    lines.append(f"## ATOM Escape Datasets ({len(escape)})")
    if escape:
        lines.append("- " + ", ".join(str(x) for x in escape))
    else:
        lines.append("- None")

    crowded = summary.get("crowded_families", [])
    lines.append("")
    lines.append(f"## Crowded Families ({len(crowded)})")
    if crowded:
        lines.append("- " + ", ".join(str(x) for x in crowded[:15]))
    else:
        lines.append("- None")

    verdicts = summary.get("dataset_verdicts", {})
    lines.append("")
    lines.append(f"## AI Dataset Verdicts ({len(verdicts)})")
    if verdicts:
        for ds, info in sorted(verdicts.items()):
            reason = str(info.get("reason") or "").replace("\n", " ")[:120]
            created = str(info.get("created_at") or "")
            lines.append(
                f"- {ds}: **{info.get('verdict', '?')}** "
                f"(source={info.get('source', '')}, at={created}) {reason}"
            )
    else:
        lines.append("- None")

    low_signal = summary.get("low_signal_datasets", [])
    lines.append("")
    lines.append(f"## Low-Signal Datasets (Early-Stop Advisory) ({len(low_signal)})")
    if low_signal:
        for d in low_signal:
            lines.append(
                f"- {d['dataset_id']}: sims={d['sims']}, zero_sharpe_ratio={d['zero_sharpe_ratio']}, "
                f"max_abs_sharpe={d['max_abs_sharpe']} -> consider switching data source (advisory only)"
            )
    else:
        lines.append("- None")

    inflight = summary.get("inflight_batches", [])
    lines.append("")
    lines.append(f"## Inflight Batches ({len(inflight)})")
    if inflight:
        for b in inflight:
            lines.append(f"- `{b['batch_id']}` status={b['status']} url={b.get('location_url', '')}")
    else:
        lines.append("- None")

    return "\n".join(lines) + "\n"


def write_handoff(
    storage: StorageManager,
    *,
    out_path: str | Path | None = None,
    region: str = "DEU",
    delay: int = 1,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build handoff summary and write Markdown to HANDOFF.md (or custom path)."""
    summary = build_handoff_summary(storage, region=region, delay=delay, cfg=cfg)
    target = Path(out_path) if out_path else (Path(storage.db_path).parent.parent / "HANDOFF.md")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(format_handoff_md(summary), encoding="utf-8")
    summary["handoff_path"] = str(target)
    return summary
