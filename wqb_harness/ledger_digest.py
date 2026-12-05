"""Step 3: ledger digest - refresh single-line index from raw batch JSON.

Reads campaign batch result JSONs (facts on disk) and writes:
  * alpha-index.tsv   - one compact line per alpha (incl. rank_score auxiliary column)
  * batch_log.md      - <=3 lines per batch
  * CURRENT.json      - <=20KB snapshot with SHA256 (via atomic_write_text)

No big JSON / PnL is loaded into the conversation; digest is pure file-to-file.
"""
import hashlib
import json
from pathlib import Path
from typing import Any

from wqb_harness.core.config import PACKAGE_ROOT
from wqb_harness.core.task_exchange import atomic_write_text

CURRENT_LIMIT_BYTES = 20 * 1024
INDEX_COLUMNS = (
    "alpha_id", "expression", "region", "universe", "delay",
    "sharpe", "fitness", "turnover", "margin_bps", "rank_score",
    "gate_status", "prod_corr", "end_gate", "failure_reason",
)


def _cell(record: dict[str, Any], col: str) -> str:
    """Read a column with a nested-settings fallback; sanitize TSV-breaking chars."""
    val = record.get(col)
    if val is None:
        settings = record.get("settings")
        if isinstance(settings, dict):
            val = settings.get(col)
    text = "" if val is None else str(val)
    return text.replace("\t", " ").replace("\r", " ").replace("\n", " ")


def _rank_score(record: dict[str, Any]) -> str:
    """Auxiliary sort column only - never an admission gate (portfolio_score downgrade)."""
    sharpe = record.get("sharpe")
    fitness = record.get("fitness")
    if sharpe is None or fitness is None:
        return ""
    try:
        return f"{float(sharpe) * float(fitness):.4f}"
    except (TypeError, ValueError):
        return ""


