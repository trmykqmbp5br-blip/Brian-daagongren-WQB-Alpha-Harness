"""Step 5 acceptance: 9 skill contracts + kb CLI + constitution guard."""
from pathlib import Path

from wqb_harness import state_gov
from wqb_harness.cli import build_parser, main

REPO = Path(__file__).resolve().parents[2]
SKILLS = (
    "wqb-orchestrator", "wqb-research", "wqb-generator", "wqb-precheck",
    "wqb-repair", "wqb-robustness", "wqb-skeptic-gate", "wqb-migrate",
    "wqb-session-close",
)


def test_nine_skills_exist_and_under_100_lines():
    for name in SKILLS:
        p = REPO / ".agents" / "skills" / name / "SKILL.md"
        assert p.is_file(), name
        lines = p.read_text(encoding="utf-8").splitlines()
        assert len(lines) <= 100, (name, len(lines))
        assert lines[0] == "---", name  # frontmatter present


def test_check_constitution_all_ok():
    assert state_gov.check_constitution() == 0
    agents = (REPO / "AGENTS.md").stat().st_size
    assert agents <= 18_432


def test_kb_cli_parser_and_search_runs_fast():
    parser = build_parser()
    args = parser.parse_args(["kb", "search", "降相关", "--top", "7", "--explore", "3"])
    assert args.command == "kb" and args.kb_cmd == "search"
    assert args.top == 7 and args.explore == 3
    # End-to-end: must return quickly with a compact summary line (may be 0 hits on fresh clone).
    import time

    t = time.time()
    rc = main(["kb", "search", "降相关", "--top", "7", "--explore", "3"])
    assert time.time() - t < 1.0
    # Fail-closed contract: 0=hits, 3=index empty, 4=no match.
    assert rc in (0, 3, 4)
    if rc != 0:
        # The empty index stays discoverable through `kb status`.
        assert main(["kb", "status"]) in (0, 1)


def test_old_transit_link_removed_from_agents():
    text = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    assert "工序技能链" in text
    # Old commands may only appear in the explicit deprecation note, never as an
    # active chain heading (the old "单役主链（Station 1→4）" section is gone).
    assert "单役主链（Station 1→4）" not in text
    for line in text.splitlines():
        if "prepare-hypothesis" in line or "solve-task" in line:
            assert "已废弃" in text or "禁止" in line
