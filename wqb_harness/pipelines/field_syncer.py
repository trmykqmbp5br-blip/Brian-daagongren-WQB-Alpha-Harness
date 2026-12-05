"""Pure-Python Bulk Datafield Syncer (0 simulation quota, 0 LLM).

Fetches `/data-sets` and `/data-fields` from WorldQuant BRAIN and persists them
into local `datafields_cache` in `wqb_state.db` so mining sessions never need to
spawn parallel ad-hoc fetch scripts.
"""
from __future__ import annotations

import logging
from typing import Any, Sequence

from wqb_harness.core.brain_api import get_datafields, get_datasets
from wqb_harness.core.config import load_settings
from wqb_harness.core.http_client import WQBAuthError
from wqb_harness.core.storage import StorageManager

logger = logging.getLogger("wqb_harness.field_syncer")

DEFAULT_SYNC_TARGETS: tuple[str, ...] = (
    "DEU/1/TOP500",
    "DEU/0/TOP500",
    "EUR/1/TOP800",
    "USA/1/TOP3000",
)


def _fetch_datafields_with_retry(adapter, *, region: str, delay: int, universe: str,
                                 dataset_id: str, cfg: dict[str, Any] | None = None,
                                 max_retries: int = 3) -> list[dict[str, Any]]:
    """FIX(#3): bounded exponential backoff for one dataset field fetch.

    SSL/connection blips and a single auth expiry must not abort the whole bulk
    sync. WQBAuthError refreshes the shared session before the next retry.
    """
    import time

    full_cfg = cfg if cfg is not None else load_settings()
    sync_cfg = (full_cfg.get("datafields_cache") or {})
    max_retries = int(sync_cfg.get("sync_max_retries", max_retries))
    base_delay = float(sync_cfg.get("sync_retry_base_delay_s", 1.0))
    transient = (ConnectionError, TimeoutError, OSError)
    try:
        from requests.exceptions import ConnectionError as _RConn, SSLError as _RSSL
        transient = transient + (_RConn, _RSSL)
    except Exception:
        pass

    last_exc: Exception | None = None
    for attempt in range(max(1, max_retries)):
        try:
            return get_datafields(
                adapter.http, region=region, delay=delay, universe=universe,
                dataset_id=dataset_id, data_type="ALL",
            )
        except WQBAuthError as exc:
            last_exc = exc
            try:
                from wqb_harness.core.auth import invalidate_session_cache
                invalidate_session_cache()
                adapter._ensure_session()
            except Exception:
                pass
        except transient as exc:
            last_exc = exc
        if attempt + 1 >= max_retries:
            break
        time.sleep(base_delay * (2 ** attempt))
    raise last_exc if last_exc is not None else RuntimeError("sync fetch failed")



def parse_target(spec: str) -> tuple[str, int, str]:
    """Parse 'REGION/DELAY/UNIVERSE' (e.g. 'DEU/0/TOP500') into (region, delay, universe)."""
    parts = [p.strip() for p in str(spec).split("/") if p.strip()]
    if len(parts) != 3:
        raise ValueError(f"Invalid sync target {spec!r}; expected REGION/DELAY/UNIVERSE (e.g. DEU/0/TOP500)")
    region = parts[0].upper()
    try:
        delay = int(parts[1])
    except ValueError as exc:
        raise ValueError(f"Invalid delay in target {spec!r}") from exc
    universe = parts[2].upper()
    return region, delay, universe


