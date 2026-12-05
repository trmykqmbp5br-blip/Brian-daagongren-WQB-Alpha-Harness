"""Step 6: cross-region / cross-universe alpha migration (thin, offline).

Two bridges (manual §6): settings migration (legal combos from region config) and
semantic field migration (structured gap list when a field is unavailable). Uses
AST field extraction - never regex, so `std` is not mistaken for a field (429 risk).
This module BUILDS a dry-run matrix; it never submits and never calls the platform.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from wqb_harness.core.ast_corrector import extract_identifiers
from wqb_harness.core.config import PACKAGE_ROOT, load_settings

# Regions where the platform forces maxTrade=ON (manual §5.2 / config regions).
MAX_TRADE_ON_REGIONS = {"ASI", "MEA"}
_OFFICIAL_SNAPSHOT = PACKAGE_ROOT / "data" / "sim_options_snapshot.json"


def _load_official_region_options(
    snapshot_path: str | Path | None = None,
) -> dict[tuple[str, int], dict[str, list[str]]]:
    """Index the official API snapshot by (Region, Delay) -> universes/neutralizations.

    Reads only the local snapshot rows; never calls the platform. Returns an empty
    mapping if the snapshot is missing/malformed so callers fall back to settings.
    """
    path = Path(snapshot_path or _OFFICIAL_SNAPSHOT)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    out: dict[tuple[str, int], dict[str, list[str]]] = {}
    for row in (data.get("rows") or []):
        if not isinstance(row, dict):
            continue
        region = str(row.get("Region") or "").strip().upper()
        if not region:
            continue
        key = (region, int(row.get("Delay", 1)))
        out[key] = {
            "universe": [str(u).upper() for u in (row.get("Universe") or [])],
            "neutralization": [str(n).upper() for n in (row.get("Neutralization") or [])],
        }
    return out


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
    # Official snapshot first: validate/fallback universe by (region, delay).
    snapshot = _load_official_region_options()
    delay = int(source.get("delay", 1))
    # P2-2: NEVER borrow a D1 row for a D0 request. GLB/ASI/IND have no Delay 0 at
    # all, and the silent fallback used to hand back "legal=True" with D1 universes,
    # i.e. a migration plan the platform would reject on submission.
    official = snapshot.get((region, delay))
    if official is None:
        gap["delay"] = {
            "requested": delay,
            "supported": False,
            "hint": f"{region} has no official Delay {delay} option"
                     + (" (GLB/ASI/IND do not support Delay 0)" if delay == 0 else ""),
        }
        official = {}
    universe = str(source.get("universe") or "TOP3000").upper()
    allowed_universes = [str(u).upper() for u in (official.get("universe") or [])]
    universe_source = "snapshot"
    if allowed_universes:
        if universe not in allowed_universes:
            gap["universe"] = {
                "requested": universe, "allowed": allowed_universes,
                "fallback": allowed_universes[0],
            }
            universe = allowed_universes[0]
    else:
        # No snapshot row (e.g. MEA): fall back to settings.yaml region config.
        universe_source = "settings-fallback"
        fallback_universe = str(rcfg.get("universe") or "").upper()
        if fallback_universe and universe != fallback_universe:
            gap["universe"] = {
                "requested": universe,
                "allowed": [fallback_universe],
                "fallback": fallback_universe,
                "source": "settings",
            }
            universe = fallback_universe
    # FIX: official snapshot may also restrict neutralization for (region, delay).
    allowed_neut = [str(n).upper() for n in (official.get("neutralization") or [])]
    neut_source = "settings"
    if allowed_neut:
        neut_source = "snapshot"
        if neutralization not in allowed_neut:
            gap["neutralization"] = {
                "requested": neutralization, "allowed": allowed_neut,
                "fallback": allowed_neut[0], "source": "snapshot",
            }
            neutralization = allowed_neut[0]
    return {
        "region": region,
        "neutralization_source": neut_source,
        "universe": universe,
        "universe_source": universe_source,
        "delay": delay,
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
    # FIX: available_fields=set() means "zero fields available", NOT "no filter".
    # An explicit empty set must report every field as a gap.
    missing = sorted(f for f in fields if available_fields is not None and f not in available)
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
    "_load_official_region_options", "MAX_TRADE_ON_REGIONS",
]
