"""Step 1: unified ``wqb`` CLI entry point (thin control-plane facade).

Skeleton subcommands only; real work is delegated to existing harness wheels in
later steps. stdout carries compact conclusions/TSV; diagnostics go to stderr.
UTF-8 output is forced for Windows consistency.
"""
from __future__ import annotations

import argparse
import sys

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

    # Skeleton subcommands are registered but not yet implemented.
    print(f"wqb {args.command}: skeleton only (implemented in a later step)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