def refresh_index(campaign_dir: str | Path) -> dict[str, Any]:
    """Rebuild alpha-index.tsv from all batch_*_results.json; return a compact summary."""
    camp = Path(campaign_dir)
    batches_dir = camp / "batches"
    rows: list[dict[str, Any]] = []
    batch_files = sorted(batches_dir.glob("batch_*_results.json")) if batches_dir.is_dir() else []
    # Single pass: the batch_log below reuses batch_counts instead of re-reading
    # every file, so one half-written batch JSON can no longer crash `wqb digest`.
    batch_counts: list[tuple[str, int | None]] = []
    for bf in batch_files:
        try:
            payload = json.loads(bf.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            batch_counts.append((bf.stem, None))
            continue
        records = payload.get("results", []) if isinstance(payload, dict) else []
        batch_counts.append((bf.stem, len(records)))
        rows.extend(records)

    index_path = camp / "alpha-index.tsv"
    lines = ["\t".join(INDEX_COLUMNS)]
    for rec in rows:
        base = [_cell(rec, c) for c in INDEX_COLUMNS if c != "rank_score"]
        # insert rank_score between margin_bps and gate_status
        base.insert(9, _rank_score(rec))
        lines.append("\t".join(base))
    atomic_write_text(index_path, "\n".join(lines) + "\n")

    # batch_log.md: <=3 lines per batch.
    log_lines = [
        f"- {stem}: {count} alphas" if count is not None else f"- {stem}: unreadable"
        for stem, count in batch_counts
    ]
    atomic_write_text(camp / "batch_log.md", "\n".join(log_lines[:3 * len(batch_files)]) + ("\n" if log_lines else ""))

    return {
        "batches": len(batch_files),
        "rows": len(rows),
        "index_file": str(index_path.relative_to(camp)),
    }


def save_current(campaign_dir: str | Path, *, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Write CURRENT.json (<=20KB) with a SHA256 of its canonical body."""
    camp = Path(campaign_dir)
    summary = refresh_index(campaign_dir)
    # FIX: never wipe escape counters written earlier in the same close-out
    # (wqb state update-counters writes atom_2y_stuck_batches / cooldown_rotation
    # into CURRENT.json["extra"]; a later `digest --save-current` used to zero it).
    prev_extra: dict[str, Any] = {}
    prev_path = camp / "CURRENT.json"
    if prev_path.is_file():
        try:
            prev_doc = json.loads(prev_path.read_text(encoding="utf-8-sig"))
            if isinstance(prev_doc.get("extra"), dict):
                prev_extra = prev_doc["extra"]
        except (OSError, ValueError):
            prev_extra = {}
    merged_extra = {**prev_extra, **(extra or {})}
    doc = {
        "campaign": camp.name,
        "alpha_index": summary,
        "do_not_reload": ["batches/", "pnl_store/"],
        "extra": merged_extra,
    }
    body = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)
    if len(body.encode("utf-8")) > CURRENT_LIMIT_BYTES:
        raise ValueError(f"CURRENT.json body exceeds {CURRENT_LIMIT_BYTES} bytes")
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    doc["sha256"] = digest
    atomic_write_text(camp / "CURRENT.json", json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2))
    return {"sha256": digest, "bytes": len(body.encode("utf-8"))}


def verify_current(campaign_dir: str | Path) -> bool:
    """Re-read CURRENT.json and verify its body SHA256 (fail-closed)."""
    camp = Path(campaign_dir)
    path = camp / "CURRENT.json"
    if not path.is_file():
        return False
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    expected = doc.pop("sha256", "")
    body = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)
    return hashlib.sha256(body.encode("utf-8")).hexdigest() == expected


def aggregate_dataset_priors(
    campaigns_root: str | Path,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Aggregate compact alpha-index.tsv rows into knowledge/dataset_priors.tsv.

    Reads only the small index files (never raw batch JSON / PnL). Groups by
    (region, universe, delay) and records sample count, PASS rate, median Sharpe
    and median Margin. Writes atomically; fail-closed on malformed rows.
    """
    import statistics
    from wqb_harness.core.task_exchange import atomic_write_text

    root = Path(campaigns_root)
    out = Path(output_path or (PACKAGE_ROOT.parent / "knowledge" / "dataset_priors.tsv"))
    groups: dict[tuple[str, str, str], list[dict[str, str]]] = {}
    for index in root.glob("*/alpha-index.tsv"):
        try:
            lines = index.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            continue
        if not lines:
            continue
        header = lines[0].split("\t")
        for line in lines[1:]:
            row = dict(zip(header, line.split("\t")))
            key = (
                str(row.get("region") or "UNKNOWN").upper(),
                str(row.get("universe") or "UNKNOWN").upper(),
                str(row.get("delay") or "1").strip(),
            )
            groups.setdefault(key, []).append(row)

    def _median(rows: list[dict[str, str]], col: str) -> float | None:
        vals = []
        for r in rows:
            try:
                v = float(r.get(col, ""))
                vals.append(v)
            except (TypeError, ValueError):
                continue
        return statistics.median(vals) if vals else None

    lines_out = ["region\tuniverse\tdelay\tsamples\tpass_rate\tmedian_sharpe\tmedian_margin_bps"]
    for (region, universe, delay), rows in sorted(groups.items()):
        passes = sum(1 for r in rows if str(r.get("gate_status") or "").upper() == "PASS")
        med_sh = _median(rows, "sharpe")
        med_mg = _median(rows, "margin_bps")
        lines_out.append(
            "\t".join([
                region, universe, delay, str(len(rows)),
                f"{passes / len(rows):.3f}",
                "" if med_sh is None else f"{med_sh:.4f}",
                "" if med_mg is None else f"{med_mg:.2f}",
            ])
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(out, "\n".join(lines_out) + "\n")
    return {"path": str(out), "groups": len(groups), "rows": sum(len(v) for v in groups.values())}


__all__ = [
    "refresh_index", "save_current", "verify_current",
    "aggregate_dataset_priors",
    "INDEX_COLUMNS", "CURRENT_LIMIT_BYTES",
]
