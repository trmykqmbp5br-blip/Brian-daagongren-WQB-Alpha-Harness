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


def cancel_simulation(http: BrainHttp, url_or_id: str) -> bool:
    """Actively DELETE a timed-out or stuck simulation URL to free the concurrent slot (Post 45324233283863)."""
    if not url_or_id:
        return False
    target = url_or_id if str(url_or_id).startswith("http") else f"{API}/simulations/{url_or_id}"
    try:
        resp = http.request("DELETE", target)
        return int(getattr(resp, "status_code", 0) or 0) in {200, 202, 204, 404}
    except Exception as exc:
        logger.warning("Failed to DELETE stuck simulation %s: %s", target, exc)
        return False


def multisimulation_progress(
    http: BrainHttp,
    location: str,
    *,
    max_wait_s: float = 1800,
    abort_event: Any | None = None,
) -> list[str]:
    """Poll the parent multi-simulation until children are available."""
    resp = http.poll(
        location,
        max_wait_s=max_wait_s,
        done=lambda r: "children" in (r.json() or {}) or (r.json() or {}).get("status") in {"ERROR", "FAIL"},
        **_abort_kwargs(http, abort_event),
    )
    return list((resp.json() or {}).get("children") or [])


def get_simulation_result_json(http: BrainHttp, alpha_id: str) -> dict[str, Any]:
    if not alpha_id:
        return {}
    resp = http.request("GET", API + "/alphas/" + alpha_id)
    return resp.json() or {}


def get_alpha_pnl(http: BrainHttp, alpha_id: str, *, max_wait_s: float = 1800, abort_event: Any | None = None) -> dict[str, Any]:
    resp = http.poll(
        API + "/alphas/" + alpha_id + "/recordsets/pnl",
        max_wait_s=max_wait_s,
        done=lambda r: bool((r.text or "").strip()),
        **_abort_kwargs(http, abort_event),
    )
    return resp.json() if (resp.text or "").strip() else {}


def get_alpha_yearly_stats(http: BrainHttp, alpha_id: str, *, max_wait_s: float = 1800, abort_event: Any | None = None) -> list[dict[str, Any]]:
    resp = http.poll(
        API + "/alphas/" + alpha_id + "/recordsets/yearly-stats",
        max_wait_s=max_wait_s,
        done=lambda r: bool((r.text or "").strip()),
        **_abort_kwargs(http, abort_event),
    )
    payload = resp.json() if (resp.text or "").strip() else {}
    records = payload.get("records") or []
    props = payload.get("schema", {}).get("properties", [])
    names = [p.get("name") for p in props if isinstance(p, dict)]
    if names and records:
        return [dict(zip(names, row)) for row in records]
    return []


def get_prod_corr_with_headers(
    http: BrainHttp,
    alpha_id: str,
    *,
    max_wait_s: float = 15.0,
    max_retries: int = 4,
    retry_delay_s: float = 3.0,
) -> tuple[Any, dict[str, str]]:
    """Fetch production correlation with bounded transient-empty retries.

    Default budget is ~15s (was 80s with 5x20s). Retries back off geometrically
    and stop early when the empty payload is stable (no sign of progressing),
    which avoids burning the whole budget on alphas that will never get a corr.
    """
    import time

    elapsed = 0.0
    last_payload: Any = {}
    last_headers: dict[str, str] = {}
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
        last_headers = dict(getattr(resp, "headers", None) or {})
        payload: Any = resp.json() if raw_text else {}

        is_transient_empty = False
        if not raw_text or status_code == 202:
            is_transient_empty = True
        elif isinstance(payload, dict):
            schema = payload.get("schema") if isinstance(payload.get("schema"), dict) else {}
            records = payload.get("records")
            if payload.get("max") is None and schema.get("max") is None and not records:
                is_transient_empty = True

        last_payload = payload
        if not is_transient_empty:
            return payload, last_headers

        if attempt + 1 >= int(max_retries) or elapsed >= float(max_wait_s):
            break
        # Geometric backoff: 3s, 6s, 12s ... clipped by remaining budget.
        wait_s = min(float(retry_delay_s) * (2 ** attempt), max(0.0, float(max_wait_s) - elapsed))
        if wait_s > 0:
            sleep_fn(wait_s)
            elapsed += wait_s
    return last_payload, last_headers


def get_prod_corr(
    http: BrainHttp,
    alpha_id: str,
    *,
    max_wait_s: float = 15.0,
    max_retries: int = 4,
    retry_delay_s: float = 3.0,
) -> Any:
    """Fetch production correlation with bounded (~15s) transient-empty retries."""
    payload, _ = get_prod_corr_with_headers(
        http,
        alpha_id,
        max_wait_s=max_wait_s,
        max_retries=max_retries,
        retry_delay_s=retry_delay_s,
    )
    return payload


def _abort_kwargs(http: BrainHttp, abort_event: Any | None) -> dict[str, Any]:
    """Only real BrainHttp accepts abort_event; test fakes keep their old signature."""
    return ({"abort_event": abort_event}
            if abort_event is not None and isinstance(http, BrainHttp) else {})


