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
            undist_now = self.scheduler.storage.fetch_undistilled_breakthroughs()
            if undist_now:
                d_reg = str(undist_now[0]["region"]).upper()
            else:
                cand_targets = list(self.cfg.get("radar", {}).get("candidate_targets", []) or [])
                d_reg = str(cand_targets[0]).split("/")[0].upper() if cand_targets else "DEU"
            if self.scheduler.enqueue("distill", {"region": d_reg}, pool="llm", priority=20, dedup_key=f"distill:{d_reg}:" + datetime.now().strftime("%Y-%m-%d")) is not None:
                self._set_daemon_state("last_distill", datetime.now(timezone.utc).isoformat())
        if self._recent("last_radar", "radar_interval_h", 6):
            if self.scheduler.enqueue("radar", {}, pool="misc", priority=40, dedup_key="radar") is not None:
                self._set_daemon_state("last_radar", datetime.now(timezone.utc).isoformat())

        # LLM pool replenishment (Allocator-driven target selection)
        pending_seeds = self._pending_seed_count()
        daemon_cfg = self.cfg.get("daemon", {})
        min_pending = int(daemon_cfg.get("min_pending_seeds", 40))
        if pending_seeds < min_pending:
            from wqb_harness.pipelines.allocator import Allocator

            raw_targets = list(self.cfg.get("radar", {}).get("candidate_targets", []) or [])
            if not raw_targets:
                raw_targets = ["USA/1/TOP3000/fundamental6"]
            chosen = Allocator(self.scheduler.storage, self.cfg).choose(raw_targets) or raw_targets[0]
            parts = str(chosen).strip().split("/")
            reg = parts[0].upper() if len(parts) >= 1 and parts[0] else "USA"
            dly = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 1
            univ = parts[2].upper() if len(parts) >= 3 and parts[2] else "TOP3000"
            ds = parts[3] if len(parts) >= 4 and parts[3] else "fundamental6"
            self.scheduler.enqueue(
                "seed_gen",
                {"region": reg, "delay": dly, "universe": univ, "dataset": ds},
                pool="llm",
                priority=50,
                dedup_key=f"seed:{reg}:{ds}",
            )

        # Single-trunk progression: PROMISING -> final_audit; stuck high-Sharpe -> symptom_optimize
        with self.scheduler.storage._connect() as conn:
            promising_row = conn.execute(
                """
                SELECT region, dataset_id FROM alphas_record
                WHERE status = 'PROMISING' AND review_json IS NULL AND alpha_id IS NOT NULL
                ORDER BY sharpe DESC LIMIT 1
                """
            ).fetchone()
            stuck_row = conn.execute(
                """
                SELECT region, dataset_id, alpha_id FROM alphas_record
                WHERE COALESCE(sharpe, 0) >= 1.50 AND COALESCE(fail_ra_count, 0) > 0
                  AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE', 'REJECTED', 'REJECTED_BY_USER', 'APPROVED')
                  AND alpha_id IS NOT NULL
                ORDER BY sharpe DESC LIMIT 1
                """
            ).fetchone()

        if promising_row:
            p_reg = str(promising_row[0] or "DEU").upper()
            p_ds = str(promising_row[1] or "model109")
            self.scheduler.enqueue(
                "final_audit",
                {"region": p_reg, "dataset": p_ds},
                pool="sim",
                priority=30,
                dedup_key=f"audit:{p_reg}:{p_ds}",
            )
        if stuck_row:
            s_reg = str(stuck_row[0] or "DEU").upper()
            s_ds = str(stuck_row[1] or "model109")
            self.scheduler.enqueue(
                "symptom_optimize",
                {"region": s_reg, "dataset": s_ds, "alpha_id": stuck_row[2]},
                pool="llm",
                priority=40,
                dedup_key=f"opt:{s_reg}:{stuck_row[2]}",
            )

        undistilled = self.scheduler.storage.fetch_undistilled_breakthroughs()
        if undistilled:
            d_reg = str(undistilled[0]["region"]).upper()
            d_ds = undistilled[0].get("dataset_id")
            self.scheduler.enqueue(
                "distill",
                {"region": d_reg, "dataset": d_ds},
                pool="llm",
                priority=35,
                dedup_key=f"distill:{d_reg}",
            )

    def _pending_seed_count(self) -> int:
        with self.scheduler.storage._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM seed_signals WHERE status='PENDING'").fetchone()
        return int(row["n"]) if row else 0
