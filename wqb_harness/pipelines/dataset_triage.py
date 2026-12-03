"""Dataset triage: stop pouring simulations into datasets that never pay off.

The mining numbers made this concrete (2026-12-03 audit of `wqb_state.db`):

    QUICK simulations          4395
    QUICK candidates             80   (1.82%)
    simulations spent on the 13 datasets with a 0.0% hit rate   3216  (73%)

In other words three quarters of the simulation budget bought nothing. The
knowledge base already prescribes the remedy - KB 44461992405015:

    "switch direction: a field judged to be a dead signal or a factory field is
     removed from the candidate pool; TWO CONSECUTIVE batches without a hit ->
     stop pouring on more, run triage first (is the problem the field pool, the
     hypothesis quality, or the operator expression?)"

That rule was never implemented: `blocker_streaks` tracks per-ALPHA optimisation
tactics, and `build_relay_session_feedback` only ever looks at ONE dataset, so
nothing in the harness could notice "we have simulated this dataset 564 times and
still have zero candidates".

This module supplies exactly that missing global view. It is read-only/triage:
it never deletes history, it only tells the conductor which datasets to skip and
which ones deserve the next batch.
"""
from __future__ import annotations

from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.storage import StorageManager

# KB 44461992405015: "two consecutive batches without a hit -> triage".
DEFAULT_MAX_BARREN_BATCHES = 2


def _triage_cfg(cfg: dict[str, Any] | None) -> dict[str, Any]:
    full = cfg if cfg is not None else load_settings()
    return full.get("dataset_triage") or {}


