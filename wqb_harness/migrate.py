"""Step 6: cross-region / cross-universe alpha migration (thin, offline).

Two bridges (manual §6): settings migration (legal combos from region config) and
semantic field migration (structured gap list when a field is unavailable). Uses
AST field extraction - never regex, so `std` is not mistaken for a field (429 risk).
This module BUILDS a dry-run matrix; it never submits and never calls the platform.
"""
from __future__ import annotations

from typing import Any

from wqb_harness.core.ast_corrector import extract_identifiers
from wqb_harness.core.config import load_settings

# Regions where the platform forces maxTrade=ON (manual §5.2 / config regions).
MAX_TRADE_ON_REGIONS = {"ASI", "MEA"}


def _region_cfg(cfg: dict[str, Any], region: str) -> dict[str, Any]:
    regions = cfg.get("regions") or {}
    return regions.get(region.strip().upper()) or {}


def migrate_settings(
    source: dict[str, Any], target_region: str, *, cfg: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Build a legal target-region settings combo from a source settings dict."""
    cfg = cfg or load_settings()
    region = target_region.strip().upper()
    rcfg = _region_cfg(cfg, region)
    allowed = list(rcfg.get("allowed_neutralizations") or [])
    neutralization = str(source.get("neutralization", "")).upper()
    gap: dict[str, Any] = {}
    if allowed and neutralization not in allowed:
        gap["neutralization"] = {
            "requested": neutralization, "allowed": allowed,
            "hint": "switch to a legal axis or use the semantic bridge",
        }
        neutralization = allowed[0] if allowed else neutralization

    max_trade = "ON" if region in MAX_TRADE_ON_REGIONS else str(
        rcfg.get("max_trade") or source.get("max_trade") or "OFF"
    ).upper()
    universe = str(source.get("universe") or "TOP3000").upper()
    return {
        "region": region,
        "universe": universe,
        "delay": int(source.get("delay", 1)),
        "neutralization": neutralization,
        "decay": int(source.get("decay", 0)),
        "truncation": float(source.get("truncation", 0.08)),
        "max_trade": max_trade,
        "legal": not gap,
        "gaps": gap,
    }


def migrate_expression(
    expr: str, *, target_region: str, available_fields: set[str] | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Extract fields via AST and report semantic gaps (no silent field rewriting)."""
    _ops, fields = extract_identifiers(expr)
    available = available_fields or set()
    missing = sorted(f for f in fields if available and f not in available)
    return {
        "expression": expr,
        "target_region": target_region.strip().upper(),
        "used_fields": sorted(fields),
        "semantic_gaps": missing,
        "note": ("AST-extracted (no regex); supply semantic replacements for gaps"
                 if missing else "all fields available"),
    }


def migration_matrix(
    alpha_id: str,
    *,
    expression: str,
    source_settings: dict[str, Any],
    targets: list[str],
    available_fields: set[str] | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Dry-run migration matrix for one alpha across target regions."""
    cfg = cfg or load_settings()
    rows = []
    for region in targets:
        settings = migrate_settings(source_settings, region, cfg=cfg)
        expr_info = migrate_expression(
            expression, target_region=region,
            available_fields=available_fields, cfg=cfg,
        )
        rows.append({
            "target_region": region.strip().upper(),
            "settings": settings,
            "expression": expr_info,
            "ready": settings["legal"] and not expr_info["semantic_gaps"],
        })
    return {
        "alpha_id": alpha_id,
        "mode": "DRY_RUN",
        "submitted": False,
        "rows": rows,
    }


__all__ = [
    "migrate_settings", "migrate_expression", "migration_matrix",
    "MAX_TRADE_ON_REGIONS",
]
