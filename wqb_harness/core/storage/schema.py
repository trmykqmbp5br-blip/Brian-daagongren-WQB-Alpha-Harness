"""T21: storage schema, migration metadata and shared helpers."""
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
    -- R1: which simulation MODE produced this row. The projection must never
    -- lock the QUICK -> FULL promotion path (see _COLUMN_MIGRATIONS below).
    simulation_mode TEXT NOT NULL DEFAULT 'FULL',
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
    self_corr_at TIMESTAMP,
    prod_corr_at TIMESTAMP,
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
    date_coverage REAL,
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

-- 7b. 官方字段快照完整性与 hash 绑定元数据表
CREATE TABLE IF NOT EXISTS dataset_snapshots (
    region TEXT NOT NULL,
    delay INTEGER NOT NULL,
    universe TEXT NOT NULL,
    instrument_type TEXT NOT NULL DEFAULT 'EQUITY',
    dataset_id TEXT NOT NULL,
    expected_count INTEGER NOT NULL DEFAULT 0,
    actual_count INTEGER NOT NULL DEFAULT 0,
    payload_sha256 TEXT NOT NULL DEFAULT '',
    is_complete INTEGER NOT NULL DEFAULT 1,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (region, delay, universe, instrument_type, dataset_id)
);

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

-- 14b. A1: daily submission-slot ledger (4 regular + 1 Super per US-Eastern day)
CREATE TABLE IF NOT EXISTS submit_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quota_date TEXT NOT NULL,
    alpha_id TEXT NOT NULL,
    region TEXT NOT NULL DEFAULT '',
    slot_kind TEXT NOT NULL DEFAULT 'REGULAR',
    outcome TEXT NOT NULL DEFAULT 'SUBMITTED',
    http_status INTEGER,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_submit_ledger_day ON submit_ledger(quota_date, region, slot_kind);
CREATE UNIQUE INDEX IF NOT EXISTS idx_submit_ledger_alpha_day
    ON submit_ledger(quota_date, alpha_id, slot_kind);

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

-- 15. Station-1 AI dataset verdicts (audit trail for the AI-owned decision)
CREATE TABLE IF NOT EXISTS dataset_verdicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    region TEXT NOT NULL,
    delay INTEGER NOT NULL DEFAULT 1,
    dataset_id TEXT NOT NULL,
    verdict TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'station1_ai',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_dataset_verdicts_scope
    ON dataset_verdicts(region, delay, dataset_id, created_at);
"""


_TABLE_NAMES: tuple[str, ...] = (
    "alphas_record",
    "os_alphas_pnl",
    "submitted_field_usage",
    "seed_signals",
    "optimization_runs",
    "blocker_streaks",
    "datafields_cache",
    "dataset_snapshots",
    "inflight_batches",
    "field_probe_profiles",
    "official_check_limits",
    "job_queue",
    "daemon_state",
    "quota_ledger",
    "submit_ledger",
    "review_decisions",
    "notifications",
    "dataset_verdicts",
)


_COLUMN_MIGRATIONS: dict[str, tuple[tuple[str, str], ...]] = {
    "alphas_record": (
        ("tier", "ALTER TABLE alphas_record ADD COLUMN tier INTEGER NOT NULL DEFAULT 0"),
        # A2: ProdCorr/SelfCorr are SNAPSHOTS, not permanent facts. Without a timestamp
        # an alpha optimised yesterday keeps scoring on a stale PC (KB 44790178030487:
        # "相关性测一次就记账，不要复测；隔天的值一律作废").
        ("prod_corr_at", "ALTER TABLE alphas_record ADD COLUMN prod_corr_at TIMESTAMP"),
        ("self_corr_at", "ALTER TABLE alphas_record ADD COLUMN self_corr_at TIMESTAMP"),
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
        ("slot_type", "ALTER TABLE alphas_record ADD COLUMN slot_type TEXT DEFAULT 'RA'"),
        # P0-1: the campaign bridge needs the owning directory on the record, and the
        # PPA lane needs its OWN correlation number stored apart from ProdCorr.
        ("campaign_dir", "ALTER TABLE alphas_record ADD COLUMN campaign_dir TEXT"),
        ("channel", "ALTER TABLE alphas_record ADD COLUMN channel TEXT"),
        ("power_pool_corr", "ALTER TABLE alphas_record ADD COLUMN power_pool_corr REAL"),
        # R1: the downstream PROJECTION of a simulation must carry the mode it was
        # run in. Without it a QUICK row looked identical to a FULL row, so the
        # mode-aware dedup in ast_sandbox could not tell "already promoted" from
        # "only pre-screened" and every FULL promotion died on a false duplicate.
        (
            "simulation_mode",
            "ALTER TABLE alphas_record ADD COLUMN simulation_mode TEXT NOT NULL DEFAULT 'FULL'",
        ),
    ),
    "os_alphas_pnl": (
        ("alpha_type", "ALTER TABLE os_alphas_pnl ADD COLUMN alpha_type TEXT NOT NULL DEFAULT 'REGULAR'"),
    ),
    "blocker_streaks": (
        (
            "distinct_parents_json",
            "ALTER TABLE blocker_streaks ADD COLUMN distinct_parents_json TEXT NOT NULL DEFAULT '[]'",
        ),
    ),
    "submitted_field_usage": (
        ("delay", "ALTER TABLE submitted_field_usage ADD COLUMN delay INTEGER"),
        ("alpha_field_count", "ALTER TABLE submitted_field_usage ADD COLUMN alpha_field_count INTEGER"),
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

