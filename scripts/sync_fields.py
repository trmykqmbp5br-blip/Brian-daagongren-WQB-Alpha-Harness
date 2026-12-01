"""One-click Python script to bulk-sync WorldQuant BRAIN datafields into SQLite (0 sim quota).

Usage:
  & "d:\Brian 打工人\.venv\Scripts\python.exe" "d:\Brian 打工人\scripts\sync_fields.py" --targets DEU/0/TOP500,DEU/1/TOP500
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from wqb_harness.core.config import load_settings
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import WQBAdapter
from wqb_harness.pipelines.field_syncer import DEFAULT_SYNC_TARGETS, sync_all_targets
from wqb_harness.pipelines.payout_common import resolve_db_path


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Bulk-sync BRAIN datafields into local datafields_cache (0 sim quota)")
    p.add_argument("--targets", default=",".join(DEFAULT_SYNC_TARGETS[:2]), help="Comma-separated REGION/DELAY/UNIVERSE")
    p.add_argument("--category", default="", help="Optional dataset category filter (e.g. model, analyst)")
    p.add_argument("--datasets", default="", help="Optional comma-separated dataset IDs")
    p.add_argument("--force", action="store_true", help="Re-fetch even if cached within stale_days")
    p.add_argument("--dry-run", action="store_true", help="Offline dry-run (no network calls)")
    p.add_argument("--db-path", default=None)
    p.add_argument("--config", default=None)
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    cfg = load_settings(args.config)
    db = resolve_db_path(dry_run=bool(args.dry_run), db_path=args.db_path)
    storage = StorageManager(db_path=db, config=cfg)
    adapter = None if args.dry_run else WQBAdapter(config=cfg, storage=storage)

    targets = [t.strip() for t in str(args.targets).split(",") if t.strip()]
    ds_ids = [d.strip() for d in str(args.datasets).split(",") if d.strip()] or None
    summary = sync_all_targets(
        adapter,
        storage,
        targets,
        category=str(args.category or ""),
        dataset_ids=ds_ids,
        skip_fresh=not bool(args.force),
        dry_run=bool(args.dry_run),
        cfg=cfg,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if summary.get("errors") else 0


if __name__ == "__main__":
    raise SystemExit(main())
