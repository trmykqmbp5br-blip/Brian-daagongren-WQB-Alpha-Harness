"""Manual confirmation desk - six-dimension health card (read-only).

Aggregates per-alpha evidence from campaign ledger files; NEVER calls the
platform. The submit button is enabled ONLY when all five hard dimensions pass:
PC/SC numbers must stay within the settings.yaml thresholds and the skeptic
verdict must be a validate_verdict-signed PASS bound to the original pack.
Missing evidence disables the button (fail-closed) and is reported explicitly.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.corr_policy import evaluate_corr_gate  # noqa: F401 (re-exported for tests)

DIMENSIONS = ("base_gate", "end_gate", "pc_sc", "robust", "skeptic", "ppa")
# NOT_APPLICABLE is accepted for the PPA dimension ONLY: it is a PPA-channel fact
# and on RA/ATOM there is nothing to confirm. Every other dimension must be an
# affirmative PASS/PROCEED - a blanket exception would let any future dimension
# unlock the button merely by declining to be measured.
_NEUTRAL_DEFAULT = {"PASS", "PROCEED"}
_NEUTRAL_OPTIONAL = {"PASS", "PROCEED", "NOT_APPLICABLE"}
_DIM_NEUTRAL = {"ppa": _NEUTRAL_OPTIONAL}


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _signed_json(path: Path) -> dict[str, Any] | None:
    """T2.3(V7): read an audit only if its HMAC signature is intact."""
    from wqb_harness.core.task_exchange import verify_signed_audit

    ok, payload, _reason = verify_signed_audit(path)
    return payload if ok else None


def _index_row(index: Path, alpha_id: str) -> dict[str, str]:
    """Match by the alpha_id HEADER column, never by hardcoded cells[0]."""
    if not index.is_file():
        return {}
    try:
        lines = index.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    if not lines:
        return {}
    header = lines[0].split("\t")
    for line in lines[1:]:
        row = dict(zip(header, line.split("\t")))
        if row.get("alpha_id") == alpha_id:
            return row
    return {}


def _as_number(value: Any) -> float | None:
    """Parse a finite numeric scalar; bool / PENDING / FAIL are never numeric."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip().upper()
        if text in {"", "PENDING", "FAIL", "UNKNOWN", "N/A", "NA", "NONE", "NAN"}:
            return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if num == num and abs(num) != float("inf") else None


def _pc_sc_dimension(
    row: dict[str, str], alpha_id: str, campaign_dir: Path,
) -> dict[str, Any]:
    """Numeric PC/SC comparison, delegated to the ONE correlation policy.

    P1-2: the comparison used to be hand-written here, in cli.py and in
    quality_gate.py, and the three copies disagreed about the PPA ceiling and the
    SC boundary. corr_policy.evaluate_corr_gate is now the only implementation.
    """
    cfg = load_settings()
    side_pc = _signed_json(campaign_dir / "audits" / f"prodcorr_{alpha_id}.json")
    side_screen = _signed_json(campaign_dir / "audits" / f"screen_{alpha_id}.json")
    channel = str(
        (side_pc or {}).get("channel")
        or row.get("channel")
        or (side_screen or {}).get("channel")
        or "RA"
    ).upper()

    # BUG-3: only a HMAC-signed audit can supply numeric evidence. An unsigned
    # alpha-index.tsv cell is NEVER allowed to make a PASS.
    pc_raw = (side_pc or {}).get("prod_corr")
    pc = _as_number(pc_raw)
    ppac_raw = (side_pc or {}).get("power_pool_corr")
    ppac = _as_number(ppac_raw)
    side_sc = _signed_json(campaign_dir / "audits" / f"selfcorr_{alpha_id}.json")
    sc_raw = (side_sc or {}).get("max_corr", (side_sc or {}).get("self_corr"))
    sc = _as_number(sc_raw)

    verdict = evaluate_corr_gate(
        channel=channel, prod_corr=pc, power_pool_corr=ppac,
        self_corr=sc, cfg=cfg,
    )
    # NOTE: absent/unparseable PC or SC reports REJECT here, matching the existing
    # `test_pc_sc_rejects_over_limit_and_bad_format` contract ("fail-closed"). This
    # is stricter than the UNKNOWN used by end_gate/skeptic in the same card.
    return {
        "status": verdict["status"],
        "evidence": {
            # needs_measurement == a required number was never measured (PC, SC, or
            # the PPA lane's Power-Pool corr). The status stays REJECT so the submit
            # button stays dark, but the desk may still name the measurement to run.
            "needs_measurement": (
                pc is None or sc is None
                or (channel == "PPA" and ppac is None)
            ),
            "channel": channel,
            "prod_corr": pc_raw,
            "power_pool_corr": ppac_raw,
            "local_sc": sc_raw,
            "pc_limit": verdict["pc_limit"],
            "ppac_limit": verdict["ppac_limit"],
            "sc_limit": verdict["sc_limit"],
            "reasons": verdict["reasons"],
        },
    }


