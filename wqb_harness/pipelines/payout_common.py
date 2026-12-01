"""Shared helpers for the payout workflow pipeline modules.

This module is intentionally dependency-light and read-only with respect to the
production schema: it never issues ``ALTER TABLE`` / ``DROP TABLE`` and never
imports or calls ``submit_alpha`` / ``mark_alpha_blue``.

Provides:
  - Exact-4 wave JSON loading/validation
  - SimSettings (de)serialization and signature helpers
  - margin unit normalization (fraction -> bps)
  - adapter/storage construction (live or --dry-run)
  - RA-gated simulation recording (always PENDING_REVIEW on zero-fail)
"""
from __future__ import annotations

import hashlib
import json
import logging
import random
import sqlite3
import time
from pathlib import Path
from typing import Any, Iterable, Sequence

from wqb_harness.core.config import DEFAULT_DATA_DIR, PACKAGE_ROOT, load_settings
from wqb_harness.core.gates import evaluate_ra_checks
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.core.storage.schema import compute_alpha_md5 as _compute_md5  # noqa: F401
from wqb_harness.core.wqb_adapter import WQBAdapter, _basic_extract_fields

logger = logging.getLogger("wqb_harness.payout_common")

EXACT_BATCH_SIZE = 4


# ---------------------------------------------------------------------------
# Settings / wave helpers
# ---------------------------------------------------------------------------

_SETTINGS_KEYS: tuple[str, ...] = (
    "region", "universe", "delay", "neutralization", "decay",
    "truncation", "max_trade", "pasteurization", "nan_handling",
    "unit_handling", "language", "instrument_type", "test_period",
    "visualization", "simulation_mode",
)


def settings_from_dict(raw: dict[str, Any]) -> SimSettings:
    """Build SimSettings from a wave/spec settings mapping, defaults from model."""
    kwargs = {k: raw[k] for k in _SETTINGS_KEYS if k in raw}
    for key in ("region", "universe", "neutralization", "max_trade",
                "pasteurization", "nan_handling", "unit_handling", "language",
                "instrument_type", "test_period", "simulation_mode"):
        if key in kwargs and isinstance(kwargs[key], str):
            kwargs[key] = kwargs[key].strip().upper()
    if str(kwargs.get("simulation_mode", "FULL")).upper() == "QUICK":
        kwargs["visualization"] = False
    return SimSettings(**kwargs)


def settings_signature(settings: SimSettings) -> str:
    """Stable hashable signature of the core settings that define a batch."""
    payload = {
        "region": settings.region,
        "universe": settings.universe,
        "delay": int(settings.delay),
        "neutralization": settings.neutralization,
        "decay": int(settings.decay),
        "truncation": round(float(settings.truncation), 4),
        "max_trade": settings.max_trade,
        "simulation_mode": getattr(settings, "simulation_mode", "FULL"),
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.md5(encoded.encode("utf-8")).hexdigest()


def settings_to_dict(settings: SimSettings) -> dict[str, Any]:
    """Serialize SimSettings into the compact wave-JSON settings shape."""
    sim_mode = getattr(settings, "simulation_mode", "FULL")
    vis = False if sim_mode == "QUICK" else settings.visualization
    return {
        "region": settings.region,
        "universe": settings.universe,
        "delay": int(settings.delay),
        "neutralization": settings.neutralization,
        "decay": int(settings.decay),
        "truncation": float(settings.truncation),
        "max_trade": settings.max_trade,
        "pasteurization": settings.pasteurization,
        "nan_handling": settings.nan_handling,
        "unit_handling": settings.unit_handling,
        "language": settings.language,
        "instrument_type": settings.instrument_type,
        "test_period": settings.test_period,
        "visualization": vis,
        "simulation_mode": sim_mode,
    }


def make_batch(
    expressions: Sequence[str],
    settings: SimSettings,
    dataset_id: str,
    **extra: Any,
) -> dict[str, Any]:
    """Create one wave batch dict (caller must supply exactly 4 expressions)."""
    batch: dict[str, Any] = {
        "dataset_id": dataset_id,
        "settings": settings_to_dict(settings),
        "expressions": list(expressions),
    }
    batch.update(extra)
    return batch


def pack_exact_batches(
    expressions: Sequence[str],
    settings: SimSettings,
    dataset_id: str,
) -> tuple[list[dict[str, Any]], int]:
    """Pack expressions into Exact-4 batches sharing one SimSettings.

    Returns ``(batches, remainder)``. When the last group has < 4 expressions
    it is truncated and the remainder count is reported so callers can log it.
    """
    chunks = [list(expressions)[i:i + EXACT_BATCH_SIZE]
              for i in range(0, len(expressions), EXACT_BATCH_SIZE)]
    full = [c for c in chunks if len(c) == EXACT_BATCH_SIZE]
    remainder = 0
    if chunks and len(chunks[-1]) < EXACT_BATCH_SIZE:
        remainder = len(chunks[-1])
        logger.warning(
            "Exact-4 packing dropped %d expression(s) (remainder < 4) for %s",
            remainder, dataset_id,
        )
    batches = [make_batch(chunk, settings, dataset_id) for chunk in full]
    return batches, remainder


def load_wave_batches(paths: Sequence[str | Path]) -> list[dict[str, Any]]:
    """Load and validate wave JSON files (a JSON list of Exact-4 batches)."""
    batches: list[dict[str, Any]] = []
    for raw_path in paths:
        path = Path(raw_path)
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list):
            raise ValueError(f"Wave file must contain a JSON list of batches: {path}")
        for idx, batch in enumerate(data, 1):
            exprs = batch.get("expressions")
            if not isinstance(exprs, list) or len(exprs) != EXACT_BATCH_SIZE:
                raise ValueError(
                    f"{path} batch #{idx}: expected exactly {EXACT_BATCH_SIZE} "
                    f"expressions, got {len(exprs) if isinstance(exprs, list) else 'N/A'}"
                )
            batches.append(batch)
    return batches


