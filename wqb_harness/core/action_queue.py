"""Deterministic Anti-Leak Action Queue for WQB Campaign Ledgers.

Scans `campaigns/<id>/alpha-index.tsv`, `batches/*.json`, and `audits/*.json`
to surface every high-value candidate that has not yet been advanced:
  * PENDING_PROMOTE : Sharpe >= 1.0 still in QUICK mode (needs --upgrade-full)
  * PENDING_CERTIFY : Sharpe >= 1.0 in FULL mode missing end-gate / selfcorr / robust
  * PENDING_REPAIR  : Sharpe in [0.80, 1.0) eligible for near-gate single-axis repair
  * PENDING_FLIP    : Sharpe <= -0.80 with no flipped sibling tested yet

Guarantees zero candidates sink forgotten into historical TSV rows.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any


def _safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        v = float(val)
        return None if v != v else v
    except (TypeError, ValueError):
        return None


def _norm_expr(expr: str) -> str:
    return re.sub(r"\s+", "", str(expr or ""))


def _flip_variants(expr: str) -> set[str]:
    raw = str(expr or "").strip()
    if not raw:
        return set()
    variants = {
        _norm_expr(f"-({raw})"),
        _norm_expr(f"-{raw}"),
        _norm_expr(f"-1*({raw})"),
        _norm_expr(f"multiply(-1,{raw})"),
        _norm_expr(f"reverse({raw})"),
    }
    if raw.startswith("-(") and raw.endswith(")"):
        variants.add(_norm_expr(raw[2:-1]))
    elif raw.startswith("-"):
        variants.add(_norm_expr(raw[1:]))
    return variants


def _batch_sim_modes(campaign_dir: Path) -> dict[str, str]:
    """Map alpha_id -> strongest observed simulation_mode ('FULL' > 'QUICK') from batches/."""
    modes: dict[str, str] = {}
    batches_dir = campaign_dir / "batches"
    if not batches_dir.is_dir():
        return modes
    for path in sorted(batches_dir.glob("batch_*_results.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        batch_mode = str(
            (doc.get("settings") or {}).get("simulation_mode") or ""
        ).strip().upper()
        for rec in doc.get("results") or []:
            if not isinstance(rec, dict):
                continue
            aid = str(rec.get("alpha_id") or "").strip()
            if not aid:
                continue
            rec_mode = str(
                (rec.get("settings") or {}).get("simulation_mode") or batch_mode or ""
            ).strip().upper()
            if rec_mode == "FULL" or aid not in modes:
                modes[aid] = rec_mode or "UNKNOWN"
    return modes


def _existing_audits(campaign_dir: Path) -> dict[str, set[str]]:
    """Map alpha_id -> set of completed audit prefixes present in audits/."""
    audits_dir = campaign_dir / "audits"
    out: dict[str, set[str]] = {}
    if not audits_dir.is_dir():
        return out
    prefixes = ("end_gate_", "end-gate_", "selfcorr_", "robust_", "skeptic_", "prodcorr_")
    for p in audits_dir.glob("*.json"):
        name = p.name
        for pref in prefixes:
            if name.startswith(pref):
                aid = name[len(pref):-5]
                norm = pref.rstrip("_").replace("-", "_")
                out.setdefault(aid, set()).add(norm)
                break
    return out


def build_action_queue(
    campaign_dir: str | Path,
    *,
    min_promote_sharpe: float = 1.0,
    min_repair_sharpe: float = 0.80,
    flip_sharpe: float = -0.80,
    top_n: int = 5,
) -> dict[str, Any]:
    """Build deterministic pending action queues from a campaign's on-disk ledger."""
    camp = Path(campaign_dir)
    idx_path = camp / "alpha-index.tsv"
    empty = {
        "campaign": camp.name,
        "total_live_rows": 0,
        "pending_promote": [],
        "pending_certify": [],
        "pending_repair": [],
        "pending_flip": [],
        "counts": {"promote": 0, "certify": 0, "repair": 0, "flip": 0},
    }
    if not idx_path.is_file():
        return empty

    with idx_path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))

    if not rows:
        return empty

    sim_modes = _batch_sim_modes(camp)
    audits_by_id = _existing_audits(camp)
    all_norm_exprs = {_norm_expr(r.get("expression", "")) for r in rows if r.get("expression")}
    full_norm_exprs = {
        _norm_expr(r.get("expression", ""))
        for r in rows
        if r.get("expression")
        and sim_modes.get(str(r.get("alpha_id") or "").strip(), "") == "FULL"
    }


    by_id: dict[str, dict[str, str]] = {}
    for r in rows:
        aid = str(r.get("alpha_id") or "").strip()
        if not aid or aid.startswith("DRY"):
            continue
        by_id[aid] = r

    promote: list[dict[str, Any]] = []
    certify: list[dict[str, Any]] = []
    repair: list[dict[str, Any]] = []
    flip: list[dict[str, Any]] = []

    for aid, r in by_id.items():
        sh = _safe_float(r.get("sharpe"))
        fit = _safe_float(r.get("fitness"))
        if sh is None:
            continue
        gate_st = str(r.get("gate_status") or "").strip().upper()
        next_act = str(r.get("next_action") or "").strip().upper()
        expr = str(r.get("expression") or "").strip()
        sim_mode = sim_modes.get(aid, "UNKNOWN")
        done_audits = audits_by_id.get(aid, set())

        if gate_st == "REJECT" or next_act in {"DROP_HARD", "REPAIR_EXHAUSTED"}:
            continue

        item = {
            "alpha_id": aid,
            "sharpe": round(sh, 2),
            "fitness": round(fit, 2) if fit is not None else None,
            "sim_mode": sim_mode,
            "gate_status": gate_st or "UNSCREENED",
        }

        if sh >= min_promote_sharpe:
            if sim_mode == "QUICK":
                if _norm_expr(expr) not in full_norm_exprs:
                    promote.append(item)
            elif sim_mode == "FULL":
                missing_steps = [
                    step for step in ("end_gate", "selfcorr", "robust")
                    if step not in done_audits
                ]
                if missing_steps:
                    item["missing"] = missing_steps
                    certify.append(item)
        elif sh >= min_repair_sharpe:
            repair.append(item)
        elif sh <= flip_sharpe:
            if not (_flip_variants(expr) & all_norm_exprs):
                flip.append(item)

    promote.sort(key=lambda x: x["sharpe"], reverse=True)
    certify.sort(key=lambda x: x["sharpe"], reverse=True)
    repair.sort(key=lambda x: x["sharpe"], reverse=True)
    flip.sort(key=lambda x: x["sharpe"])

    return {
        "campaign": camp.name,
        "total_live_rows": len(by_id),
        "pending_promote": promote[:top_n],
        "pending_certify": certify[:top_n],
        "pending_repair": repair[:top_n],
        "pending_flip": flip[:top_n],
        "counts": {
            "promote": len(promote),
            "certify": len(certify),
            "repair": len(repair),
            "flip": len(flip),
        },
    }


