"""Task 1: WQB API Adapter with legacy wrapper delegation, elastic batching, and 300s ProdCorrLock.

Delegates authentication, session handling, and core WQB endpoints to the existing
production-verified wrappers under ``D:\\打工人`` (``brain_runtime.py`` and ``ace_lib.py``)
when available, while enforcing Phase 1 harness guardrails:
  - Elastic multi-simulation batch window (2..10, GLB 2..5; ``BatchSizeError`` outside it)
  - 300s cross-process reserve-slot physical lock for ``check_prod_correlation``
  - No ``submit_alpha`` method exposed in Phase 1 (only ``mark_alpha_blue``)
"""
from __future__ import annotations

import ast
import json
import logging
import os
import re
import sys
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping

import pandas as pd
import requests

from wqb_harness.core.auth import create_session
from wqb_harness.core.brain_api import (
    cancel_simulation as api_cancel_simulation,
    get_alpha_pnl as api_get_alpha_pnl,
    get_alpha_yearly_stats as api_get_alpha_yearly_stats,
    get_daily_simulation_activity as api_get_daily_simulation_activity,
    get_datafields as api_get_datafields,
    get_operators as api_get_operators,
    get_self_corr as api_get_self_corr,
    get_power_pool_corr as api_get_power_pool_corr,
    get_alpha_daily_pnl as api_get_alpha_daily_pnl,
    get_prod_corr as api_get_prod_corr,
    get_prod_corr_with_headers as api_get_prod_corr_with_headers,
    get_simulation_options as api_get_simulation_options,
    get_simulation_result_json as api_get_simulation_result,
    multisimulation_progress as api_multisimulation_progress,
    set_alpha_properties as api_set_alpha_properties,
    start_simulation as api_start_simulation,
)
from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.http_client import (
    BrainHttp,
    RetryPolicy,
    SimSlotPool,
    WQBAuthError,
    WQBConcurrencyLimitError,
    WQBHttpError,
    WQBPollTimeoutError,
    WQBRateLimitError,
    WQBQuotaExceededError,
)
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.official_settings import (
    OfficialSettingsError,
    build_snapshot as build_sim_options_snapshot,
    filter_legal_neutralizations,
    validate_settings as validate_official_settings,
)

logger = logging.getLogger(__name__)

BRAIN_API_URL = "https://api.worldquantbrain.com"
import os
DEFAULT_LEGACY_ROOT = Path(
    os.environ.get("WQB_LEGACY_ROOT", r"D:\打工人")
)  # deprecated: credentials data source only; env-overridable
_GROUP_BUILTINS = {"market", "sector", "industry", "subindustry", "country", "exchange"}


class BatchSizeError(ValueError):
    """Raised when a multi-simulation batch falls outside the configured window."""


