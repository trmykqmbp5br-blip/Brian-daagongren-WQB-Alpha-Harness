"""Clean WQ BRAIN endpoint wrappers built on BrainHttp (T03).

Every function mirrors the legacy ace_lib/brain_runtime HTTP contract but
contains no imports from the old D directory. Returned structures stay
compatible with the existing WQBAdapter parsers.
"""
from __future__ import annotations

import logging
from typing import Any

from wqb_harness.core.http_client import BrainHttp

logger = logging.getLogger(__name__)
API = "https://api.worldquantbrain.com"


def start_simulation(http: BrainHttp, payloads: list[dict[str, Any]]) -> Any:
    return http.request("POST", API + "/simulations", json=payloads)


def multisimulation_progress(
    http: BrainHttp,
    location: str,
    *,
    max_wait_s: float = 1800,
) -> list[str]:
    """Poll the parent multi-simulation until children are available."""
    resp = http.poll(
        location,
        max_wait_s=max_wait_s,
        done=lambda r: "children" in (r.json() or {}) or (r.json() or {}).get("status") in {"ERROR", "FAIL"},
    )
    return list((resp.json() or {}).get("children") or [])


def get_simulation_result_json(http: BrainHttp, alpha_id: str) -> dict[str, Any]:
    if not alpha_id:
        return {}
    resp = http.request("GET", API + "/alphas/" + alpha_id)
    return resp.json() or {}


def get_alpha_pnl(http: BrainHttp, alpha_id: str, *, max_wait_s: float = 1800) -> dict[str, Any]:
    resp = http.poll(
        API + "/alphas/" + alpha_id + "/recordsets/pnl",
        max_wait_s=max_wait_s,
        done=lambda r: bool((r.text or "").strip()),
    )
    return resp.json() if (resp.text or "").strip() else {}


def get_alpha_yearly_stats(http: BrainHttp, alpha_id: str, *, max_wait_s: float = 1800) -> list[dict[str, Any]]:
    resp = http.poll(
        API + "/alphas/" + alpha_id + "/recordsets/yearly-stats",
        max_wait_s=max_wait_s,
        done=lambda r: bool((r.text or "").strip()),
    )
    payload = resp.json() if (resp.text or "").strip() else {}
    records = payload.get("records") or []
    props = payload.get("schema", {}).get("properties", [])
    names = [p.get("name") for p in props if isinstance(p, dict)]
    if names and records:
        return [dict(zip(names, row)) for row in records]
    return []


def get_prod_corr(
    http: BrainHttp,
    alpha_id: str,
    *,
    max_wait_s: float = 120.0,
    max_retries: int = 5,
    retry_delay_s: float = 20.0,
) -> Any:
    """Fetch production correlation with transient-empty retries (matching platform_functions 5x20s)."""
    import time

    elapsed = 0.0
    last_payload: Any = {}
    sleep_fn = getattr(http, "_sleep", None) or time.sleep

    for attempt in range(max(1, int(max_retries))):
        remaining = max(1.0, float(max_wait_s) - elapsed)
        resp = http.poll(
            API + "/alphas/" + alpha_id + "/correlations/prod",
            max_wait_s=remaining,
            done=lambda r: bool((r.text or "").strip()) and float((getattr(r, "headers", None) or {}).get("Retry-After", 0) or 0) <= 0,
        )
        raw_text = (getattr(resp, "text", "") or "").strip()
        status_code = int(getattr(resp, "status_code", 200) or 200)
        payload: Any = resp.json() if raw_text else {}
        last_payload = payload

        is_transient_empty = False
        if not raw_text or status_code == 202:
            is_transient_empty = True
        elif isinstance(payload, dict):
            schema = payload.get("schema") if isinstance(payload.get("schema"), dict) else {}
            records = payload.get("records")
            if payload.get("max") is None and schema.get("max") is None and not records:
                is_transient_empty = True

        if not is_transient_empty:
            return payload
        if attempt + 1 >= int(max_retries) or elapsed >= float(max_wait_s):
            break
        wait_s = min(float(retry_delay_s), max(0.0, float(max_wait_s) - elapsed))
        if wait_s > 0:
            sleep_fn(wait_s)
            elapsed += wait_s
    return last_payload


