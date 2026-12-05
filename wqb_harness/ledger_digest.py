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
    # P0 §1.1 + 补充施工 §1a: appended at the END so older TSV readers keep
    # their positional columns; readers match by header name so old files stay
    # readable. No new top-level module: everything lives in this digest wheel.
    "returns", "drawdown", "2y_sharpe", "local_sc", "failed_checks",
    # P1-4: repair-mode lineage. Without these the repair-round cap and the per-parent
    # polish budget had nothing to count, so both limits were silently inert.
    "parent_alpha_id", "mode", "channel",
    # V2: the 5-tier routing verdict. It lived only inside gate output, so the
    # ledger showed a raw Sharpe with no statement about what the next round is
    # allowed to do with it - and every reader re-derived a different answer.
    "next_action",
    # V2 §2.2: the batch this row came from. Two counters need BATCH boundaries and
    # neither can be derived from legs: the repair ROUND cap (<=2 rounds, i.e. two
    # repair batches) and the "3 batches without progress" stall counter. Counting
    # legs instead made one 8-expression repair batch look like 8 rounds, so the
    # cap fired after the FIRST surgery - the opposite of its purpose.
    "batch",
    # L2/L3: the projection axis of the row. The coverage gate needs it to ask
    # "how many neutralisations were actually tried?", and without the column that
    # answer was always the default - so the gate could never see a second axis.
    # Populated by the nested-settings fallback in _cell (settings.neutralization).
    "neutralization",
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


def _next_action_cell(record: dict[str, Any]) -> str:
    """V2: the 5-tier routing verdict for this record (empty when unknowable).

    Derived from the record's own numbers so the ledger and the gate can never
    disagree, and so a later reader does not have to re-derive a threshold.
    """
    from wqb_harness.core.gates import classify_next_round_action
    from wqb_harness.core.models import SimResult

    try:
        sim = SimResult.model_validate(record)
    except Exception:  # noqa: BLE001 - a half-written record is simply unlabelled
        return ""
    try:
        verdict = classify_next_round_action(
            sim,
            channel=str(record.get("channel") or "RA"),
        )
    except Exception:  # noqa: BLE001
        return ""
    return str(verdict.get("next_action") or "")


def _rank_score(record: dict[str, Any]) -> str:
    """Signed Shinka weight: sign(sharpe) * abs(sharpe * fitness).

    L3: a plain product let two negatives multiply into a POSITIVE score, so the
    live ledgers ranked genuinely toxic alphas at the top (EUR RR9J1r6n at
    Sharpe -1.18 / Fitness -0.34 scored +0.40 and led the board; GLB e7Nlj7od at
    -3.02 / -1.32 scored +3.99). The sign of the Sharpe is what decides whether a
    candidate belongs on the recommendation board, so it is applied separately: a
    non-positive Sharpe can never produce a positive rank_score.
    """
    sharpe = record.get("sharpe")
    fitness = record.get("fitness")
    if sharpe is None or fitness is None:
        return ""
    try:
        sh = float(sharpe)
        fit = float(fitness)
    except (TypeError, ValueError):
        return ""
    if sh != sh or fit != fit:  # NaN
        return ""
    sign = 1.0 if sh > 0 else (-1.0 if sh < 0 else 0.0)
    return f"{sign * abs(sh * fit):.4f}"


