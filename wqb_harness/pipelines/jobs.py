"""T08 job handlers: thin wrappers around existing pipelines."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable

from wqb_harness.core.config import PACKAGE_ROOT

logger = logging.getLogger(__name__)


def build_handlers(
    *,
    adapter_factory: Callable[[], Any],
    llm_factory: Callable[[], Any],
    cfg: dict[str, Any],
    kb_dir: Path | None = None,
) -> dict[str, Callable[[dict[str, Any]], dict[str, Any]]]:
    """Return mapping job_type -> handler(payload) -> result dict."""

    def _kb_sync(payload: dict[str, Any]) -> dict[str, Any]:
        from wqb_harness.core.kb_store import KBStore
        from wqb_harness.core.kb_sync import KBSyncManager
        from wqb_harness.core.kb_digest import build_volumes

        kb = KBStore(config=cfg, kb_dir=kb_dir)
        syncer = KBSyncManager(kb, config=cfg)
        result = syncer.sync(auto_clean=bool(payload.get("auto_clean", True)))
        # Rebuild the merged digest volumes in the Drive-sync folder after each
        # weekly KB refresh. Only summaries live there, never raw note files.
        if bool(payload.get("build_digest", True)):
            try:
                result["digest"] = {
                    "volumes": build_volumes(kb_dir=kb_dir or (PACKAGE_ROOT / "kb"))
                }
            except Exception as exc:
                result["digest"] = {"error": str(exc)}
        return result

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
        "kb_sync": _kb_sync,
        "radar": _radar,
        "sync_os": _sync_os,
        "seed_gen": _seed_gen,
        "enhance": _enhance,
        "distill": _distill,
    }