def _base_gate_dimension(
    row: dict[str, str], alpha_id: str, campaign_dir: Path,
) -> dict[str, Any]:
    """Base gate verdict from the SIGNED screen audit (never from the raw TSV).

    P0-3: an explicit REJECT is a different fact from "never measured", and folding
    both into UNKNOWN made the desk emit rerun commands for a candidate that had
    already failed, which is an agent-level infinite loop.
    """
    screen = _signed_json(campaign_dir / "audits" / f"screen_{alpha_id}.json")
    raw = str((screen or {}).get("verdict", "")).strip().upper()
    if raw in {"PASS", "PROCEED"}:
        status = "PASS"
    elif raw in {"REJECT", "CLOSE", "FAIL"}:
        status = "REJECT"
    elif raw in {"UNKNOWN", "PENDING"} or not screen:
        status = "UNKNOWN"
    else:
        status = "UNKNOWN"
    evidence = {
        "verdict": raw or "missing",
        "source": (f"audits/screen_{alpha_id}.json" if screen
                   else "missing signed screen audit"),
        "failure_reason": row.get("failure_reason") or "",
    }
    return {"status": status, "evidence": evidence}


def _end_gate_dimension(    row: dict[str, str], alpha_id: str, campaign_dir: Path,
) -> dict[str, Any]:
    """Read the REAL end-gate verdict from a signed audit only (BUG-3)."""
    # BUG-3: never trust alpha-index.tsv or an unsigned pnl_verdict fallback.
    gate = _signed_json(campaign_dir / "audits" / f"end-gate_{alpha_id}.json")
    verdict = str((gate or {}).get("verdict", "")).strip().upper()
    source = f"audits/end-gate_{alpha_id}.json" if gate is not None else "missing signed audit"
    evidence: dict[str, Any] = {"verdict": verdict or "missing", "source": source}
    if verdict in {"PASS", "OPEN"}:
        status = "PASS"
    elif verdict in {"CLOSE", "REJECT", "FAIL"}:
        status = "REJECT"
    else:
        status = "UNKNOWN"
        # BOUNDARY 2: a stale end-gate UNKNOWN caused ONLY by an unconfirmed PPA
        # must not deadlock the card forever. prodcorr --live refreshes the signed
        # eligibility sidecar; if it now says CONFIRMED the end gate can be graded
        # PASS (the OTHER dimensions were already green). NOT_ELIGIBLE -> REJECT.
        unknown_sources = (gate or {}).get("unknown_sources") or []
        if verdict == "UNKNOWN" and list(unknown_sources) == ["ppa_unconfirmed"]:
            evidence["only_ppa_unconfirmed"] = True
            side = _signed_json(
                campaign_dir / "audits" / f"ppa_eligibility_{alpha_id}.json"
            )
            if side is not None:
                if bool(side.get("confirmed")):
                    status = "PASS"
                    evidence["ppa_refreshed_confirmed"] = True
                elif str(side.get("status") or "").upper() == "NOT_ELIGIBLE":
                    status = "REJECT"
    return {"status": status, "evidence": evidence}


