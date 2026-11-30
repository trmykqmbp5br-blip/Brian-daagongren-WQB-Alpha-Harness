"""Unit tests for T00 online SQLite backup and pre-migration integration."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from wqb_harness.core.backup import backup_sqlite
from wqb_harness.core.storage import StorageManager


def _make_db(db_path: Path, rows: int = 3) -> None:
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
        conn.executemany(
            "INSERT INTO items (name) VALUES (?)",
            [("item-%d" % i,) for i in range(rows)],
        )


def test_backup_creates_valid_copy(tmp_path: Path) -> None:
    db = tmp_path / "sample.db"
    _make_db(db, rows=5)
    backup_dir = tmp_path / "backups"

    result = backup_sqlite(db, backup_dir, tag="unit")

    assert result is not None
    assert result.is_file()
    assert result.parent == backup_dir
    assert result.stem.startswith("sample_")
    assert result.name.endswith("_unit.db")
    with sqlite3.connect(str(result)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 5


def test_backup_missing_source_returns_none(tmp_path: Path) -> None:
    assert backup_sqlite(tmp_path / "missing.db", tmp_path / "backups") is None
    assert not (tmp_path / "backups").exists()


def test_backup_retention_keeps_only_newest_14(tmp_path: Path) -> None:
    import os

    db = tmp_path / "retention.db"
    _make_db(db)
    backup_dir = tmp_path / "backups"
    created: list[Path] = []
    for idx in range(16):
        result = backup_sqlite(db, backup_dir)
        assert result is not None
        created.append(result)
        # Force strictly increasing mtimes so retention order is deterministic.
        forced = 1_700_000_000.0 + idx
        os.utime(result, (forced, forced))

    backups = list(backup_dir.glob("retention_*.db"))
    assert len(backups) == 14
    # The two oldest backups (by forced mtime) must have been removed.
    assert {p.stat().st_mtime for p in backups} == {
        1_700_000_000.0 + i for i in range(2, 16)
    }


def test_storage_backs_up_before_legacy_migration(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    # Phase 1-era DB without the migrated columns or new tables.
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
            INSERT INTO alphas_record (md5_hash, expression, canonical_expression, region,
                universe, delay, neutralization, decay, truncation)
            VALUES ('abc', 'rank(close)', 'rank(close)', 'USA', 'TOP3000', 1,
                'SUBINDUSTRY', 6, 0.08);
            """
        )

    storage = StorageManager(db_path=db_path)

    backups = list((tmp_path / "backups").glob("legacy_*pre_migration.db"))
    assert len(backups) == 1
    with sqlite3.connect(str(backups[0])) as conn:
        assert conn.execute("SELECT COUNT(*) FROM alphas_record").fetchone()[0] == 1
        cols = {r[1] for r in conn.execute("PRAGMA table_info(alphas_record)")}
        assert "tier" not in cols
    # The live DB was migrated after the backup was taken.
    with storage._connect() as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(alphas_record)")}
    assert "tier" in cols


def test_storage_no_backup_when_schema_current(tmp_path: Path) -> None:
    db_path = tmp_path / "current.db"
    StorageManager(db_path=db_path)  # create a current-schema DB
    assert not (tmp_path / "backups").exists()
    StorageManager(db_path=db_path)  # reopening must not back up again
    assert not (tmp_path / "backups").exists()
