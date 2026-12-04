"""Step 6: independent adversarial verdict gate (skeptic gate).

Packs an alpha's evidence into a <=8KB, read-only task envelope (with a SHA256
provenance digest) for a subagent that must NOT inherit the producer's context.
Validation is fail-closed: any PENDING / missing evidence -> REJECT, never PASS.
The producer session cannot rewrite the verdict file (hash-checked).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from wqb_harness.core.gates import evaluate_evidence_completeness
from wqb_harness.core.task_exchange import atomic_write_text

PACK_LIMIT_BYTES = 8 * 1024
PASS_VERDICTS = {"PROCEED"}


def _digest(obj: dict[str, Any]) -> str:
    body = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def pack_skeptic(
    alpha_id: str,
    *,
    checks: list[dict[str, Any]] | None = None,
    pnl_verdict: dict[str, Any] | None = None,
    robust_audit: dict[str, Any] | None = None,
    self_corr: float | None = None,
    prod_corr: float | None = None,
    margin_bps: float | None = None,
    campaign_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Build a <=8KB task pack with a provenance SHA256. No producer辩护词."""
    evidence = evaluate_evidence_completeness(
        checks=checks, yearly_stats=(pnl_verdict or {}).get("yearly_stats"),
        self_corr=self_corr, prod_corr=prod_corr, margin_bps=margin_bps,
    )
    pack = {
        "alpha_id": alpha_id,
        "checks": checks or [],
        "pnl_verdict": pnl_verdict or {},
        "robust_audit": robust_audit or {},
        "self_corr": self_corr,
        "prod_corr": prod_corr,
        "margin_bps": margin_bps,
        "evidence_completeness": evidence,
        "instruction": (
            "Independent review. DO NOT read producer reasoning. "
            "Provide >=2 adversarial risks; PENDING is never a pass. "
            "Return PROCEED / TEST_FIRST / HOLD with JSON verdict."
        ),
    }
    pack["pack_sha256"] = _digest(pack)
    body = json.dumps(pack, ensure_ascii=False, sort_keys=True)
    if len(body.encode("utf-8")) > PACK_LIMIT_BYTES:
        raise ValueError(f"skeptic task pack exceeds {PACK_LIMIT_BYTES} bytes")
    if campaign_dir is not None:
        camp = Path(campaign_dir)
        audits = camp / "audits"
        audits.mkdir(parents=True, exist_ok=True)
        atomic_write_text(
            audits / f"skeptic_pack_{alpha_id}.json",
            json.dumps(pack, ensure_ascii=False, indent=2),
        )
    return pack


def validate_verdict(
    verdict: dict[str, Any],
    *,
    pack: dict[str, Any],
) -> dict[str, Any]:
    """Fail-closed validation of a subagent verdict against the original pack.

    Any PENDING/missing evidence in the pack, a mismatched pack hash, <2 risks,
    or a verdict other than PROCEED -> REJECT (never a silent PASS).
    """
    reasons: list[str] = []
    expected_hash = pack.get("pack_sha256", "")
    if verdict.get("pack_sha256") != expected_hash:
        reasons.append("pack_sha256 mismatch (verdict cannot be trusted)")

    evidence = pack.get("evidence_completeness", {}) or {}
    if not evidence.get("complete", False):
        reasons.append(f"evidence incomplete: {evidence.get('missing', [])}")
    pending = [
        c.get("name", "?") for c in (pack.get("checks") or [])
        if str(c.get("result", "")).upper() == "PENDING"
    ]
    if pending:
        reasons.append(f"PENDING checks: {', '.join(pending)}")

    risks = verdict.get("risks") or []
    if not isinstance(risks, list) or len(risks) < 2:
        reasons.append("fewer than 2 adversarial risks")

    decided = str(verdict.get("verdict", "")).upper()
    if decided not in PASS_VERDICTS:
        reasons.append(f"verdict is {decided or 'MISSING'}, not PROCEED")

    ok = not reasons
    return {
        "verdict": "PASS" if ok else "REJECT",
        "alpha_id": pack.get("alpha_id"),
        "reasons": reasons,
        "evidence_rows": [{"decided": decided, "risk_count": len(risks) if isinstance(risks, list) else 0}],
        "missing_count": len(reasons),
    }


def save_verdict(
    alpha_id: str, verdict: dict[str, Any], *, campaign_dir: str | Path
) -> Path:
    """Persist the adjudicated verdict (audit trail), hash-checked by the caller."""
    audits = Path(campaign_dir) / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    path = audits / f"skeptic_verdict_{alpha_id}.json"
    atomic_write_text(path, json.dumps(verdict, ensure_ascii=False, indent=2))
    return path


__all__ = [
    "pack_skeptic", "validate_verdict", "save_verdict",
    "PACK_LIMIT_BYTES", "PASS_VERDICTS",
]
