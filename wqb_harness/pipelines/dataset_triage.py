"""Dataset yield report: a read-only OBSERVATION view, not a verdict engine.

A previous revision of this module tried to decide which datasets were "exhausted"
and the conductor silently skipped them. That was reverted, for two measured
reasons:

  1. The statistics were not sound for this corpus. The whole database spans
     2026-11-30 .. 2026-12-03 (4 days) and every dataset was explored for only
     1-2 days, so "0 hits" mostly means "the first round has not shipped yet".
     Condemning a dataset on a one-day sample would retire real opportunities,
     and the cost is asymmetric: a wrongly-kept dataset wastes some quota, a
     wrongly-retired one is lost for good.

  2. It was not even the mechanism that chooses targets. `Allocator` (Beta-
     Bernoulli over ``portfolio_score``) already ranks datasets, and the datasets
     that looked "wasted" were not in ``radar.candidate_targets`` at all - they
     came from an explicit ``--dataset``. Re-implementing the ranking here added a
     second, weaker opinion with no authority.

So this module now only REPORTS yield. The dataset decision belongs to the AI
(``dataset_verdict`` on the Station-1 spec, justified from this report) and to
``Allocator`` for automatic selection. Nothing here blocks a run.
"""
from __future__ import annotations

from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.storage import StorageManager

# A dataset is only flagged "needs a look" once it has both breadth and depth of
# evidence. Below this the numbers are not a signal, they are noise.
DEFAULT_MIN_SIMS = 200
DEFAULT_MIN_DAYS = 3


def _report_cfg(cfg: dict[str, Any] | None) -> dict[str, Any]:
    full = cfg if cfg is not None else load_settings()
    return full.get("dataset_report") or {}