def batch_md5s(batch: dict[str, Any], settings: SimSettings | None = None) -> list[str]:
    """Compute MD5 fingerprints for all expressions in a batch."""
    if settings is None:
        settings = settings_from_dict(batch.get("settings", {}))
    return [compute_alpha_md5(expr, settings) for expr in batch["expressions"]]


# ---------------------------------------------------------------------------
# Numeric / field helpers
# ---------------------------------------------------------------------------

def normalize_margin_bps(raw: Any) -> float:
    """Normalize margin stored as fraction (<1) or bps (>=1) into bps."""
    try:
        val = float(raw or 0.0)
    except (TypeError, ValueError):
        return 0.0
    return val * 10000.0 if abs(val) < 1.0 else val


def extract_fields(expr: str) -> set[str]:
    """Best-effort extraction of datafield identifiers from an expression."""
    try:
        from wqb_harness.core.ast_corrector import extract_identifiers
        _, fields = extract_identifiers(expr)
        return set(fields)
    except Exception:
        return set(_basic_extract_fields(expr))


def pyramid_multiplier_for(
    region: str,
    cfg: dict[str, Any] | None = None,
    *,
    delay: int | None = None,
) -> float:
    """Return a conservative default pyramid multiplier for a region/delay.

    DEU D1 model = 1.8, DEU D0 model = 1.9 (per payout design); unknown
    regions fall back to 1.0. Values may be overridden via config.
    """
    full_cfg = cfg if cfg is not None else load_settings()
    overrides = full_cfg.get("payout_ranker", {}).get("pyramid_multipliers", {})
    key = region.upper()
    if delay is not None:
        d_key = f"{key}_D{int(delay)}"
        if d_key in overrides:
            return float(overrides[d_key])
    if key in overrides:
        return float(overrides[key])
    if key == "DEU" and delay is not None and int(delay) == 0:
        return 1.9
    return {"DEU": 1.8}.get(key, 1.0)


