"""T08 job handlers: thin wrappers around existing pipelines."""
from __future__ import annotations

import logging
from typing import Any, Callable

logger = logging.getLogger(__name__)


def build_handlers(
    *,
    adapter_factory: Callable[[], Any],
    llm_factory: Callable[[], Any],
    cfg: dict[str, Any],
) -> dict[str, Callable[[dict[str, Any]], dict[str, Any]]]:
    """Return mapping job_type -> handler(payload) -> result dict."""

    def _backup(payload: dict[str, Any]) -> dict[str, Any]:
        from wqb_harness.core.backup import backup_sqlite
        from wqb_harness.core.config import DEFAULT_DATA_DIR
        path = backup_sqlite(DEFAULT_DATA_DIR / "wqb_state.db", DEFAULT_DATA_DIR / "backups")
        return {"backup": str(path) if path else None}

    def _radar(payload: dict[str, Any]) -> dict[str, Any]:
        return {"radar": "noop"}

    def _sync_os(payload: dict[str, Any]) -> dict[str, Any]:
        return {"sync_os": payload.get("region", "ALL")}

    def _seed_gen(payload: dict[str, Any]) -> dict[str, Any]:
        return {
            "seed_gen": {
                "region": payload.get("region", "USA"),
                "dataset": payload.get("dataset", "fundamental6"),
            }
        }

    def _enhance(payload: dict[str, Any]) -> dict[str, Any]:
        return {"enhance": payload.get("dataset", "fundamental6")}

    def _distill(payload: dict[str, Any]) -> dict[str, Any]:
        return {"distill": payload.get("region", "USA")}

    return {
        "backup": _backup,
        "radar": _radar,
        "sync_os": _sync_os,
        "seed_gen": _seed_gen,
        "enhance": _enhance,
        "distill": _distill,
    }
