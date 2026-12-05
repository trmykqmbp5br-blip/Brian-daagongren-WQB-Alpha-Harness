"""Elastic multi-simulation batch packing (post Exact-4).

``pack_exact_batches`` / ``load_wave_batches`` used to hard-code 4. The batch window
now comes from :mod:`wqb_harness.core.batch_policy`, which reads
``simulation.min/default/max_batch_size`` plus the optional per-region override and the
tighter GLB cap. A batch is legal for any length in ``[min, max]``, so a remainder of 2
or 3 is simulated instead of being thrown away.
"""
from __future__ import annotations

import hashlib
import json
import logging
import random
import sqlite3
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from wqb_harness.core.batch_policy import (
    MAX_BATCH_SIZE,
    MIN_BATCH_SIZE,
    batch_bounds,
    chunk_expressions,
    describe_batch_policy,
    resolve_batch_size,
)
from wqb_harness.core.config import DEFAULT_DATA_DIR, PACKAGE_ROOT, load_settings
from wqb_harness.core.gates import evaluate_ra_checks, is_dead_or_invalid_alpha
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.overfit import deflated_sharpe
from wqb_harness.core.portfolio_score import PortfolioBaseline, score_and_store
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.core.storage.schema import compute_alpha_md5 as _compute_md5  # noqa: F401
from wqb_harness.core.wqb_adapter import WQBAdapter, _basic_extract_fields

logger = logging.getLogger("wqb_harness.payout_common")

__all__ = [
    "MAX_BATCH_SIZE",
    "MIN_BATCH_SIZE",
    "batch_bounds",
    "chunk_expressions",
    "compute_batch_seal",
    "describe_batch_policy",
    "extract_fields",
    "load_carry_expressions",
    "load_wave_batches",
    "make_batch",
    "pack_sim_batches",
    "resolve_batch_size",
    "settings_from_dict",
    "settings_signature",
    "verify_batch_seal",
]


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


