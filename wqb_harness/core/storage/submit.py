"""A1: daily submission-slot ledger mixin."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

class SubmitLedgerMixin:
    """A1: daily submission-slot ledger.

    The platform allows 4 regular + 1 Super Alpha submissions per US-Eastern day and
    the quota resets with the same DST-aware boundary as the simulation ledger
    (KB 44695807123991 official announcement + 44557356963863 / 45026356255767).
    Without this ledger the harness cannot answer "how many slots are left today"
    and a re-run after an uncertain POST can silently burn a second slot.
    """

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
        """Insert one submission event; returns the ledger rowid.

        ``outcome`` is one of ``SUBMITTED`` / ``AMBIGUOUS`` / ``FAILED``. AMBIGUOUS
        events still consume a slot: the platform may already have accepted the POST,
        so treating a timeout as a free retry is how slots get double-spent (A5).
        """
        norm_kind = str(slot_kind or "REGULAR").strip().upper()
        if norm_kind not in {"REGULAR", "SUPER"}:
            norm_kind = "REGULAR"
        norm_outcome = str(outcome or "SUBMITTED").strip().upper()
        if norm_outcome not in {"SUBMITTED", "AMBIGUOUS", "FAILED"}:
            norm_outcome = "SUBMITTED"
        day = str(quota_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"))
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO submit_ledger "
                "(quota_date, alpha_id, region, slot_kind, outcome, http_status, notes) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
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
            return int(cur.lastrowid or 0)

    def submission_slots_used(
        self,
        *,
        region: str,
        quota_date: str | None = None,
        slot_kind: str = "REGULAR",
    ) -> int:
        """Count slots already consumed today, INCLUDING ambiguous (possibly-accepted) ones."""
        day = str(quota_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"))
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM submit_ledger "
                "WHERE quota_date = ? AND region = ? AND slot_kind = ? "
                "AND outcome IN ('SUBMITTED', 'AMBIGUOUS')",
                (day, str(region or "").upper(), str(slot_kind).upper()),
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
            clauses.append("quota_date = ?")
            params.append(str(quota_date))
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(int(limit))
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT quota_date, alpha_id, region, slot_kind, outcome, http_status, notes, created_at "
                "FROM submit_ledger" + where + " ORDER BY id DESC LIMIT ?",
                tuple(params),
            ).fetchall()
        return [dict(r) for r in rows]