"""Online SQLite backup helper with retention policy (T00).

Uses the sqlite3 online backup API (Connection.backup) so a live database with
WAL journaling can be copied safely without stopping writers.
"""
from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


def backup_sqlite(
    db_path: Path,
    backup_dir: Path,
    *,
    keep: int = 14,
    tag: str = "",
) -> Path | None:
    """Copy db_path into backup_dir using sqlite3 online backup API.

    Destination is named <stem>_<YYYYmmdd_HHMMSS><_tag>.db. Returns None when
    the source file does not exist; otherwise the created backup path. Once
    more than keep backups of the same stem exist, the oldest by mtime are
    removed.
    """
    src = Path(db_path)
    if not src.is_file():
        logger.debug("SQLite source does not exist, skip backup: %s", src)
        return None

    target_dir = Path(backup_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = "_" + tag if tag else ""
    backup_path = target_dir / (src.stem + "_" + timestamp + suffix + ".db")
    # Multiple backups in the same second: append a numeric suffix.
    collision = 1
    while backup_path.exists():
        backup_path = target_dir / (
            src.stem + "_" + timestamp + suffix + "_" + str(collision) + ".db"
        )
        collision += 1
    # Online backup: works even while other connections hold WAL locks.
    source = sqlite3.connect("file:" + str(src) + "?mode=ro", uri=True)
    try:
        destination = sqlite3.connect(str(backup_path))
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()

    logger.info("SQLite backup created: %s", backup_path)

    # Retention: keep only the newest keep backups of the same stem.
    pattern = src.stem + "_*.db"
    backups = sorted(
        target_dir.glob(pattern),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for stale in backups[max(keep, 0):]:
        try:
            stale.unlink()
            logger.info("Removed stale backup: %s", stale)
        except OSError as exc:  # pragma: no cover - defensive cleanup
            logger.warning("Could not remove stale backup %s: %s", stale, exc)

    return backup_path
