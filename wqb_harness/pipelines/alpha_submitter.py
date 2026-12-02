"""Explicitly-authorized alpha submission pipeline (separation of privilege).

`WQBAdapter` remains strictly submission-free. This module is the ONLY
submission entrypoint and fails CLOSED unless:
  1. Explicit user authorization is passed (`authorized=True` / `--i-authorize-submit`).
  2. Preflight checks pass: FULL mode (not QUICK_*), not already APPROVED,
     `fail_ra_count == 0`, `prod_corr < 0.70`, and `expression_gate` (<=20 total ops,
     <=12 distinct ops, 90-day ban, no bare VECTOR, no stacked weapons).
  3. Post-submit verification confirms platform `ACTIVE` via `verify_alpha`,
     updates local DB status to `APPROVED`, and records 90-day `submitted_field_usage`.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Sequence

from wqb_harness.core.brain_api import (
    get_simulation_result_json,
    set_alpha_properties,
    submit_alpha_request,
)
from wqb_harness.core.config import load_settings
from wqb_harness.core.expression_gate import check_expression, gate_config_from_cfg
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.payout_common import extract_fields
from wqb_harness.pipelines.verify_active import parse_alpha_detail, verify_alpha

logger = logging.getLogger("wqb_harness.alpha_submitter")


@dataclass
class SubmitOutcome:
    alpha_id: str
    submitted: bool = False
    verified_active: bool = False
    http_status: int | None = None
    platform_status: str = "UNKNOWN"
    recorded_fields: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def preflight_check_alpha(
    storage: StorageManager,
    alpha_id: str,
    *,
    cfg: dict[str, Any] | None = None,
    skip_local_checks: bool = False,
    skip_pc_check: bool = False,
    allow_untracked: bool = False,
    allow_ppa_route: bool = False,
) -> tuple[bool, list[str], dict[str, Any] | None]:
    """Fail-closed preflight check before any platform POST /alphas/{id}/submit."""
    full_cfg = cfg if cfg is not None else load_settings()
    with storage._connect() as conn:
        row = conn.execute(
            """
            SELECT expression, region, delay, universe, status, fail_ra_count, prod_corr,
                   checks_json, review_json, slot_type
            FROM alphas_record
            WHERE alpha_id = ?
            LIMIT 1
            """,
            (str(alpha_id),),
        ).fetchone()

    if row is None:
        if allow_untracked:
            return True, [], None
        return False, [f"alpha_id '{alpha_id}' not found in local alphas_record"], None

    expr, region, delay, univ, status, fail_cnt, pc, checks_raw, review_raw, slot_type = row
    row_dict = {
        "expression": str(expr or ""),
        "region": str(region or "DEU").upper(),
        "delay": int(delay if delay is not None else 1),
        "universe": str(univ or "TOP500").upper(),
        "status": str(status or ""),
        "fail_ra_count": fail_cnt,
        "prod_corr": pc,
        "review_json": review_raw,
        "slot_type": str(slot_type or "RA").upper(),
    }
    errors: list[str] = []
    if row_dict["status"] in {"QUICK_SIMULATED", "QUICK_CANDIDATE", "QUICK_PROMOTED"}:
        errors.append("QUICK mode alpha cannot be submitted; promote and run FULL first")
    if row_dict["status"] in {"REJECTED", "REJECTED_BY_USER", "ERROR"}:
        errors.append(f"alpha status is {row_dict['status']}")
    if row_dict["status"] == "APPROVED":
        errors.append("alpha is already APPROVED/submitted")
    if not skip_local_checks and int(fail_cnt or 0) > 0:
        errors.append(f"fail_ra_count={fail_cnt} > 0")
    if not skip_pc_check and (pc is None or float(pc) >= 0.70):
        errors.append(f"prod_corr={pc} is missing or >= 0.70")

    if checks_raw and not skip_local_checks:
        try:
            for c in json.loads(checks_raw) or []:
                if not isinstance(c, dict):
                    continue
                cname = str(c.get("name") or "").upper()
                cres = str(c.get("result") or "").upper()
                if cres == "PENDING":
                    errors.append(f"platform check {cname or 'UNKNOWN'} is still PENDING")
                if "INVESTABILITY" in cname and cres == "FAIL":
                    errors.append(f"platform check {cname} is FAIL")
        except Exception:
            pass

    if row_dict["expression"]:
        gc = gate_config_from_cfg(full_cfg)
        eff_slot = None if allow_ppa_route else row_dict["slot_type"]
        gr = check_expression(
            row_dict["expression"],
            storage=storage,
            region=row_dict["region"],
            delay=row_dict["delay"],
            universe=row_dict["universe"],
            slot_type=eff_slot,
            cfg=full_cfg,
            gate_cfg=gc,
        )
        if not gr.ok:
            errors.extend(gr.errors)

    return len(errors) == 0, errors, row_dict


def _extract_review_description(row_dict: dict[str, Any] | None) -> str | None:
    if not row_dict:
        return None
    raw = row_dict.get("review_json")
    if not raw:
        return None
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(parsed, dict) and parsed.get("platform_description"):
            return str(parsed["platform_description"]).strip()
    except Exception:
        return None
    return None


def submit_authorized_alphas(
    adapter: Any,
    storage: StorageManager,
    alpha_ids: Sequence[str],
    *,
    authorized: bool = False,
    dry_run: bool = False,
    skip_local_checks: bool = False,
    skip_pc_check: bool = False,
    allow_untracked: bool = False,
    allow_ppa_route: bool = False,
    description: str | None = None,
    cfg: dict[str, Any] | None = None,
) -> list[SubmitOutcome]:
    """Submit alphas ONLY when explicitly authorized (`authorized=True`), then verify ACTIVE."""
    if not authorized and not dry_run:
        raise PermissionError(
            "Explicit user authorization required (authorized=True / --i-authorize-submit)."
        )

    full_cfg = cfg if cfg is not None else load_settings()
    outcomes: list[SubmitOutcome] = []

    for aid in alpha_ids:
        aid_s = str(aid).strip()
        outcome = SubmitOutcome(alpha_id=aid_s)
        ok, errs, row_dict = preflight_check_alpha(
            storage,
            aid_s,
            cfg=full_cfg,
            skip_local_checks=skip_local_checks,
            skip_pc_check=skip_pc_check,
            allow_untracked=allow_untracked,
            allow_ppa_route=allow_ppa_route,
        )
        if not ok:
            outcome.errors.extend(errs)
            outcomes.append(outcome)
            continue

        if dry_run:
            outcome.notes.append("dry-run: preflight passed; no platform POST")
            outcomes.append(outcome)
            continue

        adapter._ensure_session()
        before_tags: list[str] = []
        if hasattr(adapter, "http") and hasattr(adapter.http, "request"):
            # Live pre-submit recheck against platform + 3-part description PATCH
            try:
                live_detail = get_simulation_result_json(adapter.http, aid_s)
                if isinstance(live_detail, dict) and live_detail:
                    before_tags = [str(t) for t in (live_detail.get("tags") or []) if t]
                    p_status, _sc_fail, failed_checks = parse_alpha_detail(live_detail)
                    if p_status == "ACTIVE" and not failed_checks:
                        outcome.platform_status = "ACTIVE"
                        outcome.verified_active = True
                        outcome.notes.append("already ACTIVE on platform; skipped duplicate POST")
                        outcomes.append(outcome)
                        continue
                    live_checks = (live_detail.get("is") or {}).get("checks") or live_detail.get("checks") or []
                    pending_live = [
                        str(c.get("name") or "") for c in live_checks
                        if isinstance(c, dict) and str(c.get("result") or "").upper() == "PENDING"
                    ]
                    if not skip_local_checks and (failed_checks or pending_live):
                        outcome.errors.append(
                            f"live platform recheck blocked submit (failed={failed_checks}, pending={pending_live})"
                        )
                        outcomes.append(outcome)
                        continue
            except Exception as exc:
                logger.debug("[submit-alpha] live pre-recheck warning for %s: %s", aid_s, exc)

            eff_desc = (description or _extract_review_description(row_dict) or "").strip()
            if eff_desc:
                try:
                    set_alpha_properties(
                        adapter.http,
                        aid_s,
                        regular_desc=eff_desc[:300],
                        tags=before_tags if before_tags else None,
                    )
                    if before_tags:
                        after_patch = get_simulation_result_json(adapter.http, aid_s)
                        if isinstance(after_patch, dict) and after_patch and not after_patch.get("tags"):
                            set_alpha_properties(adapter.http, aid_s, tags=before_tags)
                            outcome.notes.append("canary: restored wiped tags after PATCH")
                except Exception as exc:
                    # A description is part of the submission contract (AQP scores it).
                    # Never submit silently without the requested description.
                    msg = f"description PATCH failed for {aid_s}: {exc}"
                    outcome.errors.append(msg)
                    logger.warning("[submit-alpha] %s", msg)
                    if not skip_local_checks:
                        outcomes.append(outcome)
                        continue
                    outcome.notes.append(msg + " (proceeding because skip_local_checks=True)")

        res = submit_alpha_request(adapter.http, aid_s)
        http_status = int(res.get("http_status") or 0)
        outcome.http_status = http_status

        if http_status in (200, 201):
            outcome.submitted = True
            v = verify_alpha(adapter, aid_s)
            outcome.platform_status = v.platform_status
            outcome.verified_active = v.verified
            if v.verified:
                with storage._connect() as conn:
                    conn.execute(
                        "UPDATE alphas_record SET status = 'APPROVED' WHERE alpha_id = ?",
                        (aid_s,),
                    )
                if row_dict and row_dict["expression"]:
                    fields = sorted(extract_fields(row_dict["expression"]))
                    if fields:
                        storage.record_submitted_field_usage(
                            region=row_dict["region"],
                            field_ids=fields,
                            alpha_id=aid_s,
                            submitted_at=datetime.now(timezone.utc).isoformat(),
                            delay=int(row_dict["delay"]),
                        )
                        outcome.recorded_fields = fields
            else:
                outcome.notes.extend(v.notes)
        else:
            outcome.errors.append(f"POST /alphas/{aid_s}/submit returned HTTP {http_status}")

        outcomes.append(outcome)

    return outcomes
