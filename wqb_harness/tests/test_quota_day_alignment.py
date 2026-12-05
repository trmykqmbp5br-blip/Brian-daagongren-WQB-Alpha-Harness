"""Regression: the submit ledger and the quota planner must agree on the day.

submit.py docstring promised a "US-Eastern day" ledger but wrote plain UTC, while
plan_slots reads it via QuotaGuard.today() (settings -> quota.reset_timezone).
Between 00:00 and ~13:00 Beijing those differ by a day, so a fresh submission was
counted as 0 used slots - measured directly: write then read gave used=0.
"""
from __future__ import annotations

from wqb_harness.core.config import load_settings
from wqb_harness.core.quota import QuotaGuard
from wqb_harness.core.storage import StorageManager


def test_written_submission_is_counted_by_the_quota_day(tmp_path):
    st = StorageManager(db_path=tmp_path / "s.db", config=load_settings())
    st.record_submission(alpha_id="A1", region="USA", slot_kind="REGULAR",
                         outcome="SUBMITTED")
    day = QuotaGuard(st, load_settings()).today()
    assert st.submission_slots_used(quota_date=day, slot_kind="REGULAR") == 1


def test_ledger_row_date_matches_quota_date(tmp_path):
    st = StorageManager(db_path=tmp_path / "s.db", config=load_settings())
    st.record_submission(alpha_id="A1", region="USA", slot_kind="REGULAR",
                         outcome="SUBMITTED")
    with st._connect() as conn:
        row = conn.execute("SELECT quota_date FROM submit_ledger").fetchone()
    assert row["quota_date"] == QuotaGuard(st, load_settings()).today()


def test_super_slot_counted_separately(tmp_path):
    st = StorageManager(db_path=tmp_path / "s.db", config=load_settings())
    st.record_submission(alpha_id="A1", region="USA", slot_kind="SUPER",
                         outcome="SUBMITTED")
    day = QuotaGuard(st, load_settings()).today()
    assert st.submission_slots_used(quota_date=day, slot_kind="SUPER") == 1
    assert st.submission_slots_used(quota_date=day, slot_kind="REGULAR") == 0