def _ppa_dimension(
    row: dict[str, str], alpha_id: str, campaign_dir: Path,
) -> dict[str, Any]:
    """BOUNDARY 2: PPA membership is part of the card, and it is fail-closed.

    screen() intentionally lets an UNCONFIRMED alpha keep flowing - refusing it
    there would kill real candidates on a payload the platform simply did not spell
    out. The confirm desk is the other half of that rule: nothing turns green on a
    membership claim nobody proved. Only a SIGNED eligibility audit counts, and it
    only counts when it says CONFIRMED; the desk never re-derives the verdict from
    the TSV or from a theme row.

    Non-PPA channels are not applicable rather than passing, so the summariser can
    tell "not needed here" from "checked and clean".
    """
    channel = str(row.get("channel") or "").upper()
    side = _signed_json(campaign_dir / "audits" / f"ppa_eligibility_{alpha_id}.json")
    if side is not None:
        channel = str(side.get("channel") or channel).upper()
    if channel != "PPA":
        return {
            "status": "NOT_APPLICABLE",
            "evidence": {
                "channel": channel or "UNKNOWN",
                "reasons": ["PPA membership is only required on the PPA channel"],
            },
        }
    if side is None:
        return {
            "status": "UNKNOWN",
            "evidence": {
                "channel": channel,
                "reasons": [
                    "no signed ppa eligibility audit; run `uv run wqb gate screen "
                    f"--alpha-id {alpha_id} --campaign <dir> --channel PPA`, then "
                    "`uv run wqb review --refresh-ppa` to re-read /alphas/{id}",
                ],
            },
        }
    status = str(side.get("status") or "UNKNOWN").upper()
    confirmed = bool(side.get("confirmed"))
    if confirmed:
        state = "PASS"
    elif status == "NOT_ELIGIBLE":
        state = "REJECT"
    else:
        # UNCONFIRMED / UNKNOWN: the membership claim is unproven, so the button
        # stays dark. This is the fail-closed rule, not a rejection of the alpha.
        state = "UNKNOWN"
    evidence: dict[str, Any] = {
        "channel": channel,
        "ppa_status": status,
        "confirmed": confirmed,
        "power_pool_correlation": side.get("power_pool_correlation"),
        "classifications": side.get("classifications") or [],
        "reasons": list(side.get("reasons") or []),
        "source": f"audits/ppa_eligibility_{alpha_id}.json",
    }
    # PLAN B (strictly controlled): only an ALREADY-REFRESHED UNCONFIRMED alpha
    # in a VERIFIED-EMPTY OS region whose power-pool correlation is still PENDING
    # may move to PENDING_REVIEW. This is NOT a PASS - the submit button stays
    # dark until a human checks the Power Pool Alpha tag on the WQB web desk.
    if state == "UNKNOWN" and str(side.get("refreshed")).lower() == "true" \
            and status == "UNCONFIRMED" \
            and str(side.get("power_pool_correlation") or "").upper() == "PENDING":
        region = str(
            row.get("region") or side.get("region") or ""
        ).upper()
        verified_empty = False
        if region:
            try:
                from wqb_harness.state_gov import os_book_verified_empty

                verified_empty = bool(os_book_verified_empty(region))
            except Exception:  # noqa: BLE001 - missing watermark means NOT verified
                verified_empty = False
        if verified_empty:
            state = "PENDING_REVIEW"
            evidence["reasons"].append(
                "空区域触发 power-pool 并刷新 /alphas/{id} 后平台仍为 PENDING，"
                "未自动签发 PASS，请人工在 WQB 网页确认 Power Pool Alpha 标签后拍板"
            )
    return {"status": state, "evidence": evidence}


def _skeptic_dimension(alpha_id: str, campaign_dir: Path) -> dict[str, Any]:
    """Only a validate_verdict-signed PASS with matching pack hash counts.

    R3: the verdict is now HMAC-signed by the Python runner. An unsigned file is
    treated as ABSENT, so the main agent can no longer hand a "PASS" to the submit
    button - the signature is the only receipt that validate_verdict actually ran.
    """
    audits = campaign_dir / "audits"
    verdict = _signed_json(audits / f"skeptic_verdict_{alpha_id}.json")
    pack_path = audits / f"skeptic_pack_{alpha_id}.json"
    pack = _read_json(pack_path)
    if pack is None:
        return {
            "status": "UNKNOWN",
            "evidence": {"reasons": ["skeptic verdict or pack missing"]},
        }
    if verdict is None:
        return {
            "status": "REJECT" if pack_path.is_file() else "UNKNOWN",
            "evidence": {
                "reasons": [
                    "skeptic verdict is unsigned or missing: a hand-written verdict "
                    "never unlocks submit; run `uv run wqb skeptic`",
                ]
            },
        }
    v_hash = verdict.get("pack_sha256")
    p_hash = pack.get("pack_sha256")
    if not v_hash or v_hash != p_hash:
        return {
            "status": "REJECT",
            "evidence": {"reasons": ["pack_sha256 mismatch (unsigned/tampered verdict)"]},
        }
    from wqb_harness.skeptic_gate import SIGNED_BY

    if str(verdict.get("signed_by", "")).upper() != SIGNED_BY.upper():
        return {
            "status": "REJECT",
            "evidence": {"reasons": [f"verdict not signed by {SIGNED_BY}"]},
        }
    # R3: the signed deterministic evidence document must exist and agree on the
    # pack hash. Without it the PENDING/complete half of the review is unverifiable.
    evidence_doc = _signed_json(audits / f"skeptic_evidence_{alpha_id}.json")
    if not evidence_doc:
        return {
            "status": "REJECT",
            "evidence": {"reasons": ["signed skeptic evidence document missing"]},
        }
    if str(evidence_doc.get("pack_sha256") or "") and (
            str(evidence_doc.get("pack_sha256")) != str(p_hash)):
        return {
            "status": "REJECT",
            "evidence": {"reasons": ["evidence pack_sha256 does not match the pack"]},
        }
    status = "PASS" if str(verdict.get("verdict", "")).upper() == "PASS" else "REJECT"
    evidence = {"pack_sha256": p_hash, "verdict": verdict.get("verdict")}
    _transport = verdict.get("review_transport")
    if _transport:
        evidence["review_transport"] = _transport
    return {"status": status, "evidence": evidence}


