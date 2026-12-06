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
# R3: the ONLY value the confirmation desk accepts on a verdict file, and it is
# now reachable only from a HMAC-signed write performed by the Python runner.
SIGNED_BY = "PYTHON_SKEPTIC_RUNNER"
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
    expression: str | None = None,
    settings: dict[str, Any] | None = None,
    field_descriptions: dict[str, dict[str, Any]] | None = None,
    complexity: dict[str, Any] | None = None,
    blind_summary: dict[str, Any] | None = None,
    ablation_hint: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a <=8KB task pack with a provenance SHA256. No producer辩护词.

    L6: the pack used to carry ONLY numbers (checks / yearly stats / corr / margin).
    A reviewer that never sees the formula, the settings or what the fields MEAN can
    only produce generic macro prose - the exact opposite of a Zero-IS adversarial
    read. The pack now ships the formula, the simulation settings, the field
    dictionary and a complexity profile, and the headline IS numbers move into
    ``blind_summary`` as BOOLEANS (passed / not) so the reviewer cannot anchor on
    them.
    """
    evidence = evaluate_evidence_completeness(
        checks=checks, yearly_stats=(pnl_verdict or {}).get("yearly_stats"),
        self_corr=self_corr, prod_corr=prod_corr, margin_bps=margin_bps,
    )
    blind = dict(blind_summary or {})
    # R3: the reviewer-facing pack is a Zero-IS payload. Raw IS magnitudes, the
    # platform check table and the yearly performance table NEVER ship here - they
    # live in skeptic_evidence_<id>.json (see write_evidence_document), which no LLM
    # ever receives. Keeping them in one file made "Zero-IS" an honour system and
    # made a real 3-field factor overflow the 8KB ceiling.
    pending = [
        str((c or {}).get("name") or "?") for c in (checks or [])
        if isinstance(c, dict) and str(c.get("result", "")).upper() == "PENDING"
    ]
    pack = {
        "alpha_id": alpha_id,
        # L6: the reviewable CONTENT. A skeptic that cannot see the formula cannot
        # challenge the formula.
        "expression": str(expression or ""),
        "settings": dict(settings or {}),
        "field_descriptions": dict(field_descriptions or {}),
        "complexity": dict(complexity or {}),
        # R3: deterministic, number-free compression/redundancy hint. A reviewer
        # that cannot see it has to GUESS whether an operator does real work.
        "ablation_hint": dict(ablation_hint or {}),
        "blind_summary": blind,
        # Boolean gate states only. `check_states` keeps WHICH checks demanded a
        # look (by NAME) without exposing any magnitude.
        "check_states": {
            str((c or {}).get("name") or "?"): str((c or {}).get("result") or "")
            for c in (checks or []) if isinstance(c, dict)
        },
        "has_pending_checks": bool(pending),
        "pending_checks": sorted(pending),
        "robust_verdict": str((robust_audit or {}).get("verdict") or "") or None,
        # P0-2: the reviewer must know WHICH correlation ceiling applies, not the
        # measured value.
        "channel": str(channel).upper() if channel else None,
        # Completeness is a BOOLEAN + the NAMES of what is missing. No magnitude
        # travels with it, but a validator without the evidence document (a unit
        # test, or a campaign that predates it) can still fail closed correctly.
        "evidence_completeness": {
            "complete": bool(evidence.get("complete", False)),
            "missing": [str(m) for m in (evidence.get("missing") or [])],
        },
        "exhaustion_evidence": exhaustion_evidence or {},
        "mode": "exhaustion" if exhaustion_evidence else "readiness",
        "instruction": (
            "Independent Zero-IS review. DO NOT read producer reasoning and do NOT "
            "anchor on past IS performance: reason from blind_summary plus the "
            "expression, settings and field_descriptions. "
            "You MUST cite at least 2 falsifiable risks that name a CONCRETE "
            "identifier from the formula (field, operator, neutralization axis, "
            "unit mismatch or operator redundancy). Generic macro commentary is "
            "rejected. PENDING is never a pass. "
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
        # R3: the deterministic half is written SEPARATELY and sibling to the pack,
        # so verification can be exhaustive while the reviewer payload stays blind.
        write_evidence_document(
            alpha_id,
            campaigns_dir=camp,
            checks=checks,
            yearly_stats=(pnl_verdict or {}).get("yearly_stats"),
            self_corr=self_corr,
            prod_corr=prod_corr,
            power_pool_corr=power_pool_corr,
            margin_bps=margin_bps,
            channel=str(channel).upper() if channel else None,
            evidence=evidence,
            robust_audit=robust_audit,
            pack_sha256=str(pack["pack_sha256"]),
            expression=str(expression or ""),
            settings=dict(settings or {}),
        )
    return pack



def write_evidence_document(
    alpha_id: str,
    *,
    campaigns_dir: str | Path,
    checks: list[dict[str, Any]] | None,
    yearly_stats: list[dict[str, Any]] | None = None,
    self_corr: float | None = None,
    prod_corr: float | None = None,
    power_pool_corr: float | None = None,
    margin_bps: float | None = None,
    channel: str | None = None,
    evidence: dict[str, Any] | None = None,
    robust_audit: dict[str, Any] | None = None,
    pack_sha256: str = "",
    expression: str = "",
    settings: dict[str, Any] | None = None,
) -> Path:
    """R3: persist the full deterministic evidence OUTSIDE the reviewer pack.

    Nothing here is ever handed to an LLM. It exists so ``validate_verdict`` can
    check the COMPLETE platform check list, the yearly table, the correlation
    numbers and the margin WITHOUT those magnitudes travelling with the blind
    payload. It is HMAC-signed like every other audit, so it cannot be edited to
    turn a PENDING check into a PASS.
    """
    from wqb_harness.core.task_exchange import write_signed_audit

    camp = Path(campaigns_dir)
    audits = camp / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    doc = {
        "alpha_id": alpha_id,
        "kind": "skeptic_evidence",
        "pack_sha256": pack_sha256,
        "expression": str(expression or ""),
        "settings": dict(settings or {}),
        "channel": str(channel).upper() if channel else None,
        "checks": [dict(c) for c in (checks or []) if isinstance(c, dict)],
        "pending_checks": [
            str((c or {}).get("name") or "?") for c in (checks or [])
            if isinstance(c, dict) and str(c.get("result", "")).upper() == "PENDING"
        ],
        "yearly_stats": [dict(r) for r in (yearly_stats or []) if isinstance(r, dict)],
        "self_corr": self_corr,
        "prod_corr": prod_corr,
        "power_pool_corr": power_pool_corr,
        "margin_bps": margin_bps,
        "evidence_completeness": dict(evidence or {}),
        "robust_verdict": str((robust_audit or {}).get("verdict") or "") or None,
    }
    return write_signed_audit(audits / f"skeptic_evidence_{alpha_id}.json", doc)


def read_evidence_document(alpha_id: str, campaign_dir: str | Path) -> dict[str, Any]:
    """Read the signed deterministic evidence; {} when absent or tampered."""
    from wqb_harness.core.task_exchange import verify_signed_audit

    path = Path(campaign_dir) / "audits" / f"skeptic_evidence_{alpha_id}.json"
    ok, payload, _reason = verify_signed_audit(path)
    return payload if ok and isinstance(payload, dict) else {}


def skeptic_documents(
    *,
    alpha_id: str,
    campaign_dir: str | Path,
    checks: list[dict[str, Any]] | None = None,
    yearly_stats: list[dict[str, Any]] | None = None,
    self_corr: float | None = None,
    prod_corr: float | None = None,
    power_pool_corr: float | None = None,
    margin_bps: float | None = None,
    channel: str | None = None,
    evidence: dict[str, Any] | None = None,
    robust_audit: dict[str, Any] | None = None,
    expression: str = "",
    settings: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    """Re-issue the pack AND its evidence document with ONE shared pack hash.

    R3: a pack hash is a provenance receipt. Re-issuing either half alone leaves
    the other half describing a pack that no longer exists, so this helper exists
    to make "both, or neither" the only expressible operation.
    """
    from wqb_harness.core.task_exchange import verify_signed_audit

    camp = Path(campaign_dir)
    evidence_path = camp / "audits" / f"skeptic_evidence_{alpha_id}.json"
    verify_signed_audit(evidence_path)  # touch: never trust an unread path
    if evidence_path.exists():
        evidence_path.unlink()
    pack = pack_skeptic(
        alpha_id,
        checks=checks,
        pnl_verdict={"yearly_stats": yearly_stats},
        robust_audit=robust_audit,
        self_corr=self_corr,
        prod_corr=prod_corr,
        margin_bps=margin_bps,
        power_pool_corr=power_pool_corr,
        channel=channel,
        expression=expression,
        settings=settings,
        complexity=_complexity_profile(expression),
        ablation_hint=_ablation_hint(expression),
        blind_summary=_blind_summary(
            evidence_complete=bool((evidence or {}).get("complete")),
            checks=checks, self_corr=self_corr, prod_corr=prod_corr,
            power_pool_corr=power_pool_corr, channel=channel,
            margin_bps=margin_bps, robust_audit=robust_audit,
        ),
        campaign_dir=None,
    )
    write_evidence_document(
        alpha_id,
        campaigns_dir=camp,
        checks=checks,
        yearly_stats=yearly_stats,
        self_corr=self_corr,
        prod_corr=prod_corr,
        power_pool_corr=power_pool_corr,
        margin_bps=margin_bps,
        channel=channel,
        evidence=evidence,
        robust_audit=robust_audit,
        pack_sha256=str(pack["pack_sha256"]),
        expression=expression,
        settings=settings,
    )
    audits = camp / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    atomic_write_text(
        audits / f"skeptic_pack_{alpha_id}.json",
        json.dumps(pack, ensure_ascii=False, indent=2),
    )
    return pack, str(evidence_path)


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


def _blind_summary(
    *, evidence_complete: bool, checks: list[dict[str, Any]] | None,
    self_corr: float | None, prod_corr: float | None,
    power_pool_corr: float | None, channel: str | None,
    margin_bps: float | None, robust_audit: dict[str, Any] | None,
) -> dict[str, Any]:
    """L6: the Zero-IS view handed to the reviewer.

    Every headline IS number is reduced to a BOOLEAN gate state. The reviewer is
    told what PASSED, never HOW MUCH it passed by - otherwise the "adversarial"
    read just re-derives the same numbers and rubber-stamps them.
    """
    ch = str(channel or "RA").upper()
    names = {str((c or {}).get("name", "")).upper() for c in (checks or [])
             if isinstance(c, dict)}
    pending = [
        str((c or {}).get("name", "?")) for c in (checks or [])
        if isinstance(c, dict) and str(c.get("result", "")).upper() == "PENDING"
    ]
    from wqb_harness.core.corr_policy import (
        evaluate_corr_gate,
    )

    from wqb_harness.core.config import load_settings as _ls

    corr = evaluate_corr_gate(
        channel=ch, prod_corr=prod_corr, power_pool_corr=power_pool_corr,
        self_corr=self_corr, cfg=_ls(),
    )
    robust = robust_audit or {}
    return {
        "evidence_complete": bool(evidence_complete),
        "base_gate_passed": bool(checks) and not pending,
        "end_gate_passed": bool((robust or {}).get("verdict") == "PASS")
        if robust else None,
        "corr_passed": corr["status"] == "PASS",
        "robust_passed": (robust.get("verdict") == "PASS") if robust else None,
        "has_pending_checks": bool(pending),
        "margin_measured": margin_bps is not None,
        "channel": ch,
        "check_names": sorted(names),
        "note": (
            "Numbers are intentionally withheld. Challenge the MECHANISM "
            "(formula, field semantics, neutralization axis, operator redundancy), "
            "not the past performance."
        ),
    }


def _field_descriptions(expr: str, campaign_dir: str | Path | None) -> dict[str, dict[str, Any]]:
    """Local datafields_cache definitions for every field the formula touches."""
    from wqb_harness.core.ast_corrector import extract_identifiers

    try:
        _ops, fields = extract_identifiers(str(expr or ""))
    except Exception:  # noqa: BLE001
        return {}
    if not fields:
        return {}
    out: dict[str, dict[str, Any]] = {}
    try:
        from wqb_harness.core.storage import StorageManager

        st = StorageManager()
        with st._connect() as conn:
            for fname in sorted(fields):
                row = conn.execute(
                    "SELECT field_id, dataset_id, field_type, description "
                    "FROM datafields_cache WHERE LOWER(field_id) = LOWER(?) LIMIT 1",
                    (str(fname),),
                ).fetchone()
                if row is None:
                    continue
                out[str(fname)] = {
                    "id": row["field_id"],
                    "dataset_id": row["dataset_id"],
                    "type": row["field_type"],
                    "description": (row["description"] or "")[:120],
                }
    except Exception:  # noqa: BLE001 - cache is best-effort context, never fatal
        return out
    return out


def _complexity_profile(expr: str) -> dict[str, Any]:
    """Deterministic complexity facts the reviewer can argue about."""
    from wqb_harness.core.ast_corrector import extract_identifiers
    from wqb_harness.core.expression_gate import _count_weapon_layers
    from wqb_harness.core.op_compressor import measure_expression_complexity

    text = str(expr or "")
    try:
        ops, fields = extract_identifiers(text)
        m = measure_expression_complexity(text)
        return {
            "distinct_ops": int(m.genius_distinct_ops),
            "fields": len(fields),
            "operator_names": sorted(ops),
            "weapon_layers": int(_count_weapon_layers(text)),
            "has_trade_when": "trade_when" in ops,
            "implicit_pv1": any(str(o).lower() in {"convert", "inst_pnl"} for o in ops),
        }
    except Exception:  # noqa: BLE001
        return {}


GROUP_AXES: tuple[str, ...] = (
    "market", "sector", "industry", "subindustry", "country", "exchange",
)


def _grouping_axes_in_formula(expr: str) -> list[str]:
    """Distinct GROUPING axes the formula actually groups along (AST, not text).

    A substring test is wrong twice over: ``subindustry`` CONTAINS ``industry``, so
    every plain subindustry factor looked doubly neutralised, and a field simply
    named e.g. ``industry_score`` is not an axis at all. Only the AXIS ARGUMENT of a
    group_* call counts.
    """
    try:
        import ast as _ast

        from wqb_harness.core.ast_corrector import _parse_fastexpr

        parsed = _parse_fastexpr(str(expr or ""))
        # ``_parse_fastexpr`` returns ``(tree, used_c_logic)``.
        tree = parsed[0] if isinstance(parsed, tuple) else parsed
    except Exception:  # noqa: BLE001 - unparseable text has no proven axis
        return []
    found: set[str] = set()
    for node in _ast.walk(tree):
        if not isinstance(node, _ast.Call):
            continue
        name = getattr(node.func, "id", "")
        if not str(name).startswith("group_"):
            continue
        for arg in node.args[1:]:
            if isinstance(arg, _ast.Name) and arg.id.lower() in GROUP_AXES:
                found.add(arg.id.lower())
    return sorted(found)


MULTI_LEG_ABLATION_HINT = (
    "multi-leg/cross-dataset expression: verify each leg has an independent "
    "economic role; reject if any leg is a filler or redundant "
    "(require single-leg ablation)"
)


def _multi_leg_structure(expr: str) -> dict[str, Any]:
    """Deterministic multi-leg / cross-dataset facts for the ablation hint.

    Counts INDEPENDENT (non-nested) add/subtract branches and distinct field
    categories. A same-dataset raw-difference pair is one leg, not two.
    """
    import ast as _ast

    from wqb_harness.core.ast_corrector import extract_identifiers

    out: dict[str, Any] = {"independent_legs": 0, "dataset_count": 0}
    try:
        from wqb_harness.core.ast_corrector import _parse_fastexpr as _parse

        parsed = _parse(str(expr or ""))
        tree = parsed[0] if isinstance(parsed, tuple) else parsed

        def _is_addsub(node):
            if isinstance(node, _ast.Call) and isinstance(node.func, _ast.Name):
                return str(node.func.id).lower() in {"add", "subtract"}
            return isinstance(node, _ast.BinOp) and isinstance(node.op, (_ast.Add, _ast.Sub))

        def _operands(node):
            if isinstance(node, _ast.Call):
                return list(node.args)
            if isinstance(node, _ast.BinOp):
                return [node.left, node.right]
            return []

        addsubs = [n for n in _ast.walk(tree) if _is_addsub(n)]
        nested = {id(c) for n in addsubs for c in _operands(n) if _is_addsub(c)}
        tops = [n for n in addsubs if id(n) not in nested]
        out["independent_legs"] = len(tops)

        _ops, fields = extract_identifiers(str(expr or ""))
        # Field-id prefix is a reliable dataset proxy (fnd6_, anl69_, pv87_...).
        # Do NOT filter by a hardcoded prefix list: most dataset ids have no
        # relation to the field stem (mean_, tm_, img_, ...). Any two distinct
        # field stems are a cross-dataset signal for hint purposes.
        out["dataset_count"] = len({str(f).split("_")[0] for f in fields})
    except Exception:  # noqa: BLE001 - advisory context only
        pass
    return out


def _ablation_hint(expr: str) -> dict[str, Any]:
    """R3: deterministic lossless-compression + redundancy hint for the reviewer.

    Two facts matter and neither requires any IS number. (1) Can the expression be
    losslessly compressed without leaving the PPA band - i.e. is part of it dead
    weight? (2) Are two neutralization axes stacked on the same underlying field,
    which is the classic "redundant branch" that inflates operator count without
    adding an orthogonal bet?
    """
    text = str(expr or "").strip()
    if not text:
        return {}
    out: dict[str, Any] = {}
    try:
        from wqb_harness.core.op_compressor import compress_expression

        res = compress_expression(text)
        out["compressible"] = bool(res.changed)
        out["compressed_expression"] = str(res.compressed) if res.changed else None
        out["rules"] = list(res.applied_rules or [])
        before_ops = int(getattr(res.before, "genius_distinct_ops", 0) or 0)
        after_ops = int(getattr(res.after, "genius_distinct_ops", 0) or 0)
        out["distinct_ops_before"] = before_ops
        out["distinct_ops_after"] = after_ops
    except Exception:  # noqa: BLE001 - compression is advisory context
        pass
    try:
        from wqb_harness.core.ast_corrector import extract_identifiers

        _ops, fields = extract_identifiers(text)
        out["fields"] = sorted(str(f) for f in fields)
        out["field_count"] = len(fields)
    except Exception:  # noqa: BLE001
        pass
    # Same-axis redundancy: the formula groups along MORE THAN ONE axis, so one
    # branch cannot be doing independent work. Matched on AST identifiers, never on
    # substrings - "subindustry" contains "industry", and a substring test therefore
    # reported a spurious second axis on every plain subindustry factor.
    axes = _grouping_axes_in_formula(text)
    out["neutralization_axes_in_formula"] = axes
    out["same_axis_redundancy_suspected"] = len(axes) > 1
    out["warning"] = (
        "stacked neutralization axes detected: " + ", ".join(axes)
    ) if len(axes) > 1 else None
    structure = _multi_leg_structure(text)
    out.update(structure)
    if structure["independent_legs"] >= 2 or structure["dataset_count"] >= 2:
        out["ablation_hint"] = MULTI_LEG_ABLATION_HINT
    return out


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

    if not raw:
        raw = _raw_sim_record(camp, alpha_id)
    expression = str(raw.get("expression") or "")
    settings = dict(raw.get("settings") or {})
    channel = str(prodcorr.get("channel") or screen.get("channel") or "RA").upper()
    self_c = selfcorr.get("max_corr", selfcorr.get("self_corr"))
    prod_c = prodcorr.get("prod_corr")
    ppac = prodcorr.get("power_pool_corr")
    _pchecks = [dict(c) for c in checks if isinstance(c, dict)] if checks else None

    # L6: the reviewer-facing yearly table keeps the YEARS but drops the Sharpe
    # magnitudes - completeness was already evaluated above and is stored, so the
    # deterministic validator never needs the numbers back.
    _redacted_yearly = [
        {"year": (r or {}).get("year"), "pnl": None}
        for r in (yearly or []) if isinstance(r, dict)
    ]
    pnl_verdict = {
        "yearly_stats": _redacted_yearly,
        "verdict": end_gate.get("verdict"),
    }
    evidence = evaluate_evidence_completeness(
        checks=_pchecks, yearly_stats=yearly, self_corr=self_c,
        prod_corr=prod_c, margin_bps=margin,
    )
    return pack_skeptic(
        alpha_id,
        # R3: the RAW numbers go to the signed evidence document (pack_skeptic
        # strips them from the reviewer payload). They are still required HERE,
        # because evidence completeness must be judged on real measurements.
        checks=_pchecks,
        pnl_verdict={"yearly_stats": yearly, "verdict": end_gate.get("verdict")},
        robust_audit=robust or None,
        self_corr=self_c,
        prod_corr=prod_c,
        margin_bps=margin,
        power_pool_corr=ppac,
        channel=channel,
        # L6: the reviewer gets the formula, the settings, what the fields MEAN and
        # what the gates concluded - and none of the raw IS magnitudes.
        expression=expression,
        settings=settings,
        field_descriptions=_field_descriptions(expression, camp),
        complexity=_complexity_profile(expression),
        ablation_hint=_ablation_hint(expression),
        blind_summary=_blind_summary(
            evidence_complete=bool(evidence.get("complete")),
            checks=_pchecks, self_corr=self_c, prod_corr=prod_c,
            power_pool_corr=ppac, channel=channel, margin_bps=margin,
            robust_audit=robust or None,
        ),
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
    campaign_dir: str | Path | None = None,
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
        # R3: the deterministic half of the evidence now lives in its OWN signed
        # document. The reviewer pack never carried the numbers (and no longer
        # carries the full check table either), so completeness and PENDING must be
        # judged against the evidence document - and an ABSENT document is an
        # incomplete chain, never a silent pass.
        evidence_doc: dict[str, Any] = {}
        if campaign_dir:
            evidence_doc = read_evidence_document(
                str(pack.get("alpha_id") or ""), campaign_dir,
            )
        evidence = (
            evidence_doc.get("evidence_completeness")
            or pack.get("evidence_completeness")
            or {}
        )
        # R3 reorder: the skeptic runs BEFORE prodcorr --live, so platform
        # correlations (prod / power-pool) and self-corr are not yet measured.
        # Those are deferrable to the confirmation desk's pc_sc / ppa dimensions,
        # which fail CLOSED independently. Local prerequisites (yearly_stats,
        # margin, non-correlation hard checks) still REJECT if missing.
        _DEFERRED = {"prod_corr", "power_pool_corr"}
        missing = [
            str(m) for m in (evidence.get("missing") or [])
            if str(m).strip().lower() not in _DEFERRED
        ]
        if missing:
            reasons.append(f"evidence incomplete: {missing}")
        pending = list(evidence_doc.get("pending_checks") or [])
        if not pending:
            pending = [
                str((c or {}).get("name", "?")) for c in (evidence_doc.get("checks") or [])
                if str((c or {}).get("result", "")).upper() == "PENDING"
            ]
        if not pending:
            pending = list(pack.get("pending_checks") or [])
        # Correlation PENDING rows are measured LATER by prodcorr --live / the
        # confirmation desk; they do not veto a pre-PC blind review.
        _DEFERRED_CHECKS = {
            "PROD_CORRELATION", "POWER_POOL_CORRELATION", "SELF_CORRELATION",
        }
        pending = [
            p for p in pending
            if str(p).strip().upper() not in _DEFERRED_CHECKS
        ]
        if pending:
            reasons.append(f"PENDING checks: {', '.join(str(p) for p in pending)}")
        # A reviewer pack that claims a pack hash the evidence document does not know
        # is a replayed pack: the deterministic facts must describe THIS review.
        _doc_hash = str(evidence_doc.get("pack_sha256") or "")
        if _doc_hash and _doc_hash != str(expected_hash):
            reasons.append(
                "evidence document pack_sha256 mismatch (pack was re-issued after evidence)"
            )

    risks = verdict.get("risks") or []
    if not isinstance(risks, list) or len(risks) < 2:
        reasons.append("fewer than 2 adversarial risks")
    # L6: a risk that names nothing in the formula is macro filler, not a review.
    expression = str(pack.get("expression") or "")
    if mode == "readiness" and expression and isinstance(risks, list) and risks:
        from wqb_harness.core.ast_corrector import extract_identifiers as _extract

        try:
            _ops, _fields = _extract(expression)
        except Exception:  # noqa: BLE001
            _ops, _fields = set(), set()
        identifiers = {str(x).lower() for x in (_ops | _fields)}
        identifiers |= {"neutralization", "decay", "truncation", "turnover",
                        "margin", "universe", "delay", "region"}
        named = [
            r for r in risks
            if isinstance(r, str) and any(i in r.lower() for i in identifiers)
        ]
        if len(named) < min(2, len(risks)):
            reasons.append(
                "adversarial risks name no concrete identifier from the formula "
                "(cite a field / operator / neutralization axis / unit mismatch)"
            )

    # R3: two DETERMINISTIC facts can veto a PROCEED outright. A verdict that
    # ignores a detected dimensional inconsistency or an admitted redundant branch
    # is a rubber stamp, not a review: it becomes TEST_ABLATION_FIRST (a REJECT at
    # this gate) together with the ablation that must be run first.
    decided_now = str(verdict.get("verdict", "")).upper()
    if mode == "readiness":
        _dim = verdict.get("dimensional_consistency")
        _redundant = verdict.get("redundant_branches")
        _hint = pack.get("ablation_hint") or {}
        if isinstance(_dim, dict) and _dim.get("ok") is False:
            reasons.append(
                "dimensional_consistency.ok is false -> TEST_ABLATION_FIRST"
            )
        if isinstance(_redundant, (list, tuple)) and list(_redundant):
            reasons.append(
                "redundant_branches is non-empty -> TEST_ABLATION_FIRST"
            )
        _risk_text = " ".join(
            str(r).lower() for r in risks if isinstance(r, str)
        ) if isinstance(risks, list) else ""
        _mentions_redundancy = any(
            tok in _risk_text for tok in ("compress", "redundan", "冗余", "压缩")
        )
        if decided_now == "PROCEED" and _hint.get("compressible") and not _mentions_redundancy:
            reasons.append(
                f"expression compresses losslessly ({_hint.get('distinct_ops_before')} -> "
                f"{_hint.get('distinct_ops_after')} ops) but the review never addresses the "
                "redundancy -> TEST_ABLATION_FIRST"
            )
        _mentions_axis = ("neutral" in _risk_text) or ("中性" in _risk_text)
        if (decided_now == "PROCEED" and _hint.get("same_axis_redundancy_suspected")
                and not _mentions_axis):
            reasons.append(
                "formula stacks multiple neutralization axes ("
                + ", ".join(str(a) for a in (_hint.get("neutralization_axes_in_formula") or []))
                + ") but the review never addresses it -> TEST_ABLATION_FIRST"
            )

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
    alpha_id: str,
    verdict: dict[str, Any],
    *,
    campaign_dir: str | Path,
    pack: dict[str, Any] | None = None,
) -> Path:
    """Persist a validate_verdict-signed verdict, hash-checked by the caller.

    The ``signed_by`` marker is what the confirmation desk checks: a raw
    subagent output written straight to disk can never masquerade as an
    adjudicated verdict. The pack hash is carried through verbatim.
    """
    from wqb_harness.core.task_exchange import write_signed_audit

    if str(verdict.get("verdict", "")).upper() not in {"PASS", "REJECT"}:
        raise ValueError("save_verdict requires a verdict from validate_verdict")
    signed = dict(verdict)
    signed["signed_by"] = SIGNED_BY
    signed["alpha_id"] = alpha_id
    audits = Path(campaign_dir) / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    path = audits / f"skeptic_verdict_{alpha_id}.json"
    # R3: HMAC-sign the verdict. A plain atomic write let the MAIN agent author its
    # own "PASS" file and walk straight past the adversarial gate; only a Python
    # runner that actually performed validate_verdict can produce a valid signature.
    write_signed_audit(path, signed)
    # R3: the verdict and the deterministic evidence travel as ONE unit. If the
    # evidence document for this alpha is absent (a verdict produced from a pack
    # built without a campaign_dir), write the boolean half now so the chain is
    # never half-signed: the confirmation desk rejects a verdict without it.
    evidence_path = audits / f"skeptic_evidence_{alpha_id}.json"
    if not evidence_path.is_file() and isinstance(pack, dict):
        from wqb_harness.core.task_exchange import write_signed_audit as _wsa

        _evidence = dict(pack.get("evidence_completeness") or {})
        _wsa(evidence_path, {
            "alpha_id": alpha_id,
            "kind": "skeptic_evidence",
            "pack_sha256": str(pack.get("pack_sha256") or signed.get("pack_sha256") or ""),
            "expression": str(pack.get("expression") or ""),
            "checks": [],
            "pending_checks": list(pack.get("pending_checks") or []),
            "evidence_completeness": {
                "complete": bool(_evidence.get("complete", False)),
                "missing": [str(m) for m in (_evidence.get("missing") or [])],
            },
            "source": "derived_from_pack",
        })
    return path


__all__ = [
    "pack_skeptic", "pack_from_disk", "validate_verdict", "validate_exhaustion_claim",
    "save_verdict", "write_evidence_document", "read_evidence_document",
    "PACK_LIMIT_BYTES", "PASS_VERDICTS", "SIGNED_BY", "skeptic_documents",
    "VALID_MODES", "EXHAUSTION_DIMENSIONS", "MAX_EVIDENCE_OVERLAP",
]
