"""T08: durable job queue + daemon scheduler (SQLite-backed, atomic claim)."""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from wqb_harness.core.storage import StorageManager

logger = logging.getLogger(__name__)


class Scheduler:
    def __init__(
        self,
        storage: StorageManager,
        cfg: dict[str, Any],
        *,
        adapter_factory: Callable[[], Any],
        llm_factory: Callable[[], Any],
        stop_file: Path,
    ) -> None:
        self.storage = storage
        self.cfg = cfg
        self.adapter_factory = adapter_factory
        self.llm_factory = llm_factory
        self.stop_file = Path(stop_file)
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}
        daemon_cfg = cfg.get("daemon", {})
        self.planner_interval_s = float(daemon_cfg.get("planner_interval_s", 30))
        self.stale_after_s = int(daemon_cfg.get("stale_after_s", 900))

    def register(self, job_type: str, handler: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        self._handlers[job_type] = handler

    def enqueue(
        self,
        job_type: str,
        payload: dict[str, Any],
        *,
        pool: str = "misc",
        priority: int = 50,
        dedup_key: str | None = None,
        not_before: datetime | None = None,
    ) -> int | None:
        with self.storage._connect() as conn:
            if dedup_key:
                existing = conn.execute(
                    "SELECT id FROM job_queue WHERE dedup_key = ? AND status IN ('PENDING','RUNNING')",
                    (dedup_key,),
                ).fetchone()
                if existing:
                    return None
            cur = conn.execute(
                "INSERT INTO job_queue (job_type, pool, payload_json, priority, dedup_key, not_before) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    job_type, pool,
                    json.dumps(payload, ensure_ascii=False), int(priority), dedup_key,
                    not_before.isoformat() if not_before else None,
                ),
            )
            return int(cur.lastrowid)

    def claim(self, pool: str, worker_id: str) -> dict[str, Any] | None:
        """Atomically claim one pending job using RETURNING (SQLite 3.35+)."""
        with self.storage._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "UPDATE job_queue SET status='RUNNING', worker_id=?, started_at=CURRENT_TIMESTAMP, "
                "heartbeat_at=CURRENT_TIMESTAMP, attempts=attempts+1 "
                "WHERE id = (SELECT id FROM job_queue WHERE pool=? AND status='PENDING' "
                "AND (not_before IS NULL OR not_before<=CURRENT_TIMESTAMP) "
                "ORDER BY priority DESC, id LIMIT 1) RETURNING *",
                (worker_id, pool),
            ).fetchone()
        return dict(row) if row else None

    def complete(self, job_id: int, result: dict[str, Any]) -> None:
        with self.storage._connect() as conn:
            conn.execute(
                "UPDATE job_queue SET status='DONE', result_json=?, finished_at=CURRENT_TIMESTAMP WHERE id=?",
                (json.dumps(result, ensure_ascii=False, default=str), job_id),
            )

    def fail(self, job_id: int, error: str) -> None:
        with self.storage._connect() as conn:
            row = conn.execute("SELECT attempts, max_attempts FROM job_queue WHERE id=?", (job_id,)).fetchone()
            if row is None:
                return
            attempts = int(row["attempts"])
            max_attempts = int(row["max_attempts"])
            if attempts < max_attempts:
                delay = 60 * (2 ** max(0, attempts - 1))
                conn.execute(
                    "UPDATE job_queue SET status='PENDING', error=?, not_before=?, "
                    "finished_at=CURRENT_TIMESTAMP WHERE id=?",
                    (error[:2000], (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat(), job_id),
                )
            else:
                conn.execute(
                    "UPDATE job_queue SET status='FAILED', error=?, finished_at=CURRENT_TIMESTAMP WHERE id=?",
                    (error[:2000], job_id),
                )

    def recover_stale(self, stale_after_s: int | None = None) -> int:
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=stale_after_s or self.stale_after_s)).isoformat()
        with self.storage._connect() as conn:
            cur = conn.execute(
                "UPDATE job_queue SET status='PENDING', worker_id=NULL, heartbeat_at=NULL "
                "WHERE status='RUNNING' AND (heartbeat_at IS NULL OR heartbeat_at < ?)",
                (cutoff,),
            )
            return int(cur.rowcount)

    def heartbeat(self, job_id: int) -> None:
        with self.storage._connect() as conn:
            conn.execute("UPDATE job_queue SET heartbeat_at=CURRENT_TIMESTAMP WHERE id=?", (job_id,))

    def queue_stats(self) -> dict[str, int]:
        with self.storage._connect() as conn:
            rows = conn.execute("SELECT status, COUNT(*) AS n FROM job_queue GROUP BY status").fetchall()
        return {str(r["status"]): int(r["n"]) for r in rows}

    def _worker(self, pool: str, worker_id: str) -> None:
        while not self.stop_file.exists():
            job = self.claim(pool, worker_id)
            if job is None:
                time.sleep(5)
                continue
            handler = self._handlers.get(str(job["job_type"]))
            if handler is None:
                self.fail(int(job["id"]), "No handler for " + str(job["job_type"]))
                continue
            stop = threading.Event()

            def _hb() -> None:
                while not stop.wait(30):
                    self.heartbeat(int(job["id"]))

            hb_thread = threading.Thread(target=_hb, daemon=True)
            hb_thread.start()
            try:
                payload = json.loads(job["payload_json"] or "{}")
                result = handler(payload)
                self.complete(int(job["id"]), result)
            except Exception as exc:
                self.fail(int(job["id"]), type(exc).__name__ + ": " + str(exc))
            finally:
                stop.set()

    def run_forever(self) -> None:
        """Run workers until stop_file appears."""
        self.recover_stale()
        daemon_cfg = self.cfg.get("daemon", {})
        n_sim = int(daemon_cfg.get("sim_concurrency", 1))
        pools = [("sim", n_sim), ("llm", 1), ("misc", 1)]
        for pool, n in pools:
            for i in range(n):
                threading.Thread(target=self._worker, args=(pool, pool + "-" + str(i)), daemon=True).start()
        while not self.stop_file.exists():
            try:
                from wqb_harness.core.ops import write_heartbeat
                write_heartbeat(self.storage)
                self.tick()
            except Exception as exc:
                logger.warning("[daemon] planner tick failed: %s", exc)
            time.sleep(self.planner_interval_s)
        logger.info("[daemon] stop file detected, exiting")

    def tick(self) -> None:
        """Planner hook; overridden in the daemon entrypoint."""
        return None
