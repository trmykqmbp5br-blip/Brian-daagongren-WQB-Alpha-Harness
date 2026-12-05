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
VALID_MODES = ("readiness", "exhaustion")
EXHAUSTION_DIMENSIONS = ("dataset", "forum", "operator", "template", "field")
MAX_EVIDENCE_OVERLAP = 0.20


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
    power_pool_corr: float | None = None,
    channel: str | None = None,
    campaign_dir: str | Path | None = None,
    exhaustion_evidence: dict[str, Any] | None = None,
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
        # P0-2: the reviewer must know WHICH correlation ceiling applies.
        "power_pool_corr": power_pool_corr,
        "channel": str(channel).upper() if channel else None,
        "evidence_completeness": evidence,
        "exhaustion_evidence": exhaustion_evidence or {},
        "mode": "exhaustion" if exhaustion_evidence else "readiness",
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



def _raw_sim_record(campaign_dir: str | Path, alpha_id: str) -> dict[str, Any]:
    """P0-2: last resort - the original SimResult straight from a batch JSON.

    Only the raw batch payload carries checks / yearly_stats / margin_bps for
    campaigns simulated before those fields were mirrored into the signed audits.
    Read-only, no PnL, and never a substitute for a MISSING value: an absent key
    stays absent so the evidence gate can still fail closed on it.
    """
    batches = Path(campaign_dir) / "batches"
    if not batches.is_dir():
        return {}
    for path in sorted(batches.glob("batch_*_results.json"), reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        records = payload.get("results") if isinstance(payload, dict) else None
        for rec in records or []:
            if isinstance(rec, dict) and str(rec.get("alpha_id")) == str(alpha_id):
                return rec
    return {}


def pack_from_disk(alpha_id: str, campaign_dir: str | Path) -> dict[str, Any]:
    """T2.3(V9): build a readiness pack ONLY from HMAC-signed audits + index.

    No hand-filled checks/SC/PC values are accepted; the CLI state pack-skeptic
    path uses this so the main agent cannot self-sign a fake evidence bundle.
    """
    from wqb_harness.core.task_exchange import verify_signed_audit

    camp = Path(campaign_dir)
    audits = camp / "audits"

    def _signed(name: str) -> dict[str, Any]:
        ok, payload, _ = verify_signed_audit(audits / name)
        return payload or {}

    screen = _signed(f"screen_{alpha_id}.json")
    end_gate = _signed(f"end-gate_{alpha_id}.json")
    selfcorr = _signed(f"selfcorr_{alpha_id}.json")
    prodcorr = _signed(f"prodcorr_{alpha_id}.json")
    robust = _signed(f"robust_{alpha_id}.json")

    # P0-2: ``checks`` must be the PLATFORM check list (PENDING included). The old
    # code passed ``evidence_rows`` (a summary dict) as checks, so a real PENDING
    # verdict was invisible to the skeptic and the gate could never clear.
    raw: dict[str, Any] = {}
    checks = screen.get("checks")
    if not checks:
        raw = _raw_sim_record(camp, alpha_id)
        checks = raw.get("checks")
    yearly = end_gate.get("yearly_stats")
    if not yearly:
        if not raw:
            raw = _raw_sim_record(camp, alpha_id)
        yearly = raw.get("yearly_stats")
    margin = screen.get("margin_bps")
    if margin is None:
        if not raw:
            raw = _raw_sim_record(camp, alpha_id)
        margin = raw.get("margin_bps")

    pnl_verdict = {
        "yearly_stats": yearly or [],
        "verdict": end_gate.get("verdict"),
    }
    return pack_skeptic(
        alpha_id,
        checks=[dict(c) for c in checks if isinstance(c, dict)] if checks else None,
        pnl_verdict=pnl_verdict,
        robust_audit=robust or None,
        self_corr=selfcorr.get("max_corr", selfcorr.get("self_corr")),
        prod_corr=prodcorr.get("prod_corr"),
        margin_bps=margin,
        power_pool_corr=prodcorr.get("power_pool_corr"),
        channel=prodcorr.get("channel") or screen.get("channel"),
        campaign_dir=camp,
    )

def _overlap_ratio(terms_a: Any, terms_b: Any) -> float:
    """Jaccard-style overlap of positive/negative evidence term sets."""
    def _norm(seq: Any) -> set[str]:
        if not isinstance(seq, (list, tuple, set)):
            return set()
        return {str(t).strip().lower() for t in seq if str(t).strip()}

    a, b = _norm(terms_a), _norm(terms_b)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def validate_exhaustion_claim(
    verdict: dict[str, Any], pack: dict[str, Any],
) -> dict[str, Any]:
    """Exhaustion mode: five exploration dimensions non-empty + low term overlap.

    An Agent must prove it explored dataset / forum / operator / template / field
    evidence before claiming "nothing works, switch library". Positive and
    negative evidence term sets must overlap <20% (otherwise the claim is just
    restating the same terms -- premature surrender).
    """
    reasons: list[str] = []
    evidence = pack.get("exhaustion_evidence") or {}
    if not isinstance(evidence, dict):
        evidence = {}
    # P0-2: when no hand-filled bundle was supplied the CLI derives everything from
    # disk, which can never satisfy forum/template/term-overlap. Say so explicitly
    # instead of pretending the keys are simply missing.
    disk_derived = str(evidence.get("source", "")).startswith("alpha-index.tsv")
    if disk_derived:
        for dim in ("forum", "template"):
            if not evidence.get(dim):
                reasons.append(
                    f"exhaustion dimension '{dim}' has no disk source; supply --input "
                    "with the forum/template evidence (disk stats cannot fabricate it)"
                )
    for dim in EXHAUSTION_DIMENSIONS:
        val = evidence.get(dim)
        if val is None or val == "" or val == [] or val == {}:
            reasons.append(f"exhaustion dimension '{dim}' is empty")

    positive = evidence.get("positive_terms")
    negative = evidence.get("negative_terms")
    if not positive:
        reasons.append("positive_terms is empty")
    if not negative:
        reasons.append("negative_terms is empty")
    overlap = _overlap_ratio(positive, negative)
    # P0-2: disk-derived coverage is the authoritative half of the claim. An agent
    # that ran zero legs cannot "exhaust" a library, and the five nARRATIVE
    # dimensions above are only believable once real work sits under them.
    from wqb_harness.core.config import load_settings

    esc = (load_settings() or {}).get("escape_ladder") or {}
    min_legs = int(esc.get("exhaustion_min_legs", 8))
    has_disk = "total_legs" in evidence
    total_legs = int(evidence.get("total_legs", 0) or 0)
    disk_ops = evidence.get("operator") or evidence.get("operator_set") or []
    bucket_count = int(evidence.get("shape_bucket_count", 0) or 0)
    if not has_disk:
        # No disk-derived stats at all: the claim has no measured basis, which is
        # exactly the "empty campaign declares exhaustion" hole this closes.
        reasons.append(
            "no disk-derived coverage stats (total_legs missing); run the campaign "
            "through alpha-index.tsv before claiming the library is exhausted"
        )
    if total_legs < min_legs:
        reasons.append(
            f"only {total_legs} simulated legs on disk (< {min_legs}); "
            "an empty campaign cannot be exhausted"
        )
    if len(list(disk_ops)) < 3:
        reasons.append(
            f"only {len(list(disk_ops))} distinct operators exercised (< 3)"
        )
    if bucket_count < 2:
        reasons.append(
            f"only {bucket_count} expression shape buckets tried (< 2)"
        )
    if overlap >= MAX_EVIDENCE_OVERLAP:
        reasons.append(
            f"evidence term overlap {overlap:.1%} >= {MAX_EVIDENCE_OVERLAP:.0%} "
            "(premature surrender)"
        )
    return {
        "verdict": "PASS" if not reasons else "REJECT",
        "mode": "exhaustion",
        "reasons": reasons,
        "overlap": overlap,
        "dimensions_checked": list(EXHAUSTION_DIMENSIONS),
        "disk_evidence": {
            "total_legs": total_legs, "min_legs": min_legs,
            "operators": len(list(disk_ops)), "shape_buckets": bucket_count,
        },
    }


def validate_verdict(
    verdict: dict[str, Any],
    *,
    pack: dict[str, Any],
    mode: str = "readiness",
) -> dict[str, Any]:
    """Fail-closed validation of a subagent verdict against the original pack.

    Any PENDING/missing evidence in the pack, a mismatched pack hash, <2 risks,
    or a verdict other than PROCEED -> REJECT (never a silent PASS).
    In ``exhaustion`` mode the five exploration dimensions and term-overlap rules
    are additionally enforced.
    """
    mode = str(mode or "readiness").strip().lower()
    if mode not in VALID_MODES:
        return {"verdict": "REJECT", "alpha_id": pack.get("alpha_id"),
                "reasons": [f"invalid mode {mode!r}; expected {VALID_MODES}"],
                "evidence_rows": [], "missing_count": 1}
    reasons: list[str] = []
    expected_hash = pack.get("pack_sha256", "")
    if verdict.get("pack_sha256") != expected_hash:
        reasons.append("pack_sha256 mismatch (verdict cannot be trusted)")

    # Single-alpha evidence completeness and PENDING checks apply to readiness
    # verdicts only: an exhaustion claim is about search breadth, not one alpha.
    if mode == "readiness":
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

    exhaustion_result: dict[str, Any] | None = None
    if mode == "exhaustion":
        exhaustion_result = validate_exhaustion_claim(verdict, pack)
        reasons.extend(exhaustion_result["reasons"])

    ok = not reasons
    return {
        "verdict": "PASS" if ok else "REJECT",
        "alpha_id": pack.get("alpha_id"),
        "mode": mode,
        "reasons": reasons,
        "evidence_rows": [
            {"decided": decided, "risk_count": len(risks) if isinstance(risks, list) else 0},
            *([{"exhaustion_overlap": exhaustion_result["overlap"]}]
              if exhaustion_result else []),
        ],
        "missing_count": len(reasons),
    }


def save_verdict(
    alpha_id: str, verdict: dict[str, Any], *, campaign_dir: str | Path
) -> Path:
    """Persist a validate_verdict-signed verdict, hash-checked by the caller.

    The ``signed_by`` marker is what the confirmation desk checks: a raw
    subagent output written straight to disk can never masquerade as an
    adjudicated verdict. The pack hash is carried through verbatim.
    """
    if str(verdict.get("verdict", "")).upper() not in {"PASS", "REJECT"}:
        raise ValueError("save_verdict requires a verdict from validate_verdict")
    signed = dict(verdict)
    signed["signed_by"] = "VALIDATE_VERDICT"
    signed["alpha_id"] = alpha_id
    audits = Path(campaign_dir) / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    path = audits / f"skeptic_verdict_{alpha_id}.json"
    atomic_write_text(path, json.dumps(signed, ensure_ascii=False, indent=2))
    return path


__all__ = [
    "pack_skeptic", "validate_verdict", "validate_exhaustion_claim",
    "save_verdict", "PACK_LIMIT_BYTES", "PASS_VERDICTS",
    "VALID_MODES", "EXHAUSTION_DIMENSIONS", "MAX_EVIDENCE_OVERLAP",
]
