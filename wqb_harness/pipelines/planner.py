"""T08 Planner: replenishes the job queue from radar/metrics rules."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from wqb_harness.pipelines.scheduler import Scheduler

logger = logging.getLogger(__name__)


class Planner:
    def __init__(self, scheduler: Scheduler, cfg: dict[str, Any]) -> None:
        self.scheduler = scheduler
        self.cfg = cfg

    def _daemon_state(self, key: str) -> str | None:
        with self.scheduler.storage._connect() as conn:
            row = conn.execute("SELECT value FROM daemon_state WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None

    def _set_daemon_state(self, key: str, value: str) -> None:
        with self.scheduler.storage._connect() as conn:
            conn.execute(
                "INSERT INTO daemon_state (key, value, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP",
                (key, value),
            )

    def _recent(self, key: str, interval_key: str, default_hours: float) -> bool:
        raw = self._daemon_state(key)
        if not raw:
            return True
        try:
            last = datetime.fromisoformat(raw)
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            hours = float(self.cfg.get("daemon", {}).get(interval_key, default_hours))
            return datetime.now(timezone.utc) - last >= timedelta(hours=hours)
        except (ValueError, TypeError):
            return True

    def tick(self) -> None:
        if self.scheduler.stop_file.exists():
            return
        # T10: when the daily quota is exhausted, only misc jobs are processed.
        quota_cfg = self.cfg.get("quota", {})
        if int(quota_cfg.get("daily_sim_limit", 0)) > 0:
            from wqb_harness.core.quota import QuotaGuard
            guard = QuotaGuard(self.scheduler.storage, self.cfg)
            if guard.exhausted_today():
                return
        # daily/periodic misc jobs
        if self._recent("last_sync_os", "os_sync_interval_h", 24):
            if self.scheduler.enqueue("sync_os", {"region": "ALL"}, pool="misc", priority=100, dedup_key="sync_os") is not None:
                self._set_daemon_state("last_sync_os", datetime.now(timezone.utc).isoformat())
        # Weekly community KB sync (default: Monday 02:00 Asia/Shanghai).
        # Automatic daily backup has been removed; manual backup remains available.
        daemon_cfg = self.cfg.get("daemon", {})
        if bool(daemon_cfg.get("kb_sync_weekly_enabled", True)):
            weekday = int(daemon_cfg.get("kb_sync_weekday", 0))  # Python weekday: 0=Mon
            hour = int(daemon_cfg.get("kb_sync_hour", 2))
            now_utc = datetime.now(timezone.utc)
            now_bj = now_utc.astimezone(timezone(timedelta(hours=8)))
            target_bj = (now_bj - timedelta(days=(now_bj.weekday() - weekday) % 7)).replace(
                hour=hour, minute=0, second=0, microsecond=0
            )
            # If today is the target weekday but the hour has not arrived yet,
            # the most recent scheduled slot is last week's.
            if target_bj > now_bj:
                target_bj -= timedelta(days=7)
            target_utc = target_bj.astimezone(timezone.utc)
            if now_utc >= target_utc:
                due = True
                last_raw = self._daemon_state("last_kb_sync")
                if last_raw:
                    try:
                        last = datetime.fromisoformat(last_raw)
                        if last.tzinfo is None:
                            last = last.replace(tzinfo=timezone.utc)
                        due = last < target_utc
                    except (ValueError, TypeError):
                        due = True
                if due and self.scheduler.enqueue(
                    "kb_sync", {"auto_clean": True}, pool="misc", priority=30, dedup_key="kb-sync"
                ) is not None:
                    self._set_daemon_state("last_kb_sync", now_utc.isoformat())
        if self._recent("last_distill", "distill_interval_h", 24):
            if self.scheduler.enqueue("distill", {"region": "USA"}, pool="llm", priority=20, dedup_key="distill:" + datetime.now().strftime("%Y-%m-%d")) is not None:
                self._set_daemon_state("last_distill", datetime.now(timezone.utc).isoformat())
        if self._recent("last_radar", "radar_interval_h", 6):
            if self.scheduler.enqueue("radar", {}, pool="misc", priority=40, dedup_key="radar") is not None:
                self._set_daemon_state("last_radar", datetime.now(timezone.utc).isoformat())

        # LLM pool replenishment
        pending_seeds = self._pending_seed_count()
        daemon_cfg = self.cfg.get("daemon", {})
        min_pending = int(daemon_cfg.get("min_pending_seeds", 40))
        if pending_seeds < min_pending:
            self.scheduler.enqueue(
                "seed_gen",
                {"region": "USA", "delay": 1, "universe": "TOP3000", "dataset": "fundamental6"},
                pool="llm",
                priority=50,
                dedup_key="seed:USA:fundamental6",
            )

    def _pending_seed_count(self) -> int:
        with self.scheduler.storage._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM seed_signals WHERE status='PENDING'").fetchone()
        return int(row["n"]) if row else 0
