"""Step 1: state governance CLI (constitution guard + future state commands).

Reuses ``wqb_harness.core.task_exchange.atomic_write_text`` for any snapshot writes.
All stdout is compact; diagnostics go to stderr. UTF-8 is forced by the entry point.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from wqb_harness.core.config import PACKAGE_ROOT

REPO_ROOT = PACKAGE_ROOT.parent
CONSTITUTION_LIMIT_BYTES = 18_432
SKILL_LIMIT_LINES = 100
EXPECTED_SKILLS = (
    "wqb-orchestrator",
    "wqb-research",
    "wqb-generator",
    "wqb-precheck",
    "wqb-repair",
    "wqb-robustness",
    "wqb-skeptic-gate",
    "wqb-migrate",
    "wqb-session-close",
)


def check_constitution() -> int:
    """Validate root AGENTS.md byte limit and the 9 SKILL.md line limits.

    Skills not created yet (Steps 5/6) are reported as pending and do not fail;
    an oversized existing file does fail.
    """
    ok = True
    agents = REPO_ROOT / "AGENTS.md"
    if not agents.is_file():
        print("AGENTS.md: MISSING", file=sys.stderr)
        ok = False
    else:
        size = agents.stat().st_size
        status = "OK" if size <= CONSTITUTION_LIMIT_BYTES else "OVER"
        print(f"AGENTS.md: {size} bytes / {CONSTITUTION_LIMIT_BYTES} [{status}]")
        if status == "OVER":
            ok = False

    skills_dir = REPO_ROOT / ".agents" / "skills"
    for name in EXPECTED_SKILLS:
        skill = skills_dir / name / "SKILL.md"
        if not skill.is_file():
            print(f"SKILL {name}: PENDING (not created yet)")
            continue
        lines = len(skill.read_text(encoding="utf-8").splitlines())
        status = "OK" if lines <= SKILL_LIMIT_LINES else "OVER"
        print(f"SKILL {name}: {lines} lines / {SKILL_LIMIT_LINES} [{status}]")
        if status == "OVER":
            ok = False
    return 0 if ok else 1


def register(subparsers: object) -> None:
    """Attach state subcommands to the wqb CLI parser."""
    state = subparsers.add_parser("state", help="State governance / constitution guard")  # type: ignore[attr-defined]
    ss = state.add_subparsers(dest="state_cmd")
    ss.add_parser("check-constitution", help="Check AGENTS.md <=18KB and 9 SKILL.md <=100 lines")
    pk = ss.add_parser("pack-skeptic", help="Build a <=8KB read-only skeptic task pack")
    pk.add_argument("--alpha-id", required=True)
    pk.add_argument("--input", required=True, help="JSON file: evidence bundle")
    pk.add_argument("--campaign", default=None)


def dispatch(args: object) -> int:
    """Route a parsed state namespace; returns process exit code."""
    cmd = getattr(args, "state_cmd", None)
    if cmd == "check-constitution":
        return check_constitution()
    if cmd == "pack-skeptic":
        from wqb_harness.skeptic_gate import pack_skeptic

        bundle = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        try:
            pack = pack_skeptic(
                args.alpha_id,
                checks=bundle.get("checks"),
                pnl_verdict=bundle.get("pnl_verdict"),
                robust_audit=bundle.get("robust_audit"),
                self_corr=bundle.get("self_corr"),
                prod_corr=bundle.get("prod_corr"),
                margin_bps=bundle.get("margin_bps"),
                campaign_dir=args.campaign,
            )
        except ValueError as exc:
            print(f"state pack-skeptic FAILED: {exc}", file=sys.stderr)
            return 1
        print(
            f"pack-skeptic alpha={args.alpha_id} bytes_ok=True "
            f"sha256={pack['pack_sha256'][:12]}"
        )
        return 0
    print(f"state: unknown or missing subcommand {cmd!r}", file=sys.stderr)
    return 2
