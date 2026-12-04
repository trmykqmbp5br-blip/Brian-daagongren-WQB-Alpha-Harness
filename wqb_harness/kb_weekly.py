"""Weekly community-KB refresh: deterministic due-check + idempotent run.

Why this module exists: the Monday-02:00 Asia/Shanghai refresh used to live in
``pipelines/planner.py``, which is only reachable from the legacy
``harness_cli daemon`` path. The real entry (``start_daemon.bat`` ->
``wqb daemon``) never ran it, so ``kb_sync_weekly_*`` had been dead config.

This is the control-plane implementation: the KB stays an independent tool, and
the daemon merely asks "is it due?" once per round. All decisions are
deterministic (pure function of now + last-run timestamp), so they are testable
without a clock or a network.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

BEIJING = timezone(timedelta(hours=8))
STATE_KEY = "last_kb_sync"


def last_due_slot(
    *,
    now: datetime,
    weekday: int = 0,
    hour: int = 2,
) -> datetime:
    """Return the most recent scheduled slot at or before ``now`` (UTC aware).

    ``weekday`` follows Python conventions (0 = Monday). The schedule is
    interpreted in Asia/Shanghai, matching ``kb_sync_hour`` in settings.yaml.
    """
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now_bj = now.astimezone(BEIJING)
    target = (now_bj - timedelta(days=(now_bj.weekday() - int(weekday)) % 7)).replace(
        hour=int(hour), minute=0, second=0, microsecond=0
    )
    # If today is the target weekday but the hour has not arrived, the most
    # recent slot is last week's.
    if target > now_bj:
        target -= timedelta(days=7)
    return target.astimezone(timezone.utc)


def is_due(
    *,
    now: datetime,
    last_run: datetime | None,
    weekday: int = 0,
    hour: int = 2,
) -> bool:
    """True when the latest scheduled slot has not been served yet."""
    slot = last_due_slot(now=now, weekday=weekday, hour=hour)
    if last_run is None:
        return True
    if last_run.tzinfo is None:
        last_run = last_run.replace(tzinfo=timezone.utc)
    return last_run < slot


def _parse_ts(raw: Any) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw))
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def read_last_run(storage: Any) -> datetime | None:
    """Read the persisted last-run timestamp from the daemon_state table."""
    if storage is None:
        return None
    try:
        with storage._connect() as conn:
            row = conn.execute(
                "SELECT value FROM daemon_state WHERE key = ?", (STATE_KEY,)
            ).fetchone()
    except Exception:
        return None
    if row is None:
        return None
    return _parse_ts(row["value"] if hasattr(row, "keys") else row[0])


def write_last_run(storage: Any, stamp: datetime) -> None:
    """Persist the last-run timestamp (upsert)."""
    if storage is None:
        return
    with storage._connect() as conn:
        conn.execute(
            "INSERT INTO daemon_state (key, value, updated_at) "
            "VALUES (?, ?, CURRENT_TIMESTAMP) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, "
            "updated_at=CURRENT_TIMESTAMP",
            (STATE_KEY, stamp.astimezone(timezone.utc).isoformat()),
        )


def run_weekly_sync(
    *,
    cfg: dict[str, Any],
    storage: Any | None = None,
    source_dir: str | None = None,
    now: datetime | None = None,
    force: bool = False,
    kb_store: Any | None = None,
) -> dict[str, Any]:
    """Run the weekly KB refresh when due (or when forced).

    Returns a compact dict so the CLI can print one line and the daemon can
    ignore failures without masking them (``ok``/``due``/``reason``).
    """
    daemon_cfg = (cfg or {}).get("daemon") or {}
    enabled = bool(daemon_cfg.get("kb_sync_weekly_enabled", True))
    weekday = int(daemon_cfg.get("kb_sync_weekday", 0))
    hour = int(daemon_cfg.get("kb_sync_hour", 2))
    now = now or datetime.now(timezone.utc)

    if not enabled and not force:
        return {"ok": True, "due": False, "reason": "disabled by settings"}

    last = read_last_run(storage)
    due = force or is_due(now=now, last_run=last, weekday=weekday, hour=hour)
    if not due:
        return {"ok": True, "due": False,
                "reason": f"already ran (last={last.isoformat() if last else None})"}

    from wqb_harness.core.kb_store import KBStore
    from wqb_harness.core.kb_sync import KBSyncManager

    store = kb_store or KBStore()
    manager = KBSyncManager(store, config=cfg)
    try:
        if source_dir:
            # Local corpus refresh: re-import then clean.
            result = manager.sync(source_dir=source_dir, auto_clean=True)
        else:
            # Network channel: fetch -> clean -> ingest, as one run.
            result = manager.sync(auto_clean=True)
            # A network sync only lands data in kb/external/community.db; the FTS
            # index that `kb search` reads is a different file. Importing here is
            # what makes "refresh" actually visible to the workflow.
            db = getattr(manager, "external_sqlite_path", None)
            if db is not None and Path(db).is_file():
                imported_from_db = manager.import_sqlite_file(Path(db), reset_cleaned=True)
                result["imported_from_sqlite"] = imported_from_db
                if imported_from_db:
                    result["auto_clean"] = manager.auto_clean_community_corpus()
    except Exception as exc:
        return {"ok": False, "due": True, "reason": f"sync failed: {exc}"}

    if storage is not None:
        write_last_run(storage, now)
    return {
        "ok": True,
        "due": True,
        "reason": "ran",
        "mode": result.get("mode"),
        "imported": result.get("imported_items"),
        "layer2_items": (store.kb_status() or {}).get("layer2_items"),
    }


__all__ = ["last_due_slot", "is_due", "read_last_run", "write_last_run", "run_weekly_sync"]
