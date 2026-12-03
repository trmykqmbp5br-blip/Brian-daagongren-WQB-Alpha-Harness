"""T10: daily simulation quota ledger with atomic reserve/commit/release."""
from __future__ import annotations

import json
import logging
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

# P0-3: on Windows the IANA database is NOT shipped with CPython - ``ZoneInfo("America/
# New_York")`` raises ZoneInfoNotFoundError unless the ``tzdata`` wheel is installed.
# The old ``except Exception: tz = timezone.utc`` swallowed that and silently computed
# the platform day in UTC, i.e. rolled the ledger over 5 hours early every day.
TZ_FALLBACK_WARNING = (
    "quota reset timezone %r is unavailable (install the 'tzdata' package!) - "
    "falling back to UTC. The daily quota/submission day WILL roll over at the wrong "
    "time; platform-day accounting is untrustworthy until this is fixed."
)


def _resolve_zone(name: str, *, context: str = "quota") -> Any:
    """Return the configured ZoneInfo, warning LOUDLY (once) when it is unavailable."""
    try:
        return ZoneInfo(name)
    except Exception:
        if not getattr(_resolve_zone, "_warned", False):
            logger.error("[%s] %s", context, TZ_FALLBACK_WARNING % (name,))
            _resolve_zone._warned = True  # type: ignore[attr-defined]
        return timezone.utc


def _first_header(norm: dict[str, Any], *names: str) -> Any:
    """Return the first present, non-empty header among ``names`` (already lower-cased)."""
    for name in names:
        raw = norm.get(name)
        if raw is not None and str(raw).strip() != "":
            return raw
    return None


def _normalize_headers(headers: Any) -> dict[str, Any]:
    if not headers:
        return {}
    try:
        items = headers.items()
    except AttributeError:
        return {}
    return {str(k).lower(): v for k, v in items}


def _server_remaining_from_headers(headers: Any) -> int | None:
    """Read the remaining simulation count from a POST /simulations response.

    Post 44644492783255: this number only rides the batch-submit POST response; later
    poll GETs never carry it, so it has to be captured at submit time. Both the bare
    (``ratelimit-*``) and the ``x-``-prefixed spellings are accepted, and a
    ``limit``/``used`` pair is accepted as a fallback.
    """
    norm = _normalize_headers(headers)
    raw = _first_header(
        norm,
        "ratelimit-remaining",
        "x-ratelimit-remaining",
        "x-rate-limit-remaining",
    )
    if raw is not None:
        try:
            return int(float(raw))
        except (TypeError, ValueError):
            pass
    used = _first_header(norm, "ratelimit-used", "x-ratelimit-used")
    limit = _first_header(norm, "ratelimit-limit", "x-ratelimit-limit")
    if used is not None and limit is not None:
        try:
            return max(0, int(float(limit)) - int(float(used)))
        except (TypeError, ValueError):
            return None
    return None


def _server_reset_seconds_from_headers(headers: Any) -> float | None:
    """Seconds until the platform rolls the quota window (for snapshot expiry).

    Only the ``*-ratelimit-reset`` family is used: on a batch POST, ``retry-after`` is
    the poll hint ("GET again in N seconds"), not the quota window, and treating it as
    an expiry would throw the authoritative number away almost immediately.
    """
    norm = _normalize_headers(headers)
    raw = _first_header(
        norm,
        "x-ratelimit-reset",
        "ratelimit-reset",
        "x-rate-limit-reset",
    )
    if raw is None:
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value > 1e9:
        # Some deployments return an absolute Unix-epoch reset instant instead of a
        # relative delta. Treating 1.7e9 as "seconds from now" would push the snapshot
        # decades into the future and make a stale count look authoritative forever.
        return max(0.0, value - time.time())
    return max(0.0, value)




