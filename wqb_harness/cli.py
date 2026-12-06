"""Step 1: unified ``wqb`` CLI entry point (thin control-plane facade).

Skeleton subcommands only; real work is delegated to existing harness wheels in
later steps. stdout carries compact conclusions/TSV; diagnostics go to stderr.
UTF-8 output is forced for Windows consistency.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from wqb_harness import state_gov



EXIT_PRODCORR_BUSY = 75
PRODCORR_LOCK_BUSY = "PRODCORR_LOCK_BUSY"


SUBCOMMANDS: tuple[tuple[str, str], ...] = (
    ("precheck", "AST self-heal + MD5 dedup + Lesson 61 route guard"),
    ("sim", "Three-stage concurrent simulation runner"),
    ("digest", "Refresh alpha-index.tsv / batch_log.md ledgers"),
    ("gate", "Non-compensatory quality funnel (screen/prune/end-gate/selfcorr/prodcorr)"),
    ("robust", "Post-PC neighborhood / decay / rank-sign-winsorize audit"),
    ("kb", "SQLite FTS5 knowledge base search/read"),
    ("state", "State governance / constitution guard"),
    ("migrate", "Cross-region / cross-universe alpha migration"),
    ("daemon", "Outer-loop 3+1 slot scheduler"),
    ("brief", "Zero-friction briefing: constitution / campaign / slots / KB"),
    ("review", "Six-dimension confirmation health card (read-only)"),
    ("skeptic", "R3: black-box Zero-IS adversarial review (Python process, HMAC-signed)"),
    ("radar", "Stage-0 zero-LLM bare-field signal radar draft generator"),
    ("run-batch", "Thin fail-closed macro: precheck -> token -> sim -> action_queue"),
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wqb",
        description="WQB Alpha Harness — unified control plane",
    )
    subs = parser.add_subparsers(dest="command", metavar="<subcommand>")
    for name, help_text in SUBCOMMANDS:
        if name == "state":
            state_gov.register(subs)
            continue
        if name == "precheck":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--draft", required=True, help="Path to batch draft JSON")
            sub.add_argument("--channel", default="RA", choices=("RA", "ATOM", "PPA"))
            sub.add_argument("--allow-ppa-dual", action="store_true",
                             help="Exempt [Power Pool + ATOM] single-field Pure ATOM from forced-route padding")
            sub.add_argument("--fingerprint-db", default=None, help="Fingerprint SQLite path")
            sub.add_argument("--campaign", default=None,
                             help="Campaign dir (required for --mode repair round/gap checks)")
            sub.add_argument("--mode", default="probe",
                             choices=("explore", "diagnose", "repair", "robust", "probe"),
                             help="explore=new topology; diagnose=one-variable control on "
                                  "a parent; repair=near-gate polish; robust=deterministic "
                                  "audit variants; probe=canary, cumulative <=2 legs per "
                                  "campaign (then use explore/diagnose); auto-upgrades to "
                                  "diagnose when --parent-alpha-id is given)")
            sub.add_argument("--parent-alpha-id", default=None,
                             help="Required for --mode diagnose|robust (the alpha under test)")
            sub.add_argument("--strict-catalogue", action="store_true",
                             help="Fail-closed when the field catalogue is not fully synced")





            sub.add_argument("--history-db", default=None,
                             help="wqb_state.db used as the history source (same as sim --db)")



            sub.add_argument("--no-history", action="store_true",
                             help="Skip the historical duplicate check (explore/repair/"
                                  "diagnose consult it by default)")
            sub.add_argument("--sim-mode", default=None, choices=("QUICK", "FULL"),
                             help="Simulation mode this draft will run under")
            sub.add_argument("--force-repair", action="store_true",
                             help="V3: allow a repair beyond the near-gate band when a symptom is declared")
            sub.add_argument("--symptom", default=None,
                             help="V3: the check being repaired (e.g. LOW_2Y_SHARPE); implies --force-repair")
            sub.add_argument("--json", action="store_true", help="Emit full JSON report")
            continue
        if name == "sim":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--campaign", required=True, help="Campaign directory")
            sub.add_argument("--draft", default=None,
                             help="Batch draft JSON (optional with --upgrade-full)")
            sub.add_argument("--channel", default="RA", choices=("RA", "ATOM", "PPA"))
            sub.add_argument("--allow-ppa-dual", action="store_true",
                             help="Exempt [Power Pool + ATOM] single-field Pure ATOM from forced-route padding")
            sub.add_argument("--fingerprint-db", default=None)
            sub.add_argument("--mode", default="probe",
                             choices=("explore", "diagnose", "repair", "robust", "probe"))
            sub.add_argument("--parent-alpha-id", default=None,
                             help="Required for --mode diagnose|robust")
            sub.add_argument("--upgrade-full", default=None, nargs="+", metavar="ALPHA_ID",
                             help="L2/R1: promote one or more QUICK-screened alphas to FULL by "
                                  "rebuilding their draft from the campaign batches. A single id "
                                  "is paired with its own rank() sibling so the batch stays legal")
            sub.add_argument("--precheck-token", default=None,
                             help="One-time signed precheck_ok token (JSON or nonce)")
            sub.add_argument("--live", action="store_true",
                             help="Use the real WQBAdapter (network + quota). Exactly one of --live/--dry-run is required")
            sub.add_argument("--dry-run", action="store_true",
                             help="Offline DryRunWQBAdapter with SYNTHETIC DRY* data. Pytest-only; never for mining. "
                                  "Exactly one of --live/--dry-run is required")
            sub.add_argument("--sim-mode", default=None, choices=("QUICK", "FULL"),
                             help="Override simulation.simulation_mode for this batch. "
                                  "QUICK is cheap but the platform then omits the "
                                  "region-split and theme checks; use FULL for GLB/PPA.")
            sub.add_argument("--db", default=None,
                             help="Historical wqb_state.db path (MD5 dual-check + session cache)")
            sub.add_argument("--max-legs", type=int, default=None,
                             help="P1 §3.2: hard budget cap for this single track")
            continue
        if name == "digest":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--campaign", required=True, help="Campaign directory")
            sub.add_argument("--save-current", action="store_true", help="Also write CURRENT.json")
            sub.add_argument("--update-priors", action="store_true",
                             help="Aggregate campaign indexes into knowledge/dataset_priors.tsv")
            sub.add_argument("--tail", type=int, default=None,
                             help="Print only the last N index rows (read-only view)")
            sub.add_argument("--top", type=int, default=None,
                             help="Print only the first K index rows (read-only view)")
            continue
        if name == "gate":
            sub = subs.add_parser(name, help=help_text)
            g = sub.add_subparsers(dest="gate_cmd")
            for cmd in ("screen", "prune", "end-gate", "selfcorr", "prodcorr", "evidence", "pc-preflight"):
                sp = g.add_parser(cmd)


                sp.add_argument("--input", default=None, help="JSON file: SimResult dict(s)")
                sp.add_argument("--alpha-id", default=None, help="Alpha id for live corr queries")
                sp.add_argument("--live", action="store_true",
                                help="Query platform /correlations/* (must be explicitly requested)")
                sp.add_argument("--campaign", default=None, help="H1: persist verdict to audits/<cmd>_<alpha_id>.json")


                sp.add_argument("--campaigns", nargs="+", default=None,
                                help="S3: prune ACROSS these campaigns (cluster same-PnL "
                                     "twins into one champion per component)")
                sp.add_argument("--os-pnls", default=None, help="JSON file of OS PnL dict (selfcorr)")
                sp.add_argument("--prod-corr", type=float, default=None)
                sp.add_argument("--prod-corr-reference", default=None, help="JSON: ref -> [corr, known_pc]")
                sp.add_argument("--self-corr", type=float, default=None)
                sp.add_argument("--channel", default="RA", choices=("RA", "ATOM", "PPA"),
                                help="Channel for radar/funnel Failed determination")


                sp.add_argument("--lock-timeout", type=float, default=None,
                                dest="lock_timeout",
                                help="Seconds to wait for the 300s ProdCorr lock "
                                     "(default from settings.prodcorr_daemon); "
                                     "exceeding it exits 75 PRODCORR_LOCK_BUSY")
            continue
        if name == "robust":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--alpha-id", required=True)


            sub.add_argument("--expr", default=None)
            sub.add_argument("--campaign", required=True)
            sub.add_argument("--original-sharpe", type=float, default=None)
            sub.add_argument("--variant-sharpes", default=None, help="JSON file of variant->sharpe")
            continue
        if name == "kb":
            sub = subs.add_parser(name, help=help_text)
            k = sub.add_subparsers(dest="kb_cmd")
            sp = k.add_parser("search", help="FTS5 summary table (Top-7 + 3 explore)")
            sp.add_argument("query")
            sp.add_argument("--top", type=int, default=7)
            sp.add_argument("--explore", type=int, default=3)
            sp.add_argument("--region", default="")
            sp3 = k.add_parser("get", help="Slice one knowledge doc (<=120 lines)")
            sp3.add_argument("item_id")
            sp3.add_argument("--lines", default="1:120", help="A:B 1-based slice")
            sp2 = k.add_parser("read", help="Read one KB markdown (<=120 lines) by id/path")
            sp2.add_argument("item_id")
            sp2.add_argument("--lines", default="1:120", help="A:B 1-based slice, <=120 lines (same cap as kb get)")
            st_ = k.add_parser("status", help="Layer 1 / Layer 2 inventory (is the FTS index built?)")
            st_.add_argument("--json", action="store_true", help="Emit JSON summary")
            ss = k.add_parser("sync", help="Ingest a local corpus into Layer 2 FTS5")
            ss.add_argument("--source-dir", default=None,
                            help="Local dir of .md/.json/.sqlite files to import")
            ss.add_argument("--auto-clean", action="store_true",
                            help="Run the zero-key cleaner after import")
            ss.add_argument("--json", action="store_true", help="Emit JSON summary")
            sw = k.add_parser("sync-weekly",
                              help="Weekly refresh: no-op unless the Monday slot is due")
            sw.add_argument("--source-dir", default=None,
                            help="Local corpus dir (omit for the wqb_cli network channel)")
            sw.add_argument("--force", action="store_true", help="Ignore the schedule")
            sw.add_argument("--json", action="store_true", help="Emit JSON summary")
            continue
        if name == "migrate":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--alpha-id", required=True)
            sub.add_argument("--expr", required=True)
            sub.add_argument("--settings", required=True, help="JSON file of source settings")
            sub.add_argument("--targets", required=True, help="Comma-separated regions")
            sub.add_argument("--available-fields", default=None, help="JSON list of available field ids")
            sub.add_argument("--dry-run", action="store_true")
            continue
        if name == "daemon":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--region", default="USA")
            sub.add_argument("--dry-run", action="store_true")
            sub.add_argument("--stop-file", default=None)
            sub.add_argument("--db", default=None, help="Historical wqb_state.db for real submit-slot gaps")
            sub.add_argument("--os-gap-json", default=None,
                             help="Gap 5: JSON list of OS alpha records for classifications gap sensing")
            sub.add_argument("--resume-after-abnormal", default=None,
                             help="Gap 5: JSON {returncode,timed_out,context_compressed} resume planner")
            continue
        if name == "brief":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--campaign", default=None)
            sub.add_argument("--region", default="USA")
            sub.add_argument("--json", action="store_true")
            continue
        if name == "review":
            sub = subs.add_parser(name, help="Six-dimension confirmation health card")
            sub.add_argument("--alpha-id", required=True)
            sub.add_argument("--campaign", required=True)



            sub.add_argument("--refresh-ppa", action="store_true",
                             help="Re-read /alphas/{id} and record the platform's "
                                  "current PPA eligibility as a signed audit")
            sub.add_argument("--live", action="store_true",
                             help="Allow the --refresh-ppa network call (required)")
            continue
        if name == "skeptic":
            sub = subs.add_parser(
                name,
                help="R3: black-box Zero-IS adversarial review. Runs INSIDE this Python "
                     "process: pack -> fresh LLM client -> validate -> HMAC-signed verdict. "
                     "There is no supported path for the agent to author the verdict itself",
            )
            sub.add_argument("--alpha-id", required=True)
            sub.add_argument("--campaign", required=True)
            sub.add_argument("--mode", default="readiness",
                             choices=("readiness", "exhaustion"))
            sub.add_argument("--verdict-file", default=None,
                             help="Canned verdict JSON. In 'auto' mode TEST ONLY "
                                  "(requires WQB_ALLOW_OFFLINE_SKEPTIC_MOCK=1); in "
                                  "'subagent' mode the reviewer's own pack_sha256 "
                                  "echo is verified, no test switch needed.")
            sub.add_argument("--reviewer-mode", choices=("auto", "subagent"),
                             default="auto",
                             help="auto=runner stamps pack_sha256 (LLM/tests); "
                                  "subagent=reviewer must echo pack_sha256 verbatim")
            sub.add_argument("--pack-only", action="store_true",
                             help="Only write audits/skeptic_pack_<ID>.json and print "
                                  "its path and pack_sha256, then exit 0")
            sub.add_argument("--json", action="store_true", help="Emit JSON summary")
            continue
        if name == "radar":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--profile", required=True, help="Path to dataset Field Evidence Pack JSON")
            sub.add_argument("--max-fields", type=int, default=32, help="Max bare fields to include (default 32)")
            sub.add_argument("--lookback", type=int, default=66, help="ts_backfill lookback days (default 66)")
            sub.add_argument("--channel", default="RA", choices=("RA", "ATOM", "PPA"))
            sub.add_argument("--neutralization", default="SUBINDUSTRY")
            sub.add_argument("--crowding", default=None, choices=("virgin", "low", "medium", "crowded"))
            sub.add_argument("--out", default=None, help="Output radar draft JSON path")
            continue
        if name == "run-batch":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--campaign", required=True, help="Campaign directory")
            sub.add_argument("--draft", required=True, help="Batch draft JSON")
            sub.add_argument("--channel", default="RA", choices=("RA", "ATOM", "PPA"))
            sub.add_argument("--mode", default="explore",
                             choices=("explore", "diagnose", "repair", "robust", "probe"))
            sub.add_argument("--allow-ppa-dual", action="store_true")
            sub.add_argument("--parent-alpha-id", default=None)
            sub.add_argument("--live", action="store_true", help="Run real WQB simulation")
            sub.add_argument("--dry-run", action="store_true", help="Explicit offline DryRun")
            sub.add_argument("--sim-mode", default=None, choices=("QUICK", "FULL"))
            sub.add_argument("--max-legs", type=int, default=None)
            sub.add_argument("--db", default=None)
            sub.add_argument("--fingerprint-db", default=None)
            continue
        sub = subs.add_parser(name, help=help_text)


        sub.add_argument("args", nargs="*", help="Subcommand arguments (wired in later steps)")
    return parser


def _num_or_none(value: Any) -> float | None:
    """Parse a finite float from an index cell; empty/PENDING/FAIL never numeric."""
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip().upper()
    if text in {"", "PENDING", "FAIL", "UNKNOWN", "N/A", "NA", "NONE", "NAN"}:
        return None
    try:
        num = float(text)
    except (TypeError, ValueError):
        return None
    return num if num == num and abs(num) != float("inf") else None


def _inject_parent(draft_path: str | Path, parent: str | None) -> None:
    """Write --parent-alpha-id INTO the draft so precheck/sim read one source.

    L4: ``diagnose`` and ``robust`` are defined relative to a parent; passing it on
    the command line only would let the two stages disagree about which alpha the
    batch belongs to.
    """
    if not parent:
        return
    path = Path(draft_path)
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return
    if not isinstance(doc, dict) or doc.get("parent_alpha_id") == parent:
        return
    doc["parent_alpha_id"] = str(parent)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")


def _inject_repair_override(draft_path: str | Path, *, symptom: str = "") -> None:
    """V3: record --force-repair / --symptom INSIDE the draft.

    The repair gate runs in ``ast_sandbox`` and must be able to see the declared
    symptom; keeping it only on the command line made the two stages disagree, and
    the batch then failed the near-gate check the operator had already overridden.
    """
    path = Path(draft_path)
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return
    if not isinstance(doc, dict):
        return
    doc["force_repair"] = True
    if symptom:
        doc["symptom"] = str(symptom)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")


def _batch_record_for_alpha(camp: Path, alpha_id: str) -> dict[str, Any] | None:
    """One raw SimResult record from the campaign batches (L2 upgrade path)."""
    batches = Path(camp) / "batches"
    if not batches.is_dir():
        return None
    for path in sorted(batches.glob("batch_*_results.json"), reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        for rec in (payload.get("results") or []) if isinstance(payload, dict) else []:
            if isinstance(rec, dict) and str(rec.get("alpha_id")) == str(alpha_id):
                return rec
    return None


def _decay_for_alpha(camp: Path, alpha_id: str) -> float | None:
    """Read the decay an alpha was actually simulated with (batch JSON).

    L5: the robust audit needs the SELECTED decay to build a local platform. The
    compact index does not carry it, so the raw batch record is consulted (still
    a single small field, never a PnL series).
    """
    batches = Path(camp) / "batches"
    if not batches.is_dir():
        return None
    for path in sorted(batches.glob("batch_*_results.json"), reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        for rec in (payload.get("results") or []) if isinstance(payload, dict) else []:
            if not isinstance(rec, dict) or str(rec.get("alpha_id")) != str(alpha_id):
                continue
            settings = rec.get("settings") or {}
            try:
                return float(settings.get("decay"))
            except (TypeError, ValueError):
                return None
    return None


def _upgrade_pair_expression(expr: str) -> str:
    """The rank() sibling that makes a 1-alpha promotion a LEGAL 2-expression batch.

    R1: the platform refuses a single-expression batch (``min_batch_size: 2``), so
    ``--upgrade-full`` used to die with BatchSizeError before any quota was spent.
    Pairing the promoted expression with its own ``rank(...)`` sibling is not a
    filler leg: it is the first leg of the robustness triple, so the second slot
    buys the rank-retention evidence instead of wasting a simulation.
    """
    text = str(expr or "").strip()
    if not text:
        return ""
    if text.startswith("rank(") and text.endswith(")"):
        return f"zscore({text[5:-1].strip()})"
    return f"rank({text})"


def _build_upgrade_draft(
    camp: Path,
    alpha_ids: list[str],
    *,
    channel: str = "RA",
    fingerprint_db: str | Path | None = None,
    db: str | Path | None = None,
    live: bool = False,
) -> dict[str, Any]:
    """Rebuild a legal FULL batch for one or more QUICK-screened alphas (R1).

    Returns ``{"draft": ..., "alpha_ids": [...], "pairs": [...]}`` on success or
    ``{"error": "..."}`` when any requested alpha has no batch record.
    """
    if not alpha_ids:
        return {"error": "--upgrade-full requires at least one alpha id"}
    records: list[dict[str, Any]] = []
    missing: list[str] = []
    for aid in alpha_ids:
        rec = _batch_record_for_alpha(camp, aid)
        if rec is None:
            missing.append(aid)
            continue
        records.append(rec)
    if missing:
        return {
            "error": f"--upgrade-full alpha(s) {missing} not found in {camp}/batches",
        }
    settings = dict(records[0].get("settings") or {})



    settings["simulation_mode"] = "FULL"
    settings.pop("visualization", None)
    expressions: list[str] = []
    pairs: list[dict[str, str]] = []
    for rec in records:
        expr = str(rec.get("expression") or "").strip()
        if not expr:
            continue
        if expr in expressions:
            continue
        expressions.append(expr)
        pair = _upgrade_pair_expression(expr)
        if pair and pair not in expressions:
            expressions.append(pair)
            pairs.append({"alpha_id": str(rec.get("alpha_id") or ""), "pair": pair})
    if not expressions:
        return {"error": "--upgrade-full found no usable expression in the batch record"}


    if len(expressions) < 2:
        return {"error": "--upgrade-full could not assemble a >=2 expression batch"}
    draft = {
        "expressions": expressions,
        "settings": settings,
        "parent_alpha_id": str(records[0].get("alpha_id") or alpha_ids[0]),
        "channel": str(channel or "RA").upper(),
        "dataset_id": settings.get("dataset_id") or records[0].get("dataset_id"),

        "upgrade_full": True,
        "upgrade_alpha_ids": list(alpha_ids),
    }
    if draft["dataset_id"] is None:
        draft.pop("dataset_id")
    return {"draft": draft, "alpha_ids": list(alpha_ids), "pairs": pairs}


def _precheck_upgrade_draft(
    draft_path: str | Path,
    *,
    report_ctx: dict[str, Any],
) -> tuple[bool, str]:
    """Precheck a generated promotion draft and mint its one-time token (R1).

    Returns ``(ok, nonce_or_reason)``. The token is issued with the SAME channel/
    mode the sim run will verify against, so the consume step cannot fail on a
    mismatch that only the manual flow used to avoid.
    """
    from wqb_harness.ast_sandbox import precheck_from_file
    from wqb_harness.core.config import load_settings as _ls
    from wqb_harness.core.precheck_token import issue_token

    channel = str(report_ctx.get("channel") or "RA").upper()
    mode = str(report_ctx.get("mode") or "upgrade_full")
    cfg = _ls()
    try:
        report = precheck_from_file(
            draft_path, channel=channel, cfg=cfg,
            fingerprint_db=report_ctx.get("fingerprint_db"),
            mode=mode, strict_catalogue=False,
            campaign_dir=report_ctx.get("campaign"),
            sim_mode="FULL",
        )
    except (OSError, ValueError) as exc:
        return False, f"precheck crashed: {exc}"
    if not report.ok:
        reasons = [e for item in report.items for e in item.errors]
        reasons.extend(report.batch_errors)
        return False, "; ".join(reasons) or "precheck rejected the promotion batch"
    ttl = int((cfg.get("expression_gate") or {}).get("precheck_token_ttl_s", 900))
    token = issue_token(
        draft_path, channel=channel, verdict=report.as_dict(), ttl_s=ttl,
        fingerprint_db=report_ctx.get("fingerprint_db"), mode=mode,
    )
    return True, str(token.get("nonce") or "")


def _index_row_for_review(camp: Path, alpha_id: str) -> dict[str, str]:
    """Read one alpha's row from alpha-index.tsv by HEADER name (never by position)."""
    idx = Path(camp) / "alpha-index.tsv"
    if not idx.is_file():
        return {}
    try:
        lines = idx.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    if not lines:
        return {}
    header = lines[0].split("\t")
    for line in lines[1:]:
        row = dict(zip(header, line.split("\t")))
        if row.get("alpha_id") == alpha_id:
            return row
    return {}


