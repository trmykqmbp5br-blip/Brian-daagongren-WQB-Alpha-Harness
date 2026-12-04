"""Step 1: unified ``wqb`` CLI entry point (thin control-plane facade).

Skeleton subcommands only; real work is delegated to existing harness wheels in
later steps. stdout carries compact conclusions/TSV; diagnostics go to stderr.
UTF-8 output is forced for Windows consistency.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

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
            sub.add_argument("--live", action="store_true",
                             help="Use the real WQBAdapter (network + quota); default is offline DryRun")
            sub.add_argument("--db", default=None,
                             help="Historical wqb_state.db path (MD5 dual-check + session cache)")
            continue
        if name == "digest":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--campaign", required=True, help="Campaign directory")
            sub.add_argument("--save-current", action="store_true", help="Also write CURRENT.json")
            sub.add_argument("--update-priors", action="store_true",
                             help="Aggregate campaign indexes into knowledge/dataset_priors.tsv")
            continue
        if name == "gate":
            sub = subs.add_parser(name, help=help_text)
            g = sub.add_subparsers(dest="gate_cmd")
            for cmd in ("screen", "prune", "end-gate", "selfcorr", "prodcorr", "evidence"):
                sp = g.add_parser(cmd)
                sp.add_argument("--input", required=True, help="JSON file: SimResult dict(s)")
                sp.add_argument("--os-pnls", default=None, help="JSON file of OS PnL dict (selfcorr)")
                sp.add_argument("--prod-corr", type=float, default=None)
                sp.add_argument("--self-corr", type=float, default=None)
                sp.add_argument("--channel", default="RA", choices=("RA", "ATOM", "PPA"),
                                help="Channel for radar/funnel Failed determination")
            continue
        if name == "robust":
            sub = subs.add_parser(name, help=help_text)
            sub.add_argument("--alpha-id", required=True)
            sub.add_argument("--expr", required=True)
            sub.add_argument("--campaign", required=True)
            sub.add_argument("--original-sharpe", type=float, required=True)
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
            sp2 = k.add_parser("read", help="Read one KB markdown by id/path")
            sp2.add_argument("item_id")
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


def main(argv: list[str] | None = None) -> int:
    # Force UTF-8 stdout/stderr on Windows regardless of console code page.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            try:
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

        report = precheck_from_file(
            args.draft, channel=args.channel,
            allow_ppa_dual=getattr(args, "allow_ppa_dual", False),
            fingerprint_db=args.fingerprint_db
        )
        if args.json:
            print(_json.dumps(report.as_dict(), ensure_ascii=False))
        else:
            # Compact conclusion: one line per rejected item + summary.
            for item in report.items:
                if not item.ok:
                    print(f"REJECT #{item.index}: {'; '.join(item.errors)}")
            print(
                f"precheck channel={report.channel} total={report.total} "
                f"passed={report.passed} rejected={report.rejected} ok={report.ok}"
            )
        return 0 if report.ok else 1

    if args.command == "sim":
        from wqb_harness.sim_runner import run_sim

        result = run_sim(
            args.campaign, args.draft,
            channel=args.channel,
            allow_ppa_dual=getattr(args, "allow_ppa_dual", False),
            fingerprint_db=args.fingerprint_db,
            live=getattr(args, "live", False),
            db=getattr(args, "db", None),
        )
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
            f"mode={result['mode']}"
        )
        return 0

    if args.command == "digest":
        from wqb_harness.ledger_digest import (
            aggregate_dataset_priors, refresh_index, save_current,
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
        return 0

    if args.command == "gate":
        import json as _json

        from wqb_harness.core.models import SimResult
        from wqb_harness import quality_gate as qg

        raw = _json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        # Accept the batch envelope written by `wqb sim` as well as a bare
        # SimResult list/object, so the funnel can consume real sim output.
        if isinstance(raw, dict) and isinstance(raw.get("results"), list):
            raw = raw["results"]
        items = raw if isinstance(raw, list) else [raw]
        sims = [SimResult.model_validate(i) for i in items]
        cmd = args.gate_cmd
        if cmd == "screen":
            result = qg.screen(sims, channel=args.channel)
        elif cmd == "prune":
            result = qg.prune(sims)
        elif cmd == "end-gate":
            result = qg.end_gate(sims[0])
        elif cmd == "selfcorr":
            os_pnls = _json.loads(Path(args.os_pnls).read_text(encoding="utf-8-sig")) if args.os_pnls else {}
            result = qg.selfcorr(sims[0], os_pnls)
        elif cmd == "prodcorr":
            result = qg.prodcorr(sims[0], prod_corr=args.prod_corr)
        elif cmd == "evidence":
            result = qg.evidence(sims[0], self_corr=args.self_corr, prod_corr=args.prod_corr)
        else:
            print("gate: unknown subcommand", file=sys.stderr)
            return 2
        print(
            f"gate {cmd} verdict={result.get('verdict')} "
            f"evidence_rows={len(result.get('evidence_rows', []))} "
            f"missing_count={result.get('missing_count', 0)}"
        )
        return 0 if result.get("verdict") in ("PASS",) else 1

    if args.command == "robust":
        import json as _json

        from wqb_harness.robustness_audit import audit

        vs = _json.loads(Path(args.variant_sharpes).read_text(encoding="utf-8-sig")) if args.variant_sharpes else None
        result = audit(
            args.alpha_id, args.expr, campaign_dir=args.campaign,
            orig_sharpe=args.original_sharpe, variant_sharpes=vs,
        )
        print(
            f"robust alpha={result['alpha_id']} verdict={result['verdict']} "
            f"neighbors={result['neighbors']} decay_points={result['decay_points']} "
            f"triple={result['triple']} missing_count={result['missing_count']} "
            f"audit={result['audit_file']}"
        )
        return 0 if result["verdict"] == "PASS" else 1

    if args.command == "kb":
        from wqb_harness.core.kb_store import KBStore

        kb = KBStore()
        if args.kb_cmd == "search":
            entries, total = kb.search_layer2(
                args.query, top_core=args.top, random_explore=args.explore
            )
            # Compact single-line-per-hit summary table (no bodies in stdout).
            for e in entries:
                eid = getattr(e, "prescription_id", "") or getattr(e, "item_id", "")
                summary = (getattr(e, "title", "") or getattr(e, "text", "") or "")[:60]
                print(f"{eid}\t{str(summary).replace(chr(9), ' ').replace(chr(10), ' ')}")
            print(f"kb search hits={len(entries)} total_indexed={total}")
            return 0
        if args.kb_cmd == "read":
            try:
                print(kb.read_markdown_doc(args.item_id))
            except ValueError as exc:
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

        storage = StorageManager(db_path=args.db) if getattr(args, "db", None) else None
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
        if plan.get("goal"):
            print(plan["goal"])
        return 0

    if args.command == "review":
        from wqb_harness.confirmation_desk import build_health_card, summarize_card

        card = build_health_card(args.alpha_id, args.campaign)
        print(summarize_card(card))
        # Fail closed: a non-enabled submit button is a normal read-only result.
        return 0

    # Skeleton subcommands are registered but not yet implemented.
    # Fail closed: an unimplemented or illegal invocation must never look like success.
    print(f"wqb {args.command}: skeleton only (implemented in a later step)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