def compute_batch_seal(batch: dict[str, Any]) -> str:
    """Compute the deterministic SHA-256 seal for one wave batch.

    The seal covers the expression LIST, so it stays correct for any batch length.
    """
    canonical = json.dumps(
        {
            "v": "WQB_SEAL_V1",
            "dataset_id": str(batch.get("dataset_id") or ""),
            "settings": settings_to_dict(settings_from_dict(batch.get("settings") or {})),
            "expressions": list(batch.get("expressions") or []),
            "producer": str(batch.get("producer") or "wqb_harness"),
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_batch_seal(batch: dict[str, Any]) -> bool:
    """Return True iff batch carries a valid WQB_SEAL_V1 batch_seal."""
    seal = batch.get("batch_seal")
    if not seal:
        return False
    return str(seal) == compute_batch_seal(batch)


def make_batch(
    expressions: Sequence[str],
    settings: SimSettings,
    dataset_id: str,
    **extra: Any,
) -> dict[str, Any]:
    """Create one sealed wave batch dict (caller must supply a legal batch length)."""
    batch: dict[str, Any] = {
        "dataset_id": dataset_id,
        "settings": settings_to_dict(settings),
        "expressions": list(expressions),
    }
    batch.update(extra)
    batch.setdefault("producer", str(extra.get("rule") or "wqb_harness"))
    batch["batch_seal"] = compute_batch_seal(batch)
    return batch


def _stage_profile(expr: str) -> tuple[int, tuple[str, ...]]:
    """Coarse ``(stage, fields)`` signature used to group similar expressions.

    KB 35026543165335 measured same-field multi-simulation at roughly 1:3 versus
    serial, because the platform reloads the field panel per batch. Grouping by
    (stage, field set) keeps each batch inside one data panel instead of mixing
    unrelated fields into the same request.

    Stage = highest transformation tier present: group ops (2) beat pure time-series
    ops (1), which beat a bare signal (0). This is only an ORDERING hint - the
    batch contents, batch length and seals are unchanged.
    """
    text = str(expr or "")
    has_group = any(f"{op}(" in text for op in _GROUP_OPS)
    has_ts = any(f"{op}(" in text for op in _TS_OPS)
    stage = 2 if has_group else (1 if has_ts else 0)
    try:
        fields = tuple(sorted(extract_fields(text)))
    except Exception:
        fields = ()
    return stage, fields


_GROUP_OPS: tuple[str, ...] = (
    "group_neutralize", "group_rank", "group_zscore", "group_mean", "group_scale",
    "group_backfill", "group_sum", "group_std_dev", "group_max", "group_min",
)
_TS_OPS: tuple[str, ...] = (
    "ts_rank", "ts_zscore", "ts_mean", "ts_std_dev", "ts_delta", "ts_decay_linear",
    "ts_corr", "ts_sum", "ts_min", "ts_max", "ts_delay", "ts_arg_max", "ts_arg_min",
)


def pack_sim_batches(
    expressions: Sequence[str],
    settings: SimSettings,
    dataset_id: str,
    *,
    batch_size: int | None = None,
    cfg: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Pack expressions into sealed batches sized for the region.

    Returns ``(batches, remainder)``. ``remainder`` is non-zero only when fewer than
    ``min_batch_size`` expressions are left over - they are reported so the caller can
    carry them forward instead of pretending they were simulated.
    """
    full_cfg = cfg if cfg is not None else load_settings()
    region = getattr(settings, "region", "") or ""
    min_size, default_size, max_size = batch_bounds(full_cfg, region)
    size = int(batch_size or default_size)
    size = max(min_size, min(size, max_size))

    # KB 35026543165335: same-field / same-stage multi-simulation is ~3x faster,
    # because the platform reloads the field panel per batch. Pack each
    # (stage, field-set) RUN on its own so a wide batch never mixes two data panels;
    # only sub-minimum tails are joined across runs (better than dropping them).
    ordered = [str(e) for e in sorted(expressions, key=lambda e: (_stage_profile(e), str(e)))]
    runs: list[list[str]] = []
    for expr in ordered:
        sig = _stage_profile(expr)
        if runs and _stage_profile(runs[-1][0]) == sig:
            runs[-1].append(expr)
        else:
            runs.append([expr])

    chunks: list[list[str]] = []
    tail: list[str] = []
    for run in runs:
        run_chunks, run_tail = chunk_expressions(run, size, min_size=min_size)
        chunks.extend(run_chunks)
        tail.extend(run_tail)
    if tail:
        tail_chunks, leftover = chunk_expressions(tail, size, min_size=min_size)
        chunks.extend(tail_chunks)
        remainder_exprs = leftover
    else:
        remainder_exprs = []
    remainder = len(remainder_exprs)
    if remainder:
        logger.warning(
            "batch packing left %d expression(s) below min_batch_size=%d for %s; "
            "carry them forward",
            remainder, min_size, dataset_id,
        )
    batches = [make_batch(chunk, settings, dataset_id) for chunk in chunks]
    return batches, remainder


def pack_exact_batches(
    expressions: Sequence[str],
    settings: SimSettings,
    dataset_id: str,
) -> tuple[list[dict[str, Any]], int]:
    """Backward-compatible alias for :func:`pack_sim_batches` (name predates the change)."""
    return pack_sim_batches(expressions, settings, dataset_id)


def load_wave_batches(
    paths: Sequence[str | Path],
    *,
    require_seal: bool = False,
    cfg: dict[str, Any] | None = None,
    region: str | None = None,
) -> list[dict[str, Any]]:
    """Load and validate wave JSON files (a batch list or ``{"batches": [...]}``).

    Every batch is checked against the elastic window ``2 <= len(expressions) <= max``
    for its own region (taken from the batch settings unless ``region`` is given).
    """
    full_cfg = cfg if cfg is not None else load_settings()
    batches: list[dict[str, Any]] = []
    for raw_path in paths:
        path = Path(raw_path)
        data = json.loads(path.read_text(encoding="utf-8"))
        wave_meta: dict[str, Any] = {}
        if isinstance(data, dict):
            if isinstance(data.get("batches"), list):
                wave_meta = dict(data.get("wave_meta") or {})
                data = data["batches"]
            else:
                data = [data]
        if not isinstance(data, list):
            raise ValueError(f"Wave file must contain a JSON list of batches: {path}")
        for idx, batch in enumerate(data, 1):
            if wave_meta:
                for mk in ("envelope_id", "envelope_sha256"):
                    if wave_meta.get(mk):
                        batch.setdefault(mk, wave_meta[mk])
            exprs = batch.get("expressions")
            if not isinstance(exprs, list):
                raise ValueError(f"{path} batch #{idx}: 'expressions' must be a list")
            batch_region = str(
                region
                or (batch.get("settings") or {}).get("region")
                or ""
            )
            min_size, _default, max_size = batch_bounds(full_cfg, batch_region)
            if not (min_size <= len(exprs) <= max_size):
                raise ValueError(
                    f"{path} batch #{idx}: expected {min_size}..{max_size} expressions "
                    f"for region {batch_region or 'DEFAULT'}, got {len(exprs)}. "
                    "Single-simulation runs are forbidden."
                )
            if require_seal and not verify_batch_seal(batch):
                raise ValueError(
                    f"{path} batch #{idx}: unsealed or tampered wave batch rejected. "
                    "Generate waves via wqb_harness prepare/ingest/compile commands rather than hand-writing wave JSON."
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

def _resolve_rule_usage_path(
    cfg: dict[str, Any] | None = None,
    side_path: str | Path | None = None,
) -> Path:
    full_cfg = cfg if cfg is not None else load_settings()
    raw_path = side_path or full_cfg.get("knowledge_base", {}).get(
        "rule_usage_side_table", "kb/memory/rule_usage.json"
    )
    p = Path(raw_path)
    if not p.is_absolute():
        p = PACKAGE_ROOT / p
    return p


def _normalize_rule_entry(val: Any) -> dict[str, Any]:
    if isinstance(val, dict):
        return {
            "proposed": int(val.get("proposed", 0)),
            "simulated": int(val.get("simulated", 0)),
            "zero_fail": int(val.get("zero_fail", 0)),
            "quick_candidates": int(val.get("quick_candidates", 0)),
            "avg_sharpe": float(val.get("avg_sharpe", 0.0)),
        }
    return {
        "proposed": int(val or 0),
        "simulated": 0,
        "zero_fail": 0,
        "quick_candidates": 0,
        "avg_sharpe": 0.0,
    }


def load_rule_usage(
    region: str,
    cfg: dict[str, Any] | None = None,
    side_path: str | Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Load rule/weapon usage and outcome telemetry for ``region``."""
    p = _resolve_rule_usage_path(cfg=cfg, side_path=side_path)
    if not p.is_file():
        return {}
    try:
        raw = dict(json.loads(p.read_text(encoding="utf-8")))
    except (ValueError, OSError):
        return {}
    reg = str(region).upper()
    bucket = raw.get(reg) or {}
    outcomes = (raw.get("_outcomes") or {}).get(reg) or {}
    keys = set(bucket.keys()) | set(outcomes.keys())
    merged: dict[str, dict[str, Any]] = {}
    for k in keys:
        entry = _normalize_rule_entry(outcomes.get(k) if k in outcomes else bucket.get(k))
        if k in bucket and not isinstance(bucket.get(k), dict):
            entry["proposed"] = int(bucket.get(k) or 0)
        merged[str(k)] = entry
    return merged


def record_rule_usage(
    *,
    region: str,
    rules: dict[str, int],
    cfg: dict[str, Any] | None = None,
    side_path: str | Path | None = None,
) -> Path:
    """Append rule/weapon proposal counts to a JSON side-table (plain int values for backward compatibility)."""
    p = _resolve_rule_usage_path(cfg=cfg, side_path=side_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {}
    if p.is_file():
        try:
            data = dict(json.loads(p.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            data = {}
    bucket = data.setdefault(str(region).upper(), {})
    for rule, n in rules.items():
        prev = bucket.get(str(rule), 0)
        prev_n = int(prev.get("proposed", 0)) if isinstance(prev, dict) else int(prev or 0)
        bucket[str(rule)] = prev_n + int(n)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def record_rule_outcome(
    *,
    region: str,
    rule: str,
    simulated: int,
    zero_fail: int,
    quick_candidates: int,
    sharpes: Sequence[float] = (),
    cfg: dict[str, Any] | None = None,
    side_path: str | Path | None = None,
) -> Path:
    """Record actual simulation outcomes (simulated, zero_fail, quick_candidates, avg_sharpe) under `_outcomes`."""
    p = _resolve_rule_usage_path(cfg=cfg, side_path=side_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {}
    if p.is_file():
        try:
            data = dict(json.loads(p.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            data = {}
    reg = str(region).upper()
    outcomes_bucket = data.setdefault("_outcomes", {}).setdefault(reg, {})
    entry = _normalize_rule_entry(outcomes_bucket.get(str(rule)))
    prev_sim = entry["simulated"]
    new_sim = prev_sim + int(simulated)
    if sharpes and new_sim > 0:
        cur_sum = entry["avg_sharpe"] * prev_sim + sum(float(s) for s in sharpes)
        entry["avg_sharpe"] = round(cur_sum / float(prev_sim + len(sharpes)), 4)
    entry["simulated"] = new_sim
    entry["zero_fail"] += int(zero_fail)
    entry["quick_candidates"] += int(quick_candidates)
    outcomes_bucket[str(rule)] = entry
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


def _compute_dsr_for_result(
    storage: StorageManager,
    res: SimResult,
    dataset_id: str,
) -> float | None:
    if not res.pnl_series or len(res.pnl_series) < 10:
        return None
    ordered = [float(v) for _, v in sorted(res.pnl_series.items(), key=lambda kv: kv[0])]
    daily_rets = [ordered[i] - ordered[i - 1] for i in range(1, len(ordered))]
    if len(daily_rets) < 2:
        return None
    with storage._connect() as conn:
        rows = conn.execute(
            "SELECT sharpe FROM alphas_record WHERE region = ? AND dataset_id = ? AND sharpe IS NOT NULL",
            (res.settings.region.upper(), dataset_id),
        ).fetchall()
    trial_sharpes = [float(r[0]) for r in rows if r[0] is not None]
    if res.sharpe is not None:
        trial_sharpes.append(float(res.sharpe))
    try:
        return round(float(deflated_sharpe(daily_rets, trial_sharpes)), 4)
    except Exception:
        return None


def record_results(
    storage: StorageManager,
    results: Iterable[SimResult],
    *,
    dataset_id: str,
    cfg: dict[str, Any] | None = None,
    parent_alpha_id: str | None = None,
    parent_alpha_ids_per_item: Sequence[Sequence[str]] | None = None,
    optimization_meta_per_item: Sequence[dict[str, Any] | None] | None = None,
    slot_type: str = "RA",
    rule_name: str | None = None,
) -> dict[str, int]:
    """Persist simulation results under strict RA gating & dead-alpha filtering.

    - ``FULL`` mode: dead alphas -> ``REJECTED``; ``fail_ra_count == 0`` -> ``PROMISING``
      (must pass ``FinalAuditorPipeline`` before becoming ``PENDING_REVIEW``); others -> ``SIMULATED``.
    - ``QUICK`` mode: dead alphas -> ``QUICK_SIMULATED`` (never promoted); metrics clearing
      ``quick_mode.candidate_min_sharpe`` & ``candidate_min_fitness`` -> ``QUICK_CANDIDATE``.
    """
    counters = {
        "recorded": 0,
        "zero_fail": 0,
        "errors": 0,
        "high_sharpe": 0,
        "quick_candidates": 0,
        "dead_filtered": 0,
    }
    full_cfg = cfg if cfg is not None else load_settings()
    strict_names = set(full_cfg.get("ra_strict_check_names", [])) or None
    quick_cfg = full_cfg.get("quick_mode") or {}
    # V5: the fallbacks must equal the shipped settings.yaml values. They used to be
    # 1.25 / 0.70, i.e. the pre-2026 thresholds, so ANY caller whose config was
    # missing the key silently graded against the old, unreachable bar.
    cand_sh = float(quick_cfg.get("candidate_min_sharpe", 0.80))
    cand_fit = float(quick_cfg.get("candidate_min_fitness", 0.50))
    baseline_cache: dict[str, PortfolioBaseline] = {}

    for idx, res in enumerate(results):
        if res.alpha_id is None:
            counters["errors"] += 1
            logger.warning("  ERR: %s | %s", res.raw_error, res.expression[:70])
            continue
        fail_cnt, _failed, _diag = evaluate_ra_checks(res.checks or [], strict_names)
        sh = float(getattr(res, "sharpe", None) or 0.0)
        fit = float(getattr(res, "fitness", None) or 0.0)
        is_quick = str(getattr(res.settings, "simulation_mode", "FULL")).upper() == "QUICK"
        is_dead, _dead_reason = is_dead_or_invalid_alpha(res, full_cfg)
        if is_dead:
            counters["dead_filtered"] += 1

        if is_quick:
            cand_dly = int(getattr(res.settings, "delay", 1))
            if cand_dly == 0:
                eff_cand_sh = float(quick_cfg.get("candidate_d0_min_sharpe", 1.35))
                eff_cand_fit = float(quick_cfg.get("candidate_d0_min_fitness", 0.80))
            else:
                eff_cand_sh = cand_sh
                eff_cand_fit = cand_fit
            has_hard_fail = any(
                isinstance(c, dict)
                and str(c.get("name") or "").strip().upper() in {"CONCENTRATED_WEIGHT", "UNITS"}
                and str(c.get("result") or "").strip().upper() == "FAIL"
                for c in (res.checks or [])
            )
            if not is_dead and not has_hard_fail and sh >= eff_cand_sh and fit >= eff_cand_fit:
                status = "QUICK_CANDIDATE"
                tier = 1
                counters["quick_candidates"] += 1
            else:
                status = "QUICK_SIMULATED"
                tier = 0
        else:
            if is_dead:
                status = "REJECTED"
                tier = 1
            elif fail_cnt == 0:
                status = "PROMISING"
                tier = 2
            else:
                status = "SIMULATED"
                tier = 1

        item_pids: list[str] | None = None
        if parent_alpha_ids_per_item and idx < len(parent_alpha_ids_per_item):
            pids = [str(p) for p in parent_alpha_ids_per_item[idx] if p]
            if pids:
                item_pids = pids
        item_parent = item_pids[0] if item_pids else parent_alpha_id
        dsr_val = None if is_quick else _compute_dsr_for_result(storage, res, dataset_id)

        storage.record_sim_result(
            res,
            dataset_id=dataset_id,
            parent_alpha_id=item_parent,
            parent_alpha_ids=item_pids,
            fail_ra_count=fail_cnt,
            status=status,
            tier=tier,
            template_id=rule_name,
            slot_type=slot_type,
            dsr=dsr_val,
        )
        if not is_quick and item_pids and (rule_name or "").startswith("promote_quick"):
            with storage._connect() as conn:
                conn.execute(
                    f"UPDATE alphas_record SET status = 'QUICK_PROMOTED' "
                    f"WHERE alpha_id IN ({','.join('?' for _ in item_pids)}) "
                    f"AND status IN ('QUICK_CANDIDATE', 'QUICK_SIMULATED')",
                    list(item_pids),
                )
        if not is_quick and res.alpha_id and res.pnl_series:
            reg_key = res.settings.region.upper()
            if reg_key not in baseline_cache:
                baseline_cache[reg_key] = PortfolioBaseline.from_storage(storage, full_cfg, region=reg_key)
            try:
                score_and_store(storage, baseline_cache[reg_key], res, res.expression)
            except Exception as exc:
                logger.debug("[record_results] portfolio_score skipped for %s: %s", res.alpha_id, exc)

        if not is_quick and res.alpha_id and optimization_meta_per_item and idx < len(optimization_meta_per_item):
            om = optimization_meta_per_item[idx]
            if isinstance(om, dict) and om.get("parent_alpha_id") and om.get("tactic_signature"):
                try:
                    from wqb_harness.core.kb_store import KBStore
                    from wqb_harness.core.task_exchange import TaskExchange
                    from wqb_harness.pipelines.delta_distiller import DeltaDistillerPipeline, evaluate_delta_gate

                    p_aid = str(om["parent_alpha_id"])
                    p_row = storage.get_alpha_by_id(p_aid) or {}
                    p_sh = p_row.get("sharpe")
                    p_mgn = normalize_margin_bps(p_row.get("margin")) if p_row.get("margin") is not None else None
                    p_ra = p_row.get("fail_ra_count")
                    p_sc = p_row.get("self_corr")
                    c_mgn = normalize_margin_bps(getattr(res, "margin_bps", None))
                    c_sc = (storage.get_alpha_by_id(str(res.alpha_id)) or {}).get("self_corr")
                    run_rec = {
                        "region": res.settings.region.upper(),
                        "category": str(om.get("category") or dataset_id),
                        "dataset_id": dataset_id,
                        "parent_alpha_id": p_aid,
                        "child_alpha_id": str(res.alpha_id),
                        "symptom_code": str(om.get("symptom_code") or "WEAK_SHARPE_WITH_POTENTIAL"),
                        "tactic_signature": str(om["tactic_signature"]),
                        "parent_sharpe": p_sh,
                        "child_sharpe": res.sharpe,
                        "parent_margin_bps": p_mgn,
                        "child_margin_bps": c_mgn,
                        "parent_fail_ra_count": p_ra,
                        "child_fail_ra_count": fail_cnt,
                        "parent_self_corr": p_sc,
                        "child_self_corr": c_sc,
                    }
                    passed_dg, _dg_reason = evaluate_delta_gate(run_rec, full_cfg)
                    storage.record_optimization_run(
                        task_id=str(om.get("task_id") or f"evolve_{dataset_id}"),
                        region=run_rec["region"],
                        category=run_rec["category"],
                        dataset_id=dataset_id,
                        parent_alpha_id=p_aid,
                        symptom_code=run_rec["symptom_code"],
                        slot_index=int(om.get("slot_index") or (idx + 1)),
                        slot_type=str(om.get("slot_type") or "convergent"),
                        prescription_id=om.get("prescription_id"),
                        tactic_signature=run_rec["tactic_signature"],
                        child_expression=res.expression,
                        child_alpha_id=str(res.alpha_id),
                        parent_sharpe=p_sh,
                        child_sharpe=res.sharpe,
                        parent_margin_bps=p_mgn,
                        child_margin_bps=c_mgn,
                        parent_fail_ra_count=p_ra,
                        child_fail_ra_count=fail_cnt,
                        parent_self_corr=p_sc,
                        child_self_corr=c_sc,
                        delta_gate_passed=passed_dg,
                        distilled=False,
                    )
                    distiller = DeltaDistillerPipeline(
                        storage, KBStore(config=full_cfg), TaskExchange(config=full_cfg), config=full_cfg,
                    )
                    distiller.evaluate_and_track_streak(run_rec)
                except Exception as exc:
                    logger.warning("[record_results] optimization_runs/DeltaDistiller telemetry warning: %s", exc)

        counters["recorded"] += 1
        if not is_quick and not is_dead and fail_cnt == 0:
            counters["zero_fail"] += 1
        if sh >= 1.50:
            counters["high_sharpe"] += 1
    return counters
