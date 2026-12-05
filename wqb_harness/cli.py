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

# (name, short help) — 9 skeleton subcommands per refactor manual Step 1.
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
    ("review", "Five-dimension confirmation health card (read-only)"),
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
                                  "audit variants; probe=canary (auto-upgrades to diagnose "
                                  "when --parent-alpha-id is given)")
            sub.add_argument("--parent-alpha-id", default=None,
                             help="Required for --mode diagnose|robust (the alpha under test)")
            sub.add_argument("--strict-catalogue", action="store_true",
                             help="Fail-closed when the field catalogue is not fully synced")
            sub.add_argument("--json", action="store_true", help="Emit full JSON report")
            continue
        if name == "sim":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--campaign", required=True, help="Campaign directory")
            sub.add_argument("--draft", required=True, help="Batch draft JSON")
            sub.add_argument("--channel", default="RA", choices=("RA", "ATOM", "PPA"))
            sub.add_argument("--allow-ppa-dual", action="store_true",
                             help="Exempt [Power Pool + ATOM] single-field Pure ATOM from forced-route padding")
            sub.add_argument("--fingerprint-db", default=None)
            sub.add_argument("--mode", default="probe",
                             choices=("explore", "diagnose", "repair", "robust", "probe"))
            sub.add_argument("--parent-alpha-id", default=None,
                             help="Required for --mode diagnose|robust")
            sub.add_argument("--upgrade-full", default=None, metavar="ALPHA_ID",
                             help="L2: promote a QUICK-screened alpha to FULL by rebuilding "
                                  "its draft from the campaign batches")
            sub.add_argument("--precheck-token", default=None,
                             help="One-time signed precheck_ok token (JSON or nonce)")
            sub.add_argument("--live", action="store_true",
                             help="Use the real WQBAdapter (network + quota); default is offline DryRun")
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
                # P0 §2.2: selfcorr/prodcorr can run from --alpha-id + --campaign
                # without a SimResult input file; other gates still require --input.
                sp.add_argument("--input", default=None, help="JSON file: SimResult dict(s)")
                sp.add_argument("--alpha-id", default=None, help="Alpha id for live corr queries")
                sp.add_argument("--live", action="store_true",
                                help="Query platform /correlations/* (must be explicitly requested)")
                sp.add_argument("--campaign", default=None, help="H1: persist verdict to audits/<cmd>_<alpha_id>.json")
                sp.add_argument("--os-pnls", default=None, help="JSON file of OS PnL dict (selfcorr)")
                sp.add_argument("--prod-corr", type=float, default=None)
                sp.add_argument("--prod-corr-reference", default=None, help="JSON: ref -> [corr, known_pc]")
                sp.add_argument("--self-corr", type=float, default=None)
                sp.add_argument("--channel", default="RA", choices=("RA", "ATOM", "PPA"),
                                help="Channel for radar/funnel Failed determination")
            continue
        if name == "robust":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--alpha-id", required=True)
            # P0-3: both are resolved from --campaign/--alpha-id when omitted, so the
            # next_cmd emitted by the confirmation desk is actually executable.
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
            sub = subs.add_parser(name, help="Five-dimension confirmation health card")
            sub.add_argument("--alpha-id", required=True)
            sub.add_argument("--campaign", required=True)
            continue
        sub = subs.add_parser(name, help=help_text)
        # Skeleton: each subcommand accepts pass-through args so later steps can
        # extend without breaking the entry point.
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