def _check_miner_role_violation(args: argparse.Namespace) -> str | None:
    """Enforce MINER_AGENT.md boundaries in code when WQB_AGENT_ROLE=miner."""
    import os as _os

    role = _os.environ.get("WQB_AGENT_ROLE", "").strip().lower()
    if role != "miner":
        return None
    cmd = getattr(args, "command", None)
    if cmd in {"skeptic", "migrate", "daemon"}:
        return f"MINER_ROLE_FORBIDDEN: subcommand {cmd!r} is orchestrator-only"
    if cmd == "gate" and getattr(args, "gate_cmd", None) == "prodcorr" and getattr(args, "live", False):
        return "MINER_ROLE_FORBIDDEN: gate prodcorr --live is orchestrator-only (single-concurrency lock)"
    if cmd == "state" and getattr(args, "state_cmd", None) == "kb-append":
        return "MINER_ROLE_FORBIDDEN: state kb-append is orchestrator-only (miners have read-only KB)"
    if cmd == "kb" and getattr(args, "kb_cmd", None) in {"sync", "sync-weekly"}:
        return f"MINER_ROLE_FORBIDDEN: kb {getattr(args, 'kb_cmd', '')} is orchestrator-only"
    if cmd in {"sim", "run-batch"} and not getattr(args, "live", False) and not getattr(args, "dry_run", False):
        return "MINER_ROLE_FORBIDDEN: miners must pass --live on wqb sim (DryRun is for pytest only)"
    return None