def load_carry_expressions(carry_path: str | Path | None) -> list[dict[str, Any]]:
    """Load leftover <4 expressions from a carry-forward JSON file."""
    if not carry_path:
        return []
    p = Path(carry_path)
    if not p.is_file():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return list(data) if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_carry_expressions(carry_path: str | Path | None, items: Sequence[dict[str, Any]]) -> None:
    """Persist leftover <4 expressions to a carry-forward JSON file."""
    if not carry_path:
        return
    p = Path(carry_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(list(items), ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# KB / allocator learning writeback (P2 / A1): rule & weapon usage telemetry.
# ---------------------------------------------------------------------------

def record_rule_usage(
    *,
    region: str,
    rules: dict[str, int],
    cfg: dict[str, Any] | None = None,
    side_path: str | Path | None = None,
) -> Path:
    """Append rule/weapon usage counts to a JSON side-table (no DB schema change).

    Feeds the KB/decision-tree and Thompson allocator with which rules/weapons
    are actually being proposed over time. Pure telemetry — never a platform action.
    """
    full_cfg = cfg if cfg is not None else load_settings()
    raw_path = side_path or full_cfg.get("knowledge_base", {}).get(
        "rule_usage_side_table", "kb/memory/rule_usage.json"
    )
    p = Path(raw_path)
    if not p.is_absolute():
        p = PACKAGE_ROOT / p
    p.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {}
    if p.is_file():
        try:
            data = dict(json.loads(p.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            data = {}
    bucket = data.setdefault(str(region).upper(), {})
    for rule, n in rules.items():
        bucket[str(rule)] = int(bucket.get(str(rule), 0)) + int(n)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return p

# ---------------------------------------------------------------------------
# Adapter / storage construction
# ---------------------------------------------------------------------------

def resolve_db_path(*, dry_run: bool, db_path: str | Path | None = None) -> Path:
    if db_path:
        return Path(db_path)
    return DEFAULT_DATA_DIR / ("wqb_dry_run_state.db" if dry_run else "wqb_state.db")


def make_storage_and_adapter(
    cfg: dict[str, Any],
    *,
    dry_run: bool,
    db_path: str | Path | None = None,
) -> tuple[StorageManager, Any]:
    """Build (storage, adapter). In dry-run uses the offline DryRunWQBAdapter."""
    from wqb_harness.core.dry_run_adapter import DryRunWQBAdapter

    db = resolve_db_path(dry_run=dry_run, db_path=db_path)
    # Multiple wave workers may initialize the same SQLite file at once.
    # Retry schema init on transient "database is locked" with jitter.
    storage: StorageManager | None = None
    last_exc: Exception | None = None
    for attempt in range(8):
        try:
            storage = StorageManager(db_path=db, config=cfg)
            break
        except sqlite3.OperationalError as exc:
            last_exc = exc
            if "locked" not in str(exc).lower():
                raise
            time.sleep(0.25 * (attempt + 1) + random.uniform(0, 0.2))
    if storage is None:
        raise last_exc  # type: ignore[misc]
    if dry_run:
        adapter = DryRunWQBAdapter(data_dir=db.parent, config=cfg)
        adapter.attach_storage(storage)
    else:
        adapter = WQBAdapter(config=cfg, storage=storage)
    return storage, adapter


def record_results(
    storage: StorageManager,
    results: Iterable[SimResult],
    *,
    dataset_id: str,
    cfg: dict[str, Any] | None = None,
    parent_alpha_id: str | None = None,
) -> dict[str, int]:
    """Persist simulation results under strict RA gating.

    - ``FULL`` mode: ``fail_ra_count == 0`` -> ``PENDING_REVIEW`` (never auto-blue,
      never submit); all others -> ``SIMULATED``.
    - ``QUICK`` mode: never sets ``PENDING_REVIEW``; marks ``QUICK_CANDIDATE`` when
      metrics clear ``quick_mode.candidate_min_sharpe`` & ``candidate_min_fitness``,
      else ``QUICK_SIMULATED``.
    """
    counters = {"recorded": 0, "zero_fail": 0, "errors": 0, "high_sharpe": 0, "quick_candidates": 0}
    strict_names = None
    quick_cfg = (cfg or {}).get("quick_mode") or {}
    cand_sh = float(quick_cfg.get("candidate_min_sharpe", 1.25))
    cand_fit = float(quick_cfg.get("candidate_min_fitness", 0.70))
    if cfg is not None:
        strict_names = set(cfg.get("ra_strict_check_names", [])) or None
    for res in results:
        if res.alpha_id is None:
            counters["errors"] += 1
            logger.warning("  ERR: %s | %s", res.raw_error, res.expression[:70])
            continue
        fail_cnt, _failed, _diag = evaluate_ra_checks(res.checks or [], strict_names)
        sh = float(getattr(res, "sharpe", None) or 0.0)
        fit = float(getattr(res, "fitness", None) or 0.0)
        is_quick = str(getattr(res.settings, "simulation_mode", "FULL")).upper() == "QUICK"
        if is_quick:
            if sh >= cand_sh and fit >= cand_fit:
                status = "QUICK_CANDIDATE"
                tier = 1
                counters["quick_candidates"] += 1
            else:
                status = "QUICK_SIMULATED"
                tier = 0
        else:
            status = "PENDING_REVIEW" if fail_cnt == 0 else "SIMULATED"
            tier = 2 if fail_cnt == 0 else 1
        storage.record_sim_result(
            res,
            dataset_id=dataset_id,
            parent_alpha_id=parent_alpha_id,
            fail_ra_count=fail_cnt,
            status=status,
            tier=tier,
        )
        counters["recorded"] += 1
        if not is_quick and fail_cnt == 0:
            counters["zero_fail"] += 1
        if sh >= 1.50:
            counters["high_sharpe"] += 1
    return counters
