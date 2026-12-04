"""Lock the doc <-> CLI contract so documentation cannot drift again.

Guards two failure modes: a doc citing a subcommand/flag argparse rejects
(diagnose, validate-opt, migrate without --expr), and a doc restating a
threshold that contradicts settings.yaml.
"""
from __future__ import annotations

import io
import re
import shlex
from contextlib import redirect_stdout
from pathlib import Path

from wqb_harness.cli import build_parser, main

REPO = Path(__file__).resolve().parent.parent.parent
DUMMY = "x"


def _active_docs() -> list[Path]:
    docs = [REPO / "AGENTS.md"]
    docs.extend(sorted((REPO / ".agents" / "skills").glob("*/SKILL.md")))
    docs.append(REPO / "docs" / "KNOWLEDGE_BASE.md")
    return [d for d in docs if d.is_file()]


def _sanitize(tokens: list[str]) -> list[str]:
    """Replace placeholders with values argparse will accept.

    Numeric flags need a number, not a word, or argparse rejects the example.
    """
    numeric = {"--original-sharpe", "--prod-corr", "--self-corr", "--top",
               "--explore", "--lines", "--delay", "--region-sharpe"}
    out: list[str] = []
    expect_num = False
    for tok in tokens:
        if expect_num:
            out.append("1" if tok.startswith("<") or tok == DUMMY else tok)
            expect_num = False
            continue
        if tok in numeric:
            out.append(tok)
            expect_num = True
            continue
        if tok.startswith("<") or tok.startswith("campaigns/"):
            out.append(DUMMY)
        elif tok.endswith(".json") and "/" not in tok:
            out.append(DUMMY)
        else:
            out.append(tok)
    return out


def _extract_commands(text: str) -> list[list[str]]:
    cmds = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("uv run wqb"):
            continue
        line = re.split(r"\s+#\s", line, maxsplit=1)[0].strip()
        try:
            toks = shlex.split(line)
        except ValueError:
            continue
        if len(toks) >= 3 and toks[0] == "uv" and toks[1] == "run" and toks[2] == "wqb":
            cmds.append(_sanitize(toks[3:]))
    return cmds


def test_brief_subcommand_runs_offline():
    assert main(["brief"]) == 0


def test_all_doc_wqb_commands_parse_against_cli():
    parser = build_parser()
    problems = []
    seen = 0
    for doc in _active_docs():
        for argv in _extract_commands(doc.read_text(encoding="utf-8")):
            if not argv:
                continue
            seen += 1
            try:
                parser.parse_args(argv)
            except SystemExit:
                problems.append(doc.name + ": uv run wqb " + " ".join(argv))
    assert seen > 0, "no documented commands found"
    assert not problems, "rejected by argparse: " + " | ".join(problems)


def test_no_conflicting_thresholds_in_active_docs():
    banned = [
        "localSC < 0.60",
        "总出现次数 <= 20",
        "<= 20、不同算子 <= 12",
        "--require-diversity",
        "--allow-homogenous",
        "--validate-opt",
    ]
    hygien = REPO / "wqb_harness" / "kb" / "rules" / "expression_hygiene_and_tuning.md"
    for doc in (REPO / "AGENTS.md", hygien):
        text = doc.read_text(encoding="utf-8")
        for bad in banned:
            assert bad not in text, doc.name + " still contains " + repr(bad)


def test_archive_is_not_referenced_by_active_docs():
    """The prohibition list may name the archive; a command must not send you there."""
    for doc in _active_docs():
        if doc.name == "KNOWLEDGE_BASE.md":
            continue  # documents history rather than instructing
        text = doc.read_text(encoding="utf-8")
        # No documented command may read/cat the archive.
        for argv in _extract_commands(text):
            joined = " ".join(argv)
            assert "archive" not in joined, (
                doc.name + " documents a command against docs/archive: " + joined)

def test_brief_output_is_compact():
    buf = io.StringIO()
    with redirect_stdout(buf):
        main(["brief"])
    lines = buf.getvalue().strip().splitlines()
    assert len(lines) <= 25, "brief printed " + str(len(lines)) + " lines"
    joined = " ".join(lines)
    assert "campaign=" in joined
    assert "layer2_items=" in joined


def test_cli_enables_line_buffering():
    """A piped run must stream line by line instead of buffering until exit.

    Regression: without line_buffering a long wqb run looked like a hang under
    a pipe, because nothing flushed until the process ended.
    """
    import sys as _sys

    main(["brief"])
    assert getattr(_sys.stdout, "line_buffering", False) is True
    assert getattr(_sys.stderr, "line_buffering", False) is True
    assert _sys.stdout.encoding.lower().replace("-", "") == "utf8"


def test_cli_streams_through_a_pipe():
    """End-to-end proof that stdout survives a pipe without swallowing lines."""
    import subprocess
    import sys as _sys
    import textwrap

    code = textwrap.dedent(chr(10).join([
        "from wqb_harness import cli as _c",
        "_c.main(['brief'])",
        "print(0)",
        "print(1)",
        "print(2)",
    ]))
    proc = subprocess.run(
        [_sys.executable, "-c", code],
        capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    assert proc.returncode == 0, proc.stderr[-400:]
    for marker in ("0", "1", "2"):
        assert marker in proc.stdout, proc.stdout[-200:]
