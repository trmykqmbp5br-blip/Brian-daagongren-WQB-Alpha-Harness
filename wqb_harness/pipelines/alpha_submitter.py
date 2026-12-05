"""Explicitly-authorized alpha submission pipeline (separation of privilege).

`WQBAdapter` remains strictly submission-free. This module is the ONLY
submission entrypoint and fails CLOSED unless:
  1. Explicit user authorization is passed (`authorized=True` / `--i-authorize-submit`).
  2. Preflight checks pass: FULL mode (not QUICK_*), not already APPROVED,
     `fail_ra_count == 0`, a FRESH `prod_corr` below `family_strategy.pc_hard_max`,
     and `expression_gate` (<=24 total ops per config,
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
from wqb_harness.core.corr_policy import is_prod_corr_fresh, pc_hard_max, self_corr_hard_max
from wqb_harness.core.expression_gate import check_expression, gate_config_from_cfg
from wqb_harness.core.gates import evaluate_genius_net_impact
from wqb_harness.core.quota import QuotaGuard
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.payout_common import extract_fields, normalize_margin_bps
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
    bypass_genius_gate: bool = False,
    authorize_extra_slot: bool = False,
) -> tuple[bool, list[str], dict[str, Any] | None]:
    """Fail-closed preflight check before any platform POST /alphas/{id}/submit.

    ``authorize_extra_slot`` is the explicit human override for the daily submission
    ledger: by default the 5th regular submit of a platform day is BLOCKED, and this
    flag is the only way past it (A1 / KB 44695807123991).
    """
    full_cfg = cfg if cfg is not None else load_settings()
    with storage._connect() as conn:
        row = conn.execute(
            """
            SELECT expression, region, delay, universe, status, fail_ra_count, prod_corr,
                   checks_json, review_json, slot_type, turnover, margin, self_corr, prod_corr_at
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

    (
        expr, region, delay, univ, status, fail_cnt, pc, checks_raw, review_raw,
        slot_type, turnover_raw, margin_raw, self_corr_raw, pc_at,
    ) = row
    row_dict = {
        "expression": str(expr or ""),
        "turnover": turnover_raw,
        "margin": margin_raw,
        "self_corr": self_corr_raw,
        "region": str(region or "DEU").upper(),
        "delay": int(delay if delay is not None else 1),
        "universe": str(univ or "TOP500").upper(),
        "status": str(status or ""),
        "fail_ra_count": fail_cnt,
        "prod_corr": pc,
        # A2: a ProdCorr from another day is not evidence (KB 44790178030487).
        "prod_corr_at": pc_at,
        "prod_corr_fresh": is_prod_corr_fresh(pc, pc_at, full_cfg),
        "review_json": review_raw,
        "slot_type": str(slot_type or "RA").upper(),
    }
    errors: list[str] = []
    # A1: 4 regular + 1 Super per platform day; refuse when the ledger is full so we
    # never burn a failed submit against a closed slot.
    daily_regular_cap = int((full_cfg.get("submit") or {}).get("daily_regular_slots", 4))
    used_regular = 0
    try:
        # P0-1: the allowance is ACCOUNT-WIDE and the day is the platform's US-Eastern
        # day. Counting per-region on a UTC date is how 8 submissions fit into "4 slots".
        used_regular = storage.submission_slots_used(
            quota_date=QuotaGuard(storage, full_cfg).today(), slot_kind="REGULAR"
        )
    except Exception:  # pragma: no cover - storage without the ledger
        used_regular = 0
    over_cap = daily_regular_cap > 0 and used_regular >= daily_regular_cap
    if over_cap and not authorize_extra_slot:
        errors.append(
            f"daily submission slots exhausted: {used_regular}/{daily_regular_cap} "
            "account-wide regular slots already used today "
            "(pass --authorize-extra-slot to override)"
        )
    elif over_cap and authorize_extra_slot:
        # Explicit human authorization wins, but it is surfaced, not silent.
        logger.warning(
            "[submit-alpha] authorized over-quota submit for %s: %d/%d regular slots used",
            alpha_id,
            used_regular,
            daily_regular_cap,
        )
    if row_dict["status"] in {"QUICK_SIMULATED", "QUICK_CANDIDATE", "QUICK_PROMOTED"}:
        errors.append("QUICK mode alpha cannot be submitted; promote and run FULL first")
    if row_dict["status"] in {"REJECTED", "REJECTED_BY_USER", "ERROR"}:
        errors.append(f"alpha status is {row_dict['status']}")
    if row_dict["status"] == "APPROVED":
        errors.append("alpha is already APPROVED/submitted")
    if not skip_local_checks and int(fail_cnt or 0) > 0:
        errors.append(f"fail_ra_count={fail_cnt} > 0")
    pc_ceiling = pc_hard_max(full_cfg)
    self_corr_ceiling = self_corr_hard_max(full_cfg)
    if not skip_pc_check and not row_dict["prod_corr_fresh"]:
        # A2: an expired -- or never stamped -- ProdCorr is not proof, even when the
        # number itself looks good. The platform re-measures, so must we.
        detail = "missing" if pc is None else f"{float(pc):.4f} measured at {pc_at}"
        errors.append(
            f"prod_corr is stale or missing ({detail}); re-measure within "
            f"{full_cfg.get('correlation', {}).get('prod_corr_ttl_hours', 24)}h "
            "before submitting (prodcorr-daemon --once re-queues it)"
        )
    elif not skip_pc_check and float(pc) >= pc_ceiling:
        errors.append(f"prod_corr={float(pc):.4f} >= pc_hard_max {pc_ceiling:.2f}")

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
        # ``--allow-ppa-route`` used to mean "skip the gate" (eff_slot=None), which is
        # backwards: the alpha is still force-routed to Power Pool either way. It now
        # means "I acknowledge this alpha is PPA-routed and want it submitted as PPA",
        # so the expression is validated against the PPA lane instead of being unchecked.
        eff_slot = "PPA" if allow_ppa_route else row_dict["slot_type"]
        gr = check_expression(
            row_dict["expression"],
            storage=storage,
            region=row_dict["region"],
            delay=row_dict["delay"],
            universe=row_dict["universe"],
            slot_type=eff_slot,
            cfg=full_cfg,
            gate_cfg=gc,
            enforce_lesson61="hard",
        )
        if not gr.ok:
            errors.extend(gr.errors)
            # L1: lesson 61 is adjudicated HERE, at the submit exit - the only place
            # that knows the remaining PPA / ATOM quota. During search the same shape
            # was merely tagged, precisely so the expression kept its attribution.
            if not allow_ppa_route and any(
                "Lesson 61" in e or "force-routed to PPA" in e for e in gr.errors
            ):
                errors.append(
                    "this alpha is force-routed to Power Pool by the platform; submit it "
                    "with --allow-ppa-route (PPA lane), or widen it with a genuinely "
                    "orthogonal second leg / >8 unique operators first"
                )

    # BUG-01 + margin evidence: Genius Net-Impact is a HARD pre-submit gate (fail closed).
    # A NULL margin means the platform never reported one, so the fee cushion cannot be
    # evaluated; that is missing evidence, not a free pass.
    if row_dict["expression"] and not bypass_genius_gate:
        if row_dict.get("margin") is None:
            errors.append(
                "MISSING_EVIDENCE: margin is NULL in alphas_record; the Genius fee-cushion "
                "gate cannot be evaluated (re-simulate so the platform reports margin, or "
                "pass --bypass-genius-gate explicitly)"
            )
    if row_dict["expression"] and not bypass_genius_gate and row_dict.get("margin") is not None:
        genius_res = evaluate_genius_net_impact(
            row_dict["expression"],
            delay=row_dict["delay"],
            # Unknown margin is MISSING EVIDENCE, not a 0 bps fee cushion: pass None so
            # the gate does not veto on data we never had (evidence-completeness and
            # prod_corr checks gate that separately).
            margin_bps=(
                normalize_margin_bps(row_dict["margin"])
                if row_dict.get("margin") is not None
                else None
            ),
            turnover=_normalize_turnover(row_dict.get("turnover")),
            prod_corr=float(pc) if pc is not None else None,
            self_corr=(float(row_dict["self_corr"]) if row_dict.get("self_corr") is not None else None),
            pc_hard_max=pc_ceiling,
            # Bug 4 fix: omitting this fell back to the 0.70 default, so the submitter
            # silently accepted anything the ranker had already rejected at 0.50.
            self_corr_hard_max=self_corr_ceiling,
            # V5: the fee cushion is per REGION and per CHANNEL. Without these the
            # gate compared a DEU alpha against a USA floor and could not tell a
            # PPA tag decision from a submission veto.
            region=str(row_dict.get("region") or "USA"),
            channel=str(row_dict.get("channel") or "RA"),
            cfg=cfg,
        )
        row_dict["genius_net_impact"] = genius_res
        if not genius_res.get("passed", True):
            for veto in genius_res.get("vetoes") or []:
                errors.append(f"GENIUS_NET_IMPACT_VETO: {veto}")

    return len(errors) == 0, errors, row_dict