def main(argv: list[str] | None = None) -> int:
    # Force UTF-8 stdout/stderr on Windows regardless of console code page.
    # line_buffering=True matters because we are usually piped: without it a long
    # run shows nothing until the process exits, which looks like a hang. Each
    # stream is reconfigured independently so one failure cannot silence the other.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            try:
                reconfigure(encoding="utf-8", line_buffering=True)
            except (ValueError, OSError):
                try:
                    # Older/odd stream wrappers may reject line_buffering.
                    reconfigure(encoding="utf-8")
                except (ValueError, OSError):
                    pass

    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0

    if args.command == "state":
        return state_gov.dispatch(args)

    if args.command == "precheck":
        import json as _json

        from wqb_harness.ast_sandbox import precheck_from_file

        _pmode = getattr(args, "mode", "probe")
        # T1.4: repair mode must know which campaign to audit for round/gap limits.
        if _pmode in {"explore", "repair"} and not getattr(args, "campaign", None):
            # Fall back to the newest campaign so precheck and sim share one
            # campaign_dir for cooldown/hot/template checks.
            from wqb_harness.brief import _latest_campaign
            _auto = _latest_campaign()
            if _auto is None:
                print(f"precheck FAILED: --mode {_pmode} requires --campaign", file=sys.stderr)
                return 2
            args.campaign = str(_auto)
        # T1.2: explore/repair default to fail-closed catalogue; probe stays lenient
        # unless the operator explicitly opts in with --strict-catalogue.
        _strict = bool(getattr(args, "strict_catalogue", False)) or _pmode in {"explore", "repair"}
        _inject_parent(args.draft, getattr(args, "parent_alpha_id", None))
        report = precheck_from_file(
            args.draft, channel=args.channel,
            allow_ppa_dual=getattr(args, "allow_ppa_dual", False),
            fingerprint_db=args.fingerprint_db, mode=_pmode,
            strict_catalogue=_strict, campaign_dir=getattr(args, "campaign", None),
        )
        from wqb_harness.core.config import load_settings as _load_cfg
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
            # Compact conclusion: one line per rejected item + summary.
            for item in report.items:
                if not item.ok:
                    print(f"REJECT #{item.index}: {'; '.join(item.errors)}")
            # T1.1: make a probe-mode multi-sim token visibly non-actionable.
            if _pmode == "probe" and report.total > 2:
                print("WARN: probe token cannot be used for live multi-sim (>2 exprs); "
                      "use --mode explore|repair")
            print(
                f"precheck channel={report.channel} total={report.total} "
                f"passed={report.passed} rejected={report.rejected} ok={report.ok}"
            )
            if _token:
                print(f"precheck_ok token={_token['nonce']}")
        return 0 if report.ok else 1

    if args.command == "sim":
        from wqb_harness.sim_runner import run_sim

        # L2: --upgrade-full <alpha_id> rebuilds a FULL draft from the campaign's own
        # batch record. Without this there was NO legal way to promote a QUICK
        # candidate: its MD5 was already on record and precheck rejected the re-run.
        _upgrade = getattr(args, "upgrade_full", None)
        if _upgrade:
            _rec = _batch_record_for_alpha(Path(args.campaign), str(_upgrade))
            if _rec is None:
                print(
                    f"sim FAILED: --upgrade-full {_upgrade} not found in "
                    f"{args.campaign}/batches",
                    file=sys.stderr,
                )
                return 2
            _draft = {
                "expressions": [str(_rec.get("expression") or "")],
                "settings": dict(_rec.get("settings") or {}),
                "parent_alpha_id": str(_upgrade),
                # L7: marks this run as an Audit Reserve draw, not discovery.
                "upgrade_full": True,
            }
            _draft["settings"]["simulation_mode"] = "FULL"
            _draft_path = Path(args.campaign) / f"upgrade_full_{_upgrade}.json"
            _draft_path.write_text(
                json.dumps(_draft, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            args.draft = str(_draft_path)
            args.sim_mode = "FULL"
            # A promotion is a single-expression run; the exploration quotas do not
            # apply, and the audit reserve (not the discovery pool) foots the bill.
            args.mode = "repair"
            args.parent_alpha_id = str(_upgrade)
            print(f"sim upgrade-full alpha={_upgrade} draft={_draft_path.name}")

        _tok = getattr(args, "precheck_token", None)
        _live = getattr(args, "live", False)
        _smode = getattr(args, "mode", "probe")
        # T1.1(V1): live probe is a single-point canary only (>2 exprs needs a
        # real explore/repair token), otherwise the whole exploration quota and
        # skeleton-dedup gate can be bypassed with the default mode.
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
        # FIX(ced11a4-audit): live mode must NEVER run without a valid token.
        if _live and not _tok:
            print("sim FAILED stage=precheck_token reason=live mode requires --precheck-token",
                  file=sys.stderr)
            return 1
        if _tok:
            from wqb_harness.core.precheck_token import verify_token
            # FIX(#1/#5): only verify the signature here; consume the token
            # later in run_sim just before the real adapter submission.
            _ok, _reason = verify_token(
                _tok, args.draft, channel=args.channel, mode=getattr(args, "mode", "probe"),
                consume=False,
            )
            if not _ok:
                print(f"sim FAILED stage=precheck_token reason={_reason}", file=sys.stderr)
                return 1

        _inject_parent(args.draft, getattr(args, "parent_alpha_id", None))
        result = run_sim(
            args.campaign, args.draft,
            channel=args.channel,
            allow_ppa_dual=getattr(args, "allow_ppa_dual", False),
            fingerprint_db=args.fingerprint_db,
            live=_live,
            db=getattr(args, "db", None),
            mode=getattr(args, "mode", "probe"),  # FIX: pass mode through to precheck
            sim_mode=getattr(args, "sim_mode", None),
            max_legs=getattr(args, "max_legs", None),
            precheck_token=_tok if _live else None,
            token_channel=args.channel,
            token_mode=getattr(args, "mode", "probe"),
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

        # P0 §2.2: selfcorr/prodcorr accept --alpha-id without --input.
        _no_input = cmd in {"selfcorr", "prodcorr"} and bool(getattr(args, "alpha_id", None))
        sims: list[SimResult] = []
        if getattr(args, "input", None):
            raw = _json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
            # Accept the batch envelope written by `wqb sim` as well as a bare
            # SimResult list/object, so the funnel can consume real sim output.
            if isinstance(raw, dict) and isinstance(raw.get("results"), list):
                raw = raw["results"]
            items = raw if isinstance(raw, list) else [raw]
            sims = [SimResult.model_validate(i) for i in items]
        # FIX(#4): every gate subcommand can load SimResults from a campaign
        # when --input is omitted. With --alpha-id, select that alpha; otherwise
        # load the newest batch_*_results.json in full (matches _next_cmd output).
        if (not sims and cmd in {"screen", "prune", "end-gate", "selfcorr", "evidence"}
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
                if not _hits:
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
            result = qg.prune(sims)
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
                # --live with no local sample: query platform /correlations/self.
                from wqb_harness.core.auth import create_session_cached
                from wqb_harness.core.wqb_adapter import WQBAdapter

                _cfg = _get_cfg()  # FIX: single config source for the SC ceiling.
                adapter = WQBAdapter(config=_cfg, session=create_session_cached(_cfg))
                self_corr_val = adapter.check_self_correlation(alpha_id)
                source = "platform_live"
                sc_max = self_corr_hard_max(_cfg)
                result = {
                    "verdict": "PASS" if self_corr_val < sc_max else "REJECT",
                    "max_corr": self_corr_val, "self_corr": self_corr_val,
                    "limit": sc_max,
                    "source": source, "evidence_rows": [], "missing_count": 0,
                }
            else:
                if not os_pnls and sims:
                    # Local OS PnL cache (4-year window) from SQLite.
                    from wqb_harness.core.config import load_settings as _ls
                    from wqb_harness.core.storage import StorageManager as _SM

                    _storage = _SM(config=_ls())
                    os_pnls = _storage.get_os_pnls(
                        str(sims[0].settings.region), delay=sims[0].settings.delay
                    )
                result = qg.selfcorr(sims[0], os_pnls)
                result["source"] = source
                self_corr_val = result.get("max_corr")
        elif cmd == "prodcorr":
            alpha_id = str(getattr(args, "alpha_id", None) or "")
            prod_corr_val = getattr(args, "prod_corr", None)
            ppac_val: float | None = None
            if getattr(args, "live", False) and alpha_id:
                from wqb_harness.core.auth import create_session_cached
                from wqb_harness.core.wqb_adapter import WQBAdapter

                # P0 §2.2: preflight = SC sidecar check + pc_preflight.
                _cfg = _get_cfg()  # FIX: single config source for every ceiling.
                _sc_max = self_corr_hard_max(_cfg)
                camp_arg = getattr(args, "campaign", None)
                if camp_arg:
                    # P1-2: an UNSIGNED selfcorr sidecar is not evidence. A hand-edited
                    # number used to be able to unlock PC quota measurement.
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
                    # P1-2 / AGENTS §4.4: PC quota is only spent behind a signed,
                    # non-rejecting end gate. Otherwise a dead alpha burns the quota.
                    _eg = _signed_doc(Path(camp_arg) / "audits" / f"end-gate_{alpha_id}.json")
                    _eg_v = str((_eg or {}).get("verdict", "")).upper()
                    if _eg_v not in {"PASS", "OPEN"}:
                        print(
                            f"gate prodcorr FAILED: end-gate verdict={_eg_v or 'MISSING'} "
                            f"(need a signed PASS/OPEN); refusing PC quota",
                            file=sys.stderr,
                        )
                        return 1
                    # FIX(68ee2fa): compat both sidecar key names; a missing value
                    # defaults to 1.0 so UNKNOWN can never be mistaken for a pass.
                    _sc_val = _sc.get("max_corr", _sc.get("self_corr", 1.0))
                    if float(_sc_val) >= _sc_max:
                        print(f"gate prodcorr FAILED: selfcorr={_sc_val} >= {_sc_max}; refusing PC quota",
                              file=sys.stderr)
                        return 1
                adapter = WQBAdapter(config=_cfg, session=create_session_cached(_cfg))
                prod_corr_val = adapter.check_prod_correlation(alpha_id)
                if str(getattr(args, "channel", "RA")).upper() == "PPA":
                    ppac_val = adapter.check_power_pool_correlation(alpha_id)
            result = qg.prodcorr(sims[0] if sims else SimResult(
                expression="", settings=SimSettings()
            ), prod_corr=prod_corr_val)
            result["power_pool_corr"] = ppac_val
            result["channel"] = str(getattr(args, "channel", "RA") or "RA").upper()
            result["source"] = "platform_live" if getattr(args, "live", False) else "explicit"
            # P0-1: stamp the measurement into alphas_record so the submit preflight
            # sees a FRESH prod_corr instead of a stale/missing one.
            if prod_corr_val is not None and alpha_id:
                try:
                    from wqb_harness.core.config import load_settings as _ls2
                    from wqb_harness.core.storage import StorageManager as _SM2

                    _SM2(config=_ls2()).update_alpha_corr(
                        alpha_id, prod_corr=float(prod_corr_val),
                        power_pool_corr=ppac_val,
                        channel=str(getattr(args, "channel", "RA") or "RA").upper(),
                    )
                except Exception as _exc:  # noqa: BLE001 - ledger write is best-effort
                    print(f"gate prodcorr WARN: alphas_record stamp failed: {_exc}",
                          file=sys.stderr)
            # FIX(68ee2fa): PPA channel must ENFORCE the power-pool correlation,
            # not merely record it. >= 0.50 -> REJECT; missing -> UNKNOWN.
            if (getattr(args, "live", False)
                    and str(getattr(args, "channel", "RA")).upper() == "PPA"):
                _ppac_max = ppac_hard_max(_get_cfg())  # single source of truth
                result["ppac_limit"] = _ppac_max
                if ppac_val is None:
                    # Missing evidence is UNKNOWN, never a fabricated PASS (§1.1.3).
                    result["verdict"] = "UNKNOWN"
                    result["missing_count"] = int(result.get("missing_count") or 0) + 1
                elif float(ppac_val) >= _ppac_max:
                    result["verdict"] = "REJECT"
        elif cmd == "pc-preflight":
            # FIX(ced11a4-audit): wired cluster + triangle wheels, zero platform quota.
            os_pnls = _json.loads(Path(args.os_pnls).read_text(encoding="utf-8-sig")) if args.os_pnls else {}
            curves = _json.loads(Path(args.prod_corr_reference).read_text(encoding="utf-8-sig")) if getattr(args, "prod_corr_reference", None) else {}
            result = qg.pc_preflight(sims[0], os_pnls=os_pnls, pc_curves=curves)
        elif cmd == "evidence":
            result = qg.evidence(sims[0], self_corr=args.self_corr, prod_corr=args.prod_corr)
        else:
            print("gate: unknown subcommand", file=sys.stderr)
            return 2
        # H1: persist the verdict atomically so Web confirmation is not a deadlock.
        # P1-3: per-alpha isolation - never broadcast one verdict onto unmeasured
        # alphas, and never let a batch-level REJECT infect a kept alpha.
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
                    # P1: a missing checks/PnL series is never a PASS, even though
                    # quality_gate keeps it in `kept` for batch bookkeeping.
                    # A check the mode never measured (e.g. GLB region split on a
                    # QUICK report) is the same class of "no evidence".
                    if sim.checks is None or sim.pnl_series is None or row.get("unverified_required_checks"):
                        per = "UNKNOWN"
                    elif aid in kept:
                        per = "PASS"
                    elif aid in rejected:
                        per = "REJECT"
                    else:
                        per = "UNKNOWN"
                    # P0-2/P2-1: keep the per-alpha rejection reasons AND the raw
                    # platform checks. The skeptic pack needs the ORIGINAL check list
                    # (PENDING included) and the fee cushion; without them the pack
                    # could only guess, and failure_reason stayed permanently empty.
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
                # Single-candidate gates: prefer sims[0] id, else --alpha-id.
                aid = str(
                    sims[0].alpha_id if sims else (getattr(args, "alpha_id", None) or "unknown")
                )
                payloads.append((aid, {**dict(result), "alpha_id": aid, "gate_cmd": cmd}))
            for aid, payload in payloads:
                # T2.3: every gate verdict is HMAC-signed; hand-edited JSON is
                # rejected by the confirmation desk.
                write_signed_audit(audits / f"{cmd}_{aid}.json", payload)
        print(
            f"gate {cmd} verdict={result.get('verdict')} "
            f"evidence_rows={len(result.get('evidence_rows', []))} "
            f"missing_count={result.get('missing_count', 0)}"
        )
        return 0 if result.get("verdict") in ("PASS", "SKIP_PC", "PROCEED_PC") else 1

    if args.command == "robust":
        import json as _json

        from wqb_harness.robustness_audit import audit

        # P0-3: resolve the expression and the original Sharpe from the campaign
        # ledger when the caller (typically the confirmation desk's next_cmd) omits
        # them. Never guess: an alpha with no ledger row exits 2 instead of running
        # a torture test against an empty expression.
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
        # L5: the decay cliff is measured around the decay this alpha actually
        # uses, so a slow event factor is not "collapsed" against decay=0.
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
                # Fail closed: an empty Layer 2 is NOT "no relevant posts".
                print("kb search UNAVAILABLE: layer2 index is empty "
                      f"(db={st['layer2_db']}). Run: "
                      "uv run wqb kb sync --source-dir <corpus_dir>", file=sys.stderr)
                return 3
            rows = kb.search_summary(args.query, top=args.top, explore=args.explore)
            # Gap 2: 4-column UTF-8 TSV; no body text in stdout.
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
                # Accept BOTH a knowledge-relative path and a FTS5 item_id.
                # A leading "knowledge/" is stripped: read_doc_slice is rooted AT
                # repo knowledge/, so the prefix would otherwise "fail over" to the
                # community lookup and report a confusing "no community item".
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
        # Compact one-line-per-target summary; full matrix stays in the returned object.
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

        # P1-7: without --db the daemon ran with storage=None, so the slot planner
        # always reported inventory=UNKNOWN and the plan was meaningless. The
        # StorageManager constructor already defaults to the standard state DB.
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

    if args.command == "review":
        from wqb_harness.confirmation_desk import build_health_card, summarize_card

        card = build_health_card(args.alpha_id, args.campaign)
        print(summarize_card(card))
        # P0-1: a green card projects the candidate into alphas_record as
        # PENDING_REVIEW, which is what makes it visible on the Web desk. Without
        # this the desk stayed empty forever and the submit path had no ledger row.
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
            except Exception as _exc:  # noqa: BLE001
                print(f"review WARN: alphas_record projection failed: {_exc}", file=sys.stderr)
        # Fail closed: a non-enabled submit button is a normal read-only result.
        return 0

    # Skeleton subcommands are registered but not yet implemented.
    # Fail closed: an unimplemented or illegal invocation must never look like success.
    print(f"wqb {args.command}: skeleton only (implemented in a later step)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