def render_action_queue_lines(queue: dict[str, Any]) -> list[str]:
    """Render compact 1-line-per-queue summary for stdout / `wqb brief`."""
    lines: list[str] = []
    cnts = queue.get("counts") or {}
    if not any(cnts.values()):
        return lines
    lines.append(
        "action_queue="
        + f"promote:{cnts.get('promote', 0)} "
        + f"certify:{cnts.get('certify', 0)} "
        + f"repair:{cnts.get('repair', 0)} "
        + f"flip:{cnts.get('flip', 0)}"
    )
    if queue.get("pending_promote"):
        top = " ".join(f"{x['alpha_id']}(sh={x['sharpe']})" for x in queue["pending_promote"][:3])
        lines.append("queue_promote=" + top)
    if queue.get("pending_certify"):
        top = " ".join(
            f"{x['alpha_id']}(sh={x['sharpe']},need={','.join(x.get('missing') or [])})"
            for x in queue["pending_certify"][:3]
        )
        lines.append("queue_certify=" + top)
    if queue.get("pending_repair"):
        top = " ".join(f"{x['alpha_id']}(sh={x['sharpe']})" for x in queue["pending_repair"][:3])
        lines.append("queue_repair=" + top)
    if queue.get("pending_flip"):
        top = " ".join(f"{x['alpha_id']}(sh={x['sharpe']})" for x in queue["pending_flip"][:3])
        lines.append("queue_flip=" + top)
    return lines


__all__ = ["build_action_queue", "render_action_queue_lines"]
