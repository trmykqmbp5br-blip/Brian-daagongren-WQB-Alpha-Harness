"""Export KB markdown files into a plain local folder for Google Drive sync.

Keeps the kb/ directory structure, copies only .md files (skips the 1.1GB SQLite
cache), and only writes files that are new or changed (size mismatch). Add the
export folder to Google Drive desktop sync yourself; the daemon refreshes it
after each weekly kb_sync.
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any

from wqb_harness.core.config import PACKAGE_ROOT

logger = logging.getLogger(__name__)

# Default: D:/Brian 打工人/kb_drive_export  ( sibling of wqb_harness/ )
DEFAULT_EXPORT_DIR = PACKAGE_ROOT.parent / "kb_drive_export"


def export_kb_markdown(*, kb_dir: Path | None = None, export_dir: Path | None = None) -> dict[str, int]:
    source = Path(kb_dir) if kb_dir is not None else (PACKAGE_ROOT / "kb")
    target = Path(export_dir) if export_dir is not None else DEFAULT_EXPORT_DIR
    if not source.is_dir():
        return {"copied": 0, "skipped": 0, "errors": 1, "error": str(source)}
    target.mkdir(parents=True, exist_ok=True)
    copied = skipped = errors = 0
    for f in sorted(source.rglob("*.md")):
        dest = target / f.relative_to(source)
        try:
            if dest.exists() and dest.stat().st_size == f.stat().st_size:
                skipped += 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dest)
            copied += 1
        except Exception as exc:
            errors += 1
            logger.warning("[kb->export] copy failed %s: %s", f.name, exc)
    result = {"copied": copied, "skipped": skipped, "errors": errors}
    logger.info("[kb->export] %s", result)
    return result


def run(payload: dict[str, Any], *, kb_dir: Path | None = None,
        export_dir: Path | None = None) -> dict[str, Any]:
    source = kb_dir or PACKAGE_ROOT / "kb"
    return export_kb_markdown(kb_dir=source, export_dir=export_dir)