def _read_json(path: Path) -> dict[str, Any] | None:
    """Read one small audit JSON; any unreadable file is treated as absent."""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _audit_backfill(camp: Path) -> dict[str, dict[str, str]]:
    """Scan audits/*.json once and map alpha_id -> compact backfill fields.

    Fills the five index columns that used to stay empty (gate_status /
    local_sc / prod_corr / end_gate / failure_reason) plus 2y_sharpe /
    failed_checks. Only the small audit files are read - raw batch JSON /
    PnL never enter the conversation.
    """
    audits = camp / "audits"
    if not audits.is_dir():
        return {}
    backfill: dict[str, dict[str, str]] = {}

    def _cell_for(aid: str) -> dict[str, str]:
        return backfill.setdefault(str(aid), {})

    from wqb_harness.core.task_exchange import verify_signed_audit

    for path in sorted(audits.glob("*.json")):
        # P2-1: an audit that is not HMAC-signed (or was hand-edited) must never
        # backfill the index. A tampered JSON used to be able to inject a failure
        # reason or a fake prod_corr straight into alpha-index.tsv.
        _ok, data, _why = verify_signed_audit(path)
        if not _ok or data is None:
            continue
        stem = path.stem
        # Audit sidecars carry alpha_id in the body; older/hand-written ones may
        # only encode it in the filename (selfcorr_<ID>.json etc).
        aid = str(data.get("alpha_id") or "")
        if not aid:
            for prefix in ("screen_", "end-gate_", "selfcorr_", "prodcorr_"):
                if stem.startswith(prefix):
                    aid = stem[len(prefix):]
                    break
        rows = data.get("evidence_rows") or []
        row0 = rows[0] if rows and isinstance(rows[0], dict) else {}
        if stem.startswith("screen_") and aid:
            cell = _cell_for(aid)
            cell["gate_status"] = str(data.get("verdict") or "")
            failed = row0.get("failed_checks") or []
            cell["failed_checks"] = ",".join(str(f) for f in failed)
            reasons = []
            for r in (data.get("rejected") or []):
                if isinstance(r, dict) and str(r.get("alpha_id")) == aid:
                    reasons.extend(str(x) for x in (r.get("reasons") or []))
            cell["failure_reason"] = "; ".join(dict.fromkeys(reasons))
        elif stem.startswith("end-gate_") and aid:
            cell = _cell_for(aid)
            cell["end_gate"] = str(data.get("verdict") or "")
            sharpes = (data.get("diagnostics") or {}).get("recent_2y_sharpes") or []
            if sharpes:
                try:
                    cell["2y_sharpe"] = f"{float(sharpes[-1][1]):.4f}"
                except (TypeError, ValueError, IndexError):
                    pass
        elif stem.startswith("selfcorr_") and aid:
            cell = _cell_for(aid)
            val = data.get("max_corr", data.get("self_corr"))
            if val is not None:
                cell["local_sc"] = str(val)
        elif stem.startswith("prodcorr_") and aid:
            cell = _cell_for(aid)
            if data.get("prod_corr") is not None:
                cell["prod_corr"] = str(data["prod_corr"])
    return backfill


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
        # V2 §2.2: stamp the batch number on every row. The envelope carries it
        # explicitly; the filename is the fallback for older batch files written
        # before that key existed (batch_007_results.json -> 7).
        _bno = None
        if isinstance(payload, dict):
            try:
                _bno = int(payload.get("batch")) if payload.get("batch") is not None else None
            except (TypeError, ValueError):
                _bno = None
        if _bno is None:
            _digits = "".join(ch for ch in bf.stem.split("_")[1] if ch.isdigit())                 if bf.stem.startswith("batch_") else ""
            _bno = int(_digits) if _digits else None
        if _bno is not None:
            for _rec in records:
                if isinstance(_rec, dict) and not _rec.get("batch"):
                    _rec["batch"] = _bno
        rows.extend(records)

    audit_fill = _audit_backfill(camp)
    index_path = camp / "alpha-index.tsv"
    lines = ["\t".join(INDEX_COLUMNS)]
    for rec in rows:
        aid = str(rec.get("alpha_id") or "")
        fill = audit_fill.get(aid) or {}
        base = []
        for c in INDEX_COLUMNS:
            if c == "rank_score":
                continue
            if c == "next_action":
                val = _cell(rec, c) or _next_action_cell(rec)
                if not val and fill.get(c):
                    val = fill[c]
                base.append(val)
                continue
            val = _cell(rec, c)
            # Never overwrite a real batch value with an empty audit cell.
            if not val and fill.get(c):
                val = fill[c]
            base.append(val)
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


# Tier ordering for "did this batch make progress?". A batch is PRODUCTIVE only if
# at least one of its rows sits at NEXT_ROUND_REPAIR or above - i.e. the batch
# produced something the next round is allowed to spend legs on. DROP_* and
# NEXT_ROUND_DIAGNOSE mean "still looking", which is normal for explore batches but
# is exactly what a run of 3-5 batches with no progress looks like.
PRODUCTIVE_ACTIONS = frozenset({"NEXT_ROUND_REPAIR", "PROMOTE_FULL"})
ACTION_ORDER = {
    "DROP_HARD": 0, "DROP_WEAK": 1, "NEXT_ROUND_DIAGNOSE": 2,
    "NEXT_ROUND_REPAIR": 3, "PROMOTE_FULL": 4,
}


