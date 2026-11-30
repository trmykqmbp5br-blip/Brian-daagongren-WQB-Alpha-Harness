"""Task 2: SQLite State Management, MD5 Deduplication, and 90-Day Submitted Field Defense."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from wqb_harness.core.backup import backup_sqlite
from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.models import AlphaCandidate, SimResult, SimSettings

_SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

-- 1. 全局回测记录与 MD5 防重表
CREATE TABLE IF NOT EXISTS alphas_record (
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
CREATE INDEX IF NOT EXISTS idx_alphas_region_status ON alphas_record(region, status);
CREATE INDEX IF NOT EXISTS idx_alphas_dataset ON alphas_record(dataset_id);

-- 2. 个人已提交 ACTIVE Alpha 及本地每日 PnL 缓存表（用于秒算 SelfCorr）
CREATE TABLE IF NOT EXISTS os_alphas_pnl (
    alpha_id TEXT PRIMARY KEY,
    region TEXT NOT NULL,
    universe TEXT NOT NULL,
    delay INTEGER NOT NULL,
    expression TEXT NOT NULL,
    submitted_at TEXT NOT NULL,
    pnl_json TEXT NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_os_region ON os_alphas_pnl(region, delay);

-- 3. 已提交字段历史使用表（用于 90 天硬禁与 none/seen/heavy 分层）
CREATE TABLE IF NOT EXISTS submitted_field_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    region TEXT NOT NULL,
    field_id TEXT NOT NULL,
    alpha_id TEXT NOT NULL,
    submitted_at TEXT NOT NULL,
    UNIQUE(region, field_id, alpha_id)
);
CREATE INDEX IF NOT EXISTS idx_sub_field_lookup ON submitted_field_usage(region, field_id, submitted_at);

-- 4. 阶段 0 离线主信号种子池（Seed Reservoir，供 Phase 2/3 使用）
CREATE TABLE IF NOT EXISTS seed_signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    region TEXT NOT NULL,
    delay INTEGER NOT NULL,
    universe TEXT NOT NULL,
    category TEXT NOT NULL,
    dataset_id TEXT NOT NULL,
    expression TEXT NOT NULL,
    hypothesis TEXT NOT NULL,
    economic_mechanism TEXT,
    negative_control TEXT,
    fields_json TEXT NOT NULL,
    times_explored INTEGER NOT NULL DEFAULT 0,
    best_sharpe REAL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_seed_queue ON seed_signals(region, delay, universe, status, times_explored);

-- 5. 症状驱动优化追踪表（记录母本 -> 处方 -> 子代 -> 指标差分）
CREATE TABLE IF NOT EXISTS optimization_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    region TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    dataset_id TEXT NOT NULL,
    parent_alpha_id TEXT NOT NULL,
    symptom_code TEXT NOT NULL,
    slot_index INTEGER NOT NULL,
    slot_type TEXT NOT NULL,
    prescription_id TEXT,
    tactic_signature TEXT NOT NULL,
    child_expression TEXT NOT NULL,
    child_alpha_id TEXT,
    parent_sharpe REAL,
    child_sharpe REAL,
    delta_sharpe REAL,
    parent_margin_bps REAL,
    child_margin_bps REAL,
    delta_margin_bps REAL,
    parent_fail_ra_count INTEGER,
    child_fail_ra_count INTEGER,
    ra_cleared INTEGER NOT NULL DEFAULT 0,
    parent_self_corr REAL,
    child_self_corr REAL,
    delta_gate_passed INTEGER NOT NULL DEFAULT 0,
    distilled INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_opt_parent ON optimization_runs(parent_alpha_id);
CREATE INDEX IF NOT EXISTS idx_opt_distill ON optimization_runs(delta_gate_passed, distilled);

-- 6. 证伪黑名单连败计数表（达到 blocker_fail_streak 自动写入 kb/blockers/）
CREATE TABLE IF NOT EXISTS blocker_streaks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    region TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    dataset_id TEXT NOT NULL,
    symptom_code TEXT NOT NULL,
    tactic_signature TEXT NOT NULL,
    fail_count INTEGER NOT NULL DEFAULT 0,
    distinct_parents_json TEXT NOT NULL DEFAULT '[]',
    last_evidence TEXT,
    promoted_to_blocker INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(region, category, dataset_id, symptom_code, tactic_signature)
);

-- 7. 官方数据字段本地轻量缓存表（替代外部屎山字段库，直连官方 /data-fields）
CREATE TABLE IF NOT EXISTS datafields_cache (
    region TEXT NOT NULL,
    delay INTEGER NOT NULL,
    universe TEXT NOT NULL,
    instrument_type TEXT NOT NULL DEFAULT 'EQUITY',
    dataset_id TEXT NOT NULL,
    field_id TEXT NOT NULL,
    field_type TEXT NOT NULL DEFAULT 'MATRIX',
    coverage REAL,
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    user_count INTEGER,
    alpha_count INTEGER,
    pyramid_multiplier REAL,
    raw_json TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (region, delay, universe, instrument_type, dataset_id, field_id)
);
CREATE INDEX IF NOT EXISTS idx_df_cache_scope
    ON datafields_cache(region, delay, universe, instrument_type, dataset_id);

-- 8. 在途 Multi-Simulation 持久化防丢单表（拿到 Location 立即落盘，中断重跑只 GET 不重投）
CREATE TABLE IF NOT EXISTS inflight_batches (
    batch_hash TEXT PRIMARY KEY,
    location_url TEXT NOT NULL,
    expressions_json TEXT NOT NULL,
    settings_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'IN_FLIGHT',
    children_json TEXT,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 9. 陌生数据字段 6 步探针画像表（供 field_prober.py 零 AI 体检落盘）
CREATE TABLE IF NOT EXISTS field_probe_profiles (
    region TEXT NOT NULL,
    delay INTEGER NOT NULL,
    universe TEXT NOT NULL,
    dataset_id TEXT NOT NULL,
    field_id TEXT NOT NULL,
    base_coverage REAL,
    nonzero_coverage REAL,
    update_frequency TEXT,
    bounds_gt1_ratio REAL,
    probe_details_json TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (region, delay, universe, dataset_id, field_id)
);

-- 10. T07: platform official check limits (name/limit observed in each backtest)
CREATE TABLE IF NOT EXISTS official_check_limits (
    region TEXT NOT NULL,
    delay INTEGER NOT NULL,
    universe TEXT NOT NULL,
    check_name TEXT NOT NULL,
    limit_value REAL NOT NULL,
    last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (region, delay, universe, check_name)
);

-- 11. T08: durable job queue and daemon state
CREATE TABLE IF NOT EXISTS job_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_type TEXT NOT NULL,
    pool TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 50,
    status TEXT NOT NULL DEFAULT 'PENDING',
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    not_before TIMESTAMP,
    dedup_key TEXT,
    worker_id TEXT,
    heartbeat_at TIMESTAMP,
    result_json TEXT,
    error TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP,
    finished_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_job_claim ON job_queue(pool, status, priority DESC, id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_job_dedup ON job_queue(dedup_key) 
    WHERE dedup_key IS NOT NULL AND status IN ('PENDING','RUNNING');
CREATE TABLE IF NOT EXISTS daemon_state (
    key TEXT PRIMARY KEY, value TEXT, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 12. T10: daily simulation quota ledger
CREATE TABLE IF NOT EXISTS quota_ledger (
    quota_date TEXT PRIMARY KEY,
    sims_reserved INTEGER NOT NULL DEFAULT 0,
    sims_spent INTEGER NOT NULL DEFAULT 0,
    exhausted INTEGER NOT NULL DEFAULT 0,
    exhausted_reason TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 13. T12: user review decisions
CREATE TABLE IF NOT EXISTS review_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alpha_id TEXT NOT NULL,
    decision TEXT NOT NULL,
    reason TEXT,
    decided_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 14. T13: notifications
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'info',
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    read_at TIMESTAMP
);
"""