class QuotaGuard:
    def __init__(self, storage: Any, cfg: dict[str, Any], *, now_fn: Callable[[], datetime] | None = None) -> None:
        self.storage = storage
        self.cfg = cfg
        quota_cfg = cfg.get("quota", {})
        self.limit = int(quota_cfg.get("daily_sim_limit", 0))
        self.reserve_ratio = float(quota_cfg.get("reserve_ratio_for_audit", 0.15))
        # BUG-06: the platform day boundary is US-Eastern midnight, i.e. 13:00 Beijing
        # in winter (EST/UTC-5) but 12:00 Beijing in summer (EDT/UTC-4). The old
        # "Asia/Shanghai + (-12h)" shortcut hard-coded the ED T offset, so every
        # winter day between 12:00 and 13:00 Beijing rolled over an hour too early.
        # Anchoring on the real IANA zone follows the DST switch automatically.
        self._tz_name = str(quota_cfg.get("reset_timezone", "America/New_York"))
        self._reset_offset_hours = float(quota_cfg.get("reset_offset_hours", 0.0))
        self._now = now_fn or (lambda: datetime.now(timezone.utc))
        # Fail LOUD at construction: a UTC fallback here is invisible until the ledger
        # is five hours out of phase, which is far too late to notice.
        self._tz = _resolve_zone(self._tz_name, context="QuotaGuard")

    # ------------------------------------------------------------------
    # Platform-reported usage day (KB 43058251853847 / MY27687)
    # ------------------------------------------------------------------
    def resolve_quota_date(self, official_counts: dict[str, int] | None) -> str:
        """Return the usage day the PLATFORM itself reports, else the tz-clock estimate.

        The community consensus (Post 43058251853847 comments) is that the day boundary is
        US-Eastern midnight and that any hard-coded UTC offset drifts by an hour across the
        DST switch. ``activities/simulations`` returns one bucket per day, so the newest
        bucket IS the current usage day as the platform counts it, with no timezone
        assumption at all.

        A bucket more than one day away from the local-clock estimate is treated as stale
        or garbage and ignored (fall back to the timezone clock), so a lagging endpoint can
        never silently roll the ledger onto a wrong day.
        """
        tz_date = self.today()
        if not official_counts:
            return tz_date
        candidates: list[str] = []
        for raw in official_counts:
            text = str(raw)[:10]
            try:
                date.fromisoformat(text)
            except ValueError:
                continue
            candidates.append(text)
        if not candidates:
            return tz_date
        platform_date = max(candidates)
        try:
            drift_days = abs((date.fromisoformat(platform_date) - date.fromisoformat(tz_date)).days)
        except ValueError:  # pragma: no cover - defensive
            return tz_date
        if drift_days > 1:
            logger.warning(
                "activities/simulations reports usage day %s but the local clock says %s; "
                "ignoring the platform bucket (stale endpoint or wrong timezone config)",
                platform_date,
                tz_date,
            )
            return tz_date
        if platform_date != tz_date:
            logger.info(
                "Using platform-reported usage day %s (local clock estimate was %s)",
                platform_date,
                tz_date,
            )
        return platform_date

    # ------------------------------------------------------------------
    # Server-side remaining quota (KB 44644492783255)
    # ------------------------------------------------------------------
    def record_server_quota(
        self,
        headers: dict[str, Any] | None,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Persist the quota snapshot carried by a POST /simulations response.

        Post 44644492783255: the remaining count only rides the batch-submit POST
        response headers - later poll GETs never carry it - so it must be captured
        immediately or it is lost. ``x-ratelimit-reset`` (or, absent that, the next
        quota-day boundary) bounds the snapshot so a stale number can never throttle a
        new day.
        """
        remaining = _server_remaining_from_headers(headers)
        if remaining is None:
            return None
        moment = now or self._now()
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        reset_s = _server_reset_seconds_from_headers(headers)
        if reset_s is not None:
            reset_at = moment + timedelta(seconds=reset_s)
        else:
            # No reset header: fall back to the next quota-window boundary so the
            # snapshot can never leak into the following day.
            reset_at = self._next_window_boundary(moment)
        snapshot = {
            "quota_date": self.today(),
            "remaining": int(remaining),
            "captured_at": moment.isoformat(),
            "reset_at": reset_at.isoformat() if reset_at else None,
        }
        self._write_daemon_state("quota_server_snapshot", json.dumps(snapshot, ensure_ascii=False))
        return snapshot

    def server_remaining(self, *, now: datetime | None = None) -> int | None:
        """Return the last server-reported remaining count, or None when missing/expired."""
        raw = self._read_daemon_state("quota_server_snapshot")
        if not raw:
            return None
        try:
            snapshot = json.loads(raw)
        except (TypeError, ValueError):
            return None
        if not isinstance(snapshot, dict):
            return None
        if str(snapshot.get("quota_date") or "") != self.today():
            return None
        moment = now or self._now()
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        reset_raw = snapshot.get("reset_at")
        if reset_raw:
            try:
                reset_at = datetime.fromisoformat(str(reset_raw))
            except ValueError:
                reset_at = None
            if reset_at is not None:
                if reset_at.tzinfo is None:
                    reset_at = reset_at.replace(tzinfo=timezone.utc)
                if moment >= reset_at:
                    # The window this snapshot described has already rolled over.
                    return None
        try:
            return max(0, int(snapshot.get("remaining")))
        except (TypeError, ValueError):
            return None

    def _next_window_boundary(self, moment: datetime) -> datetime | None:
        """Return the next quota-day boundary (midnight in the reset timezone)."""
        local = moment.astimezone(self._tz)
        nxt = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        if self._reset_offset_hours:
            nxt = nxt - timedelta(hours=self._reset_offset_hours)
        return nxt.astimezone(timezone.utc)

    def _read_daemon_state(self, key: str) -> str | None:
        try:
            with self.storage._connect() as conn:
                row = conn.execute("SELECT value FROM daemon_state WHERE key = ?", (key,)).fetchone()
        except Exception:  # pragma: no cover - storage without daemon_state
            return None
        return str(row["value"]) if row and row["value"] is not None else None

    def _write_daemon_state(self, key: str, value: str) -> None:
        try:
            with self.storage._connect() as conn:
                conn.execute(
                    "INSERT INTO daemon_state (key, value, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP",
                    (key, value),
                )
        except Exception as exc:  # pragma: no cover - storage without daemon_state
            logger.warning("Could not persist %s: %s", key, exc)

    def today(self) -> str:
        """Return the business quota date under the configured reset timezone.

        With ``reset_timezone: America/New_York`` and ``reset_offset_hours: 0`` the
        boundary is US-Eastern midnight (05:00 UTC in winter / 04:00 UTC in summer),
        which is 13:00 / 12:00 Beijing respectively and matches the date buckets the
        platform returns from ``activities/simulations`` (BUG-06).
        """
        now = self._now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        shifted = now.astimezone(self._tz)
        if self._reset_offset_hours:
            shifted = shifted + timedelta(hours=self._reset_offset_hours)
        return shifted.strftime("%Y-%m-%d")

    def _row(self, conn: Any, date: str) -> Any:
        row = conn.execute("SELECT * FROM quota_ledger WHERE quota_date = ?", (date,)).fetchone()
        if row is None:
            conn.execute("INSERT INTO quota_ledger (quota_date) VALUES (?)", (date,))
            row = conn.execute("SELECT * FROM quota_ledger WHERE quota_date = ?", (date,)).fetchone()
        return row

    def try_reserve(self, n: int = 2, *, kind: str = "audit") -> bool:
        """Atomically reserve n sims if spent+reserved+n <= effective limit.

        P1-5: the local ledger drifts (children of a cancelled multi-sim still count,
        the activity endpoint lags), so the authoritative header snapshot from the last
        POST is enforced too. When the platform says 3 sims remain, a 10-sim batch must
        not be reserved just because the local counter still looks healthy.
        """
        date = self.today()
        reserve = max(1, int(n))
        with self.storage._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = self._row(conn, date)
            spent = int(row["sims_spent"])
            reserved = int(row["sims_reserved"])
            exhausted = bool(row["exhausted"])
            cap = self.limit if kind in {"audit", "optimize"} else int(self.limit * (1.0 - self.reserve_ratio))
            server = self.server_remaining()
            if server is not None and server < reserve:
                logger.info(
                    "quota reserve refused: platform reports %d remaining, batch needs %d",
                    server,
                    reserve,
                )
                return False
            if exhausted or self.limit <= 0 or spent + reserved + reserve > cap:
                return False
            conn.execute(
                "UPDATE quota_ledger SET sims_reserved = sims_reserved + ? WHERE quota_date = ?",
                (reserve, date),
            )
            return True

    def commit(self, n: int = 2) -> None:
        date = self.today()
        amount = max(1, int(n))
        with self.storage._connect() as conn:
            conn.execute(
                "UPDATE quota_ledger SET sims_reserved = MAX(0, sims_reserved - ?), "
                "sims_spent = sims_spent + ? WHERE quota_date = ?",
                (amount, amount, date),
            )

    def release(self, n: int = 2) -> None:
        date = self.today()
        amount = max(1, int(n))
        with self.storage._connect() as conn:
            conn.execute(
                "UPDATE quota_ledger SET sims_reserved = MAX(0, sims_reserved - ?) WHERE quota_date = ?",
                (amount, date),
            )

    # ------------------------------------------------------------------
    # Account-wide 429 cooldown (KB 45148494497175)
    # ------------------------------------------------------------------
    _COOLDOWN_KEY = "account_429_cooldown"

    def account_cooldown_remaining(self, *, profile: str = "default") -> float:
        """Seconds the account must stay quiet, or 0 when not in a 429 cooldown.

        A 429 is a SHORT cooldown, not a spent daily quota. The KB is explicit that
        the two must not be conflated: the cooldown is driven by ``Retry-After``
        while the quota line is driven by the ``X-RateLimit`` headers. Keeping the
        deadline in ``daemon_state`` makes it shared by every worker process, so one
        worker hitting a 429 quiets all of them instead of each retrying blind.
        """
        try:
            raw = self._read_daemon_state(self._COOLDOWN_KEY)
        except Exception:
            return 0.0
        if not raw:
            return 0.0
        try:
            data = json.loads(raw) if isinstance(raw, str) else dict(raw)
        except Exception:
            return 0.0
        entry = (data or {}).get(str(profile)) or {}
        until = float(entry.get("until") or 0.0)
        return max(0.0, until - time.time())

    def start_account_cooldown(
        self,
        retry_after_s: float | None,
        *,
        profile: str = "default",
        reason: str = "http_429",
    ) -> float:
        """Open (or extend) the account cooldown; returns the applied seconds.

        Bounds follow the KB: ``max(60s, min(Retry-After, 3600s))`` - a floor so a
        header-less 429 still backs off meaningfully, and a ceiling so a bogus
        ``Retry-After`` cannot park the account for a day.
        """
        secs = float(retry_after_s or 0.0)
        applied = max(60.0, min(secs if secs > 0 else 60.0, 3600.0))
        until = time.time() + applied
        try:
            raw = self._read_daemon_state(self._COOLDOWN_KEY)
            data = json.loads(raw) if isinstance(raw, str) and raw else {}
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
        prev = float((data.get(str(profile)) or {}).get("until") or 0.0)
        until = max(until, prev)
        data[str(profile)] = {
            "until": until,
            "applied_s": applied,
            "reason": str(reason)[:120],
            "at": time.time(),
        }
        try:
            self._write_daemon_state(self._COOLDOWN_KEY, json.dumps(data))
        except Exception:
            logger.warning("[quota] could not persist the account 429 cooldown")
        logger.warning(
            "[quota] account-level 429 cooldown for %ss (profile=%s, reason=%s)",
            int(applied), profile, reason,
        )
        return applied

    def wait_for_account_cooldown(self, *, profile: str = "default", max_wait_s: float = 3600.0) -> float:
        """Block until the account cooldown clears. Returns the seconds actually slept."""
        waited = 0.0
        while True:
            left = self.account_cooldown_remaining(profile=profile)
            if left <= 0:
                return waited
            if waited + left > max_wait_s:
                return waited
            step = min(left, 5.0)
            time.sleep(step)
            waited += step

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
        """Remaining simulations, preferring the authoritative server-reported number.

        The local ledger can drift (multi-sim children count individually, and the
        activity endpoint lags), so a fresh header snapshot from the last batch POST
        wins whenever it is present and still inside the same quota window.
        """
        server = self.server_remaining()
        if server is not None:
            return max(0, int(server))
        with self.storage._connect() as conn:
            row = conn.execute(
                "SELECT sims_spent, sims_reserved FROM quota_ledger WHERE quota_date = ?", (self.today(),)
            ).fetchone()
        if not row:
            return max(0, self.limit)
        return max(0, self.limit - int(row["sims_spent"]) - int(row["sims_reserved"]))

    def reconcile_official_spent(self, official_counts: dict[str, int]) -> dict[str, Any]:
        """Reconcile the local quota_ledger against /users/self/activities/simulations.

        The usage day comes from the platform's own buckets (``resolve_quota_date``), so
        a DST shift or a lagging endpoint cannot move the reconciliation onto another day.
        """
        date = self.resolve_quota_date(official_counts)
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