def main(argv: list[str] | None = None) -> int:




    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            try:
                reconfigure(encoding="utf-8", line_buffering=True)
            except (ValueError, OSError):
                try:

                    reconfigure(encoding="utf-8")
                except (ValueError, OSError):
                    pass

    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0

    _role_err = _check_miner_role_violation(args)
    if _role_err:
        print(_role_err, file=sys.stderr)
        return 2

    if args.command == "state":
        return state_gov.dispatch(args)

    if args.command == "precheck":
        import json as _json

        from wqb_harness.ast_sandbox import precheck_from_file
        from wqb_harness.core.config import load_settings as _load_cfg

        _pmode = getattr(args, "mode", "probe")




        if _pmode in {"explore", "repair", "diagnose", "robust"} and not getattr(
                args, "campaign", None):
            print(f"precheck FAILED: --mode {_pmode} requires --campaign", file=sys.stderr)
            return 2


        _strict = bool(getattr(args, "strict_catalogue", False)) or _pmode in {"explore", "repair"}
        _inject_parent(args.draft, getattr(args, "parent_alpha_id", None))


        _symptom = str(getattr(args, "symptom", None) or "").strip()
        if _symptom or getattr(args, "force_repair", False):
            _inject_repair_override(args.draft, symptom=_symptom)


        from wqb_harness.sim_runner import build_precheck_kwargs as _build_pc

        _draft_doc = _json.loads(Path(args.draft).read_text(encoding="utf-8-sig"))







        _pc = _build_pc(
            _draft_doc, db=getattr(args, "history_db", None), cfg=_load_cfg(),
            live=(bool(getattr(args, "history_db", None))
                  and not getattr(args, "no_history", False)), mode=_pmode,
            sim_mode_override=getattr(args, "sim_mode", None),
            skip_history=bool(getattr(args, "no_history", False)),
            channel=args.channel,
        )
        _sim_mode = getattr(args, "sim_mode", None) or _pc["sim_mode"]
        report = precheck_from_file(
            args.draft, channel=args.channel,
            allow_ppa_dual=getattr(args, "allow_ppa_dual", False),
            fingerprint_db=args.fingerprint_db, mode=_pmode,
            strict_catalogue=_strict, campaign_dir=getattr(args, "campaign", None),
            history_storage=_pc["history_storage"], sim_mode=_sim_mode,
        )
        from wqb_harness.core.precheck_token import issue_token
        _cfg = _load_cfg()
        _ttl = int((_cfg.get("expression_gate") or {}).get("precheck_token_ttl_s", 900))
        _token = issue_token(
            args.draft, channel=args.channel, verdict=report.as_dict(), ttl_s=_ttl,
            fingerprint_db=args.fingerprint_db, mode=getattr(args, "mode", "probe"),
        ) if report.ok else None
        if args.json:
            payload = report.as_dict()
            payload["precheck_token"] = _token["nonce"] if _token else ""
            print(_json.dumps(payload, ensure_ascii=False))
        else:

            for item in report.items:
                if not item.ok:
                    print(f"REJECT #{item.index}: {'; '.join(item.errors)}")






            for err in report.batch_errors:
                print(f"BATCH-REJECT: {err}")
            for warn in report.batch_warnings:
                print(f"BATCH-WARN: {warn}")

            if _pmode == "probe" and report.total > 2:
                print("WARN: probe token cannot be used for live multi-sim (>2 exprs); "
                      "use --mode explore|repair")
            print(
                f"precheck channel={report.channel} total={report.total} "
                f"passed={report.passed} rejected={report.rejected} ok={report.ok}"
            )
            if not report.ok and not report.batch_errors:
                print(" (reason: per-expression rejections listed above)")
            if _token:
                print(f"precheck_ok token={_token['nonce']}")
        return 0 if report.ok else 1

    if args.command == "sim":
        from wqb_harness.sim_runner import run_sim

        if not getattr(args, "draft", None) and not getattr(args, "upgrade_full", None):
            print("sim FAILED: --draft is required unless --upgrade-full is given",
                  file=sys.stderr)
            return 2


        _live = bool(getattr(args, "live", False))
        _dry = bool(getattr(args, "dry_run", False))
        if _live == _dry:
            print("sim FAILED: exactly one of --live or --dry-run is required "
                  "(DryRun emits synthetic DRY* data and is pytest-only)",
                  file=sys.stderr)
            return 2

        _tok = getattr(args, "precheck_token", None)




        _upgrade = getattr(args, "upgrade_full", None)
        if _upgrade:
            _up_ids = [str(x) for x in (
                _upgrade if isinstance(_upgrade, (list, tuple)) else [_upgrade]
            ) if str(x).strip()]
            _built = _build_upgrade_draft(
                Path(args.campaign), _up_ids, channel=args.channel,
                fingerprint_db=getattr(args, "fingerprint_db", None),
                db=getattr(args, "db", None), live=bool(_live),
            )
            if _built.get("error"):
                print(f"sim FAILED: {_built['error']}", file=sys.stderr)
                return 2
            _draft_path = Path(args.campaign) / f"upgrade_full_{'_'.join(_up_ids)}.json"
            _draft_path.write_text(
                json.dumps(_built["draft"], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            args.draft = str(_draft_path)
            args.sim_mode = "FULL"



            args.mode = "upgrade_full"
            args.parent_alpha_id = _up_ids[0] if _up_ids else None




            _uok, _umessage = _precheck_upgrade_draft(
                args.draft, report_ctx={
                    "channel": args.channel, "mode": "upgrade_full",
                    "campaign": args.campaign,
                    "fingerprint_db": getattr(args, "fingerprint_db", None),
                    "live": bool(_live),
                },
            )
            if not _uok:
                print(f"sim FAILED stage=upgrade_precheck {_umessage}", file=sys.stderr)
                return 1
            _tok = _umessage


            print(
                f"sim upgrade-full alpha={','.join(_up_ids)} "
                f"draft={_draft_path.name} batch={len(_built['draft']['expressions'])} "
                f"pool=audit precheck=ok token=minted"
            )

        _smode = getattr(args, "mode", "probe")



        if _live and _smode == "probe":
            import json as _json_probe
            try:
                _d = _json_probe.loads(Path(args.draft).read_text(encoding="utf-8-sig"))
                _raw = _d.get("expressions")
                if _raw is None:
                    _raw = [
                        it.get("expression", "") if isinstance(it, dict) else str(it)
                        for it in (_d.get("batch") or [])
                    ]
                _n = len(_raw or [])
            except (OSError, ValueError):
                _n = 0
            if _n > 2:
                print("sim FAILED stage=mode: live simulation with >2 expressions "
                      "requires --mode explore or --mode repair", file=sys.stderr)
                return 1

        if _live and not _tok:
            print("sim FAILED stage=precheck_token reason=live mode requires --precheck-token",
                  file=sys.stderr)
            return 1
        if _tok:
            from wqb_harness.core.precheck_token import verify_token


            _ok, _reason = verify_token(
                _tok, args.draft, channel=args.channel, mode=getattr(args, "mode", "probe"),
                consume=False,
            )
            if not _ok:
                print(f"sim FAILED stage=precheck_token reason={_reason}", file=sys.stderr)
                return 1

        _parent_arg = getattr(args, "parent_alpha_id", None)
        if not _tok:
            _inject_parent(args.draft, _parent_arg)
        result = run_sim(
            args.campaign, args.draft,
            channel=args.channel,
            allow_ppa_dual=getattr(args, "allow_ppa_dual", False),
            fingerprint_db=args.fingerprint_db,
            live=_live,
            db=getattr(args, "db", None),
            mode=getattr(args, "mode", "probe"),
            sim_mode=getattr(args, "sim_mode", None),
            max_legs=getattr(args, "max_legs", None),
            precheck_token=_tok if _live else None,
            token_channel=args.channel,
            token_mode=getattr(args, "mode", "probe"),
            parent_alpha_id=_parent_arg,
        )
        if result.get("stage") == "budget":
            print(f"sim BUDGET {result.get('code')} "
                  f"used={result.get('used_legs')} max={result.get('max_legs')}",
                  file=sys.stderr)
            return 42
        if not result.get("ok"):
            print(
                f"sim FAILED stage={result.get('stage')} "
                f"errors={result.get('errors')}",
                file=sys.stderr,
            )
            return 1
        print(
            f"sim batch={result['batch']} simulated={result['simulated']} "
            f"results={result['results_file']} channel={result['channel']} "
            f"mode={result['mode']} index={result['index_file']} rows={result['index_rows']}"
        )
        return 0

    if args.command == "digest":
        from wqb_harness.ledger_digest import (
            aggregate_dataset_priors, read_index_view, refresh_index, save_current,
        )

        summary = refresh_index(args.campaign)
        prior_note = ""
        if getattr(args, "update_priors", False):
            from wqb_harness.core.config import PACKAGE_ROOT

            pri = aggregate_dataset_priors(PACKAGE_ROOT.parent / "campaigns")
            prior_note = f" priors={pri['groups']}groups"
        extra = ""
        if args.save_current:
            cur = save_current(args.campaign)
            extra = f" current_sha256={cur['sha256'][:8]}"
        print(
            f"digest batches={summary['batches']} rows={summary['rows']} "
            f"index={summary['index_file']}{extra}{prior_note}"
        )
        if getattr(args, "tail", None) is not None or getattr(args, "top", None) is not None:
            view = read_index_view(
                args.campaign, tail=getattr(args, "tail", None), top=getattr(args, "top", None)
            )
            for line in view:
                print(line)
            print(f"digest view rows={max(0, len(view) - 1)}")
        return 0

    if args.command == "gate":
        import json as _json

        from wqb_harness.core.models import SimResult, SimSettings
        from wqb_harness import quality_gate as qg

        cmd = args.gate_cmd
        from wqb_harness.core.corr_policy import ppac_hard_max, self_corr_hard_max

        _load_cfg = None

        def _get_cfg():
            nonlocal _load_cfg
            if _load_cfg is None:
                from wqb_harness.core.config import load_settings as _ls
                _load_cfg = _ls()
            return _load_cfg


        _no_input = cmd in {"selfcorr", "prodcorr"} and bool(getattr(args, "alpha_id", None))





        _campaign_list = [str(c) for c in (getattr(args, "campaigns", None) or [])]
        sims: list[SimResult] = []
        if getattr(args, "input", None):
            raw = _json.loads(Path(args.input).read_text(encoding="utf-8-sig"))


            if isinstance(raw, dict) and isinstance(raw.get("results"), list):
                raw = raw["results"]
            items = raw if isinstance(raw, list) else [raw]
            sims = [SimResult.model_validate(i) for i in items]



        if not sims and cmd == "prune" and _campaign_list:
            for _cd in _campaign_list:
                _cb = sorted((Path(_cd) / "batches").glob("batch_*_results.json"))
                for _bf in _cb:
                    try:
                        _cp = _json.loads(_bf.read_text(encoding="utf-8-sig"))
                    except (OSError, ValueError):
                        continue
                    for _cr in (_cp.get("results", []) if isinstance(_cp, dict) else []):
                        try:
                            sims.append(SimResult.model_validate(_cr))
                        except Exception:
                            continue




            if getattr(args, "campaign", None):
                print(
                    f"gate {cmd}: --campaign {args.campaign} is ignored for a "
                    f"cross-campaign cluster ({len(_campaign_list)} campaigns); "
                    "no per-campaign audit will be written",
                    file=sys.stderr,
                )
            args.campaign = None
        if (not sims and cmd in {"screen", "prune", "end-gate", "selfcorr", "prodcorr", "evidence"}
                and getattr(args, "campaign", None)):
            _want = str(getattr(args, "alpha_id", None) or "")
            _batches = sorted((Path(args.campaign) / "batches").glob("batch_*_results.json"))
            _hits: list[SimResult] = []
            if _want:
                for _bf in _batches:
                    try:
                        _payload = _json.loads(_bf.read_text(encoding="utf-8-sig"))
                    except (OSError, ValueError):
                        continue
                    for _rec in (_payload.get("results", []) if isinstance(_payload, dict) else []):
                        if str(_rec.get("alpha_id")) == _want:
                            _hits.append(SimResult.model_validate(_rec))
                if not _hits and cmd != "prodcorr":
                    print(f"gate: alpha_id={_want} not found in campaign batches", file=sys.stderr)
                    return 2
                sims = _hits[:1]
            elif _batches:
                try:
                    _payload = _json.loads(_batches[-1].read_text(encoding="utf-8-sig"))
                    _recs = _payload.get("results", []) if isinstance(_payload, dict) else []
                    sims = [SimResult.model_validate(r) for r in _recs]
                except (OSError, ValueError):
                    pass
        if not sims and not _no_input:
            print("gate: empty input", file=sys.stderr)
            return 2
        if cmd == "screen":
            result = qg.screen(sims, channel=args.channel)
        elif cmd == "prune":


            result = (
                qg.prune_multi_campaign(sims)
                if getattr(args, "campaigns", None) else qg.prune(sims)
            )
        elif cmd == "end-gate":
            result = qg.end_gate(sims[0], channel=args.channel)
        elif cmd == "selfcorr":
            os_pnls = (
                _json.loads(Path(args.os_pnls).read_text(encoding="utf-8-sig"))
                if getattr(args, "os_pnls", None) else {}
            )
            alpha_id = str(getattr(args, "alpha_id", None) or "")
            source = "local_4y"
            self_corr_val: float | None = None
            if getattr(args, "live", False) and alpha_id:

                from wqb_harness.core.auth import create_session_cached
                from wqb_harness.core.wqb_adapter import WQBAdapter

                _cfg = _get_cfg()
                adapter = WQBAdapter(config=_cfg, session=create_session_cached(_cfg))
                source = "platform_live"
                sc_max = self_corr_hard_max(_cfg)








                try:
                    self_corr_val = adapter.check_self_correlation(alpha_id)
                except Exception as exc:
                    print(f"gate selfcorr WARN: live query yielded no payload ({exc})",
                          file=sys.stderr)
                    self_corr_val = None
                if self_corr_val is None:
                    result = {
                        "verdict": "UNKNOWN",
                        "max_corr": None,
                        "self_corr": None,
                        "limit": sc_max,
                        "source": source,
                        "evidence_rows": [],
                        "missing_count": 1,
                        "reason": "platform returned no self-correlation payload",
                    }
                else:
                    result = {
                        "verdict": "PASS" if self_corr_val < sc_max else "REJECT",
                        "max_corr": self_corr_val, "self_corr": self_corr_val,
                        "limit": sc_max,
                        "source": source, "evidence_rows": [], "missing_count": 0,
                    }
            else:
                if not os_pnls and sims:

                    from wqb_harness.core.config import load_settings as _ls
                    from wqb_harness.core.storage import StorageManager as _SM

                    _storage = _SM(config=_ls())
                    os_pnls = _storage.get_os_pnls(
                        str(sims[0].settings.region), delay=sims[0].settings.delay
                    )




                from wqb_harness.state_gov import os_book_verified_empty

                _verified_empty = bool(
                    not os_pnls and sims and os_book_verified_empty(str(sims[0].settings.region))
                )
                result = qg.selfcorr(
                    sims[0], os_pnls,
                    region_book_verified_empty=_verified_empty,
                )
                result["source"] = source
                self_corr_val = result.get("max_corr")
        elif cmd == "prodcorr":
            alpha_id = str(getattr(args, "alpha_id", None) or "")
            prod_corr_val = getattr(args, "prod_corr", None)
            ppac_val: float | None = None
            ppac_source: str | None = None



            from wqb_harness.state_gov import os_book_verified_empty

            _verified_empty = bool(
                sims and os_book_verified_empty(str(sims[0].settings.region))
            )
            if getattr(args, "live", False) and alpha_id:
                from wqb_harness.core.auth import create_session_cached
                from wqb_harness.core.wqb_adapter import ProdCorrBusy, WQBAdapter



                _lock_timeout = float(
                    getattr(args, "lock_timeout", None)
                    or (_get_cfg().get("prodcorr_daemon") or {}).get("lock_timeout_s", 60)
                )

                _cfg = _get_cfg()
                _sc_max = self_corr_hard_max(_cfg)
                camp_arg = getattr(args, "campaign", None)
                if camp_arg:


                    from wqb_harness.core.task_exchange import verify_signed_audit as _vsa
                    from wqb_harness.confirmation_desk import _signed_json as _signed_doc

                    _side_p = Path(camp_arg) / "audits" / f"selfcorr_{alpha_id}.json"
                    _ok_sc, _sc, _why_sc = _vsa(_side_p)
                    if not _ok_sc:
                        print(
                            f"gate prodcorr FAILED: selfcorr sidecar is missing/unsigned "
                            f"({_why_sc}); refusing PC quota",
                            file=sys.stderr,
                        )
                        return 1


                    _eg = _signed_doc(Path(camp_arg) / "audits" / f"end-gate_{alpha_id}.json")
                    _eg_v = str((_eg or {}).get("verdict", "")).upper()
                    _eg_ppa = str(((_eg or {}).get("ppa_eligibility_verdict") or "")).upper()
                    _eg_unknown_src = (_eg or {}).get("unknown_sources") or []






                    _ppa_only_unknown = (
                        str(getattr(args, "channel", "RA") or "RA").upper() == "PPA"
                        and _eg_v == "UNKNOWN"
                        and _eg_ppa == "UNKNOWN"


                        and list(_eg_unknown_src) == ["ppa_unconfirmed"]
                    )
                    if _eg_v not in {"PASS", "OPEN"} and not _ppa_only_unknown:
                        print(
                            f"gate prodcorr FAILED: end-gate verdict={_eg_v or 'MISSING'} "
                            f"(unknown_sources={_eg_unknown_src}); refusing PC quota",
                            file=sys.stderr,
                        )
                        return 1



                    _sc_verdict = str(_sc.get("verdict") or "").upper()
                    _sc_val = _sc.get("max_corr", _sc.get("self_corr"))
                    if _sc_verdict == "UNKNOWN" or _sc_val is None:
                        print(
                            "gate prodcorr DEFERRED: selfcorr is UNMEASURED "
                            "(retry later or run local 'wqb gate selfcorr "
                            f"--campaign {camp_arg} --alpha-id {alpha_id}' without --live)",
                            file=sys.stderr,
                        )
                        return EXIT_PRODCORR_BUSY
                    if float(_sc_val) >= _sc_max:
                        print(f"gate prodcorr FAILED: selfcorr={_sc_val} >= {_sc_max}; refusing PC quota",
                              file=sys.stderr)
                        return 1
                adapter = WQBAdapter(config=_cfg, session=create_session_cached(_cfg))
                try:
                    prod_corr_val = adapter.check_prod_correlation(
                        alpha_id, lock_timeout_s=_lock_timeout,
                    )
                except ProdCorrBusy as _busy:



                    print(
                        f"gate prodcorr BUSY {_busy} pool_concurrency=1",
                        file=sys.stderr,
                    )
                    return EXIT_PRODCORR_BUSY
                except Exception as exc:



                    print(f"gate prodcorr WARN: live query yielded no payload ({exc})",
                          file=sys.stderr)
                    prod_corr_val = None
                if str(getattr(args, "channel", "RA")).upper() == "PPA":
                    try:



                        ppac_val = adapter.check_power_pool_correlation(
                            alpha_id, allow_empty_pool=_verified_empty,
                        )
                        ppac_source = (
                            "platform_empty_pp_pool"
                            if _verified_empty and ppac_val == 0.0
                            else "platform_live"
                        )
                    except Exception as exc:
                        print(
                            f"gate prodcorr WARN: no power-pool payload ({exc})",
                            file=sys.stderr,
                        )
                        ppac_val = None
                        ppac_source = None
            result = qg.prodcorr(sims[0] if sims else SimResult(
                expression="", settings=SimSettings()
            ), prod_corr=prod_corr_val)
            result["power_pool_corr"] = ppac_val
            if ppac_source is not None:
                result["ppac_source"] = ppac_source





            if (getattr(args, "live", False) and alpha_id and camp_arg
                    and str(getattr(args, "channel", "RA")).upper() == "PPA"):
                try:
                    from wqb_harness.confirmation_desk import refresh_ppa_eligibility

                    _elig = refresh_ppa_eligibility(
                        alpha_id, Path(camp_arg), cfg=_cfg, adapter=adapter,
                    )
                    result["ppa_eligibility_refreshed"] = {
                        "status": _elig.get("status"),
                        "confirmed": bool(_elig.get("confirmed")),
                    }
                    result["ppa_status"] = _elig.get("status")
                    result["ppa_confirmed"] = bool(_elig.get("confirmed"))
                except Exception as _exc:
                    print(
                        f"gate prodcorr WARN: ppa eligibility refresh failed ({_exc})",
                        file=sys.stderr,
                    )
                    result["ppa_eligibility_refreshed"] = {"status": "UNKNOWN", "confirmed": False}
            result["channel"] = str(getattr(args, "channel", "RA") or "RA").upper()
            result["source"] = "platform_live" if getattr(args, "live", False) else "explicit"


            if prod_corr_val is not None and alpha_id:
                try:
                    from wqb_harness.core.config import load_settings as _ls2
                    from wqb_harness.core.storage import StorageManager as _SM2

                    _SM2(config=_ls2()).update_alpha_corr(
                        alpha_id, prod_corr=float(prod_corr_val),
                        power_pool_corr=ppac_val,
                        channel=str(getattr(args, "channel", "RA") or "RA").upper(),
                    )
                except Exception as _exc:
                    print(f"gate prodcorr WARN: alphas_record stamp failed: {_exc}",
                          file=sys.stderr)


            if (getattr(args, "live", False)
                    and str(getattr(args, "channel", "RA")).upper() == "PPA"):
                _ppac_max = ppac_hard_max(_get_cfg())
                result["ppac_limit"] = _ppac_max
                if ppac_val is None:

                    result["verdict"] = "UNKNOWN"
                    result["missing_count"] = int(result.get("missing_count") or 0) + 1
                elif float(ppac_val) >= _ppac_max:
                    result["verdict"] = "REJECT"
        elif cmd == "pc-preflight":

            os_pnls = _json.loads(Path(args.os_pnls).read_text(encoding="utf-8-sig")) if args.os_pnls else {}
            curves = _json.loads(Path(args.prod_corr_reference).read_text(encoding="utf-8-sig")) if getattr(args, "prod_corr_reference", None) else {}
            result = qg.pc_preflight(sims[0], os_pnls=os_pnls, pc_curves=curves)
        elif cmd == "evidence":
            result = qg.evidence(sims[0], self_corr=args.self_corr, prod_corr=args.prod_corr)
        else:
            print("gate: unknown subcommand", file=sys.stderr)
            return 2



        camp_arg = getattr(args, "campaign", None)
        if camp_arg:
            from wqb_harness.core.task_exchange import write_signed_audit
            audits = Path(camp_arg) / "audits"
            audits.mkdir(parents=True, exist_ok=True)
            rows_by_aid = {
                str(r.get("alpha_id")): r
                for r in (result.get("evidence_rows") or [])
                if isinstance(r, dict) and r.get("alpha_id")
            }
            payloads: list[tuple[str, dict]] = []
            if cmd == "screen":
                kept = {str(a) for a in (result.get("kept") or [])}
                rejected = {str(r.get("alpha_id")) for r in (result.get("rejected") or [])
                            if isinstance(r, dict) and r.get("alpha_id")}
                for sim in sims:
                    aid = str(sim.alpha_id)
                    row = rows_by_aid.get(aid, {})




                    if sim.checks is None or sim.pnl_series is None or row.get("unverified_required_checks"):
                        per = "UNKNOWN"
                    elif aid in kept:
                        per = "PASS"
                    elif aid in rejected:
                        per = "REJECT"
                    else:
                        per = "UNKNOWN"




                    matched_rejected = [
                        dict(r) for r in (result.get("rejected") or [])
                        if isinstance(r, dict) and str(r.get("alpha_id")) == aid
                    ]
                    failure_reason = "; ".join(
                        str(x) for r in matched_rejected for x in (r.get("reasons") or [])
                    )
                    payloads.append((aid, {
                        "verdict": per,
                        "alpha_id": aid,
                        "gate_cmd": cmd,
                        "channel": result.get("channel"),
                        "evidence_rows": [row] if row else [],
                        "missing_count": 1 if per == "UNKNOWN" else 0,
                        "margin_bps": sim.margin_bps,
                        "checks": [dict(c) for c in (sim.checks or []) if isinstance(c, dict)],
                        "rejected": matched_rejected,
                        "failure_reason": failure_reason,
                    }))
            else:

                aid = str(
                    sims[0].alpha_id if sims else (getattr(args, "alpha_id", None) or "unknown")
                )
                payloads.append((aid, {**dict(result), "alpha_id": aid, "gate_cmd": cmd}))
            for aid, payload in payloads:


                write_signed_audit(audits / f"{cmd}_{aid}.json", payload)




            if cmd == "screen":
                from wqb_harness.core.task_exchange import verify_signed_audit as _vsa_ppa

                for _aid, _row in rows_by_aid.items():
                    _ppa = _row.get("ppa_eligibility")
                    if not isinstance(_ppa, dict):
                        continue
                    _ppa_path = audits / f"ppa_eligibility_{_aid}.json"
                    _prev_ok, _prev_doc, _ = _vsa_ppa(_ppa_path)
                    if _prev_ok and isinstance(_prev_doc, dict) and _prev_doc.get("refreshed") is True:
                        continue
                    _side = {**_ppa, "alpha_id": _aid, "refreshed": False}
                    _side["channel"] = str(
                        result.get("channel") or "PPA"
                    ).upper()
                    write_signed_audit(_ppa_path, _side)
        _pc_tier = result.get("pc_tier")
        _pc_action = result.get("pc_action")
        _pc_line = (
            f" pc_tier={_pc_tier} pc_action={_pc_action}"
            if _pc_tier and _pc_action else ""
        )
        print(
            f"gate {cmd} verdict={result.get('verdict')} "
            f"evidence_rows={len(result.get('evidence_rows', []))} "
            f"missing_count={result.get('missing_count', 0)}{_pc_line}"
        )
        return 0 if result.get("verdict") in ("PASS", "SKIP_PC", "PROCEED_PC") else 1

    if args.command == "robust":
        import json as _json

        from wqb_harness.robustness_audit import audit





        _expr = getattr(args, "expr", None)
        _orig = getattr(args, "original_sharpe", None)
        if not _expr or _orig is None:
            _row = _index_row_for_review(Path(args.campaign), args.alpha_id)
            if not _expr:
                _expr = str(_row.get("expression") or "")
            if _orig is None:
                _orig = _num_or_none(_row.get("sharpe"))
        if not _expr or _orig is None:
            print(
                f"robust FAILED: cannot resolve --expr/--original-sharpe for "
                f"alpha={args.alpha_id} from campaign {args.campaign}",
                file=sys.stderr,
            )
            return 2
        vs = _json.loads(Path(args.variant_sharpes).read_text(encoding="utf-8-sig")) if args.variant_sharpes else None


        _decay = _decay_for_alpha(Path(args.campaign), args.alpha_id)
        result = audit(
            args.alpha_id, _expr, campaign_dir=args.campaign,
            orig_sharpe=float(_orig), variant_sharpes=vs,
            current_decay=None if _decay is None else int(_decay),
        )
        print(
            f"robust alpha={result['alpha_id']} verdict={result['verdict']} "
            f"neighbors={result['neighbors']} decay_points={result['decay_points']} "
            f"triple={result['triple']} missing_count={result['missing_count']} "
            f"audit={result['audit_file']}"
        )
        return 0 if result["verdict"] == "PASS" else 1

    if args.command == "kb":
        import json as _json

        from wqb_harness.core.kb_store import KBStore

        kb = KBStore()
        if args.kb_cmd == "status":
            st = kb.kb_status()
            if getattr(args, "json", False):
                print(_json.dumps(st, ensure_ascii=False))
            else:
                print(f"layer1 files={st['layer1_count']} dir={st['layer1_dir']}")
                print(f"layer2 db={st['layer2_db']} exists={st['layer2_db_exists']} "
                      f"items={st['layer2_items']}")
                if not st["ready_for_search"]:
                    print("layer2 EMPTY: 'wqb kb search' will return hits=0. "
                          "Run: uv run wqb kb sync --source-dir <corpus_dir>")
            return 0 if st["ready_for_search"] else 1
        if args.kb_cmd == "sync-weekly":
            from wqb_harness.core.config import load_settings as _ls
            from wqb_harness.core.storage import StorageManager as _SM
            from wqb_harness.kb_weekly import run_weekly_sync
            _cfg = _ls()
            try:
                _storage = _SM(config=_cfg)
            except Exception:
                _storage = None
            _res = run_weekly_sync(
                cfg=_cfg, storage=_storage,
                source_dir=getattr(args, "source_dir", None),
                force=bool(getattr(args, "force", False)),
                kb_store=kb,
            )
            if getattr(args, "json", False):
                print(_json.dumps(_res, ensure_ascii=False))
            else:
                print(f"kb sync-weekly due={_res.get('due')} ok={_res.get('ok')} "
                      f"reason={_res.get('reason')}"
                      + (f" imported={_res.get('imported')}" if _res.get("imported") is not None else ""))
            return 0 if _res.get("ok") else 1
        if args.kb_cmd == "sync":
            from wqb_harness.core.kb_sync import KBSyncManager
            mgr = KBSyncManager(kb)
            src = getattr(args, "source_dir", None)
            if not src:
                print("kb sync FAILED: --source-dir is required "
                      "(the wqb_cli bridge is a legacy path, not the control plane)",
                      file=sys.stderr)
                return 2
            try:
                res = mgr.sync(source_dir=src, auto_clean=bool(getattr(args, "auto_clean", False)))
            except Exception as exc:
                print(f"kb sync FAILED: {exc}", file=sys.stderr)
                return 1
            st = kb.kb_status()
            if getattr(args, "json", False):
                print(_json.dumps({"sync": res, "status": st}, ensure_ascii=False))
            else:
                print(f"kb sync mode={res.get('mode')} imported={res.get('imported_items')} "
                      f"layer2_items={st['layer2_items']}")
            return 0 if int(res.get("imported_items") or 0) > 0 or st["layer2_items"] > 0 else 1
        if args.kb_cmd == "search":
            st = kb.kb_status()
            if not st["ready_for_search"]:

                print("kb search UNAVAILABLE: layer2 index is empty "
                      f"(db={st['layer2_db']}). Run: "
                      "uv run wqb kb sync --source-dir <corpus_dir>", file=sys.stderr)
                return 3
            rows = kb.search_summary(args.query, top=args.top, explore=args.explore)

            for row in rows:
                cells = [str(row.get(k, "")).replace(chr(9), " ").replace(chr(10), " ")
                         for k in ("item_id", "title", "tags", "snippet_80c")]
                print(chr(9).join(cells))
            print(f"kb search hits={len(rows)}")
            return 0 if rows else 4
        if args.kb_cmd == "get":
            try:
                a, b = args.lines.split(":", 1)
                start, end = int(a), int(b)
                if end - start + 1 > 120:
                    raise ValueError("slice exceeds 120-line cap")




                _id = str(args.item_id)
                if _id.replace("\\", "/").startswith("knowledge/"):
                    _id = _id.split("/", 1)[1]
                try:
                    text = kb.read_doc_slice(_id, start, end - start + 1)
                except ValueError:
                    text = kb.read_community_item_slice(_id, start, end - start + 1)
                print(text)
            except (ValueError, OSError) as exc:
                print(f"kb get FAILED: {exc}", file=sys.stderr)
                return 1
            return 0
        if args.kb_cmd == "read":
            try:
                a, b = str(getattr(args, "lines", "1:120")).split(":", 1)
                start, end = int(a), int(b)
                if start < 1 or end < start or end - start + 1 > 120:
                    raise ValueError("slice must be A:B with end-start+1 <= 120 lines")
                _id = str(args.item_id)
                if _id.replace("\\", "/").startswith("knowledge/"):
                    _id = _id.split("/", 1)[1]
                try:
                    text = kb.read_doc_slice(_id, start, end - start + 1)
                except ValueError:
                    text = kb.read_community_item_slice(_id, start, end - start + 1)
                print(text)
            except (ValueError, OSError) as exc:
                print(f"kb read FAILED: {exc}", file=sys.stderr)
                return 1
            return 0
        print("kb: unknown subcommand", file=sys.stderr)
        return 2

    if args.command == "migrate":
        import json as _json

        from wqb_harness.migrate import migration_matrix

        settings = _json.loads(Path(args.settings).read_text(encoding="utf-8-sig"))
        available = (
            set(_json.loads(Path(args.available_fields).read_text(encoding="utf-8-sig")))
            if args.available_fields else None
        )
        targets = [t.strip() for t in args.targets.split(",") if t.strip()]
        matrix = migration_matrix(
            args.alpha_id, expression=args.expr, source_settings=settings,
            targets=targets, available_fields=available,
        )

        for row in matrix["rows"]:
            s = row["settings"]
            gaps = len(row["expression"]["semantic_gaps"]) + len(s["gaps"])
            print(
                f"{row['target_region']}\tmaxTrade={s['max_trade']}\t"
                f"neut={s['neutralization']}\tready={row['ready']}\tgaps={gaps}"
            )
        print(f"migrate alpha={args.alpha_id} mode=DRY_RUN submitted=False targets={len(targets)}")
        return 0

    if args.command == "daemon":
        from wqb_harness.daemon_scheduler import plan_slots

        from wqb_harness.core.storage import StorageManager




        from wqb_harness.core.config import load_settings as _ls_d

        if getattr(args, "db", None):
            storage = StorageManager(db_path=args.db)
        else:
            storage = StorageManager(config=_ls_d())
        plan = plan_slots(
            region=args.region,
            stop_file=args.stop_file,
            storage=storage,
        )
        if plan.get("stopped"):
            print(f"daemon STOPPED: {plan['reason']}", file=sys.stderr)
            return 1
        print(
            f"daemon region={plan['region']} mode={plan['mode']} "
            f"inventory={plan['inventory']} caps={plan['caps']} "
            f"launched={plan['launched']}"
        )
        import json as _json
        if getattr(args, "os_gap_json", None):
            from wqb_harness.daemon_scheduler import os_gap_snapshot
            alphas = _json.loads(Path(args.os_gap_json).read_text(encoding="utf-8-sig"))
            snap = os_gap_snapshot(alphas if isinstance(alphas, list) else [])
            print(f"os-gap N={snap['N']} S_A={snap['S_A']} S_P={snap['S_P']} "
                  f"S_H={snap['S_H']} atom_recovery={snap['atom_recovery_priority']}")
            if snap.get("atom_recovery_priority"):
                print("ATOM_RECOVERY_PRIORITY: Slot 1 优先 PPA+ATOM 双标")
        if getattr(args, "resume_after_abnormal", None):
            from wqb_harness.daemon_scheduler import plan_resume_after_abnormal_exit
            rec = _json.loads(args.resume_after_abnormal)
            rp = plan_resume_after_abnormal_exit(
                returncode=rec.get("returncode"), timed_out=bool(rec.get("timed_out", False)),
                context_compressed=bool(rec.get("context_compressed", False)),
            )
            print(f"resume-planner resume={rp['resume']} reason={rp['reason']}")
        if plan.get("goal"):
            print(plan["goal"])
        return 0

    if args.command == "radar":
        from wqb_harness.core.field_radar import build_radar_draft
        try:
            res = build_radar_draft(
                args.profile, max_fields=args.max_fields, lookback=args.lookback,
                channel=args.channel, neutralization=args.neutralization,
                crowding_filter=args.crowding, out_path=args.out,
            )
        except (FileNotFoundError, ValueError) as exc:
            print(f"radar FAILED: {exc}", file=sys.stderr)
            return 1
        print(
            f"radar ok=True dataset={res['dataset_id']} count={res['count']} "
            f"sim_mode={res['simulation_mode']} draft={res['draft_path']}"
        )
        return 0
    if args.command == "run-batch":
        from wqb_harness.ast_sandbox import precheck_from_file
        from wqb_harness.core.action_queue import build_action_queue, render_action_queue_lines
        from wqb_harness.core.config import load_settings as _load_cfg
        from wqb_harness.core.precheck_token import issue_token
        from wqb_harness.sim_runner import build_precheck_kwargs as _build_pc, run_sim
        _cfg = _load_cfg()
        _pmode = args.mode
        _inject_parent(args.draft, getattr(args, "parent_alpha_id", None))
        _draft_doc = json.loads(Path(args.draft).read_text(encoding="utf-8-sig"))
        _pc = _build_pc(
            _draft_doc, db=getattr(args, "db", None), cfg=_cfg,
            live=bool(args.live), mode=_pmode, sim_mode_override=getattr(args, "sim_mode", None),
            channel=args.channel,
        )
        _strict = _pmode in {"explore", "repair"} and not bool(_draft_doc.get("radar"))
        report = precheck_from_file(
            args.draft, channel=args.channel, allow_ppa_dual=args.allow_ppa_dual,
            fingerprint_db=args.fingerprint_db, mode=_pmode, strict_catalogue=_strict,
            campaign_dir=args.campaign, history_storage=_pc["history_storage"],
            sim_mode=getattr(args, "sim_mode", None) or _pc["sim_mode"],
        )
        if not report.ok:
            for item in report.items:
                if not item.ok:
                    print(f"REJECT #{item.index}: {'; '.join(item.errors)}", file=sys.stderr)
            for err in report.batch_errors:
                print(f"BATCH-REJECT: {err}", file=sys.stderr)
            return 1
        _ttl = int((_cfg.get("expression_gate") or {}).get("precheck_token_ttl_s", 900))
        _tok = issue_token(
            args.draft, channel=args.channel, verdict=report.as_dict(), ttl_s=_ttl,
            fingerprint_db=args.fingerprint_db, mode=_pmode,
        )["nonce"]
        result = run_sim(
            args.campaign, args.draft, channel=args.channel,
            allow_ppa_dual=args.allow_ppa_dual, fingerprint_db=args.fingerprint_db,
            live=bool(args.live), db=args.db, mode=_pmode, sim_mode=args.sim_mode,
            max_legs=args.max_legs, precheck_token=_tok if args.live else None,
            token_channel=args.channel, token_mode=_pmode,
        )
        if result.get("stage") == "budget":
            print(f"run-batch BUDGET {result.get('code')} used={result.get('used_legs')} max={result.get('max_legs')}", file=sys.stderr)
            return 42
        if not result.get("ok"):
            print(f"run-batch FAILED stage={result.get('stage')} errors={result.get('errors')}", file=sys.stderr)
            return 1
        print(
            f"run-batch ok=True batch={result.get('batch')} simulated={result.get('simulated')} "
            f"mode={result.get('mode')} index_rows={result.get('index_rows')}"
        )
        for line in render_action_queue_lines(build_action_queue(args.campaign)):
            print(line)
        return 0
    if args.command == "brief":
        import json as _json

        from wqb_harness.brief import build_brief, render_brief

        _b = build_brief(campaign_dir=getattr(args, "campaign", None),
                         region=getattr(args, "region", "USA"))
        if getattr(args, "json", False):
            print(_json.dumps(_b, ensure_ascii=False))
        else:
            for _line in render_brief(_b, region=getattr(args, "region", "USA")):
                print(_line)
        return 0

    if args.command == "skeptic":
        import json as _json

        from wqb_harness import skeptic_runner

        _camp = Path(args.campaign)
        _mode = getattr(args, "mode", "readiness")
        _rmode = str(getattr(args, "reviewer_mode", "auto") or "auto")

        if getattr(args, "pack_only", False):


            try:
                from wqb_harness.skeptic_gate import pack_from_disk

                _pack = pack_from_disk(args.alpha_id, _camp)
                _audits = _camp / "audits"
                _audits.mkdir(parents=True, exist_ok=True)
                _pack_path = _audits / f"skeptic_pack_{args.alpha_id}.json"
                _pack_path.write_text(
                    _json.dumps(_pack, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            except Exception as _exc:
                print(f"skeptic pack-only FAILED: {_exc}", file=sys.stderr)
                return skeptic_runner.EXIT_PACK_FAILED
            if getattr(args, "json", False):
                print(_json.dumps({
                    "pack_path": str(_pack_path),
                    "pack_sha256": _pack["pack_sha256"],
                }, ensure_ascii=False))
            else:
                print(f"skeptic pack-only alpha={args.alpha_id} "
                      f"path={_pack_path} pack_sha256={_pack['pack_sha256']}")
            return 0

        _vf = getattr(args, "verdict_file", None)
        _client = None
        _result: dict[str, Any]
        if _vf:




            try:
                from wqb_harness.core.llm_client import MockLLMClient

                if _rmode == "subagent":
                    _canned = _json.loads(Path(_vf).read_text(encoding="utf-8-sig"))
                else:
                    _section = skeptic_runner._skeptic_cfg(None)
                    _canned = skeptic_runner._load_verdict_injection(_vf, _section)
                _client = MockLLMClient(responses=[_canned])
            except Exception as _exc:
                print(f"skeptic FAILED: {_exc}", file=sys.stderr)
                return skeptic_runner.EXIT_BACKEND_UNAVAILABLE
        _result = skeptic_runner.run_skeptic(
            args.alpha_id, args.campaign, mode=_mode,
            client=_client, reviewer_mode=_rmode,
        )
        if getattr(args, "json", False):
            print(_json.dumps(_result, ensure_ascii=False))
        else:
            print(
                f"skeptic alpha={args.alpha_id} verdict={_result.get('verdict')} "
                f"code={_result.get('code')} pack_bytes={_result.get('pack_bytes')} "
                f"saved={_result.get('saved')}"
            )
            for _reason in (_result.get("reasons") or [])[:6]:
                print(f"  reason: {_reason}")
        if _result.get("ok"):
            return skeptic_runner.EXIT_OK
        if str(_result.get("code") or "") == skeptic_runner.BACKEND_UNAVAILABLE:
            return skeptic_runner.EXIT_BACKEND_UNAVAILABLE
        return skeptic_runner.EXIT_REJECT

    if args.command == "review":
        from wqb_harness.confirmation_desk import build_health_card, summarize_card

        if getattr(args, "refresh_ppa", False):



            if not getattr(args, "live", False):
                print(
                    "review --refresh-ppa requires --live (it re-reads "
                    "/alphas/{id} from the platform)",
                    file=sys.stderr,
                )
                return 2
            from wqb_harness.confirmation_desk import refresh_ppa_eligibility

            _ref = refresh_ppa_eligibility(args.alpha_id, args.campaign)
            print(
                "ppa_refresh alpha={} status={} confirmed={}".format(
                    args.alpha_id, _ref.get("status"), _ref.get("confirmed"),
                )
                + (f" error={_ref['error']}" if _ref.get("error") else "")
            )
            for _r in (_ref.get("reasons") or [])[:4]:
                print(f"  reason: {_r}")

        card = build_health_card(args.alpha_id, args.campaign)
        print(summarize_card(card))



        if card.get("next_cmd") == "READY_FOR_HUMAN_CONFIRM_DESK":
            _row = _index_row_for_review(Path(args.campaign), args.alpha_id)
            try:
                from wqb_harness.core.config import load_settings as _ls3
                from wqb_harness.core.storage import StorageManager as _SM3

                _st = _SM3(config=_ls3())
                _pc = _num_or_none(_row.get("prod_corr"))
                _sc = _num_or_none(_row.get("local_sc"))
                _st.upsert_campaign_candidate(
                    args.alpha_id,
                    campaign_dir=str(Path(args.campaign).resolve()),
                    expression=str(_row.get("expression") or ""),
                    region=str(_row.get("region") or "USA"),
                    delay=int(_row.get("delay") or 1),
                    universe=str(_row.get("universe") or "TOP3000"),
                    metrics={
                        "sharpe": _num_or_none(_row.get("sharpe")),
                        "fitness": _num_or_none(_row.get("fitness")),
                        "turnover": _num_or_none(_row.get("turnover")),
                        "margin_bps": _num_or_none(_row.get("margin_bps")),
                    },
                    status="PENDING_REVIEW",
                    prod_corr=_pc,
                    self_corr=_sc,
                    channel=str(_row.get("channel") or "RA").upper(),
                )
                print(f"review queued alpha={args.alpha_id} status=PENDING_REVIEW")
            except Exception as _exc:
                print(f"review WARN: alphas_record projection failed: {_exc}", file=sys.stderr)

        return 0



    print(f"wqb {args.command}: skeleton only (implemented in a later step)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
