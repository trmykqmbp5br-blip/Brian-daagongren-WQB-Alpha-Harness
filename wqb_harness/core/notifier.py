"""T13: notifications stored in DB with optional webhook (no network in tests)."""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)


class Notifier:
    def __init__(self, storage: Any, cfg: dict[str, Any], *, http_post: Any | None = None) -> None:
        self.storage = storage
        self.cfg = cfg
        self._http_post = http_post
        self._last_sent: dict[str, float] = {}

    def notify(
        self,
        event: str,
        title: str,
        body: str,
        *,
        level: str = "info",
        dedup_window_s: int = 3600,
    ) -> int | None:
        now = time.time()
        last = self._last_sent.get(event, 0.0)
        if now - last < dedup_window_s:
            return None
        with self.storage._connect() as conn:
            cur = conn.execute(
                "INSERT INTO notifications (event, level, title, body) VALUES (?, ?, ?, ?)",
                (event, level, title, body),
            )
            nid = int(cur.lastrowid)
        self._last_sent[event] = now
        webhook = os.environ.get("WQB_NOTIFY_WEBHOOK", "").strip()
        if webhook and self._http_post is not None:
            fmt = str(self.cfg.get("notify", {}).get("webhook_format", "wecom"))
            payload = (
                {"msgtype": "text", "text": {"content": title + "\n" + body}}
                if fmt == "wecom"
                else {"msgtype": "text", "text": {"content": title + "\n" + body}}
            )
            try:
                self._http_post(webhook, json.dumps(payload, ensure_ascii=False), timeout=10)
            except Exception as exc:
                logger.warning("Notification webhook failed: %s", exc)
        return nid

    def unread_count(self) -> int:
        with self.storage._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM notifications WHERE read_at IS NULL").fetchone()
        return int(row["n"]) if row else 0

    def list_notifications(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.storage._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]
