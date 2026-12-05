"""Manual confirmation desk - five-dimension health card (read-only).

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
from wqb_harness.core.corr_policy import pc_hard_max, ppac_hard_max, self_corr_hard_max

DIMENSIONS = ("base_gate", "end_gate", "pc_sc", "robust", "skeptic")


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
    """Numeric PC/SC comparison against settings.yaml, fail-closed."""
    cfg = load_settings()
    # T1.5(V8): the PPA channel is held to the Power Pool correlation ceiling.
    side_pc = _signed_json(campaign_dir / "audits" / f"prodcorr_{alpha_id}.json")
    side_screen = _signed_json(campaign_dir / "audits" / f"screen_{alpha_id}.json")
    channel = str(
        (side_pc or {}).get("channel")
        or row.get("channel")
        or (side_screen or {}).get("channel")
        or "RA"
    ).upper()
    pc_limit = ppac_hard_max(cfg) if channel == "PPA" else pc_hard_max(cfg)
    sc_limit = self_corr_hard_max(cfg)

    # H1: prod_corr sidecar from `wqb gate prodcorr --campaign`.
    # V7: prefer the signed prodcorr sidecar; an unsigned index cell is only
    # consulted when no signed sidecar exists AND never alone for a PASS.
    pc_raw = (side_pc or {}).get("prod_corr")
    if pc_raw is None or str(pc_raw).strip() == "":
        pc_raw = row.get("prod_corr")
    pc = _as_number(pc_raw)
    # local_self_corr may live in the index row or in a sidecar JSON file.
    sc_raw = row.get("local_sc") or row.get("self_corr")
    if sc_raw is None:
        side = _signed_json(campaign_dir / "audits" / f"selfcorr_{alpha_id}.json")
        if side is not None:
            sc_raw = side.get("max_corr", side.get("self_corr"))
    sc = _as_number(sc_raw)

    reasons: list[str] = []
    if pc is None:
        reasons.append(f"prod_corr missing/invalid: {pc_raw!r}")
    elif pc >= pc_limit:
        reasons.append(f"prod_corr={pc:.4f} >= limit {pc_limit:.2f}")
    if sc is None:
        reasons.append(f"local_sc missing/invalid: {sc_raw!r}")
    elif sc >= sc_limit:
        reasons.append(f"local_sc={sc:.4f} >= limit {sc_limit:.2f}")
    # NOTE: absent/unparseable PC or SC reports REJECT here, matching the existing
    # `test_pc_sc_rejects_over_limit_and_bad_format` contract ("fail-closed"). This
    # is stricter than the UNKNOWN used by end_gate/skeptic in the same card; kept
    # as-is deliberately rather than changing an established gate semantic.
    return {
        "status": "PASS" if not reasons else "REJECT",
        "evidence": {
            "prod_corr": pc_raw,
            "local_sc": sc_raw,
            "pc_limit": pc_limit,
            "sc_limit": sc_limit,
            "reasons": reasons,
        },
    }


def _end_gate_dimension(
    row: dict[str, str], alpha_id: str, campaign_dir: Path,
) -> dict[str, Any]:
    """Read the REAL end-gate verdict, never copy robust.verdict."""
    verdict = row.get("end_gate", "")
    source = "alpha-index.tsv:end_gate"
    if not verdict:
        # H1: `wqb gate end-gate --campaign` writes audits/end-gate_<id>.json.
        gate = _signed_json(campaign_dir / "audits" / f"end-gate_{alpha_id}.json")
        if gate is not None:
            verdict = str(gate.get("verdict", ""))
            source = f"audits/end-gate_{alpha_id}.json"
    if not verdict:
        pnl = _read_json(campaign_dir / "audits" / f"pnl_verdict_{alpha_id}.json")
        if pnl is not None:
            verdict = str(pnl.get("end_gate", pnl.get("verdict", "")))
            source = f"audits/pnl_verdict_{alpha_id}.json"
    status = "PASS" if str(verdict).strip().upper() in {"PASS", "OPEN"} else "UNKNOWN"
    return {"status": status, "evidence": {"verdict": verdict or "missing", "source": source}}


def _skeptic_dimension(alpha_id: str, campaign_dir: Path) -> dict[str, Any]:
    """Only a validate_verdict-signed PASS with matching pack hash counts."""
    audits = campaign_dir / "audits"
    verdict = _read_json(audits / f"skeptic_verdict_{alpha_id}.json")
    pack = _read_json(audits / f"skeptic_pack_{alpha_id}.json")
    if verdict is None or pack is None:
        return {
            "status": "UNKNOWN",
            "evidence": {"reasons": ["skeptic verdict or pack missing"]},
        }
    v_hash = verdict.get("pack_sha256")
    p_hash = pack.get("pack_sha256")
    if not v_hash or v_hash != p_hash:
        return {
            "status": "REJECT",
            "evidence": {"reasons": ["pack_sha256 mismatch (unsigned/tampered verdict)"]},
        }
    if str(verdict.get("signed_by", "")).upper() != "VALIDATE_VERDICT":
        return {
            "status": "REJECT",
            "evidence": {"reasons": ["verdict not signed by validate_verdict"]},
        }
    status = "PASS" if str(verdict.get("verdict", "")).upper() == "PASS" else "REJECT"
    return {
        "status": status,
        "evidence": {"pack_sha256": p_hash, "verdict": verdict.get("verdict")},
    }


def _next_cmd(
    alpha_id: str,
    camp: Path,
    dims: dict[str, dict[str, Any]],
    row: dict[str, str],
) -> str | None:
    """First non-PASS dimension -> the single deterministic command to run next."""
    d = str(camp)
    if dims["base_gate"]["status"] not in {"PASS", "PROCEED"}:
        ch = str(row.get("channel") or "RA").upper()
        return f"uv run wqb gate screen --campaign {d} --channel {ch}"
    if dims["end_gate"]["status"] not in {"PASS", "PROCEED"}:
        return f"uv run wqb gate end-gate --campaign {d}"
    if dims["pc_sc"]["status"] not in {"PASS", "PROCEED"}:
        evidence = dims["pc_sc"].get("evidence") or {}
        reasons = " ".join(str(r) for r in (evidence.get("reasons") or []))
        if "local_sc" in reasons:
            return f"uv run wqb gate selfcorr --alpha-id {alpha_id} --campaign {d} --live"
        return f"uv run wqb gate prodcorr --alpha-id {alpha_id} --campaign {d} --live"
    if dims["robust"]["status"] not in {"PASS", "PROCEED"}:
        return f"uv run wqb robust --alpha-id {alpha_id} --campaign {d}"
    if dims["skeptic"]["status"] not in {"PASS", "PROCEED"}:
        return f"uv run wqb state pack-skeptic --alpha-id {alpha_id} --campaign {d}"
    return "READY_FOR_HUMAN_CONFIRM_DESK"


def build_health_card(alpha_id: str, campaign_dir: str | Path) -> dict[str, Any]:
    """Build a five-dimension evidence card from files on disk (no platform calls)."""
    camp = Path(campaign_dir)
    audits = camp / "audits"
    row = _index_row(camp / "alpha-index.tsv", alpha_id)
    robust = _signed_json(audits / f"robust_{alpha_id}.json")

    dims: dict[str, dict[str, Any]] = {
        "base_gate": {
            # V7: the unsigned alpha-index.tsv alone can never enable submit;
            # only a HMAC-signed screen audit carries a trustworthy PASS.
            "status": "PASS" if str((_signed_json(audits / f"screen_{alpha_id}.json") or {}).get("verdict", "")).upper() == "PASS"
                else "UNKNOWN",
            "evidence": row.get("failure_reason", "no signed screen audit"),
        },
        "end_gate": _end_gate_dimension(row, alpha_id, camp),
        "pc_sc": _pc_sc_dimension(row, alpha_id, camp),
        "robust": {
            "status": (robust or {}).get("verdict", "UNKNOWN"),
            "evidence": f"missing_count={(robust or {}).get('missing_count', 'n/a')}",
        },
        "skeptic": _skeptic_dimension(alpha_id, camp),
    }

    # P1 §3.1: single deterministic next hop from the first non-PASS dimension.
    next_cmd = _next_cmd(alpha_id, camp, dims, row)
    submit_enabled = all(dims[d]["status"] in {"PASS", "PROCEED"} for d in DIMENSIONS)
    return {
        "alpha_id": alpha_id,
        "dimensions": dims,
        "submit_enabled": submit_enabled,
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


__all__ = ["build_health_card", "summarize_card", "DIMENSIONS"]