def sync_target_fields(
    adapter: Any,
    storage: StorageManager,
    *,
    region: str,
    delay: int,
    universe: str,
    category: str = "",
    dataset_ids: Sequence[str] | None = None,
    skip_fresh: bool = True,
    stale_days: int | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Sync all (or selected) datasets & fields for one (region, delay, universe) into SQLite.

    P1-7: ``stale_days=None`` means "fall back to settings.yaml"; an explicit number
    ALWAYS wins (see sync_all_targets).
    """
    reg = region.upper()
    dly = int(delay)
    univ = universe.upper()
    target_label = f"{reg}/{dly}/{univ}"

    if dry_run:
        return {
            "target": target_label,
            "dry_run": True,
            "datasets_total": len(dataset_ids) if dataset_ids else 0,
            "datasets_synced": 0,
            "skipped_fresh": 0,
            "fields_upserted": 0,
            "errors": [],
        }

    # P1-7: a perfectly fresh local cache must cost ZERO API calls. The session was
    # created and get_datasets() was ALWAYS hit first, so the daemon pounded the
    # live API every round even when nothing could possibly be stale.
    if skip_fresh and dataset_ids and hasattr(storage, "has_fresh_target_cache"):
        _targets = [str(ds).strip() for ds in dataset_ids if str(ds).strip()]
        try:
            _all_fresh = bool(_targets) and all(
                storage.has_fresh_target_cache(
                    region=reg, delay=dly, universe=univ,
                    dataset_id=ds, stale_days=stale_days or 14,
                )
                for ds in _targets
            )
        except Exception:  # noqa: BLE001 - cache probe is an optimisation only
            _all_fresh = False
        if _all_fresh:
            return {
                "target": target_label, "dry_run": False,
                "datasets_total": len(_targets),
                "datasets_synced": 0,
                "skipped_fresh": len(_targets),
                "fields_upserted": 0, "errors": [],
                "cache_hit": True, "network_calls": 0,
            }

    adapter._ensure_session()
    if dataset_ids:
        ds_list = [str(d).strip() for d in dataset_ids if str(d).strip()]
    else:
        raw_ds = get_datasets(
            adapter.http,
            region=reg,
            delay=dly,
            universe=univ,
            category=category,
        )
        ds_list = [str(d.get("id") or "").strip() for d in raw_ds if isinstance(d, dict) and d.get("id")]

    datasets_synced = 0
    skipped_fresh = 0
    fields_upserted = 0
    errors: list[str] = []

    for ds_id in ds_list:
        if skip_fresh:
            cached = storage.get_cached_datafields(
                region=reg,
                delay=dly,
                universe=univ,
                dataset_id=ds_id,
                stale_days=stale_days,
            )
            if cached:
                skipped_fresh += 1
                continue

        try:
            # FIX(#3): retry transient SSL/auth blips; each dataset upsert
            # commits via its own connection, so a later interruption resumes
            # without refetching completed datasets.
            fields = _fetch_datafields_with_retry(
                adapter, region=reg, delay=dly, universe=univ,
                dataset_id=ds_id,
            )
            n = storage.upsert_datafields_cache(
                region=reg,
                delay=dly,
                universe=univ,
                dataset_id=ds_id,
                fields=fields,
                expected_count=len(fields),
            )
            datasets_synced += 1
            fields_upserted += n
            logger.info("[sync-fields] %s %s: %d fields cached", target_label, ds_id, n)
        except Exception as exc:
            msg = f"{target_label} {ds_id}: {exc}"
            errors.append(msg)
            logger.warning("[sync-fields] FAILED %s", msg)

    return {
        "target": target_label,
        "dry_run": False,
        "datasets_total": len(ds_list),
        "datasets_synced": datasets_synced,
        "skipped_fresh": skipped_fresh,
        "fields_upserted": fields_upserted,
        "errors": errors,
    }


def sync_all_targets(
    adapter: Any,
    storage: StorageManager,
    targets: Sequence[str] = DEFAULT_SYNC_TARGETS,
    *,
    category: str = "",
    dataset_ids: Sequence[str] | None = None,
    skip_fresh: bool = True,
    stale_days: int | None = None,
    dry_run: bool = False,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Sync multiple REGION/DELAY/UNIVERSE targets sequentially into datafields_cache."""
    full_cfg = cfg if cfg is not None else load_settings()
    # P1-7: an explicit CLI/py argument must WIN over settings.yaml. Reading the
    # config unconditionally meant --stale-days 1 silently became 14.
    if stale_days is None:
        eff_stale = int((full_cfg.get("datafields_cache") or {}).get("stale_days", 14))
    else:
        eff_stale = int(stale_days)
    per_target: list[dict[str, Any]] = []
    for raw_t in targets:
        reg, dly, univ = parse_target(raw_t)
        res = sync_target_fields(
            adapter,
            storage,
            region=reg,
            delay=dly,
            universe=univ,
            category=category,
            dataset_ids=dataset_ids,
            skip_fresh=skip_fresh,
            stale_days=eff_stale,
            dry_run=dry_run,
        )
        per_target.append(res)

    options_synced = False
    if not dry_run and hasattr(adapter, "sync_simulation_options"):
        try:
            adapter.sync_simulation_options()
            options_synced = True
        except Exception as exc:
            logger.warning("[sync-fields] OPTIONS /simulations snapshot sync skipped: %s", exc)

    return {
        "targets": per_target,
        "options_synced": options_synced,
        "total_datasets_synced": sum(r["datasets_synced"] for r in per_target),
        "total_skipped_fresh": sum(r["skipped_fresh"] for r in per_target),
        "total_fields_upserted": sum(r["fields_upserted"] for r in per_target),
        "errors": [e for r in per_target for e in r.get("errors", [])],
    }
