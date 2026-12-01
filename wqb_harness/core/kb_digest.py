"""Merge the local KB markdown corpus into NotebookLM-sized volumes.

NotebookLM limit per source: 500,000 words (Chinese char = 1, ASCII word = 1)
or 200MB. Concatenates all .md under kb/ into numbered volumes that never
exceed the word cap; an oversized document is split by lines (big -> 2 -> 3...).
Only merged volumes are written into kb_drive_export/; raw per-note md files
are removed from that folder so Drive sync sees only ready-to-import summaries.
Run: python -m wqb_harness.pipelines.kb_digest
"""
from __future__ import annotations

import logging
import re
import shutil
from pathlib import Path
from typing import Any

from wqb_harness.core.config import PACKAGE_ROOT

logger = logging.getLogger(__name__)

DEFAULT_KB = PACKAGE_ROOT / "kb"
DEFAULT_EXPORT = PACKAGE_ROOT.parent / "kb_drive_export"
WORD_LIMIT = 500_000  # NotebookLM hard cap per source
PACK_LIMIT = 480_000  # packing budget: leaves headroom for headers/separators
_WORD_RE = re.compile("([\u4e00-\u9fff]|[A-Za-z0-9_]+)")


def count_words(text: str) -> int:
    return len(_WORD_RE.findall(text))


def build_volumes(*, kb_dir: Path | None = None, export_dir: Path | None = None,
                  word_limit: int = PACK_LIMIT) -> list[dict[str, Any]]:
    source = Path(kb_dir) if kb_dir is not None else DEFAULT_KB
    target = Path(export_dir) if export_dir is not None else DEFAULT_EXPORT
    files = sorted(source.rglob("*.md"))
    volumes: list[list[tuple[str, str]]] = [[]]
    sizes = [0]
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        rel = str(f.relative_to(source)).replace("\\", "/")
        n = count_words(text)
        if n > word_limit:
            # Tokenize with positions so we can cut on word boundaries even when
            # the document is a single very long line ("big -> 2 -> 3 ...").
            tokens = list(_WORD_RE.finditer(text))
            start = 0
            while start < len(tokens):
                end = min(start + word_limit, len(tokens))
                chunk = text[tokens[start].start():tokens[end - 1].end()] if end > start else ""
                volumes[-1].append(("chunk::" + rel, chunk))
                sizes[-1] += count_words(chunk)
                start = end
                if start < len(tokens):
                    volumes.append([]); sizes.append(0)
            continue
        if sizes[-1] + n > word_limit and volumes[-1]:
            volumes.append([]); sizes.append(0)
        volumes[-1].append((rel, text))
        sizes[-1] += n
    target.mkdir(parents=True, exist_ok=True)
    for old in target.glob("*.md"):
        old.unlink()
    for old_dir in list(target.iterdir()):
        if old_dir.is_dir():
            try:
                shutil.rmtree(old_dir)
            except OSError as exc:
                logger.warning("[kb_digest] cannot remove old dir %s: %s", old_dir, exc)
    results = []
    for idx, items in enumerate(volumes, 1):
        parts = ["# WQB Alpha Harness - KB digest vol " + str(idx).zfill(2) + "\n",
                 "Documents/segments: " + str(len(items)) + ", words: " + f"{sizes[idx-1]:,}" + "\n"]
        for rel, text in items:
            parts.append("\n\n---\n\n## SOURCE: `kb/" + rel + "`\n\n")
            parts.append(text)
        name = "kb_digest_vol_" + str(idx).zfill(2) + ".md"
        (target / name).write_text("".join(parts), encoding="utf-8")
        results.append({"file": name, "documents": len(items), "words": sizes[idx - 1]})
    logger.info("[kb_digest] %d volumes -> %s", len(results), target)
    return results


def run(payload: dict[str, Any] | None = None, *, kb_dir: Path | None = None,
        export_dir: Path | None = None) -> dict[str, Any]:
    payload = payload or {}
    return {"volumes": build_volumes(kb_dir=kb_dir, export_dir=export_dir,
                                     word_limit=int(payload.get("word_limit", WORD_LIMIT)))}