def read_index_rows(campaign_dir: str | Path) -> list[dict[str, str]]:
    """Read alpha-index.tsv as dicts; empty list when absent or unreadable."""
    path = Path(campaign_dir) / "alpha-index.tsv"
    if not path.is_file():
        return []
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return []
    if not lines:
        return []
    header = lines[0].split("\t")
    out: list[dict[str, str]] = []
    for line in lines[1:]:
        cells = line.split("\t")
        out.append({h: (cells[i] if i < len(cells) else "") for i, h in enumerate(header)})
    return out


def batch_progress(campaign_dir: str | Path) -> list[dict[str, Any]]:
    """Per-batch roll-up used by BOTH the repair round cap and the stall brake.

    The two rules are one question asked twice - "has this track advanced in the
    last few batches?" - so they read the same wheel. Rows are grouped by the
    ledger's batch column; a row with no batch stamp (a legacy ledger) groups by
    MODE instead, so one repair batch still counts as one round rather than one
    round per leg.
    """
    rows = read_index_rows(campaign_dir)
    if not rows:
        return []
    by_batch: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        key = str(row.get("batch") or "").strip()
        if not key:
            key = "legacy:" + (str(row.get("mode") or "").strip().lower() or "?")
        by_batch.setdefault(key, []).append(row)
    out: list[dict[str, Any]] = []
    for key, group in by_batch.items():
        modes = [str(r.get("mode") or "").strip().lower() for r in group]
        actions = [str(r.get("next_action") or "").strip() for r in group]
        best = max(actions, key=lambda a: ACTION_ORDER.get(a, -1)) if actions else ""
        out.append({
            "batch": key,
            "rows": len(group),
            "modes": modes,
            "actions": actions,
            "best_action": best,
            "productive": any(a in PRODUCTIVE_ACTIONS for a in actions),
            "is_repair": any(m == "repair" for m in modes),
        })

    def _sort_key(item: dict[str, Any]) -> tuple[int, str]:
        try:
            return (int(str(item["batch"])), "")
        except (TypeError, ValueError):
            return (10**9, str(item["batch"]))

    out.sort(key=_sort_key)
    return out


def read_index_view(campaign_dir: str | Path, *, tail: int | None = None,
                    top: int | None = None) -> list[str]:
    """Read the index TSV and return header + at most N rows (read-only view).

    ``tail`` keeps the last N rows; ``top`` keeps the first K. Neither mode ever
    loads raw batch JSON / PnL. Both are mutually exclusive (top wins).
    """
    path = Path(campaign_dir) / "alpha-index.tsv"
    if not path.is_file():
        return []
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return []
    if not lines:
        return []
    header, rows = lines[0], lines[1:]
    if top is not None and int(top) > 0:
        rows = rows[: int(top)]
    elif tail is not None and int(tail) > 0:
        rows = rows[-int(tail):]
    return [header] + rows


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
    """Re-read CURRENT.json and verify it (fail-closed).

    P1-3: there used to be TWO implementations of this check with different rules,
    so a snapshot could satisfy one caller and fail the other. The state-governance
    version is now the only one; this is a thin boolean wrapper for compatibility.
    """
    from wqb_harness import state_gov

    try:
        return bool(state_gov.verify_current(campaign_dir)["ok"])
    except Exception:  # noqa: BLE001 - verify never raises, but fail closed anyway
        return False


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
    skipped = 0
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
            region = str(row.get("region") or "").strip().upper()
            universe = str(row.get("universe") or "").strip().upper()
            # A row with no region/universe is not a prior - it is a half-written
            # record. Bucketing it under "UNKNOWN/UNKNOWN" manufactured a fake group
            # whose medians were quoted back as if they described a real scope.
            if not region or not universe or region == "UNKNOWN" or universe == "UNKNOWN":
                skipped += 1
                continue
            key = (region, universe, str(row.get("delay") or "1").strip())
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
    return {
        "path": str(out),
        "groups": len(groups),
        "rows": sum(len(v) for v in groups.values()),
        "skipped_unknown_scope": skipped,
    }


__all__ = [
    "refresh_index", "read_index_view", "save_current", "verify_current",
    "aggregate_dataset_priors",
    "INDEX_COLUMNS", "CURRENT_LIMIT_BYTES",
]
