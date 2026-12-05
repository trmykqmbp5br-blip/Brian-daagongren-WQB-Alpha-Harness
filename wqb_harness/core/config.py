"""Configuration loader for WQB Alpha Harness Workflow."""
from __future__ import annotations

import copy
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PACKAGE_ROOT / "config" / "settings.yaml"
DEFAULT_TEMPLATES_PATH = PACKAGE_ROOT / "config" / "enhancement_templates.yaml"
DEFAULT_DATA_DIR = PACKAGE_ROOT / "data"
DEFAULT_REPORTS_DIR = PACKAGE_ROOT / "reports"


@lru_cache(maxsize=8)
def _load_yaml_cached(path_str: str, mtime_ns: int, size: int) -> dict[str, Any]:
    """Parse a YAML mapping, cached on (path, mtime, size).

    Every gate calls load_settings(); re-parsing the 500-line settings file each
    time dominated a precheck that must stay well under a second. The cache key
    includes mtime and size, so an edited file is always re-read.
    """
    del mtime_ns, size  # key-only inputs
    path = Path(path_str)
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in settings file: {path}")
    return data


def load_settings(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load and return the YAML settings dictionary (mtime-cached, copy-safe).

    Returns a fresh deep copy so a caller that mutates the dict (many do) can never
    corrupt the cache for the next caller.
    """
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    try:
        stat = path.stat()
        cached = _load_yaml_cached(str(path), stat.st_mtime_ns, stat.st_size)
    except OSError:
        raise
    return copy.deepcopy(cached)


def load_enhancement_templates(templates_path: str | Path | None = None) -> dict[str, Any]:
    """Load and return the Phase 2 deterministic enhancement templates YAML."""
    path = Path(templates_path) if templates_path is not None else DEFAULT_TEMPLATES_PATH
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in enhancement templates file: {path}")
    return data


def get_region_config(cfg: dict[str, Any], region: str) -> dict[str, Any]:
    """Return region-specific configuration dict, raising KeyError if unknown."""
    regions = cfg.get("regions", {})
    key = region.upper()
    if key not in regions:
        raise KeyError(f"Unknown region '{region}'. Configured regions: {sorted(regions.keys())}")
    return regions[key]