# Tables whose absence in an existing DB counts as a schema migration (T00).
_TABLE_NAMES: tuple[str, ...] = (
    "alphas_record",
    "os_alphas_pnl",
    "submitted_field_usage",
    "seed_signals",
    "optimization_runs",
    "blocker_streaks",
    "datafields_cache",
    "inflight_batches",
    "field_probe_profiles",
    "official_check_limits",
    "job_queue",
    "daemon_state",
    "quota_ledger",
    "review_decisions",
    "notifications",
)

# Column migrations keyed by table: (column_name, idempotent ALTER statement).
_COLUMN_MIGRATIONS: dict[str, tuple[tuple[str, str], ...]] = {
    "alphas_record": (
        ("tier", "ALTER TABLE alphas_record ADD COLUMN tier INTEGER NOT NULL DEFAULT 0"),
        ("review_json", "ALTER TABLE alphas_record ADD COLUMN review_json TEXT"),
        ("rank_sign_ratio", "ALTER TABLE alphas_record ADD COLUMN rank_sign_ratio REAL"),
        ("parent_alpha_ids_json", "ALTER TABLE alphas_record ADD COLUMN parent_alpha_ids_json TEXT"),
        ("portfolio_delta_sharpe", "ALTER TABLE alphas_record ADD COLUMN portfolio_delta_sharpe REAL"),
        ("portfolio_score", "ALTER TABLE alphas_record ADD COLUMN portfolio_score REAL"),
        ("portfolio_max_corr", "ALTER TABLE alphas_record ADD COLUMN portfolio_max_corr REAL"),
        ("score_version", "ALTER TABLE alphas_record ADD COLUMN score_version TEXT"),
        ("scored_at", "ALTER TABLE alphas_record ADD COLUMN scored_at TIMESTAMP"),
        ("pnl_json", "ALTER TABLE alphas_record ADD COLUMN pnl_json TEXT"),
        ("template_id", "ALTER TABLE alphas_record ADD COLUMN template_id TEXT"),
        ("family_id", "ALTER TABLE alphas_record ADD COLUMN family_id TEXT"),
        ("dsr", "ALTER TABLE alphas_record ADD COLUMN dsr REAL"),
    ),
    "blocker_streaks": (
        (
            "distinct_parents_json",
            "ALTER TABLE blocker_streaks ADD COLUMN distinct_parents_json TEXT NOT NULL DEFAULT '[]'",
        ),
    ),
}


class DuplicateBatchError(ValueError):
    """Raised when a batch exceeds the configured maximum historical duplicate threshold."""

    def __init__(self, message: str, duplicates: list[dict[str, Any]]) -> None:
        super().__init__(message)
        self.duplicates = duplicates


