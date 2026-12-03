"""Merge the local KB into theme-grouped, NotebookLM-friendly digest volumes.

Rules:
  * Size is counted in CHARACTERS; target 350k-400k chars per volume.
  * Cut ONLY at document boundaries (never inside a document).
  * Theme grouping: high-frequency core rules (decision_trees, playbooks,
    blockers) become ONE dedicated volume for easy selection in NotebookLM.
  * Large forum_insights are packed sequentially into further volumes,
    each filled up to 400k chars before starting the next one.
Only merged volumes are written into kb_drive_export/; raw notes are removed.
Run: python -m wqb_harness.pipelines.kb_digest
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any

from wqb_harness.core.config import PACKAGE_ROOT

logger = logging.getLogger(__name__)

DEFAULT_KB = PACKAGE_ROOT / "kb"
DEFAULT_EXPORT = PACKAGE_ROOT.parent / "kb_drive_export"
# v2: full-length notes raised total corpus to ~25.8M chars. Cap lifted from
# 400k to 560k so forum volumes stay under the NotebookLM 50-source limit.
MIN_CHARS = 480_000
MAX_CHARS = 560_000
# Leave room for the volume title header so the FINAL file stays <= MAX_CHARS.
HEADER_RESERVE = 500
CORE_SUBDIRS = ("decision_trees", "playbooks", "blockers")
FORUM_SUBDIR = Path("memory") / "forum_insights"


def count_chars(text: str) -> int:
    return len(text)


def _read_docs(directory: Path, source: Path) -> list[tuple[str, str]]:
    docs = []
    if not directory.is_dir():
        return docs
    for f in sorted(directory.rglob("*.md")):
        docs.append((str(f.relative_to(source)).replace("\\", "/"),
                     f.read_text(encoding="utf-8", errors="replace")))
    return docs


def _doc_size(rel: str, text: str) -> int:
    """Rendered size of one document including its SOURCE header + separator."""
    return count_chars(text) + count_chars("\n\n---\n\n## SOURCE: `kb/" + rel + "`\n\n")


def _pack(documents: list[tuple[str, str]], *, max_chars: int) -> list[list[tuple[str, str]]]:
    """Pack documents into volumes by rendered size, cutting only at doc boundaries."""
    budget = max_chars - HEADER_RESERVE
    groups: list[list[tuple[str, str]]] = [[]]
    sizes = [0]
    for rel, text in documents:
        n = _doc_size(rel, text)
        if n > budget:
            # Rule: cut only at document boundaries. An oversized single
            # document gets its own volume and is reported as a warning.
            logger.warning("[kb_digest] single document exceeds cap (%d > %d): %s", n, max_chars, rel)
            if groups[-1]:
                groups.append([]); sizes.append(0)
            groups[-1].append((rel, text)); sizes[-1] = n
            groups.append([]); sizes.append(0)
            continue
        if groups[-1] and sizes[-1] + n > budget:
            groups.append([]); sizes.append(0)
        groups[-1].append((rel, text))
        sizes[-1] += n
    return [g for g in groups if g]


def _render(title: str, items: list[tuple[str, str]]) -> str:
    parts = ["# " + title + "\n",
             "Documents: " + str(len(items)) + ", chars: " +
             f"{sum(count_chars(t) for _, t in items):,}" + "\n"]
    for rel, text in items:
        parts.append("\n\n---\n\n## SOURCE: `kb/" + rel + "`\n\n")
        parts.append(text)
    return "".join(parts)


def build_volumes(*, kb_dir: Path | None = None, export_dir: Path | None = None,
                  min_chars: int = MIN_CHARS,
                  max_chars: int = MAX_CHARS) -> list[dict[str, Any]]:
    source = Path(kb_dir) if kb_dir is not None else DEFAULT_KB
    target = Path(export_dir) if export_dir is not None else DEFAULT_EXPORT

    core: list[tuple[str, str]] = []
    for sub in CORE_SUBDIRS:
        core += _read_docs(source / sub, source)
    forum = _read_docs(source / FORUM_SUBDIR, source)

    groups: list[tuple[str, list[tuple[str, str]]]] = []
    if core:
        groups.append(("00_core_rules", core))
    for idx, part in enumerate(_pack(forum, max_chars=max_chars), 1):
        groups.append((f"forum_insights_{idx:02d}", part))

    target.mkdir(parents=True, exist_ok=True)
    # Remove stale digest files that are no longer produced (e.g. corpus shrank).
    expected = {name + ".md" for name, _ in groups}
    for old in target.glob("*.md"):
        if old.name not in expected:
            old.unlink()

    results = []
    written = 0
    for name, items in groups:
        text = _render("WQB KB - " + name, items)
        path = target / (name + ".md")
        # INCREMENTAL: only write when content actually changed, so Drive sync
        # and NotebookLM re-index only the affected volume, not the whole KB.
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
            written += 1
        results.append({"file": name + ".md", "documents": len(items),
                        "chars": count_chars(text)})
    logger.info("[kb_digest] %d volumes (%d rewritten) -> %s", len(results), written, target)
    return results


def run(payload: dict[str, Any] | None = None, *, kb_dir: Path | None = None,
        export_dir: Path | None = None) -> dict[str, Any]:
    payload = payload or {}
    return {"volumes": build_volumes(
        kb_dir=kb_dir, export_dir=export_dir,
        min_chars=int(payload.get("min_chars", MIN_CHARS)),
        max_chars=int(payload.get("max_chars", MAX_CHARS)))}