def _next_cmd(
    alpha_id: str,
    camp: Path,
    dims: dict[str, dict[str, Any]],
    row: dict[str, str],
) -> str | None:
    """First non-PASS dimension -> the single deterministic command to run next."""
    d = str(camp)
    # P0-3: an explicit REJECT / CLOSE closes the loop. The old code folded both into
    # "not PASS" and kept printing a rerun command, so an agent obeyed it forever.
    # The one exception is pc_sc with NOTHING measured yet: that is missing evidence
    # (the fail-closed REJECT keeps the submit button dark), and the only way forward
    # is to go and measure it. Folding it into STOP would strand the candidate.
    for dim in DIMENSIONS:
        if dim == "pc_sc":
            _ev = dims[dim].get("evidence") or {}
            if _ev.get("needs_measurement") and str(dims[dim].get("status", "")).upper() != "PASS":
                continue
        if str(dims[dim].get("status", "")).upper() in {"REJECT", "CLOSE", "FAIL"}:
            return "STOP_REJECTED"
    ch = str(
        row.get("channel")
        or (dims["pc_sc"].get("evidence") or {}).get("channel")
        or "RA"
    ).upper()
    if dims["base_gate"]["status"] not in {"PASS", "PROCEED"}:
        # --alpha-id is mandatory: without it the CLI grabs _batches[-1] and sims[0],
        # which judges a DIFFERENT alpha than the one under review.
        return (
            f"uv run wqb gate screen --alpha-id {alpha_id} --campaign {d} --channel {ch}"
        )
    if dims["end_gate"]["status"] not in {"PASS", "PROCEED"}:
        _eg_ev = dims["end_gate"].get("evidence") or {}
        # BOUNDARY 2: an end-gate UNKNOWN whose ONLY source is an unconfirmed PPA
        # cannot be fixed by re-running the local gate - that would just rewrite
        # the same stale JSON forever. Go straight to the platform correlation
        # measurement, which also triggers the live eligibility refresh.
        if _eg_ev.get("only_ppa_unconfirmed") is True \
                and dims["pc_sc"]["status"] not in {"PASS", "PROCEED"}:
            return (
                f"uv run wqb gate prodcorr --alpha-id {alpha_id} --campaign {d} "
                f"--channel PPA --live"
            )
        # R2: the end gate is CHANNEL-specific (PPA 1.00 / ATOM 1.10 / RA 1.25 /
        # D0 1.40). Dropping --channel silently graded every PPA and ATOM candidate
        # against the RA floor, so a legal PPA alpha was killed as a false negative.
        return (
            f"uv run wqb gate end-gate --alpha-id {alpha_id} --campaign {d} --channel {ch}"
        )  # order kept stable: alpha-id, campaign, then the channel
    # Deterministic order: local self-corr -> robust -> skeptic (black-box) ->
    # prodcorr --live -> PPA refresh -> human desk. The skeptic runs BEFORE the
    # platform correlation spend: R3's readiness validation defers PC/SC/PPAC
    # PENDING to the desk dimensions, so no quota is burned on an alpha that
    # already failed the blind review.
    _pc_ev = dims["pc_sc"].get("evidence") or {}
    _pc_reasons = " ".join(str(r) for r in (_pc_ev.get("reasons") or []))
    if dims["pc_sc"]["status"] not in {"PASS", "PROCEED"} and "local_sc" in _pc_reasons:
        return f"uv run wqb gate selfcorr --alpha-id {alpha_id} --campaign {d} --live"
    if dims["robust"]["status"] not in {"PASS", "PROCEED"}:
        # --expr / --original-sharpe are resolved by the CLI from this campaign.
        return f"uv run wqb robust --alpha-id {alpha_id} --campaign {d}"
    if dims["skeptic"]["status"] not in {"PASS", "PROCEED"}:
        # R3: one command performs the WHOLE black-box review (pack -> LLM ->
        # validate -> signed verdict). Telling the operator to run pack-skeptic and
        # then hand-author a verdict file was the hole this closes.
        return f"uv run wqb skeptic --alpha-id {alpha_id} --campaign {d}"
    if dims["pc_sc"]["status"] not in {"PASS", "PROCEED"}:
        # --channel decides PPA vs RA: dropping it silently measured the PPA lane
        # against the RA (0.70) ProdCorr ceiling instead of the 0.50 Power-Pool one.
        return (
            f"uv run wqb gate prodcorr --alpha-id {alpha_id} --campaign {d} "
            f"--channel {ch} --live"
        )
    # BOUNDARY 2: an unconfirmed Power Pool membership is the one hop that cannot be
    # fixed by rerunning a gate - the platform has to be ASKED again.
    if dims["ppa"]["status"] not in _NEUTRAL_OPTIONAL:
        # --live is part of the command: the refresh is a network read of
        # /alphas/{id}, and an offline attempt exits 2 rather than pretending.
        return (
            f"uv run wqb review --refresh-ppa --live --alpha-id {alpha_id} "
            f"--campaign {d}"
        )
    return "READY_FOR_HUMAN_CONFIRM_DESK"


