"""Task 1: WQB API Adapter with legacy wrapper delegation, Exact-4 batching, and 300s ProdCorrLock.

Delegates authentication, session handling, and core WQB endpoints to the existing
production-verified wrappers under ``D:\\打工人`` (``brain_runtime.py`` and ``ace_lib.py``)
when available, while enforcing Phase 1 harness guardrails:
  - Hard Exact-4 multi-simulation batch size (raises ``BatchSizeError`` otherwise)
  - 300s cross-process reserve-slot physical lock for ``check_prod_correlation``
  - No ``submit_alpha`` method exposed in Phase 1 (only ``mark_alpha_blue``)
"""
from __future__ import annotations

import ast
import importlib.util
import json
import logging
import os
import re
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Iterator

import pandas as pd
import requests

from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.http_client import (
    BrainHttp,
    RetryPolicy,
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
DEFAULT_LEGACY_ROOT = Path(os.environ.get("WQB_LEGACY_ROOT", r"D:\打工人"))
_LEGACY_ACE_CANDIDATES = (
    Path(".agents") / "skills" / "brain-inspectrawtemplate-create-setting" / "ace_lib.py",
    Path(".claude") / "skills" / "brain-inspectRawTemplate-create-Setting" / "ace_lib.py",
    Path("untracked") / "skills" / "brain-inspectRawTemplate-create-Setting" / "ace_lib.py",
    Path("ace_lib.py"),
)
_GROUP_BUILTINS = {"market", "sector", "industry", "subindustry", "country", "exchange"}


class BatchSizeError(ValueError):
    """Raised when multi-simulation batch size violates the strict exact-4 rule."""


def _load_module_from_file(module_name: str, file_path: Path) -> ModuleType | None:
    """Dynamically load a Python module from an explicit file path (supporting sibling imports)."""
    if not file_path.is_file():
        return None
    parent_dir = str(file_path.parent)
    added_to_path = False
    try:
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
            added_to_path = True
        spec = importlib.util.spec_from_file_location(module_name, str(file_path))
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception as exc:  # pragma: no cover - defensive guard for optional legacy import
        logger.warning("Failed to load legacy module %s from %s: %s", module_name, file_path, exc)
        return None
    finally:
        if added_to_path and parent_dir in sys.path:
            sys.path.remove(parent_dir)


def _basic_extract_fields(expression: str) -> set[str]:
    """Lightweight AST/regex fallback field extractor to avoid circular import with ast_corrector."""
    if not expression or not expression.strip():
        return set()
    # Replace FastExpr logical/ternary tokens minimally for best-effort AST parse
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
        cooldown_seconds: float = 300.0,
        *,
        time_fn: Callable[[], float] | None = None,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        self.lock_path = Path(lock_path) if lock_path else (DEFAULT_DATA_DIR / "prod_corr_last_time.lock")
        self.mutex_path = self.lock_path.with_name(self.lock_path.name + ".mutex")
        self.cooldown_seconds = float(cooldown_seconds)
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

    def acquire(self) -> float:
        """Reserve the next allowed ProdCorr slot and sleep if cooldown has not elapsed.

        Returns:
            Number of seconds waited (0.0 if immediately allowed).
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

        if wait_seconds > 0.0:
            self._sleep_fn(wait_seconds)
        return wait_seconds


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
    """Extract max production correlation float from ace_lib DataFrame or WQB JSON."""
    if isinstance(payload, (int, float)):
        return float(payload)

    if isinstance(payload, pd.DataFrame):
        if payload.empty:
            return 0.0
        for col in ("correlation", "prodCorrelation", "corr", "max"):
            if col in payload.columns:
                series = pd.to_numeric(payload[col], errors="coerce").dropna()
                if not series.empty:
                    return float(series.max())
        numeric_cols = payload.select_dtypes(include=["number"])
        if not numeric_cols.empty:
            return float(numeric_cols.max().max())
        return 0.0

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
                            if isinstance(item, (int, float)) and -1.0 <= float(item) <= 1.0:
                                vals.append(float(item))
                elif isinstance(row, dict):
                    for key in ("correlation", "prodCorrelation", "max"):
                        if row.get(key) is not None:
                            vals.append(float(row[key]))
            if vals:
                return max(vals)
        return 0.0

    raise TypeError(f"Unsupported production correlation payload type: {type(payload).__name__}")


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
        long_count=int(is_block["longCount"]) if is_block.get("longCount") is not None else None,
        short_count=int(is_block["shortCount"]) if is_block.get("shortCount") is not None else None,
        checks=list(is_block.get("checks") or []),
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
        brain_runtime_mod: ModuleType | None = None,
        ace_lib_mod: ModuleType | None = None,
        session_provider_mod: ModuleType | None = None,
        storage: Any | None = None,
        enforce_official_settings: bool = False,
    ) -> None:
        self.cfg = config if config is not None else load_settings(config_path)
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.legacy_root = Path(legacy_root) if legacy_root is not None else DEFAULT_LEGACY_ROOT
        self.operators_cache_path = self.data_dir / "operators_registry.json"
        self.sim_options_cache_path = self.data_dir / "sim_options_snapshot.json"
        self.session = session
        self._credentials = credentials
        self.storage = storage
        self.enforce_official_settings = enforce_official_settings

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
        cooldown = float(self.cfg.get("correlation", {}).get("prod_corr_cooldown_seconds", 300))
        self.prod_corr_lock = prod_corr_lock or ProdCorrLock(
            lock_path=self.data_dir / "prod_corr_last_time.lock",
            cooldown_seconds=cooldown,
        )

        # Dynamically bind legacy wrapper modules from D:\打工人 (if available)
        self._brain_runtime = brain_runtime_mod or self._discover_brain_runtime()
        self._ace_lib = ace_lib_mod or self._discover_ace_lib()
        self._session_provider_mod = session_provider_mod or self._discover_session_provider()

    def _discover_brain_runtime(self) -> ModuleType | None:
        return _load_module_from_file("_wqb_legacy_brain_runtime", self.legacy_root / "brain_runtime.py")

    def _discover_ace_lib(self) -> ModuleType | None:
        for rel in _LEGACY_ACE_CANDIDATES:
            candidate = self.legacy_root / rel
            if candidate.is_file():
                return _load_module_from_file("_wqb_legacy_ace_lib", candidate)
        return None

    def _discover_session_provider(self) -> ModuleType | None:
        return _load_module_from_file(
            "_wqb_legacy_workflow_brain_sessions",
            self.legacy_root / "tools" / "workflow_brain_sessions.py",
        )

    def _new_authenticated_session(self) -> Any:
        """Session factory for BrainHttp: reuse injected session or authenticate."""
        return self._ensure_session()

    def _force_reauthenticate(self) -> None:
        """Drop the cached session so the next factory call performs a fresh login."""
        self.session = None
        self._brain_runtime = self._discover_brain_runtime()
        self.authenticate()

    def _ensure_session(self) -> Any:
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
        """Authenticate using the existing legacy ``brain_runtime.start_session`` wrapper.

        Args:
            allow_interactive_persona: If False (default), fail fast when Persona biometric
                authentication is required. If True, bridge to legacy
                ``tools/workflow_brain_sessions.py`` (``BrainSessionProvider``) to surface the
                biometric verification URL and poll until completion.
            persona_poll_interval: Seconds between ``complete_biometric`` checks.
            persona_timeout_seconds: Maximum wait budget for Persona completion.
            persona_prompt_cb: Optional callback invoked with the Persona URL (defaults to logging).
            sleep_fn: Optional sleep function (injectable for unit tests).
        """
        if self.session is not None:
            return True

        if allow_interactive_persona:
            return self._authenticate_via_persona_bridge(
                poll_interval=persona_poll_interval,
                timeout_seconds=persona_timeout_seconds,
                prompt_cb=persona_prompt_cb,
                sleep_fn=sleep_fn or time.sleep,
            )

        config_json = self.legacy_root / "user_config.json"
        if self._brain_runtime is not None and hasattr(self._brain_runtime, "start_session"):
            try:
                self.session = self._brain_runtime.start_session(
                    path=config_json if self._credentials is None else None,
                    credentials=self._credentials,
                )
                return True
            except Exception as exc:
                raise WQBAuthError(f"Legacy brain_runtime authentication failed: {exc}") from exc

        # Fallback only if legacy brain_runtime.py is unavailable on the host
        creds = self._credentials
        if creds is None:
            email = os.environ.get("WQB_EMAIL") or os.environ.get("BRAIN_EMAIL")
            password = os.environ.get("WQB_PASSWORD") or os.environ.get("BRAIN_PASSWORD")
            if email and password:
                creds = (email, password)
        if creds is None:
            raise WQBAuthError(
                f"Neither legacy brain_runtime ({self.legacy_root}) nor WQB credentials are available"
            )
        sess = requests.Session()
        sess.auth = creds
        resp = sess.post(f"{BRAIN_API_URL}/authentication", timeout=30)
        if resp.status_code not in (200, 201):
            sess.close()
            raise WQBAuthError(f"WQB authentication failed with HTTP {resp.status_code}")
        self.session = sess
        return True

    def _authenticate_via_persona_bridge(
        self,
        *,
        poll_interval: float,
        timeout_seconds: float,
        prompt_cb: Callable[[str], None] | None,
        sleep_fn: Callable[[float], None],
    ) -> bool:
        """Bridge interactive Persona biometric auth to ``tools/workflow_brain_sessions.py``."""
        if self._session_provider_mod is None or not hasattr(self._session_provider_mod, "BrainSessionProvider"):
            raise WQBAuthError(
                f"Interactive Persona bridge requested, but legacy workflow_brain_sessions.py "
                f"was not found under {self.legacy_root}"
            )

        legacy_dir = str(self.legacy_root)
        added_path = False
        if legacy_dir not in sys.path:
            sys.path.insert(0, legacy_dir)
            added_path = True

        try:
            credentials_loader = (lambda _p: self._credentials) if self._credentials is not None else None
            provider = self._session_provider_mod.BrainSessionProvider(
                self.legacy_root,
                credentials_loader=credentials_loader,
            )
            init_res = provider.create_session()
            session_id = init_res["session_id"]

            if init_res.get("requires_biometric"):
                biometric_url = str(init_res.get("biometric_url") or "")
                if prompt_cb is not None:
                    prompt_cb(biometric_url)
                else:
                    logger.warning(
                        "BRAIN Persona biometric authentication required. Open URL to verify: %s",
                        biometric_url,
                    )

                max_attempts = max(1, int(timeout_seconds / max(poll_interval, 0.01)))
                for _ in range(max_attempts):
                    sleep_fn(poll_interval)
                    status = provider.complete_biometric(session_id)
                    if status.get("success"):
                        break
                else:
                    raise WQBAuthError(
                        f"BRAIN Persona biometric authentication timed out after {timeout_seconds:.0f}s"
                    )

            record = provider.get_session(session_id)
            if not record or record.get("session") is None:
                raise WQBAuthError("BrainSessionProvider returned no active session")
            self.session = record["session"]
            return True
        except WQBAuthError:
            raise
        except Exception as exc:
            raise WQBAuthError(f"Interactive Persona authentication failed: {exc}") from exc
        finally:
            if added_path and legacy_dir in sys.path:
                sys.path.remove(legacy_dir)

    def attach_storage(self, storage: Any) -> None:
        """Bind a ``StorageManager`` instance for SQLite field caching and in-flight batch recovery."""
        self.storage = storage

    def refresh_sim_options(self) -> dict[str, Any]:
        """Fetch live ``OPTIONS /simulations`` from WQB and persist ``sim_options_snapshot.json``."""
        session = self._ensure_session()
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
        """Filter neutralization candidates dynamically against ``sim_options_snapshot.json``."""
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

        session = self._ensure_session()
        results: list[dict[str, Any]] = []

        if self._ace_lib is not None and hasattr(self._ace_lib, "get_datafields"):
            df = self._ace_lib.get_datafields(
                session,
                instrument_type=instrument_type,
                region=region.upper(),
                delay=int(delay),
                universe=universe.upper(),
                dataset_id=dataset_id,
                data_type=data_type,
            )
            if isinstance(df, pd.DataFrame):
                results = df.to_dict(orient="records")
            elif isinstance(df, list):
                results = df
        else:
            # Paginated REST fallback using the authenticated session
            limit = 50
            offset = 0
            while True:
                params: dict[str, Any] = {
                    "instrumentType": instrument_type,
                    "region": region.upper(),
                    "delay": int(delay),
                    "universe": universe.upper(),
                    "dataset.id": dataset_id,
                    "limit": limit,
                    "offset": offset,
                }
                if data_type and data_type.upper() != "ALL":
                    params["type"] = data_type.upper()
                resp = self.http.request("GET", f"{BRAIN_API_URL}/data-fields", params=params)
                resp.raise_for_status()
                payload = resp.json()
                batch = payload.get("results") or []
                results.extend(batch)
                total = int(payload.get("count", len(results)))
                offset += limit
                if not batch or len(results) >= total:
                    break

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
        """Return official WQB operator definitions and persist to data/operators_registry.json."""
        if use_cache and not force_refresh and self.operators_cache_path.is_file():
            cached = json.loads(self.operators_cache_path.read_text(encoding="utf-8"))
            if isinstance(cached, list):
                return cached

        session = self._ensure_session()
        operators: list[dict[str, Any]]
        if self._ace_lib is not None and hasattr(self._ace_lib, "get_operators"):
            raw = self._ace_lib.get_operators(session)
            if isinstance(raw, pd.DataFrame):
                operators = raw.to_dict(orient="records")
            elif isinstance(raw, list):
                operators = raw
            elif isinstance(raw, dict):
                operators = list(raw.get("operators") or raw.get("results") or [])
            else:
                operators = []
        else:
            resp = self.http.request("GET", f"{BRAIN_API_URL}/operators")
            resp.raise_for_status()
            raw = resp.json()
            operators = raw if isinstance(raw, list) else list(raw.get("operators") or raw.get("results") or [])

        self.operators_cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.operators_cache_path.write_text(
            json.dumps(operators, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return operators

    def submit_multi_simulation(
        self,
        expressions: list[str],
        shared_settings: SimSettings,
        *,
        fetch_pnl: bool = True,
        fetch_yearly_stats: bool = True,
    ) -> list[SimResult]:
        """Submit an exact-4 multi-simulation batch sharing one SimSettings object.

        Raises:
            BatchSizeError: If ``len(expressions) != exact_batch_size`` (4).
        """
        required_size = int(self.cfg.get("simulation", {}).get("exact_batch_size", 4))
        if len(expressions) != required_size:
            raise BatchSizeError(
                f"Multi-simulation requires strictly exact-{required_size} expressions, "
                f"got {len(expressions)}. Single-alpha degradation is forbidden."
            )

        session = self._ensure_session()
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
            # Start multi-simulation (prefer legacy ace_lib if present)
            if self._ace_lib is not None and hasattr(self._ace_lib, "start_simulation"):
                resp = self._ace_lib.start_simulation(session, sim_payloads)
            else:
                resp = self.http.request("POST", f"{BRAIN_API_URL}/simulations", json=sim_payloads)
            if getattr(resp, "status_code", 0) not in (200, 201):
                raise RuntimeError(
                    f"Multi-simulation creation failed (HTTP {getattr(resp, 'status_code', 'unknown')})"
                )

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
        children: list[str] = []
        if (not resumed_inflight) and self._ace_lib is not None and hasattr(self._ace_lib, "multisimulation_progress"):
            progress_result = self._ace_lib.multisimulation_progress(session, resp)
            if isinstance(progress_result, dict) and progress_result.get("completed"):
                children = list((progress_result.get("result") or {}).get("children") or [])
        else:
            max_wait = float(self.cfg.get("simulation", {}).get("poll_max_wait_seconds", 1800))
            poll = self.http.poll(
                location,
                max_wait_s=max_wait,
                done=lambda r: "children" in (r.json() or {}),
            )
            children = list((poll.json() or {}).get("children") or [])

        if len(children) != required_size:
            if self.storage is not None:
                self.storage.update_inflight_batch(
                    batch_hash,
                    status="FAILED",
                    error_message=f"Expected {required_size} children, got {len(children)}",
                )
            raise RuntimeError(
                f"Expected {required_size} multi-simulation children, received {len(children)}"
            )

        results: list[SimResult] = []
        for expr, child_ref in zip(expressions, children):
            child_url = child_ref if str(child_ref).startswith("http") else f"{BRAIN_API_URL}/simulations/{child_ref}"
            max_wait = float(self.cfg.get("simulation", {}).get("poll_max_wait_seconds", 1800))
            child_resp = self.http.poll(
                child_url,
                max_wait_s=max_wait,
                done=lambda r: ("alpha" in (r.json() or {})) or (r.json() or {}).get("status") in {"ERROR", "FAIL"},
            )
            child_data = child_resp.json() or {}

            alpha_id = child_data.get("alpha")
            if not alpha_id:
                err_msg = child_data.get("message") or child_data.get("status") or "Simulation produced no alpha ID"
                results.append(
                    SimResult(
                        alpha_id=None,
                        expression=expr,
                        settings=shared_settings,
                        raw_error=str(err_msg),
                    )
                )
                continue

            if self._ace_lib is not None and hasattr(self._ace_lib, "get_simulation_result_json"):
                detail = self._ace_lib.get_simulation_result_json(session, alpha_id)
            else:
                detail_resp = self.http.request("GET", f"{BRAIN_API_URL}/alphas/{alpha_id}")
                detail_resp.raise_for_status()
                detail = detail_resp.json()

            pnl = self.get_alpha_pnl(alpha_id) if fetch_pnl else None
            yearly = self.get_alpha_yearly_stats(alpha_id) if fetch_yearly_stats else None
            results.append(
                _parse_alpha_detail_to_sim_result(
                    detail,
                    expr,
                    shared_settings,
                    pnl_series=pnl,
                    yearly_stats=yearly,
                )
            )
        if self.storage is not None:
            self.storage.update_inflight_batch(batch_hash, status="COMPLETED", children=children)
        return results

    def get_alpha_pnl(self, alpha_id: str) -> dict[str, float]:
        """Fetch cumulative daily PnL series for an alpha as {YYYY-MM-DD: float}."""
        session = self._ensure_session()
        if self._ace_lib is not None and hasattr(self._ace_lib, "get_alpha_pnl"):
            raw = self._ace_lib.get_alpha_pnl(session, alpha_id)
            return parse_pnl_payload(raw)

        while True:
            resp = self.http.request("GET", f"{BRAIN_API_URL}/alphas/{alpha_id}/recordsets/pnl")
            retry_after = float(resp.headers.get("Retry-After", 0) or 0)
            if retry_after > 0:
                time.sleep(retry_after)
                continue
            resp.raise_for_status()
            if not (resp.text or "").strip():
                return {}
            return parse_pnl_payload(resp.json())

    def get_alpha_yearly_stats(self, alpha_id: str) -> list[dict[str, Any]]:
        """Fetch yearly statistics for an alpha."""
        session = self._ensure_session()
        if self._ace_lib is not None and hasattr(self._ace_lib, "get_alpha_yearly_stats"):
            df = self._ace_lib.get_alpha_yearly_stats(session, alpha_id)
            if isinstance(df, pd.DataFrame):
                return df.to_dict(orient="records")
            if isinstance(df, list):
                return df

        while True:
            resp = self.http.request("GET", f"{BRAIN_API_URL}/alphas/{alpha_id}/recordsets/yearly-stats")
            retry_after = float(resp.headers.get("Retry-After", 0) or 0)
            if retry_after > 0:
                time.sleep(retry_after)
                continue
            resp.raise_for_status()
            payload = resp.json() if (resp.text or "").strip() else {}
            records = payload.get("records") or []
            props = payload.get("schema", {}).get("properties", [])
            col_names = [p.get("name") for p in props if isinstance(p, dict)]
            if col_names and records:
                return [dict(zip(col_names, row)) for row in records]
            return []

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
        offset = 0
        while True:
            params = {
                "stage": "OS",
                "status": "ACTIVE",
                "settings.region": region_upper,
                "limit": limit,
                "offset": offset,
            }
            resp = self.http.request("GET", f"{BRAIN_API_URL}/users/self/alphas", params=params)
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("results") or []
            if not items:
                break

            for item in items:
                alpha_id = item.get("id")
                if not alpha_id:
                    continue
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

                pnl = self.get_alpha_pnl(alpha_id)
                storage.upsert_os_alpha_pnl(
                    alpha_id=alpha_id,
                    region=region_upper,
                    universe=universe,
                    delay=delay,
                    expression=expression,
                    submitted_at=submitted_at,
                    pnl_series=pnl,
                )

                fields = extractor(expression)
                if fields:
                    storage.record_submitted_field_usage(
                        region=region_upper,
                        field_ids=sorted(fields),
                        alpha_id=alpha_id,
                        submitted_at=submitted_at,
                    )
                synced_count += 1

            total = int(payload.get("count", 0))
            offset += limit
            if len(items) < limit or (total > 0 and offset >= total):
                break

        return synced_count

    def check_prod_correlation(self, alpha_id: str) -> float:
        """Query WQB production correlation protected by the 300s cross-process ProdCorrLock."""
        self.prod_corr_lock.acquire()
        session = self._ensure_session()

        if self._ace_lib is not None and hasattr(self._ace_lib, "get_prod_corr"):
            raw = self._ace_lib.get_prod_corr(session, alpha_id)
            return parse_prod_corr_payload(raw)

        while True:
            resp = self.http.request("GET", f"{BRAIN_API_URL}/alphas/{alpha_id}/correlations/prod")
            retry_after = float(resp.headers.get("Retry-After", 0) or 0)
            if retry_after > 0:
                time.sleep(retry_after)
                continue
            resp.raise_for_status()
            if not (resp.text or "").strip():
                return 0.0
            return parse_prod_corr_payload(resp.json())

    def mark_alpha_blue(self, alpha_id: str, description: str) -> bool:
        """Tag an alpha BLUE with its evolutionary description (never submits in Phase 1)."""
        session = self._ensure_session()
        if self._ace_lib is not None and hasattr(self._ace_lib, "set_alpha_properties"):
            resp = self._ace_lib.set_alpha_properties(
                session,
                alpha_id,
                color="BLUE",
                regular_desc=description,
            )
            return getattr(resp, "status_code", 200) in (200, 201, 204)

        resp = self.http.request(
            "PATCH",
            f"{BRAIN_API_URL}/alphas/{alpha_id}",
            json={"color": "BLUE", "regular": {"description": description}},
        )
        resp.raise_for_status()
        return resp.status_code in (200, 201, 204)
