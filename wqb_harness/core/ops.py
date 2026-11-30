"""T20: ops helpers — KB zip backup, disk check, heartbeat."""
from __future__ import annotations

import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def backup_kb(kb_dir: Path, backup_dir: Path, *, keep: int = 8) -> Path | None:
    kb_dir, backup_dir = Path(kb_dir), Path(backup_dir)
    if not kb_dir.is_dir():
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = backup_dir / ("kb_" + stamp + ".zip")
    shutil.make_archive(str(target.with_suffix("")), "zip", kb_dir)
    backups = sorted(backup_dir.glob("kb_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    for stale in backups[keep:]:
        stale.unlink(missing_ok=True)
    return target


def check_disk(path: Path, *, min_gb: float = 2.0) -> tuple[float, bool]:
    usage = shutil.disk_usage(str(Path(path)))
    free_gb = usage.free / (1024 ** 3)
    return free_gb, free_gb < float(min_gb)


def write_heartbeat(storage: Any) -> None:
    with storage._connect() as conn:
        conn.execute(
            "INSERT INTO daemon_state (key, value, updated_at) VALUES ('heartbeat', ?, CURRENT_TIMESTAMP) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP",
            (datetime.now().isoformat(),),
        )