def refresh_ppa_eligibility(
    alpha_id: str, campaign_dir: str | Path, *, cfg: dict[str, Any] | None = None,
    adapter: Any | None = None,
) -> dict[str, Any]:
    """Re-read `/alphas/{id}` and record the platform's CURRENT PPA verdict.

    BOUNDARY 1's second half: an UNCONFIRMED alpha may keep flowing, but the only
    way to upgrade it is to ASK THE PLATFORM AGAIN. A freshly graded report can
    carry a classification the earlier one did not, and no amount of local reasoning
    can substitute for that. The result is written as a SIGNED audit so the confirm
    desk can trust it without re-deriving anything.

    A fetch failure is reported as UNKNOWN and writes nothing: a stale green card is
    worse than a dark one.
    """
    from wqb_harness.core.config import load_settings

    camp = Path(campaign_dir)
    cfg = cfg or load_settings()
    out: dict[str, Any] = {
        "alpha_id": alpha_id, "channel": "PPA", "refreshed": False,
    }
    if adapter is None:
        try:
            from wqb_harness.core.auth import create_session_cached
            from wqb_harness.core.wqb_adapter import WQBAdapter

            adapter = WQBAdapter(config=cfg, session=create_session_cached(cfg))
        except Exception as exc:  # noqa: BLE001 - auth is the caller's problem
            out.update({"status": "UNKNOWN", "confirmed": False,
                        "error": f"no adapter: {exc}"})
            return out
    try:
        from wqb_harness.core.brain_api import get_simulation_result_json
        from wqb_harness.core.models import SimSettings
        from wqb_harness.core.wqb_adapter import _parse_alpha_detail_to_sim_result
        from wqb_harness.core.config import load_settings as _ls

        detail = get_simulation_result_json(adapter.http, alpha_id)
        if not isinstance(detail, dict) or not detail:
            out.update({"status": "UNKNOWN", "confirmed": False,
                        "error": "empty /alphas/{id} payload"})
            return out
        # PPA terminal-state fix: the platform computes POWER_POOL_CORRELATION
        # lazily. A bare re-read can stay PENDING forever; hitting /check once
        # actually asks the platform to settle it, then we re-read the alpha so
        # the signed sidecar reflects the NEW state (never a fabricated PASS).
        def _ppc_pending(doc: dict[str, Any]) -> bool:
            for chk in (doc.get("is") or {}).get("checks") or []:
                if not isinstance(chk, dict):
                    continue
                if str(chk.get("name") or "").strip().upper() == "POWER_POOL_CORRELATION":
                    return str(chk.get("result") or "").strip().upper() == "PENDING"
            return False
        if _ppc_pending(detail):
            try:
                from wqb_harness.core.brain_api import get_alpha_check

                get_alpha_check(adapter.http, alpha_id)
                detail = get_simulation_result_json(adapter.http, alpha_id) or detail
                out["check_triggered"] = True
            except Exception as _exc:  # noqa: BLE001 - settlement failure is UNKNOWN
                out["check_trigger_error"] = f"{type(_exc).__name__}: {_exc}"
        sim = _parse_alpha_detail_to_sim_result(
            detail, str((detail.get("regular") or {}).get("code") or ""),
            SimSettings(),
        )
        from wqb_harness.quality_gate import ppa_eligibility

        elig = ppa_eligibility(sim)
    except Exception as exc:  # noqa: BLE001 - network/auth/parse all mean UNKNOWN
        out.update({"status": "UNKNOWN", "confirmed": False,
                    "error": f"{type(exc).__name__}: {exc}"})
        return out
    payload = {**elig, "alpha_id": alpha_id, "channel": "PPA",
               "refreshed": True}
    for _k in ("check_triggered", "check_trigger_error"):
        if _k in out:
            payload[_k] = out[_k]
    from wqb_harness.core.task_exchange import write_signed_audit

    audits = camp / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    write_signed_audit(audits / f"ppa_eligibility_{alpha_id}.json", payload)
    return payload