def _poll_corr_endpoint(
    http: BrainHttp, path: str, *, max_wait_s: float = 300.0,
    max_retries: int = 4, retry_delay_s: float = 3.0,
) -> Any:
    """FIX(#8): poll a correlation endpoint with bounded empty-payload retries.

    A 200 with an empty body or a still-computing records set is a transient
    state; retry up to max_retimes honoring Retry-After, then return the empty
    payload so the caller reports UNKNOWN / NEEDS_EVIDENCE (never a faked 0.0).
    """
    import time

    elapsed = 0.0
    sleep_fn = getattr(http, "_sleep", None) or time.sleep
    last: Any = {}
    for attempt in range(max(1, int(max_retries))):
        remaining = max(1.0, float(max_wait_s) - elapsed)
        resp = http.poll(
            API + path,
            max_wait_s=remaining,
            done=lambda r: bool((r.text or "").strip())
                          and float((getattr(r, "headers", None) or {}).get("Retry-After", 0) or 0) <= 0,
        )
        headers = dict(getattr(resp, "headers", None) or {})
        raw = (getattr(resp, "text", "") or "").strip()
        last = resp.json() if raw else {}
        transient = not raw
        if isinstance(last, dict) and last:
            schema = last.get("schema") if isinstance(last.get("schema"), dict) else {}
            if last.get("max") is None and schema.get("max") is None and not last.get("records"):
                transient = True
        if not transient:
            return last
        if attempt + 1 >= int(max_retries) or elapsed >= float(max_wait_s):
            break
        retry_after = float(headers.get("Retry-After", 0) or 0)
        wait_s = min(retry_after or float(retry_delay_s) * (2 ** attempt),
                     max(0.0, float(max_wait_s) - elapsed))
        if wait_s > 0:
            sleep_fn(wait_s)
            elapsed += wait_s
    return last


def get_self_corr(http: BrainHttp, alpha_id: str, *, max_wait_s: float = 300.0) -> Any:
    """GET /alphas/{id}/correlations/self (platform SelfCorr)."""
    return _poll_corr_endpoint(http, "/alphas/" + alpha_id + "/correlations/self", max_wait_s=max_wait_s)


def get_power_pool_corr(http: BrainHttp, alpha_id: str, *, max_wait_s: float = 300.0) -> Any:
    """GET /alphas/{id}/correlations/power-pool (platform PowerPool Corr)."""
    return _poll_corr_endpoint(
        http, "/alphas/" + alpha_id + "/correlations/power-pool", max_wait_s=max_wait_s
    )


def get_alpha_daily_pnl(http: BrainHttp, alpha_id: str, *, max_wait_s: float = 300.0) -> Any:
    """GET /alphas/{id}/recordsets/daily-pnl for local 4-year SelfCorr."""
    resp = http.poll(
        API + "/alphas/" + alpha_id + "/recordsets/daily-pnl",
        max_wait_s=max_wait_s,
        done=lambda r: bool((r.text or "").strip()),
    )
    return resp.json() if (resp.text or "").strip() else {}


def set_alpha_properties(
    http: BrainHttp,
    alpha_id: str,
    *,
    color: str | None = None,
    regular_desc: str | None = None,
    tags: list[str] | None = None,
) -> Any:
    payload: dict[str, Any] = {}
    if color is not None:
        payload["color"] = color
    if regular_desc is not None:
        payload["regular"] = {"description": regular_desc}
    if tags is not None:
        payload["tags"] = list(tags)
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


def get_daily_simulation_activity(
    http: BrainHttp,
    *,
    start_date: str,
) -> dict[str, int]:
    """Fetch official daily simulation counts from /users/self/activities/simulations.

    Post 43058251853847. The filter key literally contains ``>=``, and requests
    percent-encodes it to ``date%3E%3D``, which the platform rejects with HTTP 400 -
    so the query string is built by hand and passed as a raw URL. This endpoint is the
    only authoritative source for the usage day, which is why sync-quota depends on it.
    """
    since = str(start_date)[:10]
    resp = http.request(
        "GET",
        f"{API}/users/self/activities/simulations?date>={since}",
    )
    payload = resp.json() if (getattr(resp, "text", "") or "").strip() else {}
    if not isinstance(payload, dict):
        return {}
    rec_block = payload.get("records")
    rows = rec_block.get("records") if isinstance(rec_block, dict) else rec_block
    out: dict[str, int] = {}
    if isinstance(rows, list):
        for item in rows:
            if isinstance(item, (list, tuple)) and len(item) >= 2 and item[0] is not None and item[1] is not None:
                try:
                    out[str(item[0])[:10]] = int(item[1])
                except (TypeError, ValueError):
                    continue
    return out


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
    "start_simulation", "cancel_simulation", "multisimulation_progress", "get_simulation_result_json",
    "get_alpha_pnl", "get_alpha_yearly_stats", "get_prod_corr", "get_prod_corr_with_headers",
    "set_alpha_properties", "get_datafields", "get_operators", "get_datasets",
    "get_simulation_options", "get_daily_simulation_activity", "submit_alpha_request",
]
