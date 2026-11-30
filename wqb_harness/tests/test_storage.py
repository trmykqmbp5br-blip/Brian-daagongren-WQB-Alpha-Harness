"""Unit tests for Task 2: SQLite StorageManager, MD5 dedup, and 90-day field tiers."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from wqb_harness.core.models import AlphaCandidate, SimResult, SimSettings
from wqb_harness.core.storage import (
    DuplicateBatchError,
    StorageManager,
    compute_alpha_md5,
)


def _settings(**overrides) -> SimSettings:
    base = dict(
        region="USA",
        universe="TOP3000",
        delay=1,
        neutralization="SUBINDUSTRY",
        decay=6,
        truncation=0.08,
        max_trade="OFF",
    )
    base.update(overrides)
    return SimSettings(**base)


def test_compute_alpha_md5_whitespace_invariant_and_param_sensitive() -> None:
    s1 = _settings(decay=6)
    s2 = _settings(decay=12)

    h1 = compute_alpha_md5("rank(ts_delta(close, 5))", s1)
    h2 = compute_alpha_md5("  rank( \n ts_delta( close ,  5 ) ) \t ", s1)
    h3 = compute_alpha_md5("rank(ts_delta(close, 5))", s2)

    assert h1 == h2
    assert h1 != h3


def test_filter_batch_duplicates_allows_up_to_2_and_raises_over_2(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "test_state.db")
    s = _settings()

    # Seed 3 historical records
    for idx, expr in enumerate(["rank(a)", "rank(b)", "rank(c)"], start=1):
        storage.record_sim_result(
            SimResult(alpha_id=f"H000{idx}", expression=expr, settings=s, sharpe=1.1 + idx * 0.1)
        )

    # Batch with exactly 2 duplicates -> allowed (returns 2 fresh, 2 duplicates)
    batch_ok = [
        AlphaCandidate(expression="rank( a )", settings=s),
        AlphaCandidate(expression="rank(b)", settings=s),
        AlphaCandidate(expression="rank(d)", settings=s),
        AlphaCandidate(expression="rank(e)", settings=s),
    ]
    fresh, dups = storage.filter_batch_duplicates(batch_ok)
    assert len(fresh) == 2
    assert len(dups) == 2
    assert [c.expression for c in fresh] == ["rank(d)", "rank(e)"]

    # Batch with 3 duplicates -> raises DuplicateBatchError with Sharpe info
    batch_bad = [
        AlphaCandidate(expression="rank(a)", settings=s),
        AlphaCandidate(expression="rank(b)", settings=s),
        AlphaCandidate(expression="rank(c)", settings=s),
        AlphaCandidate(expression="rank(f)", settings=s),
    ]
    with pytest.raises(DuplicateBatchError) as exc_info:
        storage.filter_batch_duplicates(batch_bad)

    assert len(exc_info.value.duplicates) == 3
    assert "rank(a)" in str(exc_info.value)
    assert "1.2" in str(exc_info.value)


def test_90_day_submitted_field_tiers_and_check_allowed(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "test_state.db")
    now = datetime(2026, 11, 30, 12, 0, 0, tzinfo=timezone.utc)

    day_89 = (now - timedelta(days=89)).isoformat()
    day_91 = (now - timedelta(days=91)).isoformat()
    day_120 = (now - timedelta(days=120)).isoformat()
    day_150 = (now - timedelta(days=150)).isoformat()

    # Submitted 89 days ago -> banned_90d
    storage.record_submitted_field_usage(
        region="USA", field_ids=["f_recent"], alpha_id="A1", submitted_at=day_89
    )
    # Submitted 91 days ago -> downgraded to seen_fields (count=1)
    storage.record_submitted_field_usage(
        region="USA", field_ids=["f_old_once"], alpha_id="A2", submitted_at=day_91
    )
    # Submitted 3 times (> 90 days ago) -> heavy_fields (count=3)
    storage.record_submitted_field_usage(
        region="USA", field_ids=["f_heavy"], alpha_id="A3", submitted_at=day_91
    )
    storage.record_submitted_field_usage(
        region="USA", field_ids=["f_heavy"], alpha_id="A4", submitted_at=day_120
    )
    storage.record_submitted_field_usage(
        region="USA", field_ids=["f_heavy"], alpha_id="A5", submitted_at=day_150
    )

    tiers = storage.get_submitted_field_tiers("USA", now=now)
    assert "f_recent" in tiers["banned_90d"]
    assert "f_recent" not in tiers["seen_fields"]

    assert "f_old_once" not in tiers["banned_90d"]
    assert tiers["seen_fields"]["f_old_once"] == 1

    assert tiers["heavy_fields"]["f_heavy"] == 3

    # check_fields_allowed blocks f_recent, allows f_old_once with uses_seen_field=True
    res_blocked = storage.check_fields_allowed(["f_recent", "f_brand_new"], "USA", now=now)
    assert res_blocked["allowed"] is False
    assert res_blocked["banned_fields"] == ["f_recent"]

    res_seen = storage.check_fields_allowed(["f_old_once", "f_brand_new"], "USA", now=now)
    assert res_seen["allowed"] is True
    assert res_seen["uses_seen_field"] is True
    assert res_seen["seen_fields"] == {"f_old_once": 1}

    res_fresh = storage.check_fields_allowed(["f_brand_new"], "USA", now=now)
    assert res_fresh["allowed"] is True
    assert res_fresh["uses_seen_field"] is False


def test_wal_mode_os_pnl_and_seed_signals(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "test_state.db")

    with storage._connect() as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    assert mode.lower() == "wal"

    storage.upsert_os_alpha_pnl(
        alpha_id="OS001",
        region="USA",
        universe="TOP3000",
        delay=1,
        expression="rank(close)",
        submitted_at="2026-01-10T00:00:00Z",
        pnl_series={"2025-01-02": 100.0, "2025-01-03": 115.0},
    )
    pnls = storage.get_os_pnls("USA", delay=1)
    assert pnls == {"OS001": {"2025-01-02": 100.0, "2025-01-03": 115.0}}

    seed_id = storage.insert_seed_signal(
        region="USA",
        delay=1,
        universe="TOP3000",
        category="fundamental",
        dataset_id="fnd6",
        expression="rank(ebitda / assets)",
        hypothesis="Operating return on assets predicts future returns",
        fields=["ebitda", "assets"],
    )
    assert seed_id >= 1


def test_idempotent_phase2_migration_preserves_os_pnl_and_supports_helpers(tmp_path: Path) -> None:
    import sqlite3

    db_path = tmp_path / "legacy_phase1.db"
    # Simulate a Phase 1 database without tier / review_json / rank_sign_ratio columns
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(
            """
            CREATE TABLE alphas_record (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                md5_hash TEXT NOT NULL UNIQUE,
                alpha_id TEXT,
                expression TEXT NOT NULL,
                canonical_expression TEXT NOT NULL,
                region TEXT NOT NULL,
                universe TEXT NOT NULL,
                delay INTEGER NOT NULL,
                neutralization TEXT NOT NULL,
                decay INTEGER NOT NULL,
                truncation REAL NOT NULL,
                max_trade TEXT NOT NULL DEFAULT 'OFF',
                dataset_id TEXT,
                seed_id INTEGER,
                parent_alpha_id TEXT,
                sharpe REAL,
                fitness REAL,
                turnover REAL,
                margin REAL,
                long_count INTEGER,
                short_count INTEGER,
                fail_ra_count INTEGER DEFAULT 0,
                self_corr REAL,
                prod_corr REAL,
                status TEXT NOT NULL DEFAULT 'SIMULATED',
                checks_json TEXT,
                yearly_stats_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE os_alphas_pnl (
                alpha_id TEXT PRIMARY KEY,
                region TEXT NOT NULL,
                universe TEXT NOT NULL,
                delay INTEGER NOT NULL,
                expression TEXT NOT NULL,
                submitted_at TEXT NOT NULL,
                pnl_json TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO os_alphas_pnl VALUES (
                'OS_KEEP', 'USA', 'TOP3000', 1, 'rank(close)', '2026-01-01', '{"2025-01-02": 10.0}', CURRENT_TIMESTAMP
            );
            """
        )

    # Opening StorageManager twice must migrate idempotently without losing OS PnL rows
    storage = StorageManager(db_path=db_path)
    storage2 = StorageManager(db_path=db_path)

    with storage2._connect() as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(alphas_record)").fetchall()}
    assert {"tier", "review_json", "rank_sign_ratio"}.issubset(cols)
    assert storage2.get_os_pnls("USA") == {"OS_KEEP": {"2025-01-02": 10.0}}

    # Verify new Phase 2 helpers
    sid = storage.insert_seed_signal(
        region="USA", delay=1, universe="TOP3000", category="fnd",
        dataset_id="fundamental6", expression="rank(assets)", hypothesis="h", fields=["assets"],
    )
    pending = storage.fetch_pending_seeds(region="USA", delay=1, universe="TOP3000", dataset_id="fundamental6")
    assert len(pending) == 1 and pending[0]["id"] == sid
    storage.mark_seed_explored(sid, best_sharpe=1.42, status="ACTIVE")
    assert storage.fetch_pending_seeds(region="USA", dataset_id="fundamental6") == []

    s = _settings()
    storage.record_sim_result(
        SimResult(alpha_id="T1A", expression="rank(assets)", settings=s, sharpe=1.5, fitness=1.0, margin_bps=15.0),
        dataset_id="fundamental6",
        tier=1,
    )
    rows = storage.fetch_alphas_by_tier(region="USA", dataset_id="fundamental6", tier=1, min_sharpe=1.0)
    assert len(rows) == 1 and rows[0]["alpha_id"] == "T1A"

    storage.update_alpha_audit_result(alpha_id="T1A", status="BLUE", rank_sign_ratio=0.82, review_json='{"verdict":"RECOMMEND"}')
    updated = storage.fetch_alphas_by_tier(region="USA", dataset_id="fundamental6", statuses=["BLUE"])
    assert len(updated) == 1 and updated[0]["rank_sign_ratio"] == pytest.approx(0.82)