def _basic_extract_fields(expression: str) -> set[str]:
    """Lightweight AST/regex fallback field extractor (no legacy imports)."""
    if not expression or not expression.strip():
        return set()
    cleaned = expression.replace("&&", " and ").replace("||", " or ")
    try:
        tree = ast.parse(cleaned, mode="exec")
    except SyntaxError:
        tokens = set(re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b", expression))
        return {t for t in tokens if t not in _GROUP_BUILTINS and not t.startswith("ts_")}
    call_names: set[str] = set()
    assigned_names: set[str] = set()
    loaded_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            call_names.add(node.func.id)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assigned_names.add(target.id)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            loaded_names.add(node.id)
    return {
        name
        for name in (loaded_names - call_names - assigned_names)
        if name.lower() not in _GROUP_BUILTINS and name not in {"True", "False", "None", "nan"}
    }


@contextmanager
def _os_file_lock(mutex_path: Path, poll_interval: float = 0.05) -> Iterator[None]:
    """Cross-platform exclusive OS file lock (Windows msvcrt / POSIX fcntl)."""
    mutex_path.parent.mkdir(parents=True, exist_ok=True)
    fh = mutex_path.open("a+b")
    try:
        # Ensure at least 1 byte exists for Windows msvcrt.locking
        fh.seek(0, os.SEEK_END)
        if fh.tell() == 0:
            fh.write(b"\x00")
            fh.flush()
        fh.seek(0)

        if os.name == "nt":
            import msvcrt

            while True:
                try:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(poll_interval)
            try:
                yield
            finally:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:  # pragma: no cover - POSIX path
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


class ProdCorrBusy(RuntimeError):
    """S3: the 300s ProdCorr slot is occupied and the caller refused to wait.

    Mapped to exit code 75 / ``PRODCORR_LOCK_BUSY`` by the CLI. This is a BUSY
    signal, not a failure: the candidate is untouched and the orchestrator is
    expected to retry it after ``retry_after_s``.
    """

    def __init__(self, *, retry_after_s: float) -> None:
        super().__init__(
            f"PRODCORR_LOCK_BUSY retry_after_s={int(round(float(retry_after_s)))}"
        )
        self.retry_after_s = float(retry_after_s)


class ProdCorrLock:
    """Cross-process 300s physical cooldown lock using atomic reserve-slot timestamps.

    Acquires an OS-level exclusive lock only for the brief read-compute-write critical
    section on ``lock_path``, reserving ``target_time = max(now, last_time + cooldown)``,
    then releases the lock and sleeps until ``target_time``. This guarantees strictly
    ``>= cooldown_seconds`` spacing across concurrent processes without holding the file
    lock during long sleeps.
    """

    def __init__(
        self,
        lock_path: str | Path | None = None,
        cooldown_seconds: float = 30.0,
        *,
        min_remaining_buffer: int = 3,
        adaptive_min_spacing_s: float = 1.5,
        time_fn: Callable[[], float] | None = None,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        self.lock_path = Path(lock_path) if lock_path else (DEFAULT_DATA_DIR / "prod_corr_last_time.lock")
        self.mutex_path = self.lock_path.with_name(self.lock_path.name + ".mutex")
        self.cooldown_seconds = float(cooldown_seconds)
        self.min_remaining_buffer = int(min_remaining_buffer)
        self.adaptive_min_spacing_s = float(adaptive_min_spacing_s)
        self._time_fn = time_fn or time.time
        self._sleep_fn = sleep_fn or time.sleep

    def _read_last_timestamp(self) -> float:
        if not self.lock_path.exists():
            return 0.0
        raw = self.lock_path.read_text(encoding="utf-8").strip()
        if not raw:
            return 0.0
        try:
            return float(raw)
        except ValueError:
            return 0.0

    def _write_timestamp(self, ts: float) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("w", encoding="utf-8") as fh:
            fh.write(f"{ts:.6f}\n")
            fh.flush()
            os.fsync(fh.fileno())

    def reserve(self) -> tuple[float, float]:
        """Reserve the next slot: return ``(wait_seconds, target_ts)`` WITHOUT sleeping.

        S3: split out of :meth:`acquire` so a caller can decide how long it is
        willing to wait. A miner that must never block the orchestrator needs to
        see "the lock is busy for another 240s" and leave immediately, instead of
        parking the whole process for four minutes.
        """
        with _os_file_lock(self.mutex_path):
            now = float(self._time_fn())
            last_ts = self._read_last_timestamp()
            if last_ts > 0.0:
                next_allowed = last_ts + self.cooldown_seconds
                target_ts = max(now, next_allowed)
            else:
                target_ts = now
            wait_seconds = max(0.0, target_ts - now)
            self._write_timestamp(target_ts)
        return wait_seconds, target_ts

    def acquire(self, *, timeout_s: float | None = None) -> float:
        """Reserve the next allowed ProdCorr slot and sleep if cooldown has not elapsed.

        ``timeout_s`` bounds how long we are willing to WAIT for the slot. When the
        remaining cooldown is longer than that, this raises :class:`ProdCorrBusy`
        immediately and RESTORES the previous reservation, so a caller that gives
        up cannot burn the next slot for everybody else.

        Returns:
            Number of seconds waited (0.0 if immediately allowed).
        """
        wait_seconds, target_ts = self.reserve()
        if timeout_s is not None and wait_seconds > float(timeout_s):
            # Put the reservation back: our abandoned claim must not delay the
            # process that actually intends to use the slot.
            with _os_file_lock(self.mutex_path):
                if abs(self._read_last_timestamp() - target_ts) < 1e-6:
                    self._write_timestamp(target_ts - self.cooldown_seconds
                                          if target_ts - self.cooldown_seconds > 0 else 0.0)
            raise ProdCorrBusy(retry_after_s=float(wait_seconds))
        if wait_seconds > 0.0:
            self._sleep_fn(wait_seconds)
        return wait_seconds

    # --- Gap 4 stage 4: slow-response circuit breaker ------------------------
    def record_latency(self, elapsed_s: float, *, cfg: dict[str, Any] | None = None) -> bool:
        """Record a PC call latency; if >2.5x median and >8s, open a 300s cooldown.

        Returns True when a breaker was triggered. Uses only stdlib statistics.
        """
        import statistics
        cfg = cfg or {}
        funnel = cfg.get("prodcorr_funnel") or {}
        mult = float(funnel.get("slow_response_multiplier", 2.5))
        min_s = float(funnel.get("slow_response_min_s", 8.0))
        cooldown = float(funnel.get("slow_response_cooldown_s", 300))
        hist_path = self.mutex_path.with_name(self.lock_path.name + ".latencies.json")
        try:
            history = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.exists() else []
        except (OSError, ValueError):
            history = []
        history = [float(x) for x in history[-9:]]
        # Need >=3 samples before a slow-response breaker can fire: a single
        # cached hit (~1s) followed by one normal call (~30s) is NOT a slowdown.
        median = statistics.median(history) if history else float(elapsed_s)
        tripped = (
            len(history) >= 3
            and float(elapsed_s) > mult * median
            and float(elapsed_s) > min_s
        )
        history.append(float(elapsed_s))
        try:
            hist_path.parent.mkdir(parents=True, exist_ok=True)
            hist_path.write_text(json.dumps(history[-10:]), encoding="utf-8")
        except OSError:
            pass
        if tripped:
            with _os_file_lock(self.mutex_path):
                now = float(self._time_fn())
                # reserve() adds self.cooldown_seconds on top of the written ts.
                # Write only the REMAINING part so the total wait is exactly
                # cooldown - no double counting from breaker + reserve().
                base = max(self._read_last_timestamp(), now)
                self._write_timestamp(base + max(0.0, cooldown - self.cooldown_seconds))
        return tripped

    @staticmethod
    def _first_header(norm: Mapping[str, Any], *names: str) -> Any:
        """Return the first present non-empty header among ``names`` (case-insensitive)."""
        for name in names:
            raw = norm.get(name)
            if raw is not None and str(raw).strip() != "":
                return raw
        return None

    def update_from_headers(self, headers: Mapping[str, Any] | None) -> float | None:
        """Adapt the next ProdCorr cooldown from WQB rate-limit response headers.

        Accepts both bare (``ratelimit-*``) and ``x-``-prefixed headers plus
        ``retry-after`` (BUG-03). The previous version only read the un-prefixed
        forms and silently ignored ``Retry-After`` on 429 responses.
        """
        norm = {str(k).lower(): v for k, v in (headers or {}).items()}
        raw_rem = self._first_header(norm, "ratelimit-remaining", "x-ratelimit-remaining")
        reset_raw = self._first_header(norm, "ratelimit-reset", "x-ratelimit-reset")
        retry_after_raw = self._first_header(norm, "retry-after")

        remaining: int | None = None
        if raw_rem is not None:
            try:
                remaining = int(float(raw_rem))
            except (TypeError, ValueError):
                remaining = None
        try:
            reset_s = float(reset_raw) if reset_raw is not None else 0.0
        except (TypeError, ValueError):
            reset_s = 0.0
        try:
            retry_after_s = float(retry_after_raw) if retry_after_raw is not None else 0.0
        except (TypeError, ValueError):
            retry_after_s = 0.0

        if remaining is None and retry_after_s <= 0.0:
            # A normal 200 with NO rate-limit / Retry-After headers is a healthy
            # response, not a reason to keep the long physical cooldown. Fall
            # back to the adaptive minimum spacing and go through the normal
            # effective_last_ts write so the next acquire() is short, not 300s.
            next_wait = min(self.cooldown_seconds, 10.0)
        elif remaining is None:
            # 429 without quota headers: purely honour Retry-After.
            next_wait = max(retry_after_s, self.adaptive_min_spacing_s)
        else:
            next_wait = (
                self.adaptive_min_spacing_s
                if remaining > self.min_remaining_buffer
                else max(reset_s + 1.0, self.adaptive_min_spacing_s)
            )
        if retry_after_s > 0.0:
            next_wait = max(next_wait, retry_after_s)

        with _os_file_lock(self.mutex_path):
            now = float(self._time_fn())
            existing_ts = self._read_last_timestamp()
            effective_last_ts = max(1e-6, now - self.cooldown_seconds + next_wait)
            # BUG-03: never pull a FUTURE reservation backwards. Another process may
            # already hold a later slot written by ``acquire()``; writing an earlier
            # timestamp would let both processes hit the API at once and trigger 429.
            # A timestamp that is already in the past reserves nothing, so the adaptive
            # pull-back (the whole point of the header-driven spacing) stays allowed.
            if existing_ts > now:
                final_ts = max(existing_ts, effective_last_ts)
            else:
                final_ts = effective_last_ts
            self._write_timestamp(final_ts)
        return next_wait


def _trim_pnl_to_4y(pnl: dict[str, float]) -> dict[str, float]:
    """Keep only dates >= max_date - 4y (platform SelfCorr window)."""
    if not pnl:
        return {}
    try:
        end = max(datetime.strptime(str(d)[:10], "%Y-%m-%d") for d in pnl)
        cutoff = end.replace(year=end.year - 4)
    except (ValueError, TypeError):
        return dict(pnl)
    return {d: v for d, v in pnl.items() if str(d)[:10] >= cutoff.strftime("%Y-%m-%d")}


def parse_pnl_payload(pnl_payload: Any) -> dict[str, float]:
    """Normalize WQB PnL payload (DataFrame or recordset JSON) to {YYYY-MM-DD: float}."""
    if pnl_payload is None:
        return {}

    if isinstance(pnl_payload, pd.DataFrame):
        if pnl_payload.empty:
            return {}
        df = pnl_payload.copy()
        pnl_col = "pnl" if "pnl" in df.columns else next(
            (c for c in df.columns if c not in {"alpha_id", "date"}), None
        )
        if pnl_col is None:
            return {}
        result: dict[str, float] = {}
        for idx, val in df[pnl_col].items():
            if pd.isna(val):
                continue
            date_str = idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10]
            result[date_str] = float(val)
        return dict(sorted(result.items()))

    if isinstance(pnl_payload, dict):
        records = pnl_payload.get("records")
        if isinstance(records, list):
            props = pnl_payload.get("schema", {}).get("properties", [])
            col_names = [p.get("name") for p in props if isinstance(p, dict)]
            date_idx = col_names.index("date") if "date" in col_names else 0
            pnl_idx = col_names.index("pnl") if "pnl" in col_names else 1
            result = {}
            for row in records:
                if not isinstance(row, (list, tuple)) or len(row) <= max(date_idx, pnl_idx):
                    continue
                val = row[pnl_idx]
                if val is None:
                    continue
                result[str(row[date_idx])[:10]] = float(val)
            return dict(sorted(result.items()))
        # Already {date: value}
        result = {}
        for k, v in pnl_payload.items():
            if isinstance(v, (int, float)):
                result[str(k)[:10]] = float(v)
        return dict(sorted(result.items()))

    return {}


def parse_prod_corr_payload(payload: Any) -> float:
    """Extract max production correlation float from ace_lib DataFrame or WQB JSON.

    Explicit numeric 0.0 is valid; empty/pending payloads raise ValueError so
    missing diagnostics are never fabricated into 0.0.
    """
    if isinstance(payload, bool):
        raise TypeError("Unsupported production correlation payload type: bool")
    if isinstance(payload, (int, float)):
        val = float(payload)
        if pd.isna(val):
            raise ValueError("NaN production correlation value (NEEDS_EVIDENCE)")
        return val

    if isinstance(payload, pd.DataFrame):
        if payload.empty:
            raise ValueError("Empty production correlation DataFrame (NEEDS_EVIDENCE)")
        for col in ("correlation", "prodCorrelation", "corr", "max"):
            if col in payload.columns:
                series = pd.to_numeric(payload[col], errors="coerce").dropna()
                if not series.empty:
                    return float(series.max())
        numeric_cols = payload.select_dtypes(include=["number"])
        if not numeric_cols.empty:
            val = float(numeric_cols.max().max())
            if not pd.isna(val):
                return val
        raise ValueError("Empty production correlation DataFrame (NEEDS_EVIDENCE)")

    if isinstance(payload, dict):
        schema = payload.get("schema")
        if isinstance(schema, dict) and schema.get("max") is not None:
            return float(schema["max"])
        if payload.get("max") is not None:
            return float(payload["max"])
        records = payload.get("records") or []
        if isinstance(records, list) and records:
            props = (schema or {}).get("properties", []) if isinstance(schema, dict) else []
            col_names = [p.get("name") for p in props if isinstance(p, dict)]
            corr_idx = None
            for cand in ("correlation", "prodCorrelation", "max"):
                if cand in col_names:
                    corr_idx = col_names.index(cand)
                    break
            vals: list[float] = []
            for row in records:
                if isinstance(row, (list, tuple)):
                    if corr_idx is not None and len(row) > corr_idx and row[corr_idx] is not None:
                        vals.append(float(row[corr_idx]))
                    else:
                        for item in row:
                            if isinstance(item, (int, float)) and not isinstance(item, bool) and -1.0 <= float(item) <= 1.0:
                                vals.append(float(item))
                elif isinstance(row, dict):
                    for key in ("correlation", "prodCorrelation", "max"):
                        if row.get(key) is not None:
                            vals.append(float(row[key]))
            if vals:
                return max(vals)
        raise ValueError("Empty or pending production correlation payload (NEEDS_EVIDENCE)")

    raise TypeError(f"Unsupported production correlation payload type: {type(payload).__name__}")


def _as_float_or_none(value: Any) -> float | None:
    """Coerce a platform numeric to float, or None when absent/non-numeric."""
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if out == out else None  # drop NaN


def _parse_alpha_detail_to_sim_result(
    detail: dict[str, Any],
    fallback_expression: str,
    shared_settings: SimSettings,
    *,
    pnl_series: dict[str, float] | None = None,
    yearly_stats: list[dict[str, Any]] | None = None,
    raw_error: str | None = None,
) -> SimResult:
    """Convert raw WQB `/alphas/{id}` JSON into normalized ``SimResult``."""
    is_block = detail.get("is") or {}
    margin_raw = is_block.get("margin")
    margin_bps = round(float(margin_raw) * 10_000.0, 6) if margin_raw is not None else None
    regular_block = detail.get("regular")
    expr = (
        regular_block.get("code")
        if isinstance(regular_block, dict) and regular_block.get("code")
        else fallback_expression
    )
    return SimResult(
        alpha_id=detail.get("id"),
        expression=expr,
        settings=shared_settings,
        sharpe=float(is_block["sharpe"]) if is_block.get("sharpe") is not None else None,
        fitness=float(is_block["fitness"]) if is_block.get("fitness") is not None else None,
        turnover=float(is_block["turnover"]) if is_block.get("turnover") is not None else None,
        margin_bps=margin_bps,
        # P0 §1.1: returns / max drawdown reported by is.returns / is.drawdown.
        returns=_as_float_or_none(is_block.get("returns")),
        drawdown=_as_float_or_none(is_block.get("drawdown")),
        long_count=int(is_block["longCount"]) if is_block.get("longCount") is not None else None,
        short_count=int(is_block["shortCount"]) if is_block.get("shortCount") is not None else None,
        checks=list(is_block.get("checks") or []),
        # §2.1: keep the platform's eligibility verdict, not just its theme text.
        classifications=[
            dict(c) for c in (detail.get("classifications") or []) if isinstance(c, dict)
        ],
        tags=[str(t) for t in (detail.get("tags") or []) if str(t).strip()],
        # The platform embeds resolved correlations (is.selfCorrelation /
        # is.prodCorrelation) ONLY on SUBMITTED alpha details. For UNSUBMITTED
        # alphas use `wqb gate selfcorr` (local 4y daily-pnl or --live against
        # /correlations/self) and `wqb gate prodcorr` instead - never assume None
        # means a passing correlation.
        self_corr=_as_float_or_none(is_block.get("selfCorrelation")),
        prod_corr=_as_float_or_none(is_block.get("prodCorrelation")),
        # Platform investability / risk-neutralisation blocks - passed through
        # verbatim so the IC gate can distinguish "not reported" from measured.
        investability_constrained=is_block.get("investabilityConstrained"),
        risk_neutralized=is_block.get("riskNeutralized"),
        pnl_series=pnl_series,
        yearly_stats=yearly_stats,
        raw_error=raw_error,
    )


class WQBAdapter:
    """Unified WorldQuant BRAIN adapter delegating to legacy wrappers with Phase 1 guardrails.

    NOTE: ``submit_alpha`` is intentionally NOT implemented or exposed in Phase 1.
    """

    def __init__(
        self,
        *,
        config_path: str | Path | None = None,
        config: dict[str, Any] | None = None,
        data_dir: str | Path | None = None,
        legacy_root: str | Path | None = None,
        session: requests.Session | Any | None = None,
        credentials: tuple[str, str] | None = None,
        prod_corr_lock: ProdCorrLock | None = None,
        brain_runtime_mod: Any | None = None,  # deprecated (T03)
        ace_lib_mod: Any | None = None,  # deprecated (T03)
        session_provider_mod: Any | None = None,  # deprecated (T03)
        storage: Any | None = None,
        enforce_official_settings: bool = False,
        region: str | None = None,
        allow_single_sim: bool = False,
    ) -> None:
        self.cfg = config if config is not None else load_settings(config_path)
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.legacy_root = Path(legacy_root) if legacy_root is not None else DEFAULT_LEGACY_ROOT
        self.operators_cache_path = self.data_dir / "operators_registry.json"
        self.sim_options_cache_path = self.data_dir / "sim_options_snapshot.json"
        self.session = session
        self._session_lock = threading.RLock()  # guards lazy session init / reauth
        self._credentials = credentials
        self.storage = storage
        self.enforce_official_settings = enforce_official_settings
        # Only a robust decay sweep sets this (see _submit_multi_simulation_impl).
        self.allow_single_sim = bool(allow_single_sim)
        # KB 44644492783255: the remaining daily simulation count rides ONLY the
        # batch-submit POST response headers, so it is captured here and stashed in
        # ``daemon_state`` for QuotaGuard even when wave_executor owns the ledger.
        self.last_quota_snapshot: dict[str, Any] | None = None

        # T02: all platform HTTP traffic flows through BrainHttp.
        http_cfg = self.cfg.get("http", {})
        policy = RetryPolicy(
            max_attempts=int(http_cfg.get("max_attempts", 8)),
            base_delay=float(http_cfg.get("base_delay", 2.0)),
            max_delay=float(http_cfg.get("max_delay", 120.0)),
            connect_timeout=float(http_cfg.get("connect_timeout", 10.0)),
            read_timeout=float(http_cfg.get("read_timeout", 60.0)),
        )
        self.http = BrainHttp(
            session_factory=self._new_authenticated_session,
            policy=policy,
            cfg=self.cfg,
            reauth_hook=self._force_reauthenticate,
        )
        sim_cfg = self.cfg.get("simulation", {})
        # Dynamic concurrency per KB 39224259294999 / KB 44506972640535:
        # start at 3, promote +1 per 5 consecutive successes up to 8 (GLB 4), collapse
        # to the floor on the first 429, and slow down on low X-RateLimit-Remaining.
        # The old fixed "2 is optimal" knob was calibrated under the _POLL_RAMP 60s-cap
        # bug and is no longer valid (see core/concurrency.py).
        from wqb_harness.core.concurrency import controller_from_cfg
        self.region = str(region).upper() if region else None
        self.concurrency = controller_from_cfg(self.cfg, region=self.region)
        dc_cfg = sim_cfg.get("dynamic_concurrency") or {}
        self._glb_max_concurrent = int(dc_cfg.get("glb_max_concurrent", 4))
        self._jitter_enabled = bool(dc_cfg.get("request_jitter", True))
        self.sim_pool = SimSlotPool(
            initial=self.concurrency.get_current_concurrent(),
            minimum=self.concurrency.min_concurrent,
        )
# BUG-03: forward EVERY adaptive knob from settings.yaml, not just the cooldown,
        # otherwise ``min_remaining_buffer`` / ``adaptive_min_spacing_s`` silently fall
        # back to hard-coded defaults and the header-driven throttling is dead code.
        corr_cfg = self.cfg.get("correlation", {}) or {}
        cooldown = float(corr_cfg.get("prod_corr_cooldown_seconds", 30))
        self.prod_corr_lock = prod_corr_lock or ProdCorrLock(
            lock_path=self.data_dir / "prod_corr_last_time.lock",
            cooldown_seconds=cooldown,
            min_remaining_buffer=int(corr_cfg.get("min_remaining_buffer", 3)),
            adaptive_min_spacing_s=float(corr_cfg.get("adaptive_min_spacing_s", 1.5)),
        )
        # T03: no legacy modules are loaded; the old directory is only a data source.
        if brain_runtime_mod is not None or ace_lib_mod is not None or session_provider_mod is not None:
            warnings.warn(
                "Legacy module injection parameters are deprecated (T03) and ignored.",
                DeprecationWarning,
                stacklevel=2,
            )

    def _new_authenticated_session(self) -> Any:
        """Session factory for BrainHttp: reuse injected session or authenticate."""
        return self._ensure_session()

    def _force_reauthenticate(self) -> None:
        """Drop the cached session so the next factory call performs a fresh login."""
        with self._session_lock:
            self.session = None
            self.authenticate()

    def _ensure_session(self) -> Any:
        if self.session is not None:
            return self.session
        with self._session_lock:
            if self.session is None:
                self.authenticate()
            if self.session is None:
                raise WQBAuthError("No active WQB session available")
            return self.session

    # ------------------------------------------------------------------
    # §4.1 Required Public Interface
    # ------------------------------------------------------------------

    def authenticate(
        self,
        allow_interactive_persona: bool = False,
        *,
        persona_poll_interval: float = 5.0,
        persona_timeout_seconds: float = 300.0,
        persona_prompt_cb: Callable[[str], None] | None = None,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> bool:
        """Authenticate through the in-repo clean auth module (T03).

        Args:
            allow_interactive_persona: If False, fail fast when Persona biometric auth
                is required. If True, expose the URL via persona_prompt_cb and poll.
            persona_poll_interval: Seconds between biometric checks.
            persona_timeout_seconds: Maximum wait budget for biometric completion.
            persona_prompt_cb: Optional callback invoked with the biometric URL.
            sleep_fn: Optional sleep function (injectable for unit tests).
        """
        if self.session is not None:
            return True

        cfg = dict(self.cfg)
        if self._credentials is not None:
            # Injected credentials take priority over the config file.
            cfg["auth"] = dict(cfg.get("auth", {}))
            cfg["auth"]["credentials_file"] = ""
        if not allow_interactive_persona:
            # Fail fast on Persona by lowering the budget to a single check.
            def _on_biometric(url: str) -> None:
                if persona_prompt_cb is not None:
                    persona_prompt_cb(url)
                raise WQBAuthError("BRAIN Persona biometric authentication required: " + url)

            self.session = create_session(
                cfg,
                on_biometric=_on_biometric,
                biometric_timeout_s=persona_timeout_seconds,
                sleep_fn=sleep_fn or time.sleep,
            )
            return True

        def _on_biometric(url: str) -> None:
            if persona_prompt_cb is not None:
                persona_prompt_cb(url)
            else:
                logger.warning("BRAIN Persona biometric authentication required: %s", url)

        self.session = create_session(
            cfg,
            on_biometric=_on_biometric,
            biometric_timeout_s=persona_timeout_seconds,
            sleep_fn=sleep_fn or time.sleep,
        )
        return True

    def attach_storage(self, storage: Any) -> None:
        """Bind a StorageManager instance for SQLite field caching and in-flight batch recovery."""
        self.storage = storage

    def refresh_sim_options(self) -> dict[str, Any]:
        """Fetch live OPTIONS /simulations from WQB and persist sim_options_snapshot.json."""
        self._ensure_session()
        resp = self.http.request("OPTIONS", f"{BRAIN_API_URL}/simulations")
        resp.raise_for_status()
        snapshot = build_sim_options_snapshot(resp.json())
        self.sim_options_cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.sim_options_cache_path.write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return snapshot

    def filter_legal_neutralizations(
        self,
        candidates: list[str],
        *,
        region: str,
        delay: int,
        universe: str,
        instrument_type: str = "EQUITY",
    ) -> list[str]:
        """Filter neutralization candidates dynamically against sim_options_snapshot.json."""
        if not self.sim_options_cache_path.is_file():
            return candidates
        try:
            return filter_legal_neutralizations(
                candidates,
                self.sim_options_cache_path,
                region=region,
                delay=delay,
                universe=universe,
                instrument_type=instrument_type,
            )
        except OfficialSettingsError as exc:
            logger.warning("[WQBAdapter] Official settings filter warning: %s", exc)
            return candidates

    def get_datafields(
        self,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        *,
        instrument_type: str = "EQUITY",
        data_type: str = "ALL",
        use_cache: bool = True,
        force_refresh: bool = False,
    ) -> list[dict[str, Any]]:
        """Fetch dataset fields (reading local SQLite ``datafields_cache`` first when attached)."""
        if self.storage is not None and use_cache and not force_refresh:
            cached = self.storage.get_cached_datafields(
                region=region,
                delay=delay,
                universe=universe,
                dataset_id=dataset_id,
                instrument_type=instrument_type,
                data_type=data_type,
            )
            if cached:
                return cached

        self._ensure_session()
        results = api_get_datafields(
            self.http,
            instrument_type=instrument_type,
            region=region,
            delay=delay,
            universe=universe,
            dataset_id=dataset_id,
            data_type=data_type,
        )

        if self.storage is not None and results:
            self.storage.upsert_datafields_cache(
                region=region,
                delay=delay,
                universe=universe,
                dataset_id=dataset_id,
                fields=results,
                instrument_type=instrument_type,
            )
        return results

    def get_operators(self, *, use_cache: bool = True, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Return official WQB operator definitions, persisted to operators_registry.json.

        force_refresh=True always re-fetches from the CURRENT logged-in account.
        Otherwise a cached registry is trusted only while younger than 7 days:
        operator availability is account-specific and drifts, so a permanently
        stale static table would keep admitting removed operators.
        """
        import time

        if use_cache and not force_refresh and self.operators_cache_path.is_file():
            _age_days = (time.time() - self.operators_cache_path.stat().st_mtime) / 86400.0
            if _age_days < 7.0:
                try:
                    cached = json.loads(self.operators_cache_path.read_text(encoding="utf-8"))
                    if isinstance(cached, list):
                        return cached
                except (OSError, ValueError):
                    pass

        self._ensure_session()
        operators = api_get_operators(self.http)

        self.operators_cache_path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic overwrite: a crash mid-write must not leave a half registry
        # that silently disables every gate reading this file.
        from wqb_harness.core.task_exchange import atomic_write_text

        atomic_write_text(
            self.operators_cache_path,
            json.dumps(operators, ensure_ascii=False, indent=2),
        )
        return operators

    def sync_simulation_options(self) -> Path:
        """Fetch OPTIONS /simulations and persist verified snapshot to data/sim_options_snapshot.json."""
        self._ensure_session()
        raw = api_get_simulation_options(self.http)
        snapshot = build_sim_options_snapshot(raw)
        self.sim_options_cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.sim_options_cache_path.write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return self.sim_options_cache_path

    def submit_multi_simulation(
        self,
        expressions: list[str],
        shared_settings: SimSettings,
        *,
        fetch_pnl: bool = True,
        fetch_yearly_stats: bool = True,
        slot_context: Any | None = None,
    ) -> list[SimResult]:
        """Bounded multi-simulation submission (one concurrency slot held).

        `slot_context`, when supplied by run-wave, is a composite context that
        acquires the in-process sim_pool FIRST and the cross-process
        SimSlotSemaphore token INSIDE it. Callers must never hold a global file
        slot while merely waiting on sim_pool: that would let idle threads starve
        other run-wave processes of the shared slot budget.
        """
        ctx = slot_context if slot_context is not None else self.sim_pool
        with ctx:
            return self._submit_multi_simulation_impl(
                expressions, shared_settings,
                fetch_pnl=fetch_pnl, fetch_yearly_stats=fetch_yearly_stats,
            )

    def _salvage_children(self, location: str) -> list[str]:
        """One best-effort read of a timed-out parent; [] when nothing is ready.

        Never raises: a parent that is still running, gone (404/400), or answers a
        malformed body all mean "nothing to salvage" and the caller keeps its
        original cancel-and-raise behaviour.
        """
        if not location:
            return []
        try:
            resp = self.http.request("GET", location)
            payload = resp.json() or {}
        except Exception as exc:  # noqa: BLE001 - salvage must never mask the timeout
            logger.debug("[WQBAdapter] salvage read failed for %s: %s", location, exc)
            return []
        if not isinstance(payload, dict):
            return []
        return [str(c) for c in (payload.get("children") or [])]

    def _sync_pool_limit(self) -> None:
        """Push the controller's current concurrency into the in-process pool.

        SimSlotPool has no public setter, but its limit is a plain attribute guarded
        by a Condition. Setting it under the Condition keeps in-flight holders correct.
        """
        target = self.concurrency.get_current_concurrent()
        with self.sim_pool._cond:
            self.sim_pool._limit = max(self.sim_pool._min, target)
            self.sim_pool._cond.notify_all()

    def _respect_account_cooldown(self) -> None:
        """Sleep out an active account-wide 429 cooldown before issuing a POST."""
        if self.storage is None:
            return
        try:
            from wqb_harness.core.quota import QuotaGuard

            guard = QuotaGuard(self.storage, self.cfg)
            left = guard.account_cooldown_remaining()
            if left > 0:
                logger.warning(
                    "[WQBAdapter] account 429 cooldown active: waiting %.0fs before POST", left
                )
                guard.wait_for_account_cooldown()
        except Exception as exc:  # pragma: no cover - never block the run on this
            logger.debug("[WQBAdapter] cooldown check skipped: %s", exc)

    def _open_account_cooldown(self, *, retry_after_s: float | None, reason: str) -> None:
        """Record a 429 so every worker process backs off together."""
        if self.storage is None:
            return
        try:
            from wqb_harness.core.quota import QuotaGuard

            QuotaGuard(self.storage, self.cfg).start_account_cooldown(
                retry_after_s, reason=reason,
            )
        except Exception as exc:  # pragma: no cover
            logger.debug("[WQBAdapter] could not open cooldown: %s", exc)

    @staticmethod
    def _retry_after_from(resp: Any) -> float | None:
        """Read Retry-After from a response, tolerating case and missing headers."""
        try:
            hdrs = {str(k).lower(): v for k, v in (resp.headers or {}).items()}
            raw = hdrs.get("retry-after")
            return float(raw) if raw not in (None, "") else None
        except Exception:
            return None

    def _capture_quota_snapshot(self, resp: Any) -> dict[str, Any] | None:
        """Stash the remaining-simulation count from a POST /simulations response.

        The count only exists on this response; poll GETs never repeat it (KB 44644492783255),
        so it is written to ``daemon_state`` for QuotaGuard. Fully best-effort: a broken
        header or a storage-less adapter never interferes with the simulation itself.
        """
        headers = getattr(resp, "headers", None) or {}
        remaining = None
        try:
            from wqb_harness.core.quota import _server_remaining_from_headers

            remaining = _server_remaining_from_headers(headers)
        except Exception:  # pragma: no cover - defensive
            remaining = None
        if remaining is None:
            self.last_quota_snapshot = None
            return None
        self.last_quota_snapshot = {"remaining": int(remaining)}
        if self.storage is None:
            return self.last_quota_snapshot
        try:
            from wqb_harness.core.quota import QuotaGuard

            guard = QuotaGuard(self.storage, self.cfg)
            self.last_quota_snapshot = guard.record_server_quota(headers) or self.last_quota_snapshot
        except Exception as exc:  # pragma: no cover - defensive
            logger.debug("[WQBAdapter] quota snapshot not persisted: %s", exc)
        return self.last_quota_snapshot


    def _submit_multi_simulation_impl(        self,
        expressions: list[str],
        shared_settings: SimSettings,
        *,
        fetch_pnl: bool = True,
        fetch_yearly_stats: bool = True,
        abort_event: Any | None = None,
    ) -> list[SimResult]:
        """Submit one multi-simulation batch sharing a single SimSettings object.

        The legal window is ``[min_batch_size, max_batch_size]`` for the batch region
        (2..10 by default, 2..5 on GLB). Any length inside it is a real batch, so a
        leftover of 3 is simulated instead of dropped, and a single expression is
        still refused.

        Raises:
            BatchSizeError: when the length falls outside the configured window.
        """
        from wqb_harness.core.batch_policy import batch_bounds

        # BUG-B: one Event PER BATCH. A shared self.http._poll_abort let one batch
        # clear another batch cancellation signal / kill its healthy pollers.
        abort_event = abort_event if abort_event is not None else threading.Event()

        # Shared adapters may be built without a region (e.g. a run-wave worker that
        # handles mixed regions). A GLB batch occupies two platform slots, so tighten
        # the controller to the GLB ceiling the first time one is seen. This stays
        # monotonic: once tightened we never loosen it back to the account ceiling.
        if str(shared_settings.region).strip().upper() == "GLB" and (
            self.concurrency.max_concurrent > self._glb_max_concurrent
        ):
            with self.concurrency._lock:
                self.concurrency.max_concurrent = self._glb_max_concurrent
                if self.concurrency.current_concurrent > self._glb_max_concurrent:
                    self.concurrency.current_concurrent = self._glb_max_concurrent
            self._sync_pool_limit()

        min_size, _default_size, max_size = batch_bounds(self.cfg, shared_settings.region)
        # A robust decay sweep varies settings.decay ONE POINT AT A TIME, and the
        # platform shares a single settings block across a multi-sim task - so decay
        # points physically cannot be packed together. Refusing len==1 here made the
        # entire decay grid unreachable, which is why every robust run died on the
        # batch window instead of measuring anything.
        #
        # The exemption is OPT-IN per call, never a relaxed default: a one-expression
        # task is still refused for every ordinary submit, so "single-alpha
        # degradation" (an accidental drop to one sim) stays impossible.
        _single_ok = bool(getattr(self, "allow_single_sim", False)) and len(expressions) == 1
        if not (_single_ok or min_size <= len(expressions) <= max_size):
            raise BatchSizeError(
                f"Multi-simulation requires {min_size}..{max_size} expressions for region "
                f"{shared_settings.region}, got {len(expressions)}. "
                "Single-alpha degradation is forbidden."
            )

        self._ensure_session()
        settings_payload = shared_settings.to_wqb_payload()
        if self.enforce_official_settings and self.sim_options_cache_path.is_file():
            validate_official_settings(settings_payload, self.sim_options_cache_path)

        batch_identity = json.dumps(
            {"expressions": [re.sub(r"\s+", "", e) for e in expressions], "settings": settings_payload},
            sort_keys=True,
            ensure_ascii=False,
        )
        import hashlib as _hashlib

        batch_hash = _hashlib.sha256(batch_identity.encode("utf-8")).hexdigest()

        location = ""
        resumed_inflight = False
        if self.storage is not None:
            saved = self.storage.get_inflight_batch(batch_hash)
            if saved is not None and saved.get("status") == "IN_FLIGHT" and saved.get("location_url"):
                location = str(saved["location_url"])
                resumed_inflight = True
                logger.info(
                    "[WQBAdapter] Resuming IN_FLIGHT multi-simulation via GET-only poll: %s",
                    location,
                )

        sim_payloads = [
            {
                "type": "REGULAR",
                "settings": dict(settings_payload),
                "regular": expr,
            }
            for expr in expressions
        ]

        resp: Any = None
        if not resumed_inflight:
            # Account-level 429 cooldown (KB 45148494497175): one worker hitting a 429
            # must quiet ALL of them. Without this the other workers keep hammering and
            # the platform answer is exactly the measured "unit-time requests more ->
            # each later request slower" curve.
            self._respect_account_cooldown()
            if self._jitter_enabled:
                from wqb_harness.core.concurrency import request_jitter_delay

                time.sleep(request_jitter_delay())
            try:
                resp = api_start_simulation(self.http, sim_payloads)
            except WQBRateLimitError as exc:
                # KB 39224259294999: collapse concurrency to the floor on the first 429
                # and carry first_429_wait into the cross-worker account cooldown.
                wait_s = self.concurrency.record_failure_429(retry_count=0)
                self._sync_pool_limit()
                self._open_account_cooldown(retry_after_s=wait_s, reason="start_429")
                raise WQBRateLimitError(
                    f"{exc} (account cooldown opened: {wait_s:.0f}s)"
                ) from exc
            # Capture the server quota snapshot BEFORE anything can raise: this is the
            # only response that carries the remaining-simulations count (KB 44644492783255).
            self._capture_quota_snapshot(resp)
            # KB 39224259294999 part 3: react to X-RateLimit-Remaining before sending
            # more, so we slow down rather than waiting for a 429.
            from wqb_harness.core.quota import _server_remaining_from_headers

            self.concurrency.update_from_response_header(
                _server_remaining_from_headers(getattr(resp, "headers", None) or {})
            )
            self._sync_pool_limit()
            # NOTE: a 429 never reaches here - BrainHttp retries it internally and raises
            # WQBRateLimitError once max_attempts is exhausted (handled above). The header
            # -bearing cooldown is therefore opened from the exception path only.
            if getattr(resp, "status_code", 0) not in (200, 201):
                raise RuntimeError(
                    f"Multi-simulation creation failed (HTTP {getattr(resp, 'status_code', 'unknown')})"
                )
            # Only a real ACCEPTED response earns a promotion streak; immediately
            # release the newly earned slot so waiting threads wake up.
            self.concurrency.record_success()
            self._sync_pool_limit()

            location = resp.headers.get("Location", "")
            if not location:
                raise RuntimeError("Multi-simulation response missing Location header")

            if self.storage is not None:
                self.storage.save_inflight_batch(
                    batch_hash=batch_hash,
                    location_url=location,
                    expressions=expressions,
                    settings_payload=settings_payload,
                )

        # Poll parent multi-simulation until children appear
        max_wait = float(self.cfg.get("simulation", {}).get("poll_max_wait_seconds", 1800))
        cancel_on_timeout = bool(self.cfg.get("simulation", {}).get("cancel_on_timeout", True))
        try:
            children = api_multisimulation_progress(
                self.http, location, max_wait_s=max_wait, abort_event=abort_event
            )
        except WQBPollTimeoutError as exc:
            # BUGFIX: the parent may have completed ONE POLL after the budget expired.
            # Measured on EUR: the task sat at progress 0.35 for ~30 min, then reported
            # COMPLETE with its children and real alphas - while this handler had already
            # DELETEed the parent, destroying work that had actually landed. Always spend
            # one cheap read before cancelling; a cancel is irreversible.
            salvaged = self._salvage_children(location)
            if salvaged:
                logger.warning(
                    "[WQBAdapter] poll budget expired but %d children were already "
                    "ready; using them instead of cancelling", len(salvaged),
                )
                children = salvaged
            else:
                if cancel_on_timeout and location:
                    api_cancel_simulation(self.http, location)
                if self.storage is not None:
                    self.storage.update_inflight_batch(
                        batch_hash,
                        status="CANCELLED_TIMEOUT",
                        error_message=str(exc),
                    )
                raise

        if len(children) != len(expressions):
            if self.storage is not None:
                self.storage.update_inflight_batch(
                    batch_hash,
                    status="FAILED",
                    error_message=f"Expected {len(expressions)} children, got {len(children)}",
                )
            raise RuntimeError(
                f"Expected {len(expressions)} multi-simulation children, received {len(children)}"
            )

        def _child_url(ref: Any) -> str:
            raw = str(ref)
            return raw if raw.startswith("http") else f"{BRAIN_API_URL}/simulations/{raw}"

        # Pull child results concurrently: the old serial loop made one slow child
        # (and its PnL/yearly poll, each capped at 60s) stall the whole batch. Workers
        # only do GETs; storage writes and the cancel-sweep stay in the parent thread.
        max_wait = float(self.cfg.get("simulation", {}).get("poll_max_wait_seconds", 1800))
        workers = max(1, int(self.cfg.get("simulation", {}).get("result_fetch_workers", 4)))
        # BUG-08: children positively drained must not be cancelled by the timeout sweep.
        completed_children: set[str] = set()
        _done_lock = threading.Lock()
        child_urls = [_child_url(ref) for ref in children]

        def _fetch_one(expr: str, child_url: str) -> SimResult:
            child_resp = self.http.poll(
                child_url,
                max_wait_s=max_wait,
                done=lambda r: ("alpha" in (r.json() or {})) or (r.json() or {}).get("status") in {"ERROR", "FAIL"},
                **({"abort_event": abort_event}
                   if abort_event is not None and isinstance(self.http, BrainHttp) else {}),
            )
            with _done_lock:
                completed_children.add(child_url)
            child_data = child_resp.json() or {}
            alpha_id = child_data.get("alpha")
            if not alpha_id:
                err_msg = child_data.get("message") or child_data.get("status") or "Simulation produced no alpha ID"
                return SimResult(
                    alpha_id=None, expression=expr, settings=shared_settings, raw_error=str(err_msg),
                )
            detail = api_get_simulation_result(self.http, alpha_id)
            pnl = self.get_alpha_pnl(alpha_id, abort_event=abort_event) if fetch_pnl else None
            yearly = (
                self.get_alpha_yearly_stats(alpha_id, abort_event=abort_event)
                if fetch_yearly_stats else None
            )
            return _parse_alpha_detail_to_sim_result(
                detail, expr, shared_settings, pnl_series=pnl, yearly_stats=yearly,
            )

        # Warm BOTH sessions before workers start to avoid concurrent first-use logins.
        self._ensure_session()
        try:
            self.http._get_session()
        except AttributeError:
            pass  # injected/fake http in tests may not expose _get_session

        ordered_results: list[SimResult | None] = [None] * len(expressions)
        pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="wqb-child-fetch")
        aborted = False
        # BUG-B: abort_event is a fresh per-batch Event (never self.http._poll_abort).
        # No clear() of a signal another batch might own.
        try:
            future_to_idx = {
                pool.submit(_fetch_one, expr, child_url): idx
                for idx, (expr, child_url) in enumerate(zip(expressions, child_urls))
            }
            # as_completed surfaces a failure immediately instead of head-of-line
            # blocking on child #0 the way pool.map did.
            for fut in as_completed(future_to_idx):
                ordered_results[future_to_idx[fut]] = fut.result()
        except WQBPollTimeoutError as exc:
            aborted = True
            # Release the sibling pollers BEFORE the cancel sweep so the pool can
            # actually finish. Without this, `raise` unwinds while running workers
            # are still polling, and concurrent.futures joins them at interpreter
            # shutdown - the process hangs after the traceback with no way out.
            if abort_event is not None:
                abort_event.set()
            # Fire DELETEs WITHOUT waiting for slow siblings: the old `with` block
            # ran shutdown(wait=True) first, delaying BUG-08 slot release by up to
            # poll_max_wait_seconds. cancel_futures only stops PENDING work; RUNNING
            # siblings are covered by the sweep below.
            pool.shutdown(wait=False, cancel_futures=True)
            with _done_lock:
                drained_snapshot = set(completed_children)
            if cancel_on_timeout:
                cancel_targets = [u for u in child_urls if u not in drained_snapshot]
                for target in cancel_targets:
                    try:
                        api_cancel_simulation(self.http, target)
                    except Exception as cancel_exc:  # never let one failure abort the sweep
                        logger.warning(
                            "[WQBAdapter] cancel failed for %s during timeout sweep: %s",
                            target,
                            cancel_exc,
                        )
                if location:
                    try:
                        api_cancel_simulation(self.http, location)
                    except Exception as cancel_exc:
                        logger.warning(
                            "[WQBAdapter] cancel failed for parent %s during timeout sweep: %s",
                            location,
                            cancel_exc,
                        )
            if self.storage is not None:
                self.storage.update_inflight_batch(
                    batch_hash,
                    status="CANCELLED_TIMEOUT",
                    error_message=str(exc),
                )
            raise
        except Exception:
            aborted = True
            if abort_event is not None:
                abort_event.set()
            pool.shutdown(wait=False, cancel_futures=True)
            raise
        finally:
            if not aborted:
                pool.shutdown(wait=True)

        results = [r for r in ordered_results if r is not None]
        if self.storage is not None:
            self.storage.update_inflight_batch(batch_hash, status="COMPLETED", children=children)
        return results

    def get_alpha_pnl(
        self, alpha_id: str, *, abort_event: Any | None = None
    ) -> dict[str, float]:
        """Fetch cumulative daily PnL series for an alpha as {YYYY-MM-DD: float}."""
        self._ensure_session()
        return parse_pnl_payload(
            api_get_alpha_pnl(self.http, alpha_id, abort_event=abort_event)
        )

    def get_alpha_yearly_stats(
        self, alpha_id: str, *, abort_event: Any | None = None
    ) -> list[dict[str, Any]]:
        """Fetch yearly statistics for an alpha."""
        self._ensure_session()
        return api_get_alpha_yearly_stats(self.http, alpha_id, abort_event=abort_event)

    def sync_os_alphas(
        self,
        region: str,
        storage: Any,
        *,
        stale_days: int = 7,
        field_extractor: Callable[[str], set[str]] | None = None,
        force_refresh: bool = False,
        now: datetime | None = None,
    ) -> int:
        """Incrementally pull ACTIVE OS alphas for ``region`` into SQLite storage.

        Existing rows whose ``updated_at`` is older than ``stale_days`` are automatically
        refreshed so the local 4-year rolling SelfCorr window stays aligned with latest trading days.
        """
        session = self._ensure_session()
        region_upper = region.upper()
        ref_now = (
            now.astimezone(timezone.utc)
            if now is not None and now.tzinfo is not None
            else (now.replace(tzinfo=timezone.utc) if now is not None else datetime.now(timezone.utc))
        )
        stale_cutoff = ref_now - timedelta(days=int(stale_days)) if stale_days is not None else None

        existing_timestamps: dict[str, str] = {}
        if not force_refresh:
            if hasattr(storage, "get_os_alpha_timestamps"):
                existing_timestamps = storage.get_os_alpha_timestamps(region_upper)
            else:
                existing_timestamps = {aid: "" for aid in storage.get_os_alpha_ids(region_upper)}

        extractor = field_extractor or _basic_extract_fields

        def _is_fresh(aid: str) -> bool:
            if force_refresh or aid not in existing_timestamps:
                return False
            if stale_cutoff is None:
                return True
            ts_str = existing_timestamps.get(aid, "").strip()
            if not ts_str:
                return False
            try:
                normalized = ts_str.replace(" ", "T")
                if normalized.endswith("Z"):
                    normalized = normalized[:-1] + "+00:00"
                dt = datetime.fromisoformat(normalized)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                else:
                    dt = dt.astimezone(timezone.utc)
                return dt >= stale_cutoff
            except ValueError:
                return False

        synced_count = 0
        limit = 100
        seen_ids: set[str] = set()
        total_reported = 0

        def _fetch_pass(order_param: str | None, max_offset: int) -> None:
            nonlocal synced_count, total_reported
            offset = 0
            while offset <= max_offset:
                params: dict[str, Any] = {
                    "stage": "OS",
                    "status": "ACTIVE",
                    "settings.region": region_upper,
                    "limit": limit,
                    "offset": offset,
                }
                if order_param is not None:
                    params["order"] = order_param
                resp = self.http.request("GET", f"{BRAIN_API_URL}/users/self/alphas", params=params)
                resp.raise_for_status()
                payload = resp.json()
                items = payload.get("results") or []
                if not items:
                    break

                total_reported = max(total_reported, int(payload.get("count", 0)))

                for item in items:
                    alpha_id = item.get("id")
                    if not alpha_id or alpha_id in seen_ids:
                        continue
                    seen_ids.add(str(alpha_id))

                    item_settings = item.get("settings") or {}
                    item_region = str(item_settings.get("region", region_upper)).upper()
                    if item_region != region_upper:
                        continue
                    if _is_fresh(alpha_id):
                        continue

                    regular = item.get("regular") or {}
                    expression = regular.get("code", "") if isinstance(regular, dict) else str(regular)
                    universe = str(item_settings.get("universe", ""))
                    delay = int(item_settings.get("delay", 1))
                    submitted_at = str(item.get("dateSubmitted") or item.get("dateCreated") or "")
                    raw_tags = [str(t).strip().lower() for t in (item.get("tags") or []) if t]
                    raw_type = str(item.get("type") or "REGULAR").strip().upper()
                    alpha_type = (
                        "POWER_POOL"
                        if ("powerpoolselected" in raw_tags or raw_type in {"POWER_POOL", "PPA"})
                        else "REGULAR"
                    )

                    pnl = self.get_alpha_pnl(alpha_id)
                    # P0 §2.1: keep only the last 4 years, matching the platform
                    # SelfCorr window so local SC reproduces platform semantics.
                    pnl = _trim_pnl_to_4y(pnl)
                    storage.upsert_os_alpha_pnl(
                        alpha_id=alpha_id,
                        region=region_upper,
                        universe=universe,
                        delay=delay,
                        expression=expression,
                        submitted_at=submitted_at,
                        pnl_series=pnl,
                        alpha_type=alpha_type,
                    )

                    fields = extractor(expression)
                    if fields:
                        storage.record_submitted_field_usage(
                            region=region_upper,
                            field_ids=sorted(fields),
                            alpha_id=alpha_id,
                            submitted_at=submitted_at,
                            delay=delay,
                        )
                    synced_count += 1

                total = int(payload.get("count", 0))
                offset += limit
                if len(items) < limit or (total > 0 and offset >= total):
                    break

        # Pass 1: default order (newest, offset <= 900 to avoid WQB offset>1000 HTTP 400)
        _fetch_pass(None, 900)
        # Pass 2: ascending dateSubmitted when total > 1000
        if total_reported > 1000:
            pass2_max = min(900, max(0, ((total_reported - 1001) // limit) * limit))
            _fetch_pass("dateSubmitted", pass2_max)

        return synced_count

    def sync_daily_quota(self, quota_guard: Any, *, lookback_days: int = 3) -> dict[str, Any]:
        """Fetch /users/self/activities/simulations and reconcile local QuotaGuard."""
        self._ensure_session()
        start_date = (datetime.now(timezone.utc) - timedelta(days=max(1, int(lookback_days)))).strftime("%Y-%m-%d")
        counts = api_get_daily_simulation_activity(self.http, start_date=start_date)
        return {**quota_guard.reconcile_official_spent(counts), "official_records": counts}

    def _corr_wait_s(self) -> float:
        """Shared async-correlation budget from settings (prod/self/power-pool)."""
        return float(
            (self.cfg.get("simulation") or {}).get("corr_poll_max_wait_seconds", 300)
        )

    def check_prod_correlation(
        self, alpha_id: str, *, lock_timeout_s: float | None = None,
    ) -> float:
        """Query WQB production correlation protected by adaptive ProdCorrLock.

        ``lock_timeout_s`` (S3): when the 300s cooldown cannot be waited out
        inside that budget, this raises ProdCorrBusy WITHOUT issuing the request,
        so a parallel miner surrenders the slot instead of parking the process.
        """
        import time
        self.prod_corr_lock.acquire(timeout_s=lock_timeout_s)
        self._ensure_session()
        t0 = time.monotonic()
        try:
            payload, headers = api_get_prod_corr_with_headers(
                self.http, alpha_id, max_wait_s=self._corr_wait_s()
            )
        finally:
            # FIX(ced11a4-audit): feed the slow-response breaker with real latency.
            elapsed = time.monotonic() - t0
            self.prod_corr_lock.record_latency(elapsed, cfg=self.cfg)
        self.prod_corr_lock.update_from_headers(headers)
        return parse_prod_corr_payload(payload)

    def check_self_correlation(self, alpha_id: str) -> float:
        """Direct platform SelfCorr via /correlations/self (fail-closed)."""
        self._ensure_session()
        payload = api_get_self_corr(
            self.http, alpha_id, max_wait_s=self._corr_wait_s()
        )
        return parse_prod_corr_payload(payload)

    def check_power_pool_correlation(
        self, alpha_id: str, *, allow_empty_pool: bool = False,
    ) -> float:
        """Direct platform PowerPool Corr via /correlations/power-pool.

        A verified-empty OS region has no pool to correlate against: the platform
        answers HTTP 200 with records=[] and no numeric max. That is a REAL empty
        answer (0.0), not missing evidence - but only when the caller has
        independently verified the region book is empty. Otherwise fail CLOSED.
        """
        self._ensure_session()
        payload = api_get_power_pool_corr(
            self.http, alpha_id, max_wait_s=self._corr_wait_s()
        )
        if allow_empty_pool and isinstance(payload, dict) and (
            "schema" in payload or "records" in payload
        ) and isinstance(payload.get("records"), list) and not payload["records"] \
                and payload.get("max") is None:
            return 0.0
        return parse_prod_corr_payload(payload)

    def get_alpha_daily_pnl(self, alpha_id: str) -> dict[str, float]:
        """Fetch the full daily PnL recordset for local 4-year SelfCorr."""
        self._ensure_session()
        return parse_pnl_payload(api_get_alpha_daily_pnl(self.http, alpha_id))

    # Audited redline: the team rule is "never auto-blue; everything stays PENDING_REVIEW
    # until a human approves". The rule used to live only in AGENTS.md, so any caller could
    # silently blue an alpha. It is now enforced at runtime and needs explicit opt-in.
    ALLOW_COLOR_WRITES = False

    def mark_alpha_blue(
        self,
        alpha_id: str,
        description: str,
        *,
        i_authorize_color_write: bool = False,
    ) -> bool:
        """Tag an alpha BLUE (never submits). Refused unless colour writes are authorized."""
        if not (self.ALLOW_COLOR_WRITES or i_authorize_color_write):
            logger.warning(
                "[WQBAdapter] mark_alpha_blue(%s) REFUSED: colour writes are disabled by "
                "default (AGENTS.md: alphas stay PENDING_REVIEW until a human approves). "
                "Pass i_authorize_color_write=True for an explicit, single-call override.",
                alpha_id,
            )
            return False
        self._ensure_session()
        resp = api_set_alpha_properties(self.http, alpha_id, color="BLUE", regular_desc=description)
        resp.raise_for_status()
        return resp.status_code in (200, 201, 204)
