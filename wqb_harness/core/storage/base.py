"""T21: storage base - connection, schema init, migrations."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.backup import backup_sqlite

from .schema import _SCHEMA_SQL, _TABLE_NAMES, _COLUMN_MIGRATIONS


class _ClosingConnection(sqlite3.Connection):
    """Connection whose ``with`` block CLOSES it, not just commits.

    sqlite3.Connection.__exit__ commits but leaves the handle open. In WAL mode the
    committed rows therefore live in "<db>-wal" until a later close/checkpoint, so a
    plain file copy of the .db -- or another process opening the database -- can see
    an EMPTY table. Closing on exit makes every "with storage._connect()" block
    deterministic: the data is on disk when the block ends.
    """

    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()


class StorageMixinBase:
    """Low-level connection and schema management."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        config_path: str | Path | None = None,
        config: dict[str, Any] | None = None,
    ) -> None:
        self.db_path = Path(db_path) if db_path is not None else (DEFAULT_DATA_DIR / "wqb_state.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg = config if config is not None else load_settings(config_path)
        self._init_db()


    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self.db_path), timeout=30.0, factory=_ClosingConnection,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=30000;")
        return conn


    def _init_db(self) -> None:
        # T00: back up an existing database before any schema change.
        if self.db_path.is_file() and self._needs_migration():
            backup_sqlite(
                self.db_path,
                self.db_path.parent / "backups",
                tag="pre_migration",
            )
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)
            self._migrate_alphas_record(conn)


    def _needs_migration(self) -> bool:
        """Return True when the existing DB lacks tables/columns added by migrations."""
        with self._connect() as conn:
            existing_tables = {
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            expected_tables = set(_TABLE_NAMES)
            if not expected_tables.issubset(existing_tables):
                return True
            for table, migrations in _COLUMN_MIGRATIONS.items():
                existing_cols = {
                    row["name"]
                    for row in conn.execute(
                        "PRAGMA table_info(" + table + ")"
                    ).fetchall()
                }
                if any(col not in existing_cols for col, _ in migrations):
                    return True
        return False


    @staticmethod
    def _migrate_alphas_record(conn: sqlite3.Connection) -> None:
        """Idempotently add Phase 2+ columns without rebuilding any existing table."""
        # T12: legacy BLUE status is treated as APPROVED.
        conn.execute("UPDATE alphas_record SET status = 'APPROVED' WHERE status = 'BLUE'")
        for table, migrations in _COLUMN_MIGRATIONS.items():
            existing_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(" + table + ")").fetchall()
            }
            for col_name, ddl in migrations:
                if col_name not in existing_cols:
                    conn.execute(ddl)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_alphas_region_dataset_tier "
            "ON alphas_record(region, dataset_id, tier)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_alphas_score "
            "ON alphas_record(region, portfolio_score)"
        )

