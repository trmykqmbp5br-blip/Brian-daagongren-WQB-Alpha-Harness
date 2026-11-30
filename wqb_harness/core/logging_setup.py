"""T20: rotating log configuration."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configure(log_dir: Path, *, max_bytes: int = 10 * 1024 * 1024, backup_count: int = 10) -> logging.Logger:
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    file_handler = RotatingFileHandler(
        log_dir / "harness.log", maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    # avoid duplicate handlers on repeated calls
    for h in list(root.handlers):
        if getattr(h, "_wqb_handler", False):
            root.removeHandler(h)
    file_handler._wqb_handler = True
    console._wqb_handler = True
    root.addHandler(file_handler)
    root.addHandler(console)
    return root
