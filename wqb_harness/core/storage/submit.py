"""A1: daily submission-slot ledger mixin.

Platform rule (KB 44695807123991): the account gets 4 REGULAR + 1 SUPER Alpha
submissions per US-Eastern day. The allowance is ACCOUNT-WIDE, not per region - a
GP over DEU and a GP over USA compete for the same 4 slots. The earlier
per-region ``WHERE region = ?`` filter made a multi-region account believe it had
4 slots per region, which is how a day silently burned 8 submissions.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

_SLOT_KINDS = {"REGULAR", "SUPER"}
_SLOT_OUTCOMES = {"SUBMITTED", "AMBIGUOUS", "FAILED"}
# Only these outcomes consume the platform allowance. FAILED means the POST came
# back with a definitive rejection, so nothing was spent.
_CONSUMING_OUTCOMES = ("SUBMITTED", "AMBIGUOUS")


def _quota_day(cfg: dict[str, Any] | None = None) -> str:
    """Current quota date under the configured reset timezone.

    BUGFIX: this used to be plain UTC. The class docstring already said the ledger is
    keyed by the "US-Eastern day", and `QuotaGuard.today()` (which `plan_slots` reads
    the ledger with) uses settings -> quota.reset_timezone. Between 00:00 and ~13:00
    Beijing time those disagree by a full day, so a submission recorded here was never
    counted by the slot planner: measured as `used == 0` immediately after a write.
    Falls back to UTC only when the quota config cannot be resolved.
    """
    try:
        from wqb_harness.core.config import load_settings

        cfg = cfg if isinstance(cfg, dict) and cfg else load_settings()
        q = cfg.get("quota") or {}
        tz_name = str(q.get("reset_timezone") or "America/New_York")
        offset = int(q.get("reset_offset_hours", 0) or 0)
        try:
            from zoneinfo import ZoneInfo

            tz = ZoneInfo(tz_name)
        except Exception:  # noqa: BLE001 - bad tz name must not drop the write
            return datetime.now(timezone.utc).strftime("%Y-%m-%d")
        shifted = datetime.now(timezone.utc).astimezone(tz)
        if offset:
            shifted = shifted + timedelta(hours=offset)
        return shifted.strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class SubmitLedgerMixin:
    """A1: daily submission-slot ledger (account-wide, US-Eastern day)."""

    def record_submission(
        self,
        *,
        alpha_id: str,
        region: str,
        slot_kind: str = "REGULAR",
        outcome: str = "SUBMITTED",
        quota_date: str | None = None,
        http_status: int | None = None,
        notes: str | None = None,
    ) -> int:
        """Upsert one submission event for (quota_date, alpha_id, slot_kind).

        ``outcome`` is one of ``SUBMITTED`` / ``AMBIGUOUS`` / ``FAILED``. AMBIGUOUS
        events still consume a slot: the platform may already have accepted the POST,
        so treating a timeout as a free retry is how slots get double-spent (A5).

        The row is keyed by (quota_date, alpha_id, slot_kind), so a same-day retry of
        an alpha that first recorded FAILED OVERWRITES that row instead of tripping
        the unique index. The old bare INSERT raised IntegrityError there and the
        caller swallowed it, which silently dropped the successful submission (P0-1).
        """
        norm_kind = str(slot_kind or "REGULAR").strip().upper()
        if norm_kind not in _SLOT_KINDS:
            norm_kind = "REGULAR"
        norm_outcome = str(outcome or "SUBMITTED").strip().upper()
        if norm_outcome not in _SLOT_OUTCOMES:
            norm_outcome = "SUBMITTED"
        day = str(quota_date or _quota_day(getattr(self, "cfg", None)))
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO submit_ledger "
                "(quota_date, alpha_id, region, slot_kind, outcome, http_status, notes) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(quota_date, alpha_id, slot_kind) DO UPDATE SET "
                "region = excluded.region, "
                "outcome = excluded.outcome, "
                "http_status = excluded.http_status, "
                "notes = excluded.notes, "
                "created_at = CURRENT_TIMESTAMP",
                (
                    day,
                    str(alpha_id),
                    str(region or "").upper(),
                    norm_kind,
                    norm_outcome,
                    int(http_status) if http_status is not None else None,
                    (notes or "")[:500] or None,
                ),
            )
            row = conn.execute(
                "SELECT id FROM submit_ledger WHERE quota_date = ? AND alpha_id = ? AND slot_kind = ?",
                (day, str(alpha_id), norm_kind),
            ).fetchone()
            if row is not None:
                return int(row[0] or 0)
            return int(cur.lastrowid or 0)

    def submission_slots_used(
        self,
        *,
        region: str | None = None,
        quota_date: str | None = None,
        slot_kind: str = "REGULAR",
    ) -> int:
        """Count slots already consumed today, INCLUDING ambiguous (possibly-accepted) ones.

        ``region=None`` (the default) counts the WHOLE ACCOUNT, which is what the
        platform actually enforces. Pass an explicit region only for reporting.
        """
        day = str(quota_date or _quota_day(getattr(self, "cfg", None)))
        clauses = ["quota_date = ?", "slot_kind = ?"]
        params: list[Any] = [day, str(slot_kind or "REGULAR").upper()]
        reg = str(region or "").strip().upper()
        if reg:
            clauses.append("region = ?")
            params.append(reg)
        placeholders = ", ".join("?" for _ in _CONSUMING_OUTCOMES)
        clauses.append(f"outcome IN ({placeholders})")
        params.extend(_CONSUMING_OUTCOMES)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM submit_ledger WHERE " + " AND ".join(clauses),
                tuple(params),
            ).fetchone()
        return int(row[0] or 0) if row else 0

    def submit_ledger_rows(
        self,
        *,
        region: str | None = None,
        quota_date: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Read recent ledger rows (newest first) for reporting / debugging."""
        clauses: list[str] = []
        params: list[Any] = []
        if region:
            clauses.append("region = ?")
            params.append(str(region).upper())
        if quota_date:
            qd = str(quota_date)
            if len(qd) == 7:  # YYYY-MM -> month prefix (ledger stores YYYY-MM-DD)
                clauses.append("quota_date LIKE ?")
                params.append(qd + "%")
            else:
                clauses.append("quota_date = ?")
                params.append(qd)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(int(limit))
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT quota_date, alpha_id, region, slot_kind, outcome, http_status, notes, created_at "
                "FROM submit_ledger" + where + " ORDER BY id DESC LIMIT ?",
                tuple(params),
            ).fetchall()
        return [dict(r) for r in rows]