def build_health_card(alpha_id: str, campaign_dir: str | Path) -> dict[str, Any]:
    """Build a six-dimension evidence card from files on disk (no platform calls).

    The five original dimensions (base gate / end gate / PC-SC / robust / skeptic)
    are joined by PPA membership, because "the platform will let this in the pool"
    is a separate fact from "the numbers are good" and only it can unlock the
    submit button on the PPA lane.
    """
    camp = Path(campaign_dir)
    audits = camp / "audits"
    row = _index_row(camp / "alpha-index.tsv", alpha_id)
    robust = _signed_json(audits / f"robust_{alpha_id}.json")

    dims: dict[str, dict[str, Any]] = {
        "base_gate": _base_gate_dimension(row, alpha_id, camp),
        "end_gate": _end_gate_dimension(row, alpha_id, camp),
        "pc_sc": _pc_sc_dimension(row, alpha_id, camp),
        "robust": {
            "status": (robust or {}).get("verdict", "UNKNOWN"),
            "evidence": f"missing_count={(robust or {}).get('missing_count', 'n/a')}",
        },
        "skeptic": _skeptic_dimension(alpha_id, camp),
        "ppa": _ppa_dimension(row, alpha_id, camp),
    }

    # P1 §3.1: single deterministic next hop from the first non-PASS dimension.
    next_cmd = _next_cmd(alpha_id, camp, dims, row)
    # BOUNDARY 2: every dimension must be affirmative; NOT_APPLICABLE is honoured
    # only where the dimension declares it may be (the PPA lane on a non-PPA alpha).
    # A PENDING_REVIEW PPA dimension (verified-empty region, platform still
    # PENDING) may be SHOWN at the desk as a human-verification state, but it is
    # NOT a green PASS: submit_enabled stays False until a human confirms the tag.
    submit_enabled = all(
        str(dims[d].get("status", "")).upper()
        in _DIM_NEUTRAL.get(d, _NEUTRAL_DEFAULT)
        for d in DIMENSIONS
    )
    review_pending = (
        dims["ppa"]["status"] == "PENDING_REVIEW"
        and all(
            str(dims[d].get("status", "")).upper() in _NEUTRAL_DEFAULT
            for d in ("base_gate", "pc_sc", "robust", "skeptic")
        )
        and dims["end_gate"]["status"] in _NEUTRAL_DEFAULT
    )
    return {
        "alpha_id": alpha_id,
        "dimensions": dims,
        "submit_enabled": submit_enabled,
        # Human-verification state: display at the desk, button stays dark.
        "human_review_pending": bool(review_pending),
        "next_cmd": next_cmd,
        "note": "read-only; human click is the only submission outlet",
    }


def summarize_card(card: dict[str, Any]) -> str:
    parts = [f"{d}={card['dimensions'][d]['status']}" for d in DIMENSIONS]
    return (
        f"review alpha={card['alpha_id']} " + " ".join(parts)
        + f" submit_enabled={card['submit_enabled']}"
        + (f" next_cmd={card['next_cmd']}" if card.get("next_cmd") else "")
    )


__all__ = [
    "build_health_card", "summarize_card", "refresh_ppa_eligibility", "DIMENSIONS",
]