def compute_alpha_md5(canonical_expr: str, settings: SimSettings) -> str:
    """Compute canonical MD5 fingerprint for an expression + core simulation settings."""
    payload = {
        "expression": re.sub(r"\s+", "", canonical_expr),
        "region": settings.region,
        "universe": settings.universe,
        "delay": settings.delay,
        "neutralization": settings.neutralization,
        "decay": settings.decay,
        "truncation": round(float(settings.truncation), 4),
        "maxTrade": settings.max_trade,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.md5(encoded).hexdigest()


def _parse_iso_datetime(value: str) -> datetime:
    """Parse ISO8601 date or datetime string into a timezone-aware UTC datetime."""
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _normalize_now(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


class StorageManager:
    """SQLite persistence layer for WQB Alpha Harness Workflow."""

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
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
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

    # ------------------------------------------------------------------
    # Table 1: alphas_record & MD5 Deduplication
    # ------------------------------------------------------------------

    def record_sim_result(
        self,
        result: SimResult,
        *,
        canonical_expression: str | None = None,
        dataset_id: str | None = None,
        seed_id: int | None = None,
        parent_alpha_id: str | None = None,
        fail_ra_count: int = 0,
        self_corr: float | None = None,
        prod_corr: float | None = None,
        status: str = "SIMULATED",
        tier: int = 0,
        review_json: str | None = None,
        rank_sign_ratio: float | None = None,
    ) -> str:
        """Insert or update a simulation record keyed by canonical MD5 hash."""
        canonical = canonical_expression or result.expression
        md5_hash = compute_alpha_md5(canonical, result.settings)
        checks_json = json.dumps(result.checks, ensure_ascii=False) if result.checks is not None else None
        yearly_json = (
            json.dumps(result.yearly_stats, ensure_ascii=False)
            if result.yearly_stats is not None
            else None
        )

        sql = """
        INSERT INTO alphas_record (
            md5_hash, alpha_id, expression, canonical_expression,
            region, universe, delay, neutralization, decay, truncation, max_trade,
            dataset_id, seed_id, parent_alpha_id,
            sharpe, fitness, turnover, margin, long_count, short_count,
            fail_ra_count, self_corr, prod_corr, status, checks_json, yearly_stats_json,
            tier, review_json, rank_sign_ratio, pnl_json, family_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(md5_hash) DO UPDATE SET
            alpha_id = COALESCE(excluded.alpha_id, alphas_record.alpha_id),
            sharpe = COALESCE(excluded.sharpe, alphas_record.sharpe),
            fitness = COALESCE(excluded.fitness, alphas_record.fitness),
            turnover = COALESCE(excluded.turnover, alphas_record.turnover),
            margin = COALESCE(excluded.margin, alphas_record.margin),
            long_count = COALESCE(excluded.long_count, alphas_record.long_count),
            short_count = COALESCE(excluded.short_count, alphas_record.short_count),
            fail_ra_count = excluded.fail_ra_count,
            self_corr = COALESCE(excluded.self_corr, alphas_record.self_corr),
            prod_corr = COALESCE(excluded.prod_corr, alphas_record.prod_corr),
            status = excluded.status,
            checks_json = COALESCE(excluded.checks_json, alphas_record.checks_json),
            yearly_stats_json = COALESCE(excluded.yearly_stats_json, alphas_record.yearly_stats_json),
            tier = excluded.tier,
            review_json = COALESCE(excluded.review_json, alphas_record.review_json),
            rank_sign_ratio = COALESCE(excluded.rank_sign_ratio, alphas_record.rank_sign_ratio),
            pnl_json = COALESCE(excluded.pnl_json, alphas_record.pnl_json)
        """
        params = (
            md5_hash,
            result.alpha_id,
            result.expression,
            canonical,
            result.settings.region,
            result.settings.universe,
            result.settings.delay,
            result.settings.neutralization,
            result.settings.decay,
            round(float(result.settings.truncation), 4),
            result.settings.max_trade,
            dataset_id,
            seed_id,
            parent_alpha_id,
            result.sharpe,
            result.fitness,
            result.turnover,
            result.margin_bps,
            result.long_count,
            result.short_count,
            int(fail_ra_count),
            self_corr,
            prod_corr,
            status,
            checks_json,
            yearly_json,
            int(tier),
            review_json,
            rank_sign_ratio,
            json.dumps(result.pnl_series, ensure_ascii=False) if result.pnl_series else None,
            self._family_for(tier, dataset_id, seed_id, parent_alpha_id),
        )
        with self._connect() as conn:
            conn.execute(sql, params)
        self.upsert_official_check_limits(
            region=result.settings.region,
            delay=result.settings.delay,
            universe=result.settings.universe,
            checks=result.checks,
        )
        return md5_hash

    def get_existing_md5_set(self, md5_hashes: Iterable[str]) -> set[str]:
        hashes = list(set(md5_hashes))
        if not hashes:
            return set()
        placeholders = ",".join("?" for _ in hashes)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT md5_hash FROM alphas_record WHERE md5_hash IN ({placeholders})",
                hashes,
            ).fetchall()
        return {row["md5_hash"] for row in rows}

    def get_alpha_by_md5(self, md5_hash: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM alphas_record WHERE md5_hash = ?", (md5_hash,)).fetchone()
        return dict(row) if row is not None else None

    def filter_batch_duplicates(
        self,
        candidates: list[AlphaCandidate],
    ) -> tuple[list[AlphaCandidate], list[dict[str, Any]]]:
        """Filter out candidates whose MD5 fingerprint already exists in history or earlier in the batch.

        Raises:
            DuplicateBatchError: When duplicate count exceeds ``max_duplicates_per_batch``.
        """
        max_dups = int(self.cfg.get("anti_overfit_and_dedup", {}).get("max_duplicates_per_batch", 2))
        if not candidates:
            return [], []

        candidate_hashes = [compute_alpha_md5(c.expression, c.settings) for c in candidates]
        placeholders = ",".join("?" for _ in candidate_hashes)

        existing_map: dict[str, dict[str, Any]] = {}
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT md5_hash, alpha_id, expression, canonical_expression, sharpe, status "
                f"FROM alphas_record WHERE md5_hash IN ({placeholders})",
                candidate_hashes,
            ).fetchall()
            for row in rows:
                existing_map[row["md5_hash"]] = dict(row)

        fresh: list[AlphaCandidate] = []
        duplicates: list[dict[str, Any]] = []
        seen_in_batch: dict[str, AlphaCandidate] = {}

        for cand, md5_hash in zip(candidates, candidate_hashes):
            if md5_hash in existing_map:
                rec = dict(existing_map[md5_hash])
                rec["source"] = "history"
                duplicates.append(rec)
            elif md5_hash in seen_in_batch:
                duplicates.append(
                    {
                        "md5_hash": md5_hash,
                        "alpha_id": None,
                        "expression": cand.expression,
                        "canonical_expression": seen_in_batch[md5_hash].expression,
                        "sharpe": None,
                        "status": "IN_BATCH_DUPLICATE",
                        "source": "batch",
                    }
                )
            else:
                seen_in_batch[md5_hash] = cand
                fresh.append(cand)

        if len(duplicates) > max_dups:
            summary_lines = [
                f"- expr={d.get('expression')} | alpha_id={d.get('alpha_id')} | sharpe={d.get('sharpe')}"
                for d in duplicates
            ]
            msg = (
                f"Batch rejected: {len(duplicates)} duplicate candidates exceeded "
                f"max_duplicates_per_batch={max_dups}.\nMatched historical records:\n"
                + "\n".join(summary_lines)
            )
            raise DuplicateBatchError(msg, duplicates=duplicates)

        return fresh, duplicates

    # ------------------------------------------------------------------
    # Table 2: os_alphas_pnl
    # ------------------------------------------------------------------

    def upsert_os_alpha_pnl(
        self,
        *,
        alpha_id: str,
        region: str,
        universe: str,
        delay: int,
        expression: str,
        submitted_at: str,
        pnl_series: dict[str, float],
    ) -> None:
        sql = """
        INSERT INTO os_alphas_pnl (
            alpha_id, region, universe, delay, expression, submitted_at, pnl_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(alpha_id) DO UPDATE SET
            region = excluded.region,
            universe = excluded.universe,
            delay = excluded.delay,
            expression = excluded.expression,
            submitted_at = excluded.submitted_at,
            pnl_json = excluded.pnl_json,
            updated_at = CURRENT_TIMESTAMP
        """
        with self._connect() as conn:
            conn.execute(
                sql,
                (
                    alpha_id,
                    region.upper(),
                    universe.upper(),
                    int(delay),
                    expression,
                    submitted_at,
                    json.dumps(pnl_series, sort_keys=True),
                ),
            )

    def get_os_alpha_ids(self, region: str) -> set[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT alpha_id FROM os_alphas_pnl WHERE region = ?",
                (region.upper(),),
            ).fetchall()
        return {row["alpha_id"] for row in rows}

    def get_os_alpha_timestamps(self, region: str) -> dict[str, str]:
        """Return ``{alpha_id: updated_at}`` for cached OS alphas in ``region``."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT alpha_id, updated_at FROM os_alphas_pnl WHERE region = ?",
                (region.upper(),),
            ).fetchall()
        return {row["alpha_id"]: str(row["updated_at"] or "") for row in rows}

    def get_os_pnls(self, region: str, delay: int | None = None) -> dict[str, dict[str, float]]:
        sql = "SELECT alpha_id, pnl_json FROM os_alphas_pnl WHERE region = ?"
        params: list[Any] = [region.upper()]
        if delay is not None:
            sql += " AND delay = ?"
            params.append(int(delay))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return {row["alpha_id"]: json.loads(row["pnl_json"]) for row in rows}

    def _family_for(self, tier: int, dataset_id: str | None, seed_id: int | None, parent_alpha_id: str | None) -> str:
        if tier == 0:
            return "seed:" + str(seed_id or dataset_id or "tier0")
        if parent_alpha_id:
            with self._connect() as conn:
                found = conn.execute(
                    "SELECT family_id FROM alphas_record WHERE alpha_id = ?", (parent_alpha_id,)
                ).fetchone()
            if found and found["family_id"]:
                return str(found["family_id"])
        return "seed:" + str(seed_id or parent_alpha_id or dataset_id or "unknown")

    def upsert_official_check_limits(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        checks: list[dict[str, Any]] | None,
    ) -> None:
        """T07: persist name/limit pairs observed in platform checks."""
        if not checks:
            return
        rows: list[tuple[str, int, str, str, float]] = []
        for chk in checks:
            if not isinstance(chk, dict):
                continue
            name = str(chk.get("name") or "").strip().upper()
            limit = chk.get("limit")
            if not name or limit is None:
                continue
            try:
                rows.append((region.upper(), int(delay), universe.upper(), name, float(limit)))
            except (TypeError, ValueError):
                continue
        if not rows:
            return
        with self._connect() as conn:
            conn.executemany(
                "INSERT INTO official_check_limits (region, delay, universe, check_name, limit_value, last_seen_at) "
                "VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP) "
                "ON CONFLICT(region, delay, universe, check_name) DO UPDATE SET "
                "limit_value = excluded.limit_value, last_seen_at = CURRENT_TIMESTAMP",
                rows,
            )

    def get_official_limit(
        self, region: str, delay: int, universe: str, name: str, fallback: float
    ) -> float:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT limit_value FROM official_check_limits "
                "WHERE region = ? AND delay = ? AND universe = ? AND check_name = ?",
                (region.upper(), int(delay), universe.upper(), str(name).upper()),
            ).fetchone()
        return float(row["limit_value"]) if row else float(fallback)

    def get_all_os_pnls(self) -> dict[str, dict[str, float]]:
        """Return OS cumulative PnL for all regions (T05 all_regions baseline)."""
        with self._connect() as conn:
            rows = conn.execute("SELECT alpha_id, pnl_json FROM os_alphas_pnl").fetchall()
        return {row["alpha_id"]: json.loads(row["pnl_json"]) for row in rows}

    def update_alpha_score(self, alpha_id: str, result: Any) -> None:
        """Persist T05 portfolio score columns for an alpha record (idempotent)."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE alphas_record SET portfolio_delta_sharpe = ?, portfolio_score = ?, "
                "portfolio_max_corr = ?, score_version = ?, scored_at = CURRENT_TIMESTAMP "
                "WHERE alpha_id = ?",
                (
                    getattr(result, "delta_sharpe", None),
                    getattr(result, "score", None),
                    getattr(result, "max_corr", None),
                    getattr(result, "version", "v1"),
                    alpha_id,
                ),
            )

    def list_pending_review(self, region: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM alphas_record WHERE status = 'PENDING_REVIEW'"
        params: list[Any] = []
        if region:
            sql += " AND region = ?"
            params.append(region.upper())
        sql += " ORDER BY COALESCE(portfolio_score, -999) DESC, id DESC"
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def record_review_decision(self, alpha_id: str, decision: str, reason: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO review_decisions (alpha_id, decision, reason) VALUES (?, ?, ?)",
                (alpha_id, decision, reason),
            )

    # ------------------------------------------------------------------
    # Table 3: submitted_field_usage (90-day ban & none/seen/heavy tiers)
    # ------------------------------------------------------------------

    def record_submitted_field_usage(
        self,
        *,
        region: str,
        field_ids: Iterable[str],
        alpha_id: str,
        submitted_at: str,
    ) -> int:
        rows = [(region.upper(), fid, alpha_id, submitted_at) for fid in field_ids if fid]
        if not rows:
            return 0
        with self._connect() as conn:
            cur = conn.executemany(
                "INSERT OR IGNORE INTO submitted_field_usage (region, field_id, alpha_id, submitted_at) "
                "VALUES (?, ?, ?, ?)",
                rows,
            )
            return cur.rowcount

    def get_submitted_field_tiers(
        self,
        region: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Classify historical submitted fields into banned_90d, seen_fields (1-2), and heavy_fields (>=3)."""
        ban_days = int(self.cfg.get("anti_overfit_and_dedup", {}).get("submitted_field_ban_days", 90))
        ref_now = _normalize_now(now)
        cutoff = ref_now - timedelta(days=ban_days)

        with self._connect() as conn:
            rows = conn.execute(
                "SELECT field_id, submitted_at FROM submitted_field_usage WHERE region = ?",
                (region.upper(),),
            ).fetchall()

        total_counts: dict[str, int] = {}
        banned_90d: set[str] = set()

        for row in rows:
            fid = row["field_id"]
            total_counts[fid] = total_counts.get(fid, 0) + 1
            try:
                sub_dt = _parse_iso_datetime(row["submitted_at"])
            except ValueError:
                continue
            if sub_dt >= cutoff:
                banned_90d.add(fid)

        seen_fields: dict[str, int] = {}
        heavy_fields: dict[str, int] = {}

        for fid, count in total_counts.items():
            if count >= 3:
                heavy_fields[fid] = count
            elif fid not in banned_90d and 1 <= count <= 2:
                seen_fields[fid] = count

        return {
            "banned_90d": banned_90d,
            "seen_fields": seen_fields,
            "heavy_fields": heavy_fields,
        }

    def check_fields_allowed(
        self,
        fields: Iterable[str],
        region: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Validate candidate fields against the 90-day submitted field ban and usage tiers."""
        tiers = self.get_submitted_field_tiers(region, now=now)
        field_list = sorted(set(fields))

        banned = [f for f in field_list if f in tiers["banned_90d"]]
        seen = {f: tiers["seen_fields"][f] for f in field_list if f in tiers["seen_fields"]}
        heavy = {f: tiers["heavy_fields"][f] for f in field_list if f in tiers["heavy_fields"]}

        reasons: list[str] = []
        if banned:
            reasons.append(f"Fields banned within rolling 90-day window: {', '.join(banned)}")

        return {
            "allowed": len(banned) == 0,
            "banned_fields": banned,
            "seen_fields": seen,
            "heavy_fields": heavy,
            "uses_seen_field": bool(seen or heavy),
            "reasons": reasons,
        }

    # ------------------------------------------------------------------
    # Table 4: seed_signals & Phase 3 Context Sampling
    # ------------------------------------------------------------------

    def insert_seed_signal(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        category: str,
        dataset_id: str,
        expression: str,
        hypothesis: str,
        fields: list[str],
        economic_mechanism: str | None = None,
        negative_control: str | None = None,
        status: str = "PENDING",
    ) -> int:
        sql = """
        INSERT INTO seed_signals (
            region, delay, universe, category, dataset_id,
            expression, hypothesis, economic_mechanism, negative_control,
            fields_json, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        with self._connect() as conn:
            cur = conn.execute(
                sql,
                (
                    region.upper(),
                    int(delay),
                    universe.upper(),
                    category,
                    dataset_id,
                    expression,
                    hypothesis,
                    economic_mechanism,
                    negative_control,
                    json.dumps(fields, ensure_ascii=False),
                    status,
                ),
            )
            return int(cur.lastrowid)

    def fetch_pending_seeds(
        self,
        *,
        region: str,
        delay: int | None = None,
        universe: str | None = None,
        dataset_id: str | None = None,
        limit: int | None = None,
        status: str = "PENDING",
    ) -> list[dict[str, Any]]:
        """Fetch seed signals matching filters, ordered by least explored first."""
        sql = "SELECT * FROM seed_signals WHERE region = ? AND status = ?"
        params: list[Any] = [region.upper(), status]
        if delay is not None:
            sql += " AND delay = ?"
            params.append(int(delay))
        if universe is not None:
            sql += " AND universe = ?"
            params.append(universe.upper())
        if dataset_id is not None:
            sql += " AND dataset_id = ?"
            params.append(dataset_id)
        sql += " ORDER BY times_explored ASC, id ASC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def get_existing_seed_expressions(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
    ) -> set[str]:
        """Return normalized whitespace-stripped expressions already stored in ``seed_signals``."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT expression FROM seed_signals "
                "WHERE region = ? AND delay = ? AND universe = ? AND dataset_id = ?",
                (region.upper(), int(delay), universe.upper(), dataset_id),
            ).fetchall()
        return {re.sub(r"\s+", "", str(r["expression"])) for r in rows}

    def mark_seed_explored(
        self,
        seed_id: int,
        *,
        best_sharpe: float | None = None,
        status: str | None = None,
        increment_explored: bool = True,
    ) -> None:
        """Update exploration counter, best Sharpe, and optional status on a seed signal."""
        sets: list[str] = []
        params: list[Any] = []
        if increment_explored:
            sets.append("times_explored = times_explored + 1")
        if best_sharpe is not None:
            sets.append("best_sharpe = MAX(COALESCE(best_sharpe, -999999.0), ?)")
            params.append(float(best_sharpe))
        if status is not None:
            sets.append("status = ?")
            params.append(status)
        if not sets:
            return
        params.append(int(seed_id))
        with self._connect() as conn:
            conn.execute(f"UPDATE seed_signals SET {', '.join(sets)} WHERE id = ?", params)

    def fetch_alphas_by_tier(
        self,
        *,
        region: str,
        dataset_id: str | None = None,
        tier: int | None = None,
        exclude_tiers: Iterable[int] | None = None,
        statuses: Iterable[str] | None = None,
        min_sharpe: float | None = None,
        min_fitness: float | None = None,
        min_margin_bps: float | None = None,
        max_fail_ra: int | None = None,
        unaudited_only: bool = False,
    ) -> list[dict[str, Any]]:
        """Query ``alphas_record`` filtered by region, dataset, tier, status, and metric floors."""
        sql = "SELECT * FROM alphas_record WHERE region = ?"
        params: list[Any] = [region.upper()]
        if dataset_id is not None:
            sql += " AND dataset_id = ?"
            params.append(dataset_id)
        if tier is not None:
            sql += " AND tier = ?"
            params.append(int(tier))
        if exclude_tiers:
            ex = [int(t) for t in exclude_tiers]
            sql += f" AND tier NOT IN ({','.join('?' for _ in ex)})"
            params.extend(ex)
        if statuses:
            st = list(statuses)
            sql += f" AND status IN ({','.join('?' for _ in st)})"
            params.extend(st)
        if min_sharpe is not None:
            sql += " AND sharpe IS NOT NULL AND sharpe >= ?"
            params.append(float(min_sharpe))
        if min_fitness is not None:
            sql += " AND fitness IS NOT NULL AND fitness >= ?"
            params.append(float(min_fitness))
        if min_margin_bps is not None:
            sql += " AND margin IS NOT NULL AND margin >= ?"
            params.append(float(min_margin_bps))
        if max_fail_ra is not None:
            sql += " AND fail_ra_count <= ?"
            params.append(int(max_fail_ra))
        if unaudited_only:
            sql += " AND status NOT IN ('BLUE', 'SUBMITTED', 'REJECTED', 'ERROR')"
        sql += " ORDER BY COALESCE(sharpe, -999999.0) DESC, id ASC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def update_alpha_audit_result(
        self,
        *,
        alpha_id: str | None = None,
        md5_hash: str | None = None,
        status: str | None = None,
        self_corr: float | None = None,
        prod_corr: float | None = None,
        rank_sign_ratio: float | None = None,
        review_json: str | None = None,
    ) -> int:
        """Update audit metrics, status, and AI review JSON for an alpha record."""
        if not alpha_id and not md5_hash:
            raise ValueError("Either alpha_id or md5_hash must be provided")
        sets: list[str] = []
        params: list[Any] = []
        if status is not None:
            sets.append("status = ?")
            params.append(status)
        if self_corr is not None:
            sets.append("self_corr = ?")
            params.append(float(self_corr))
        if prod_corr is not None:
            sets.append("prod_corr = ?")
            params.append(float(prod_corr))
        if rank_sign_ratio is not None:
            sets.append("rank_sign_ratio = ?")
            params.append(float(rank_sign_ratio))
        if review_json is not None:
            sets.append("review_json = ?")
            params.append(review_json)
        if not sets:
            return 0
        where_col = "md5_hash" if md5_hash else "alpha_id"
        params.append(md5_hash if md5_hash else alpha_id)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE alphas_record SET {', '.join(sets)} WHERE {where_col} = ?",
                params,
            )
            return cur.rowcount

    def sample_evolution_context(
        self,
        region: str,
        *,
        top_k: int = 5,
        random_k: int = 20,
    ) -> dict[str, list[dict[str, Any]]]:
        """Return Top-K benchmark alphas + Random-K potential history for Phase 3 single-step evolution."""
        with self._connect() as conn:
            top_rows = conn.execute(
                "SELECT * FROM alphas_record WHERE region = ? AND sharpe IS NOT NULL "
                "ORDER BY sharpe DESC LIMIT ?",
                (region.upper(), int(top_k)),
            ).fetchall()
            top_ids = [r["id"] for r in top_rows]

            if top_ids:
                placeholders = ",".join("?" for _ in top_ids)
                rand_rows = conn.execute(
                    f"SELECT * FROM alphas_record WHERE region = ? AND sharpe IS NOT NULL "
                    f"AND id NOT IN ({placeholders}) ORDER BY RANDOM() LIMIT ?",
                    [region.upper(), *top_ids, int(random_k)],
                ).fetchall()
            else:
                rand_rows = conn.execute(
                    "SELECT * FROM alphas_record WHERE region = ? AND sharpe IS NOT NULL "
                    "ORDER BY RANDOM() LIMIT ?",
                    (region.upper(), int(random_k)),
                ).fetchall()

        return {
            "top_benchmarks": [dict(r) for r in top_rows],
            "random_history": [dict(r) for r in rand_rows],
        }

    # ------------------------------------------------------------------
    # Table 5 & Table 6: optimization_runs & blocker_streaks (Phase 3)
    # ------------------------------------------------------------------

    def get_alpha_by_id(self, alpha_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM alphas_record WHERE alpha_id = ? ORDER BY id DESC LIMIT 1",
                (alpha_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def count_optimization_rounds(self, parent_alpha_id: str) -> int:
        """Count distinct optimization tasks (rounds) already executed for a parent alpha."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(DISTINCT task_id) AS cnt FROM optimization_runs WHERE parent_alpha_id = ?",
                (parent_alpha_id,),
            ).fetchone()
        return int(row["cnt"]) if row is not None else 0

    def record_optimization_run(
        self,
        *,
        task_id: str,
        region: str,
        category: str,
        dataset_id: str,
        parent_alpha_id: str,
        symptom_code: str,
        slot_index: int,
        slot_type: str,
        prescription_id: str | None,
        tactic_signature: str,
        child_expression: str,
        child_alpha_id: str | None,
        parent_sharpe: float | None,
        child_sharpe: float | None,
        parent_margin_bps: float | None,
        child_margin_bps: float | None,
        parent_fail_ra_count: int | None,
        child_fail_ra_count: int | None,
        parent_self_corr: float | None,
        child_self_corr: float | None,
        delta_gate_passed: bool = False,
        distilled: bool = False,
    ) -> int:
        delta_sharpe = (
            round(float(child_sharpe) - float(parent_sharpe), 6)
            if child_sharpe is not None and parent_sharpe is not None
            else None
        )
        delta_margin = (
            round(float(child_margin_bps) - float(parent_margin_bps), 6)
            if child_margin_bps is not None and parent_margin_bps is not None
            else None
        )
        ra_cleared = (
            1
            if (parent_fail_ra_count is not None and parent_fail_ra_count > 0 and child_fail_ra_count == 0)
            else 0
        )
        sql = """
        INSERT INTO optimization_runs (
            task_id, region, category, dataset_id, parent_alpha_id, symptom_code,
            slot_index, slot_type, prescription_id, tactic_signature,
            child_expression, child_alpha_id,
            parent_sharpe, child_sharpe, delta_sharpe,
            parent_margin_bps, child_margin_bps, delta_margin_bps,
            parent_fail_ra_count, child_fail_ra_count, ra_cleared,
            parent_self_corr, child_self_corr,
            delta_gate_passed, distilled
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            task_id,
            region.upper(),
            category,
            dataset_id,
            parent_alpha_id,
            symptom_code.upper(),
            int(slot_index),
            slot_type,
            prescription_id,
            tactic_signature,
            child_expression,
            child_alpha_id,
            parent_sharpe,
            child_sharpe,
            delta_sharpe,
            parent_margin_bps,
            child_margin_bps,
            delta_margin,
            parent_fail_ra_count,
            child_fail_ra_count,
            ra_cleared,
            parent_self_corr,
            child_self_corr,
            1 if delta_gate_passed else 0,
            1 if distilled else 0,
        )
        with self._connect() as conn:
            cur = conn.execute(sql, params)
            return int(cur.lastrowid)

    def fetch_undistilled_breakthroughs(
        self,
        *,
        region: str | None = None,
        dataset_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch optimization runs that passed Delta Gate and have not yet been distilled."""
        sql = "SELECT * FROM optimization_runs WHERE delta_gate_passed = 1 AND distilled = 0"
        params: list[Any] = []
        if region:
            sql += " AND region = ?"
            params.append(region.upper())
        if dataset_id:
            sql += " AND dataset_id = ?"
            params.append(dataset_id)
        sql += " ORDER BY id ASC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def mark_optimization_runs_distilled(self, run_ids: Iterable[int]) -> int:
        ids = [int(i) for i in run_ids]
        if not ids:
            return 0
        placeholders = ",".join("?" for _ in ids)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE optimization_runs SET distilled = 1 WHERE id IN ({placeholders})",
                ids,
            )
            return cur.rowcount

    def update_blocker_streak(
        self,
        *,
        region: str,
        category: str,
        dataset_id: str,
        symptom_code: str,
        tactic_signature: str,
        failed: bool,
        evidence: str = "",
        parent_alpha_id: str | None = None,
    ) -> dict[str, Any]:
        """Increment or reset fail_count & distinct_parents in ``blocker_streaks`` and return the updated row."""
        reg = region.upper()
        sym = symptom_code.upper()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM blocker_streaks WHERE region = ? AND category = ? AND dataset_id = ? "
                "AND symptom_code = ? AND tactic_signature = ?",
                (reg, category, dataset_id, sym, tactic_signature),
            ).fetchone()

            if existing is None:
                new_count = 1 if failed else 0
                parents_set = {str(parent_alpha_id)} if (failed and parent_alpha_id) else set()
                parents_json = json.dumps(sorted(parents_set), ensure_ascii=False)
                conn.execute(
                    "INSERT INTO blocker_streaks "
                    "(region, category, dataset_id, symptom_code, tactic_signature, fail_count, distinct_parents_json, last_evidence, promoted_to_blocker) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (reg, category, dataset_id, sym, tactic_signature, new_count, parents_json, evidence),
                )
            else:
                if failed:
                    new_count = int(existing["fail_count"]) + 1
                    try:
                        prev_parents = set(json.loads(existing["distinct_parents_json"] or "[]"))
                    except Exception:
                        prev_parents = set()
                    if parent_alpha_id:
                        prev_parents.add(str(parent_alpha_id))
                    parents_json = json.dumps(sorted(prev_parents), ensure_ascii=False)
                else:
                    new_count = 0
                    parents_json = "[]"
                conn.execute(
                    "UPDATE blocker_streaks SET fail_count = ?, distinct_parents_json = ?, "
                    "last_evidence = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (new_count, parents_json, evidence, int(existing["id"])),
                )

            row = conn.execute(
                "SELECT * FROM blocker_streaks WHERE region = ? AND category = ? AND dataset_id = ? "
                "AND symptom_code = ? AND tactic_signature = ?",
                (reg, category, dataset_id, sym, tactic_signature),
            ).fetchone()
        out = dict(row)
        try:
            out["distinct_parents"] = json.loads(out.get("distinct_parents_json") or "[]")
        except Exception:
            out["distinct_parents"] = []
        out["distinct_parent_count"] = len(out["distinct_parents"])
        return out

    def count_distinct_positive_parents(
        self,
        *,
        region: str,
        symptom_code: str,
        tactic_signature: str,
    ) -> int:
        """Count distinct parent alphas where a tactic passed the Delta Gate."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(DISTINCT parent_alpha_id) AS cnt FROM optimization_runs "
                "WHERE region = ? AND symptom_code = ? AND tactic_signature = ? AND delta_gate_passed = 1",
                (region.upper(), symptom_code.upper(), tactic_signature),
            ).fetchone()
        return int(row["cnt"]) if row is not None else 0

    def mark_blocker_promoted(self, streak_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE blocker_streaks SET promoted_to_blocker = 1, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (int(streak_id),),
            )

    # ------------------------------------------------------------------
    # Table 7: datafields_cache (Direct Official /data-fields SQLite Cache)
    # ------------------------------------------------------------------

    def upsert_datafields_cache(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        fields: list[dict[str, Any]],
        instrument_type: str = "EQUITY",
    ) -> int:
        """Persist official dataset fields into ``datafields_cache``."""
        if not fields:
            return 0
        reg = region.upper()
        univ = universe.upper()
        inst = instrument_type.upper()
        d = int(delay)
        rows: list[tuple[Any, ...]] = []
        for f in fields:
            fid = str(f.get("id", "")).strip()
            if not fid:
                continue
            cat_val = f.get("category")
            cat_str = str(cat_val.get("id") or cat_val.get("name") or "") if isinstance(cat_val, dict) else str(cat_val or "")
            rows.append(
                (
                    reg,
                    d,
                    univ,
                    inst,
                    dataset_id,
                    fid,
                    str(f.get("type") or "MATRIX").upper(),
                    float(f["coverage"]) if f.get("coverage") is not None else None,
                    str(f.get("description") or ""),
                    cat_str,
                    int(f["userCount"]) if f.get("userCount") is not None else None,
                    int(f["alphaCount"]) if f.get("alphaCount") is not None else None,
                    float(f["pyramidMultiplier"]) if f.get("pyramidMultiplier") is not None else None,
                    json.dumps(f, ensure_ascii=False, default=str),
                )
            )
        if not rows:
            return 0
        sql = """
        INSERT INTO datafields_cache (
            region, delay, universe, instrument_type, dataset_id, field_id,
            field_type, coverage, description, category, user_count, alpha_count,
            pyramid_multiplier, raw_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(region, delay, universe, instrument_type, dataset_id, field_id) DO UPDATE SET
            field_type = excluded.field_type,
            coverage = excluded.coverage,
            description = excluded.description,
            category = excluded.category,
            user_count = excluded.user_count,
            alpha_count = excluded.alpha_count,
            pyramid_multiplier = excluded.pyramid_multiplier,
            raw_json = excluded.raw_json,
            updated_at = CURRENT_TIMESTAMP
        """
        with self._connect() as conn:
            conn.executemany(sql, rows)
        return len(rows)

    def get_cached_datafields(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        instrument_type: str = "EQUITY",
        data_type: str = "ALL",
        stale_days: int | None = None,
        now: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Read cached official fields from SQLite if present and within ``stale_days``."""
        max_days = (
            int(stale_days)
            if stale_days is not None
            else int(self.cfg.get("datafields_cache", {}).get("stale_days", 14))
        )
        sql = (
            "SELECT * FROM datafields_cache "
            "WHERE region = ? AND delay = ? AND universe = ? AND instrument_type = ? AND dataset_id = ?"
        )
        params: list[Any] = [region.upper(), int(delay), universe.upper(), instrument_type.upper(), dataset_id]
        if data_type and data_type.upper() != "ALL":
            sql += " AND field_type = ?"
            params.append(data_type.upper())
        sql += " ORDER BY field_id ASC"

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        if not rows:
            return []

        if max_days > 0:
            ref_now = _normalize_now(now)
            cutoff = ref_now - timedelta(days=max_days)
            newest_str = max(str(r["updated_at"] or "") for r in rows)
            if newest_str:
                try:
                    if _parse_iso_datetime(newest_str) < cutoff:
                        return []
                except ValueError:
                    pass

        results: list[dict[str, Any]] = []
        for r in rows:
            raw_str = r["raw_json"]
            if raw_str:
                try:
                    parsed = json.loads(raw_str)
                    if isinstance(parsed, dict):
                        results.append(parsed)
                        continue
                except Exception:
                    pass
            results.append(
                {
                    "id": r["field_id"],
                    "type": r["field_type"],
                    "coverage": r["coverage"],
                    "description": r["description"],
                    "category": r["category"],
                    "userCount": r["user_count"],
                    "alphaCount": r["alpha_count"],
                    "pyramidMultiplier": r["pyramid_multiplier"],
                }
            )
        return results

    # ------------------------------------------------------------------
    # Table 8: inflight_batches (Crash-Safe Multi-Simulation Recovery)
    # ------------------------------------------------------------------

    def save_inflight_batch(
        self,
        *,
        batch_hash: str,
        location_url: str,
        expressions: list[str],
        settings_payload: dict[str, Any],
        status: str = "IN_FLIGHT",
    ) -> None:
        """Atomically persist `Location` URL immediately after `POST /simulations`."""
        sql = """
        INSERT INTO inflight_batches (
            batch_hash, location_url, expressions_json, settings_json, status, updated_at
        ) VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(batch_hash) DO UPDATE SET
            location_url = excluded.location_url,
            status = excluded.status,
            updated_at = CURRENT_TIMESTAMP
        """
        with self._connect() as conn:
            conn.execute(
                sql,
                (
                    batch_hash,
                    location_url,
                    json.dumps(expressions, ensure_ascii=False),
                    json.dumps(settings_payload, ensure_ascii=False, sort_keys=True),
                    status,
                ),
            )

    def get_inflight_batch(self, batch_hash: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM inflight_batches WHERE batch_hash = ?",
                (batch_hash,),
            ).fetchone()
        return dict(row) if row is not None else None

    def list_inflight_batches(self, *, status: str | None = "IN_FLIGHT") -> list[dict[str, Any]]:
        sql = "SELECT * FROM inflight_batches"
        params: list[Any] = []
        if status is not None:
            sql += " WHERE status = ?"
            params.append(status)
        sql += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def update_inflight_batch(
        self,
        batch_hash: str,
        *,
        status: str,
        children: list[str] | None = None,
        error_message: str | None = None,
    ) -> None:
        children_json = json.dumps(children, ensure_ascii=False) if children is not None else None
        with self._connect() as conn:
            conn.execute(
                "UPDATE inflight_batches SET status = ?, "
                "children_json = COALESCE(?, children_json), "
                "error_message = COALESCE(?, error_message), "
                "updated_at = CURRENT_TIMESTAMP WHERE batch_hash = ?",
                (status, children_json, error_message, batch_hash),
            )

    # ------------------------------------------------------------------
    # Table 9: field_probe_profiles (Zero-AI 6-Step Field Prober)
    # ------------------------------------------------------------------

    def upsert_field_probe_profile(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        field_id: str,
        base_coverage: float | None,
        nonzero_coverage: float | None,
        update_frequency: str,
        bounds_gt1_ratio: float | None = None,
        probe_details: dict[str, Any] | None = None,
    ) -> None:
        sql = """
        INSERT INTO field_probe_profiles (
            region, delay, universe, dataset_id, field_id,
            base_coverage, nonzero_coverage, update_frequency, bounds_gt1_ratio,
            probe_details_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(region, delay, universe, dataset_id, field_id) DO UPDATE SET
            base_coverage = excluded.base_coverage,
            nonzero_coverage = excluded.nonzero_coverage,
            update_frequency = excluded.update_frequency,
            bounds_gt1_ratio = excluded.bounds_gt1_ratio,
            probe_details_json = excluded.probe_details_json,
            updated_at = CURRENT_TIMESTAMP
        """
        with self._connect() as conn:
            conn.execute(
                sql,
                (
                    region.upper(),
                    int(delay),
                    universe.upper(),
                    dataset_id,
                    field_id,
                    base_coverage,
                    nonzero_coverage,
                    update_frequency,
                    bounds_gt1_ratio,
                    json.dumps(probe_details or {}, ensure_ascii=False),
                ),
            )

    def get_field_probe_profiles(
        self,
        *,
        region: str,
        dataset_id: str | None = None,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM field_probe_profiles WHERE region = ?"
        params: list[Any] = [region.upper()]
        if dataset_id:
            sql += " AND dataset_id = ?"
            params.append(dataset_id)
        sql += " ORDER BY field_id ASC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
