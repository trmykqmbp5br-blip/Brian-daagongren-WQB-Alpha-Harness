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


# Correlation endpoints are ASYNC on the platform: a GLB factor routinely needs
# 30-120s before /correlations/* returns a real payload, and in between it serves
# an empty body or a still-computing record set. Retrying a FIXED number of times
# (4 x geometric 3/6/12s = 21s) therefore gave up while the platform was still
# working, and the empty payload surfaced as NEEDS_EVIDENCE - a measurement
# failure reported as a verdict. The budget is now TIME-based: keep polling until
# max_wait_s is spent, honouring Retry-After when the platform sends one.
CORR_DEFAULT_WAIT_S = 180.0
CORR_BACKOFF_S = (2.0, 3.0, 5.0, 8.0, 10.0, 15.0)  # then stays at 15s (less idle tail)


def _corr_empty(payload: Any, raw_text: str, status_code: int) -> bool:
    """Is this response a transient "still computing" state?

    Only an EMPTY body, a 202, or a payload that EXPLICITLY reports `max: null`
    with no records means the platform is still working. A payload that simply
    does not carry the `max` key (e.g. the multi-sim `{results, count, children}`
    envelope) is a real answer from a different endpoint shape - treating it as
    transient made the (now time-based) loop spin for the whole budget.
    """
    if not (raw_text or "").strip() or status_code == 202:
        return True
    if not isinstance(payload, dict) or not payload:
        return True
    schema = payload.get("schema") if isinstance(payload.get("schema"), dict) else {}
    # A NUMERIC max is a real answer, whatever else the envelope carries.
    for value in (payload.get("max"), schema.get("max")):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return False
    # No number yet. Two shapes still mean "computing":
    #   * a `records` key that is empty (the endpoint exists but has no rows yet);
    #   * an explicit `max: null` (the field is there, the value is not).
    # A payload with NEITHER key is a different endpoint shape (e.g. the multi-sim
    # {results, count, children} envelope) and must be returned as-is - treating it
    # as transient made the time-based loop spin for the whole budget.
    if "records" in payload or "records" in schema:
        return True
    if "max" in payload or "max" in schema:
        return True
    return False


def _poll_until_payload(
    http: BrainHttp,
    path: str,
    *,
    max_wait_s: float,
    attempt_cap: int | None = None,
    allow_empty_exit: bool = False,
) -> tuple[Any, dict[str, str]]:
    """Poll one correlation endpoint until it yields a payload or the time is up.

    ``attempt_cap`` exists only for callers that pass an explicitly tiny budget
    (tests); the production paths are bounded by TIME, never by attempt count.
    """
    import time

    budget = max(1.0, float(max_wait_s))
    deadline = time.monotonic() + budget
    last_payload: Any = {}
    last_headers: dict[str, str] = {}
    sleep_fn = getattr(http, "_sleep", None) or time.sleep
    attempt = 0
    stable_empty_polls = 0
    # Single-layer polling: the old inner http.poll(max_wait_s=remaining) clamped
    # the remaining time to >=1.0s and raised WQBPollTimeoutError just before the
    # response arrived, turning a slow correlation into a 1.0s timeout. One GET per
    # iteration keeps the 30s HTTP timeout honest and lets us retry transient
    # (empty / 202 / max:null) responses ourselves.
    while time.monotonic() < deadline:
        resp = http.get(API + path)
        raw_text = (getattr(resp, "text", "") or "").strip()
        status_code = int(getattr(resp, "status_code", 200) or 200)
        # Lowercase ONCE here; every read below uses the canonical key so a
        # server sending "retry-after" / "RETRY-AFTER" is honoured identically.
        last_headers = {
            str(k).lower(): v
            for k, v in (getattr(resp, "headers", None) or {}).items()
        }
        try:
            last_payload = resp.json() if raw_text else {}
        except ValueError:
            last_payload = {}
        # A 200 JSON with records: [] and NO Retry-After is a settled EMPTY
        # pool (new regions with no submitted OS alphas), not a "still
        # computing" state. Two stable consecutive empty reads avoid burning
        # the whole time budget waiting for rows that will never arrive.
        _is_stable_empty = (
            status_code == 200
            and not last_headers.get("retry-after")
            and isinstance(last_payload, dict)
            and isinstance(last_payload.get("records"), list)
            and not last_payload["records"]
            # A settled EMPTY pool has NO numeric max: the field is either absent
            # or explicitly null. The old "key absent" test treated schema.max=None
            # as still-computing and burned the whole 300s budget on empty pools.
            and last_payload.get("max") is None
        )
        # Only PERSONAL pools (self / power-pool) may exit early on a settled
        # empty answer. The global production pool is never legitimately empty,
        # so an empty payload there is always "still computing" and must be
        # polled until a numeric max arrives or the budget runs out.
        if allow_empty_exit and _is_stable_empty:
            stable_empty_polls += 1
            if stable_empty_polls >= 2:
                return last_payload, last_headers
        else:
            stable_empty_polls = 0
        if not _corr_empty(last_payload, raw_text, status_code):
            return last_payload, last_headers
        attempt += 1
        left = deadline - time.monotonic()
        if left <= 0 or (attempt_cap is not None and attempt >= int(attempt_cap)):
            break
        retry_after = float(last_headers.get("retry-after", 0) or 0)
        if retry_after > 0:
            wait_s = min(retry_after, left)
        else:
            step = CORR_BACKOFF_S[min(attempt - 1, len(CORR_BACKOFF_S) - 1)]
            wait_s = min(step, left)
        if wait_s <= 0:
            break
        sleep_fn(wait_s)
    return last_payload, last_headers


