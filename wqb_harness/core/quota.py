"""T10: daily simulation quota ledger with atomic reserve/commit/release."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)


class QuotaGuard:
    def __init__(self, storage: Any, cfg: dict[str, Any], *, now_fn: Callable[[], datetime] | None = None) -> None:
        self.storage = storage
        self.cfg = cfg
        quota_cfg = cfg.get("quota", {})
        self.limit = int(quota_cfg.get("daily_sim_limit", 0))
        self.reserve_ratio = float(quota_cfg.get("reserve_ratio_for_audit", 0.15))
        self._tz_name = str(quota_cfg.get("reset_timezone", "UTC"))
        self._reset_offset_hours = float(quota_cfg.get("reset_offset_hours", 0.0))
        self._now = now_fn or (lambda: datetime.now(timezone.utc))

    def today(self) -> str:
        try:
            tz = ZoneInfo(self._tz_name)
        except Exception:
            tz = timezone.utc
        now = self._now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        shifted = now.astimezone(tz) + timedelta(hours=self._reset_offset_hours)
        return shifted.strftime("%Y-%m-%d")

    def _row(self, conn: Any, date: str) -> Any:
        row = conn.execute("SELECT * FROM quota_ledger WHERE quota_date = ?", (date,)).fetchone()
        if row is None:
            conn.execute("INSERT INTO quota_ledger (quota_date) VALUES (?)", (date,))
            row = conn.execute("SELECT * FROM quota_ledger WHERE quota_date = ?", (date,)).fetchone()
        return row

    def try_reserve(self, n: int = 4, *, kind: str = "audit") -> bool:
        """Atomically reserve n sims if spent+reserved+n <= effective limit."""
        date = self.today()
        with self.storage._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = self._row(conn, date)
            spent = int(row["sims_spent"])
            reserved = int(row["sims_reserved"])
            exhausted = bool(row["exhausted"])
            cap = self.limit if kind in {"audit", "optimize"} else int(self.limit * (1.0 - self.reserve_ratio))
            if exhausted or self.limit <= 0 or spent + reserved + n > cap:
                return False
            conn.execute(
                "UPDATE quota_ledger SET sims_reserved = sims_reserved + ? WHERE quota_date = ?",
                (n, date),
            )
            return True

    def commit(self, n: int = 4) -> None:
        date = self.today()
        with self.storage._connect() as conn:
            conn.execute(
                "UPDATE quota_ledger SET sims_reserved = MAX(0, sims_reserved - ?), "
                "sims_spent = sims_spent + ? WHERE quota_date = ?",
                (n, n, date),
            )

    def release(self, n: int = 4) -> None:
        date = self.today()
        with self.storage._connect() as conn:
            conn.execute(
                "UPDATE quota_ledger SET sims_reserved = MAX(0, sims_reserved - ?) WHERE quota_date = ?",
                (n, date),
            )

    def mark_exhausted(self, reason: str) -> None:
        date = self.today()
        with self.storage._connect() as conn:
            self._row(conn, date)
            conn.execute(
                "UPDATE quota_ledger SET exhausted = 1, exhausted_reason = ? WHERE quota_date = ?",
                (reason[:200], date),
            )

    def exhausted_today(self) -> bool:
        with self.storage._connect() as conn:
            row = conn.execute(
                "SELECT exhausted FROM quota_ledger WHERE quota_date = ?", (self.today(),)
            ).fetchone()
        return bool(row and row["exhausted"])

    def remaining_today(self) -> int:
        with self.storage._connect() as conn:
            row = conn.execute(
                "SELECT sims_spent, sims_reserved FROM quota_ledger WHERE quota_date = ?", (self.today(),)
            ).fetchone()
        if not row:
            return max(0, self.limit)
        return max(0, self.limit - int(row["sims_spent"]) - int(row["sims_reserved"]))

    def reconcile_official_spent(self, official_counts: dict[str, int]) -> dict[str, Any]:
        """Reconcile today's local quota_ledger against platform /users/self/activities/simulations."""
        date = self.today()
        official_used = max(0, int((official_counts or {}).get(date, 0)))
        with self.storage._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = self._row(conn, date)
            local_before = int(row["sims_spent"])
            reserved = int(row["sims_reserved"])
            reconciled = max(local_before, official_used)
            exhausted = 1 if (bool(row["exhausted"]) or (self.limit > 0 and reconciled >= self.limit)) else 0
            reason = row["exhausted_reason"] or ("platform_activity_reconciled" if exhausted else None)
            conn.execute(
                "UPDATE quota_ledger SET sims_spent = ?, exhausted = ?, exhausted_reason = ?, "
                "updated_at = CURRENT_TIMESTAMP WHERE quota_date = ?",
                (reconciled, exhausted, reason, date),
            )
        return {
            "quota_date": date,
            "local_before": local_before,
            "official_used": official_used,
            "sims_spent": reconciled,
            "sims_reserved": reserved,
            "remaining": max(0, self.limit - reconciled - reserved),
            "exhausted": bool(exhausted),
        }