def dataset_effectiveness(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    min_sims: int = 20,
    hit_sharpe: float = 1.25,
    cfg: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Per-dataset QUICK-mode yield, most promising first.

    ``batches`` counts distinct simulation rounds (distinct ``created_at`` minutes),
    because "two consecutive batches without a hit" is the KB trigger and a single
    wave can contain several batches.
    """
    reg = str(region or "DEU").upper()
    dly = int(delay)
    floor = max(1, int(min_sims))
    hit = float(hit_sharpe)
    sql = """
        SELECT dataset_id,
               COUNT(*) AS sims,
               SUM(CASE WHEN sharpe >= ? THEN 1 ELSE 0 END) AS hits,
               MAX(sharpe) AS best_sharpe,
               AVG(sharpe) AS avg_sharpe,
               COUNT(DISTINCT substr(created_at, 1, 16)) AS batches,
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
        rows = conn.execute(sql, (hit, reg, dly, floor)).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        sims = int(r["sims"] or 0)
        hits = int(r["hits"] or 0)
        # Batches with at least one hit, counted from the tail: the KB rule is about
        # CONSECUTIVE barren rounds, so the current tail is what matters.
        out.append(
            {
                "dataset_id": str(r["dataset_id"]),
                "sims": sims,
                "hits": hits,
                "hit_rate": round(hits / sims, 4) if sims else 0.0,
                "best_sharpe": round(float(r["best_sharpe"] or 0.0), 2),
                "avg_sharpe": round(float(r["avg_sharpe"] or 0.0), 2),
                "batches": int(r["batches"] or 0),
                "last_at": str(r["last_at"] or ""),
            }
        )
    return out


def _consecutive_barren_batches(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    dataset_id: str,
    hit_sharpe: float,
) -> int:
    """How many of the most recent batches produced no hit at all."""
    sql = """
        SELECT substr(created_at, 1, 16) AS batch,
               SUM(CASE WHEN sharpe >= ? THEN 1 ELSE 0 END) AS hits
        FROM alphas_record
        WHERE region = ? AND delay = ? AND dataset_id = ?
          AND expression IS NOT NULL AND sharpe IS NOT NULL
        GROUP BY batch
        ORDER BY batch DESC
        LIMIT 12
    """
    with storage._connect() as conn:
        rows = conn.execute(
            sql, (float(hit_sharpe), str(region).upper(), int(delay), str(dataset_id)),
        ).fetchall()
    streak = 0
    for r in rows:
        if int(r["hits"] or 0) > 0:
            break
        streak += 1
    return streak


def triage_datasets(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    min_sims: int = 20,
    hit_sharpe: float = 1.25,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Split datasets into continue / triage / exhausted per the KB rule.

    * ``exhausted`` - enough simulations AND never a hit: stop pouring simulation budget in.
    * ``triage``    - had hits historically but the last N batches were barren: inspect
      the field pool / hypothesis / operators before spending more.
    * ``continue``  - still producing; keep mining.
    """
    tcfg = _triage_cfg(cfg)
    min_sims = int(tcfg.get("min_sims", min_sims))
    hit_sharpe = float(tcfg.get("hit_sharpe", hit_sharpe))
    max_barren = int(tcfg.get("max_consecutive_barren_batches", DEFAULT_MAX_BARREN_BATCHES))
    exhausted_sims = int(tcfg.get("exhausted_after_sims", 0))
    exhausted_alpha = float(tcfg.get("exhausted_zero_hit_probability", 0.05))

    rows = dataset_effectiveness(
        storage, region=region, delay=delay,
        min_sims=min_sims, hit_sharpe=hit_sharpe, cfg=cfg,
    )
    # Baseline = how often a simulation anywhere in this region/delay reaches the bar.
    # Using it (instead of an arbitrary count) makes "0 out of N" a real probability.
    total_sims = sum(r["sims"] for r in rows) or 0
    total_hits = sum(r["hits"] for r in rows)
    baseline_rate = (total_hits / total_sims) if total_sims else 0.0

    buckets: dict[str, list[dict[str, Any]]] = {"continue": [], "triage": [], "exhausted": []}
    for row in rows:
        streak = _consecutive_barren_batches(
            storage, region=region, delay=delay,
            dataset_id=row["dataset_id"], hit_sharpe=hit_sharpe,
        )
        row["consecutive_barren_batches"] = streak
        if row["hits"] == 0:
            # Never produced a single candidate. Distinguish "unlucky sample" from
            # "this dataset does not carry the signal" instead of using a flat sim count:
            # if the REGION-wide baseline hit rate makes 0-in-N this unlikely, the wait
            # is over. A flat threshold either condemns thin samples or keeps pouring.
            prob_zero = (1.0 - baseline_rate) ** max(0, row["sims"]) if baseline_rate > 0 else 1.0
            # exhausted_after_sims = 0 disables the flat-count rule entirely (the
            # statistical test is the real criterion); a positive value acts as a
            # floor so a large sample is never kept alive on a lucky p-value.
            over_count = exhausted_sims > 0 and row["sims"] >= exhausted_sims
            enough = over_count or prob_zero < exhausted_alpha
            row["verdict"] = "exhausted" if enough else "continue"
            row["zero_probability"] = round(prob_zero, 6)
            row["reason"] = (
                f"0/{row['sims']} hits, best {row['best_sharpe']:.2f}, "
                f"P(0 hits | region baseline {baseline_rate:.1%}) = {prob_zero:.4g}"
                if row["verdict"] == "exhausted"
                else f"0 hits in {row['sims']} sims - not yet conclusive (p={prob_zero:.2f})"
            )
        elif streak >= max_barren:
            row["verdict"] = "triage"
            row["reason"] = (
                f"{streak} consecutive barren batches despite {row['hits']} earlier hit(s)"
            )
        else:
            row["verdict"] = "continue"
            row["reason"] = f"{row['hits']}/{row['sims']} hits, last streak {streak}"
        buckets[row["verdict"]].append(row)

    wasted = sum(r["sims"] for r in buckets["exhausted"])
    total = sum(r["sims"] for r in rows) or 0
    return {
        "region": str(region).upper(),
        "delay": int(delay),
        "hit_sharpe": hit_sharpe,
        "max_consecutive_barren_batches": max_barren,
        "datasets": rows,
        "buckets": buckets,
        "summary": {
            "datasets_scored": len(rows),
            "continue": len(buckets["continue"]),
            "triage": len(buckets["triage"]),
            "exhausted": len(buckets["exhausted"]),
            "sims_total": total,
            "sims_wasted_on_exhausted": wasted,
            "waste_ratio": round(wasted / total, 4) if total else 0.0,
        },
    }


def exhausted_dataset_ids(
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    cfg: dict[str, Any] | None = None,
) -> set[str]:
    """Datasets the conductor should not hand out as fresh mining targets."""
    res = triage_datasets(storage, region=region, delay=delay, cfg=cfg)
    return {r["dataset_id"] for r in res["buckets"]["exhausted"]}


def format_triage_md(result: dict[str, Any]) -> str:
    s = result["summary"]
    lines = [
        f"# Dataset Triage ({result['region']}/D{result['delay']})",
        "",
        f"- continue `{s['continue']}` | triage `{s['triage']}` | exhausted `{s['exhausted']}`",
        f"- simulations spent on exhausted datasets: `{s['sims_wasted_on_exhausted']}`"
        f" / `{s['sims_total']}` ({s['waste_ratio']:.0%})",
    ]
    if result["buckets"]["exhausted"]:
        lines += ["", "## Exhausted - stop pouring", "", "| dataset | sims | best Sh | reason |", "|:--|--:|--:|:--|"]
        for r in result["buckets"]["exhausted"]:
            lines.append(f"| `{r['dataset_id']}` | {r['sims']} | {r['best_sharpe']:.2f} | {r['reason']} |")
    if result["buckets"]["triage"]:
        lines += ["", "## Triage - inspect before more spend", "", "| dataset | sims | hit-rate | barren streak | reason |", "|:--|--:|--:|--:|:--|"]
        for r in result["buckets"]["triage"]:
            lines.append(f"| `{r['dataset_id']}` | {r['sims']} | {r['hit_rate']:.1%} | {r['consecutive_barren_batches']} | {r['reason']} |")
    if result["buckets"]["continue"]:
        lines += ["", "## Continue", "", "| dataset | sims | hits | hit-rate | best Sh |", "|:--|--:|--:|--:|--:|"]
        for r in result["buckets"]["continue"][:15]:
            lines.append(f"| `{r['dataset_id']}` | {r['sims']} | {r['hits']} | {r['hit_rate']:.1%} | {r['best_sharpe']:.2f} |")
    return "\n".join(lines)


__all__ = [
    "dataset_effectiveness",
    "triage_datasets",
    "exhausted_dataset_ids",
    "format_triage_md",
]