def get_prod_corr_with_headers(
    http: BrainHttp,
    alpha_id: str,
    *,
    max_wait_s: float = CORR_DEFAULT_WAIT_S,
) -> tuple[Any, dict[str, str]]:
    """Fetch production correlation, polling for as long as the budget allows.

    See the CORR_DEFAULT_WAIT_S note: the old bound was ~15-21s, which is shorter
    than the platform's own compute time for GLB factors.
    """
    return _poll_until_payload(
        http, "/alphas/" + alpha_id + "/correlations/prod", max_wait_s=max_wait_s,
        allow_empty_exit=False,
    )


def get_prod_corr(
    http: BrainHttp,
    alpha_id: str,
    *,
    max_wait_s: float = CORR_DEFAULT_WAIT_S,
) -> Any:
    """Production correlation payload (time-bounded, not attempt-bounded)."""
    payload, _ = get_prod_corr_with_headers(http, alpha_id, max_wait_s=max_wait_s)
    return payload


def _abort_kwargs(http: BrainHttp, abort_event: Any | None) -> dict[str, Any]:
    """Only real BrainHttp accepts abort_event; test fakes keep their old signature."""
    return ({"abort_event": abort_event}
            if abort_event is not None and isinstance(http, BrainHttp) else {})


def _poll_corr_endpoint(
    http: BrainHttp, path: str, *, max_wait_s: float = 300.0,
    allow_empty_exit: bool = True,
) -> Any:
    """Poll a correlation endpoint until it settles or the TIME budget is spent.

    A 200 with an empty body or a still-computing records set is a transient
    state - the platform is still computing, which for self/power-pool routinely
    takes 30-120s. The previous attempt cap (4 tries, ~21s total) cut that short
    and returned an empty payload, so the caller reported NEEDS_EVIDENCE for a
    measurement that simply had not finished. Returning empty after the FULL
    budget is still correct: the caller reports UNKNOWN, never a faked 0.0.
    """
    payload, _ = _poll_until_payload(
        http, path, max_wait_s=max_wait_s, allow_empty_exit=allow_empty_exit,
    )
    return payload


def get_alpha_check(http: BrainHttp, alpha_id: str, *, max_wait_s: float = 300.0) -> Any:
    """Trigger platform check settlement via GET /alphas/{id}/check.

    WQB computes POWER_POOL_CORRELATION (and other is.checks rows) lazily:
    reading /alphas/{id} alone can keep returning PENDING until the check
    endpoint is hit. This call asks the platform to settle those checks,
    honouring Retry-After while it queues. It never invents a result; callers
    re-read the alpha and decide from the platform own answer.
    """
    if not alpha_id:
        return {}
    return _poll_until_payload(
        http, "/alphas/" + alpha_id + "/check", max_wait_s=max_wait_s,
    )[0]


def get_self_corr(http: BrainHttp, alpha_id: str, *, max_wait_s: float = 300.0) -> Any:
    """GET /alphas/{id}/correlations/self (platform SelfCorr)."""
    return _poll_corr_endpoint(
        http, "/alphas/" + alpha_id + "/correlations/self", max_wait_s=max_wait_s,
        allow_empty_exit=True,
    )


def get_power_pool_corr(http: BrainHttp, alpha_id: str, *, max_wait_s: float = 300.0) -> Any:
    """GET /alphas/{id}/correlations/power-pool (platform PowerPool Corr)."""
    return _poll_corr_endpoint(
        http, "/alphas/" + alpha_id + "/correlations/power-pool", max_wait_s=max_wait_s,
        allow_empty_exit=True,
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
    "get_alpha_pnl", "get_alpha_yearly_stats", "get_alpha_check", "get_prod_corr", "get_prod_corr_with_headers",
    "set_alpha_properties", "get_datafields", "get_operators", "get_datasets",
    "get_simulation_options", "get_daily_simulation_activity", "submit_alpha_request",
]