def _normalize_turnover(raw: Any) -> float | None:
    """Normalize stored turnover into a 0~1 fraction for gate math (percent inputs allowed)."""
    if raw is None:
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    if val != val:  # NaN
        return None
    return val / 100.0 if val > 2.0 else val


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


def order_ppa_submissions(alpha_ids: Sequence[str], classifications: dict[str, set[str]]) -> list[str]:
    """Gap 4: [ATOM+PPA] before pure PPA; pure PPA cap is checked separately."""
    def is_atom_ppa(aid: str) -> bool:
        cs = classifications.get(aid, set())
        return "POWER_POOL:POWER_POOL_ELIGIBLE" in cs and "DATA_USAGE:SINGLE_DATA_SET" in cs

    dual = [a for a in alpha_ids if is_atom_ppa(str(a))]
    rest = [a for a in alpha_ids if not is_atom_ppa(str(a))]
    return dual + rest


def pure_ppa_cap_blocked(
    classifications: dict[str, set[str]],
    cfg: dict | None = None,
    *,
    storage: Any | None = None,
    month: str | None = None,
    region_by_alpha: dict[str, str] | None = None,
) -> bool:
    """True when ANY region reaches the monthly pure-PPA cap (Post 39975714633751).

    FIX(ced11a4-audit): group by region, exclude REGULAR:REGULAR (PPA+RA is not
    pure PPA), and overlay already-submitted pure-PPA OS rows from the ledger.
    """
    from collections import Counter

    cap = int(((cfg or {}).get("submit") or {}).get("monthly_ppa_cap", 10))
    region_by_alpha = region_by_alpha or {}
    pure: Counter = Counter()
    for aid, cs in classifications.items():
        if "POWER_POOL:POWER_POOL_ELIGIBLE" not in cs:
            continue
        if "DATA_USAGE:SINGLE_DATA_SET" in cs:  # ATOM+PPA dual is exempt
            continue
        if "REGULAR:REGULAR" in cs:            # PPA+RA is NOT pure PPA
            continue
        reg = str(region_by_alpha.get(aid, "UNK")).upper()
        pure[reg] += 1
    if storage is not None and month:
        try:
            for row in storage.submit_ledger_rows(quota_date=month, limit=500):
                notes = str(row.get("notes") or "")
                if "PURE_PPA" in notes.upper():
                    pure[str(row.get("region") or "UNK").upper()] += 1
        except Exception:
            pass  # ledger is an overlay; never fabricate a pass on error
    # P2-3: strictly greater. Nine already submitted plus this batch's single
    # pure-PPA alpha fills the tenth legal monthly slot; >= rejected it one short.
    return any(n > cap for n in pure.values())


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
    bypass_genius_gate: bool = False,
    authorize_extra_slot: bool = False,
    description: str | None = None,
    cfg: dict[str, Any] | None = None,
    classifications: dict[str, set[str]] | None = None,
    region_by_alpha: dict[str, str] | None = None,
) -> list[SubmitOutcome]:
    """Submit alphas ONLY when explicitly authorized (`authorized=True`), then verify ACTIVE."""
    if not authorized and not dry_run:
        raise PermissionError(
            "Explicit user authorization required (authorized=True / --i-authorize-submit)."
        )

    full_cfg = cfg if cfg is not None else load_settings()
    outcomes: list[SubmitOutcome] = []
    try:
        # P0-1: one US-Eastern day for every ledger write in this call. The old code
        # let submit.py fall back to the UTC date, so between 08:00 and 13:00 Beijing
        # the CLI and the ledger disagreed about which day it was.
        quota_day: str | None = QuotaGuard(storage, full_cfg).today()
    except Exception:  # pragma: no cover - storage without the ledger
        quota_day = None

    def _ledger(aid_s: str, region: str, outcome: str, *, http_status: int | None = None,
                notes: str | None = None) -> None:
        try:
            storage.record_submission(
                alpha_id=aid_s,
                region=region or "",
                slot_kind="REGULAR",
                outcome=outcome,
                quota_date=quota_day,
                http_status=http_status,
                notes=notes,
            )
        except Exception as ledger_exc:  # pragma: no cover - defensive
            logger.warning("[submit-alpha] ledger write failed for %s: %s", aid_s, ledger_exc)

    _classes = classifications or {}
    if _classes:
        from wqb_harness.core.quota import QuotaGuard
        try:
            _month = (QuotaGuard(storage, full_cfg).today() or "")[:7]
        except Exception:
            _month = ""
        if pure_ppa_cap_blocked(_classes, full_cfg, storage=storage, month=_month,
                                region_by_alpha=region_by_alpha):
            return [SubmitOutcome(alpha_id=str(a), errors=["pure PPA >=10: blocked"]) for a in alpha_ids]
        alpha_ids = order_ppa_submissions(alpha_ids, _classes)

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
            bypass_genius_gate=bypass_genius_gate,
            authorize_extra_slot=authorize_extra_slot,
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
        live_detail: dict[str, Any] = {}  # safe default for the classification fallback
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
                        if isinstance(after_patch, dict) and after_patch:
                            # BUG-07: detect PARTIAL tag loss too (the old check only fired
                            # when the platform wiped the whole tag list).
                            after_tags = [str(t) for t in (after_patch.get("tags") or []) if t]
                            after_set = set(after_tags)
                            missing_tags = {t for t in before_tags if t not in after_set}
                            if missing_tags:
                                restored_tags = sorted(set(before_tags) | after_set)
                                set_alpha_properties(adapter.http, aid_s, tags=restored_tags)
                                if not after_tags:
                                    outcome.notes.append("canary: restored wiped tags after PATCH")
                                else:
                                    outcome.notes.append(
                                        "canary: restored partially-lost tags after PATCH "
                                        f"(missing={sorted(missing_tags)})"
                                    )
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

        try:
            res = submit_alpha_request(adapter.http, aid_s)
        except Exception as exc:
            # A5: the POST may already have been accepted before the connection died,
            # so the slot is AMBIGUOUS rather than free - never silently retry a submit
            # (KB 44464976726167: "提交后断网或超时，标记 AMBIGUOUS").
            msg = f"submit POST failed/uncertain for {aid_s}: {exc}"
            outcome.errors.append(msg)
            outcome.platform_status = "AMBIGUOUS"
            outcome.notes.append(
                "AMBIGUOUS: verify on the platform before retrying; this consumed a slot"
            )
            if not dry_run and row_dict is not None:
                _ledger(aid_s, str(row_dict.get("region") or ""), "AMBIGUOUS", notes=str(exc)[:200])
            outcomes.append(outcome)
            continue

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
                # A1: book the consumed regular submission slot.
                # P1-4: tag pure-PPA rows so the monthly cap can see history;
                # prefer region_by_alpha over the local record.
                _cs = (classifications or {}).get(aid_s, set())
                # P2: CLI callers may omit classifications; fall back to the live
                # platform detail already fetched above.
                if not _cs and isinstance(live_detail, dict):
                    _cs = {
                        str((c or {}).get("id", ""))
                        for c in (live_detail.get("classifications") or [])
                        if isinstance(c, dict)
                    } - {""}
                _is_pure_ppa = (
                    "POWER_POOL:POWER_POOL_ELIGIBLE" in _cs
                    and "DATA_USAGE:SINGLE_DATA_SET" not in _cs
                    and "REGULAR:REGULAR" not in _cs
                )
                _region = (
                    str((region_by_alpha or {}).get(aid_s) or "")
                    or str((row_dict or {}).get("region") or "")
                )
                _ledger(
                    aid_s,
                    _region,
                    "SUBMITTED",
                    http_status=http_status,
                    notes="PURE_PPA" if _is_pure_ppa else None,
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
                # P0-1: the platform answered 200/201 but the alpha is not verifiably
                # ACTIVE. The POST may have consumed a slot, so booking NOTHING here is
                # exactly the double-spend hole A5 exists to close.
                outcome.platform_status = "AMBIGUOUS"
                outcome.notes.extend(v.notes)
                outcome.notes.append(
                    "AMBIGUOUS: platform returned a success status but verify_alpha did not "
                    "confirm ACTIVE; this consumed a slot - re-check before retrying"
                )
                _ledger(
                    aid_s,
                    str((row_dict or {}).get("region") or ""),
                    "AMBIGUOUS",
                    http_status=http_status,
                    notes=f"unverified after HTTP {http_status}: {v.platform_status}",
                )
        elif http_status in (409, 429) or http_status >= 500:
            # The platform refused or errored without telling us the outcome: the slot
            # may or may not be consumed, so record it as AMBIGUOUS (A5).
            outcome.platform_status = "AMBIGUOUS"
            outcome.errors.append(f"POST /alphas/{aid_s}/submit returned HTTP {http_status}")
            _ledger(
                aid_s,
                str((row_dict or {}).get("region") or ""),
                "AMBIGUOUS",
                http_status=http_status,
                notes=f"http {http_status}",
            )
        else:
            outcome.errors.append(f"POST /alphas/{aid_s}/submit returned HTTP {http_status}")
            _ledger(
                aid_s,
                str((row_dict or {}).get("region") or ""),
                "FAILED",
                http_status=http_status,
            )

        outcomes.append(outcome)

    return outcomes