def set_alpha_properties(
    http: BrainHttp,
    alpha_id: str,
    *,
    color: str | None = None,
    regular_desc: str | None = None,
) -> Any:
    payload: dict[str, Any] = {}
    if color is not None:
        payload["color"] = color
    if regular_desc is not None:
        payload["regular"] = {"description": regular_desc}
    return http.request("PATCH", API + "/alphas/" + alpha_id, json=payload)


def get_datafields(
    http: BrainHttp,
    *,
    instrument_type: str = "EQUITY",
    region: str = "USA",
    delay: int = 1,
    universe: str = "TOP3000",
    dataset_id: str = "",
    data_type: str = "MATRIX",
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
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
        payload = http.request("GET", API + "/data-fields", params=params).json() or {}
        batch = payload.get("results") or []
        results.extend(batch)
        total = int(payload.get("count", len(results)))
        offset += limit
        if not batch or len(results) >= total:
            break
    return results


def get_datasets(
    http: BrainHttp,
    *,
    instrument_type: str = "EQUITY",
    region: str = "USA",
    delay: int = 1,
    universe: str = "TOP3000",
    category: str = "",
) -> list[dict[str, Any]]:
    """Fetch full dataset catalogue from the platform /data-sets endpoint (paginated)."""
    results: list[dict[str, Any]] = []
    limit = 50
    offset = 0
    while True:
        params: dict[str, Any] = {
            "instrumentType": instrument_type,
            "region": region.upper(),
            "delay": int(delay),
            "universe": universe.upper(),
            "limit": limit,
            "offset": offset,
        }
        if category:
            params["category"] = category
        payload = http.request("GET", API + "/data-sets", params=params).json() or {}
        batch = list(payload.get("results") or [])
        results.extend(batch)
        total = payload.get("count")
        offset += limit
        if not batch or len(batch) < limit or (total is not None and len(results) >= int(total)):
            break
    return results


def get_operators(http: BrainHttp) -> list[dict[str, Any]]:
    raw = http.request("GET", API + "/operators").json()
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        return list(raw.get("operators") or raw.get("results") or [])
    return []


def get_simulation_options(http: BrainHttp) -> dict[str, Any]:
    """Fetch official OPTIONS /simulations legal settings tree."""
    raw = http.request("OPTIONS", API + "/simulations").json()
    return dict(raw) if isinstance(raw, dict) else {}


def submit_alpha_request(http: BrainHttp, alpha_id: str, *, max_wait_s: float = 300.0) -> dict[str, Any]:
    """POST /alphas/{id}/submit and poll until completion (only for explicitly authorized submits)."""
    url = API + "/alphas/" + alpha_id + "/submit"
    resp = http.request("POST", url)
    status_code = int(getattr(resp, "status_code", 0) or 0)
    if status_code == 201 or (resp.headers.get("Retry-After") and float(resp.headers.get("Retry-After") or 0) > 0):
        resp = http.poll(
            url,
            max_wait_s=max_wait_s,
            done=lambda r: (
                int(getattr(r, "status_code", 0) or 0) >= 400
                or not r.headers.get("Retry-After")
                or float(r.headers.get("Retry-After") or 0) <= 0
            ),
        )
        status_code = int(getattr(resp, "status_code", 0) or 0)
    try:
        payload = resp.json() if (getattr(resp, "text", "") or "").strip() else {}
    except Exception:
        payload = {}
    return {"alpha_id": alpha_id, "http_status": status_code, "payload": payload}


__all__ = [
    "start_simulation", "multisimulation_progress", "get_simulation_result_json",
    "get_alpha_pnl", "get_alpha_yearly_stats", "get_prod_corr",
    "set_alpha_properties", "get_datafields", "get_operators", "get_datasets",
    "get_simulation_options", "submit_alpha_request",
]
