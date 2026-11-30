"""T21: shared CLI helpers (moved from harness_cli.py)."""
from __future__ import annotations
import argparse
import logging
from pathlib import Path
from typing import Any

from wqb_harness.core.ast_corrector import extract_identifiers
from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import WQBAdapter, _basic_extract_fields
from wqb_harness.pipelines.run_phase2 import DryRunWQBAdapter

logger = logging.getLogger("wqb_harness.harness_cli")


def _safe_extract_fields(expr: str) -> set[str]:
    try:
        _, fields = extract_identifiers(expr)
        return fields
    except Exception:
        return _basic_extract_fields(expr)


def _resolve_db_path(args: argparse.Namespace) -> Path:
    if getattr(args, "db_path", None):
        return Path(args.db_path)
    if getattr(args, "dry_run", False):
        return DEFAULT_DATA_DIR / "wqb_dry_run_state.db"
    return DEFAULT_DATA_DIR / "wqb_state.db"


def _init_adapter_and_storage(
    args: argparse.Namespace,
    cfg: dict[str, Any],
    *,
    require_auth: bool = False,
    sync_region: str | None = None,
) -> tuple[WQBAdapter, StorageManager]:
    db_path = _resolve_db_path(args)
    storage = StorageManager(db_path=db_path, config=cfg)
    if getattr(args, "dry_run", False):
        adapter: WQBAdapter = DryRunWQBAdapter(data_dir=db_path.parent, config=cfg)
        adapter.attach_storage(storage)
        return adapter, storage
    adapter = WQBAdapter(config=cfg, storage=storage)
    if require_auth:
        adapter.authenticate(allow_interactive_persona=bool(getattr(args, "allow_interactive_persona", False)))
        if sync_region:
            stale_days = int(cfg.get("phase2", {}).get("os_pnl_stale_days", 7))
            refreshed = adapter.sync_os_alphas(sync_region, storage, stale_days=stale_days, field_extractor=_safe_extract_fields)
            logger.info("[Bootstrap] Synced OS alphas for %s (refreshed=%d)", sync_region.upper(), refreshed)
    return adapter, storage


def _resolve_operator_whitelist(cfg: dict[str, Any], adapter: WQBAdapter) -> set[str]:
    ast_cfg = cfg.get("ast_and_vector", {})
    basic_ops = set(ast_cfg.get("bare_signal_basic_ops", []))
    vec_ops = set(ast_cfg.get("default_vec_ops", []))
    registry_path = getattr(adapter, "operators_cache_path", DEFAULT_DATA_DIR / "operators_registry.json")
    from wqb_harness.core.ast_corrector import load_operator_whitelist
    registry_ops = load_operator_whitelist(registry_path)
    if registry_ops:
        return registry_ops | vec_ops
    return basic_ops | vec_ops