def dataset_effectiveness(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    min_sims: int = 20,
    hit_sharpe: float = 1.25,
    cfg: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Per-dataset yield, most productive first. Pure measurement, no judgement."""
    reg = str(region or "DEU").upper()
    dly = int(delay)
    floor = max(1, int(min_sims))
    sql = """
        SELECT dataset_id,
               COUNT(*) AS sims,
               SUM(CASE WHEN sharpe >= ? THEN 1 ELSE 0 END) AS hits,
               MAX(sharpe) AS best_sharpe,
               AVG(sharpe) AS avg_sharpe,
               COUNT(DISTINCT substr(created_at, 1, 10)) AS days,
               MIN(substr(created_at, 1, 10)) AS first_day,
               MAX(created_at) AS last_at
        FROM alphas_record
        WHERE region = ? AND delay = ? AND dataset_id IS NOT NULL
          AND expression IS NOT NULL AND sharpe IS NOT NULL
          AND status NOT LIKE '%%ERROR%%'
        GROUP BY dataset_id
        HAVING sims >= ?
        ORDER BY (CAST(hits AS REAL) / sims) DESC, best_sharpe DESC
    """
    with storage._connect() as conn:
        rows = conn.execute(sql, (float(hit_sharpe), reg, dly, floor)).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        sims = int(r["sims"] or 0)
        hits = int(r["hits"] or 0)
        out.append(
            {
                "dataset_id": str(r["dataset_id"]),
                "sims": sims,
                "hits": hits,
                "hit_rate": round(hits / sims, 4) if sims else 0.0,
                "best_sharpe": round(float(r["best_sharpe"] or 0.0), 2),
                "avg_sharpe": round(float(r["avg_sharpe"] or 0.0), 2),
                "days_explored": int(r["days"] or 0),
                "first_day": str(r["first_day"] or ""),
                "last_at": str(r["last_at"] or ""),
            }
        )
    return out


def dataset_report(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    min_sims: int = 20,
    hit_sharpe: float = 1.25,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Yield table plus a "look at me" flag for datasets with enough evidence.

    ``needs_review`` is advisory only: it says "this dataset has been simulated
    enough that a zero yield is worth a human/AI look", NOT "stop using it".
    """
    rcfg = _report_cfg(cfg)
    min_sims = int(rcfg.get("min_sims", min_sims))
    hit_sharpe = float(rcfg.get("hit_sharpe", hit_sharpe))
    min_days = int(rcfg.get("min_days", DEFAULT_MIN_DAYS))
    review_sims = int(rcfg.get("review_after_sims", DEFAULT_MIN_SIMS))

    rows = dataset_effectiveness(
        storage, region=region, delay=delay,
        min_sims=min_sims, hit_sharpe=hit_sharpe, cfg=cfg,
    )
    for row in rows:
        enough_evidence = row["days_explored"] >= min_days and row["sims"] >= review_sims
        row["evidence_sufficient"] = enough_evidence
        row["needs_review"] = bool(enough_evidence and row["hits"] == 0)
        if not row["hits"]:
            if enough_evidence:
                row["note"] = (
                    f"0 hits across {row['sims']} sims over {row['days_explored']} days "
                    f"(best Sharpe {row['best_sharpe']:.2f}) - worth a look"
                )
            else:
                row["note"] = (
                    f"0 hits but only {row['sims']} sims over {row['days_explored']} day(s) "
                    "- too early to read anything into it"
                )
        else:
            row["note"] = f"{row['hits']}/{row['sims']} hits, best {row['best_sharpe']:.2f}"

    total = sum(r["sims"] for r in rows) or 0
    return {
        "region": str(region).upper(),
        "delay": int(delay),
        "hit_sharpe": hit_sharpe,
        "min_days_for_evidence": min_days,
        "datasets": rows,
        "summary": {
            "datasets": len(rows),
            "sims_total": total,
            "needs_review": sum(1 for r in rows if r["needs_review"]),
        },
    }


def dataset_yield_view(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    cfg: dict[str, Any] | None = None,
    max_lines: int = 20,
) -> dict[str, Any]:
    """Constant-size digest for the Station-1 AI (KB 45182799569559 L2).

    Reports yield and evidence depth, never a directive. The AI decides what it
    means for its own economic thesis, which is a judgement this function cannot make.
    """
    rep = dataset_report(storage, region=region, delay=delay, cfg=cfg)
    rows = rep["datasets"]
    lines = [f"### Dataset Yield ({rep['region']}/D{rep['delay']})"]
    lines.append("#### PRODUCTIVE")
    productive = [r for r in rows if r["hits"] > 0]
    for row in productive[:8]:
        lines.append(
            f"- {row['dataset_id']}: {row['hits']}/{row['sims']} hits "
            f"({row['hit_rate']:.0%}), best {row['best_sharpe']:.2f}, "
            f"{row['days_explored']}d explored"
        )
    if not productive:
        lines.append("- None yet")
    lines.append("#### ZERO SO FAR")
    zero = [r for r in rows if r["hits"] == 0]
    for row in zero[:10]:
        marker = "EVIDENCE" if row["needs_review"] else "TOO EARLY"
        lines.append(
            f"- {row['dataset_id']}: 0/{row['sims']} over {row['days_explored']}d "
            f"(best {row['best_sharpe']:.2f}) [{marker}]"
        )
    if not zero:
        lines.append("- None")
    return {
        "digest_markdown": "\n".join(lines[: max(4, int(max_lines))]),
        "productive": [r["dataset_id"] for r in productive],
        "zero_yield": [r["dataset_id"] for r in zero],
        "needs_review": [r["dataset_id"] for r in rows if r["needs_review"]],
        "summary": rep["summary"],
    }


def format_report_md(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        f"# Dataset Yield ({report['region']}/D{report['delay']})",
        "",
        f"- datasets `{s['datasets']}` | simulations `{s['sims_total']}`"
        f" | worth a look `{s['needs_review']}`",
        "",
        "| dataset | sims | hits | hit-rate | best Sh | days | note |",
        "|:--|--:|--:|--:|--:|--:|:--|",
    ]
    for r in report["datasets"]:
        lines.append(
            f"| `{r['dataset_id']}` | {r['sims']} | {r['hits']} | "
            f"{r['hit_rate']:.1%} | {r['best_sharpe']:.2f} | {r['days_explored']} | "
            f"{r['note']} |"
        )
    return "\n".join(lines)


__all__ = [
    "dataset_effectiveness",
    "dataset_report",
    "dataset_yield_view",
    "format_report_md",
]