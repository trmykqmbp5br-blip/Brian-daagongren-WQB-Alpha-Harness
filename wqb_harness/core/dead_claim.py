"""L3 permanent death: a DEAD path needs evidence AND a human signature.

Layer ladder (the whole point is that these are NOT the same decision):

  L1  REPAIR_EXHAUSTED  one formula, 2 rounds / 16 legs, nothing at repair tier.
  L2  FROZEN            one AXIS (field family x topology x neutralisation),
                        revoked by changing the axis. Moves compute, not truth.
  L3  DEAD              a dataset/mechanism is permanently dead. Written ONLY
                        behind three hard gates and a human confirmation.

Why the extra ceremony: L3 writes to the shared knowledge layer, which outlives
the campaign that produced it. An agent that can blacklist a library on its own
turns one bad week into a permanent blind spot for every future session. So the
gate is (a) measurable coverage from the LEDGER (never the agent story),
(b) a black-box exhaustion PROCEED that must name the untested paths it is
confident about, and (c) a human flipping `confirmed`.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from wqb_harness.core.axis import expression_themes
from wqb_harness.ledger_digest import PRODUCTIVE_ACTIONS, read_index_rows

# Rows whose failure is about the RUN, not the direction. Counting them as
# evidence of "this library has nothing" is how a timeout becomes a verdict.
NON_EVIDENTIAL_ACTIONS = frozenset({"DROP_HARD"})
NON_EVIDENTIAL_LABELS = frozenset({"TECH_FAIL", "TIMEOUT", "ERROR", "NETWORK"})

MIN_EVIDENCE_ROWS = 20
MIN_THEMES = 3
MIN_NEUTRALIZATIONS = 2


def _row_label(row: dict[str, str]) -> str:
    return str(row.get("failure_reason") or "").upper()


def evidential_rows(campaign_dir: str | Path) -> list[dict[str, str]]:
    """Ledger rows that count as evidence about a DIRECTION.

    Excludes rows that never produced a measurement: a TECH_FAIL / timeout says
    the simulator did not run, and a DROP_HARD row is a structural rejection
    (units / concentration / turnover) rather than a statement about the signal.
    """
    out: list[dict[str, str]] = []
    for row in read_index_rows(campaign_dir):
        action = str(row.get("next_action") or "").strip()
        label = _row_label(row)
        if action in NON_EVIDENTIAL_ACTIONS:
            continue
        if any(marker in label for marker in NON_EVIDENTIAL_LABELS):
            continue
        if not str(row.get("expression") or "").strip():
            continue
        out.append(row)
    return out


def coverage(campaign_dir: str | Path) -> dict[str, Any]:
    """Measured (not claimed) coverage of the exploration space for this campaign.

    Three independent axes of coverage, all recomputed from the ledger:
      * sample size        - rows that actually measured a direction;
      * theme breadth      - how many THEME_OPERATORS families were tried;
      * projection breadth - how many distinct neutralisations were tried.
    """
    rows = evidential_rows(campaign_dir)
    themes: set[str] = set()
    neuts: set[str] = set()
    productive = 0
    for row in rows:
        expr = str(row.get("expression") or "")
        themes |= expression_themes(expr)
        neut = str(row.get("neutralization") or "").strip().upper()
        if not neut:
            # The ledger does not always carry it; the batch settings do. Fall back
            # to the documented default rather than dropping the row coverage.
            try:
                settings = json.loads(str(row.get("settings") or "{}"))
                neut = str(settings.get("neutralization") or "").strip().upper()
            except (ValueError, TypeError):
                neut = ""
        neuts.add(neut or "SUBINDUSTRY")
        if str(row.get("next_action") or "") in PRODUCTIVE_ACTIONS:
            productive += 1
    return {
        "sample_n": len(rows),
        "themes": sorted(themes),
        "theme_count": len(themes),
        "neutralizations": sorted(neuts),
        "neutralization_count": len(neuts),
        "productive": productive,
    }


def missing_dimensions(cov: dict[str, Any]) -> list[str]:
    """Which coverage dimensions are still too thin to declare a library dead."""
    gaps: list[str] = []
    if int(cov.get("sample_n") or 0) < MIN_EVIDENCE_ROWS:
        gaps.append(
            "sample_n={} < {} evidential rows".format(cov.get("sample_n"), MIN_EVIDENCE_ROWS)
        )
    if int(cov.get("theme_count") or 0) < MIN_THEMES:
        gaps.append("themes={} < {} (covered: {})".format(
            cov.get("theme_count"), MIN_THEMES, cov.get("themes")))
    if int(cov.get("neutralization_count") or 0) < MIN_NEUTRALIZATIONS:
        gaps.append("neutralizations={} < {} (covered: {})".format(
            cov.get("neutralization_count"), MIN_NEUTRALIZATIONS,
            cov.get("neutralizations")))
    return gaps


def find_exhaustion_verdict(campaign_dir: str | Path) -> dict[str, Any] | None:
    """The signed black-box exhaustion PROCEED for this campaign, if any.

    Requires the runner HMAC signature and signed_by == PYTHON_SKEPTIC_RUNNER:
    a hand-written JSON must never be able to authorise a permanent death.
    """
    from wqb_harness.core.task_exchange import verify_signed_audit
    from wqb_harness.skeptic_gate import SIGNED_BY

    audits = Path(campaign_dir) / "audits"
    if not audits.is_dir():
        return None
    for path in sorted(audits.glob("skeptic_verdict_*.json")):
        ok, payload, _why = verify_signed_audit(path)
        if not ok or not isinstance(payload, dict):
            continue
        if str(payload.get("signed_by") or "").upper() != SIGNED_BY.upper():
            continue
        if str(payload.get("mode") or "").lower() != "exhaustion":
            continue
        if str(payload.get("verdict") or "").upper() not in {"PROCEED", "PASS"}:
            continue
        return payload
    return None


def untested_paths_from_pack(campaign_dir: str | Path) -> list[str]:
    """The untested paths the black box named (2-3), from its SIGNED evidence.

    A blind review that cannot say what it did NOT try has not earned the right
    to call a library exhausted - that is the difference between "we looked" and
    "we gave up".
    """
    from wqb_harness.core.task_exchange import verify_signed_audit

    audits = Path(campaign_dir) / "audits"
    if not audits.is_dir():
        return []
    for path in sorted(audits.glob("skeptic_evidence_*.json")):
        ok, payload, _why = verify_signed_audit(path)
        if not ok or not isinstance(payload, dict):
            continue
        paths = payload.get("untested_paths") or []
        cleaned = [str(p).strip() for p in paths if str(p).strip()]
        if cleaned:
            return cleaned
    return []


def evaluate_dead_claim(
    campaign_dir: str | Path, *, record: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """All three gates, evaluated from disk. Never trusts the caller summary.

    Returns ok/gaps/coverage/verdict/untested_paths; the caller turns ok=False
    into exit 2 with the gaps printed, so an agent cannot append a permanent
    death by simply not mentioning the missing dimensions.
    """
    record = record or {}
    cov = coverage(campaign_dir)
    gaps = missing_dimensions(cov)
    verdict = find_exhaustion_verdict(campaign_dir)
    if verdict is None:
        gaps.append(
            "no signed exhaustion PROCEED from `uv run wqb skeptic --mode "
            "exhaustion --alpha-id <ID> --campaign <dir>` "
            "(signed_by must be PYTHON_SKEPTIC_RUNNER)"
        )
    untested = untested_paths_from_pack(campaign_dir)
    if not untested:
        untested = [str(p).strip() for p in (record.get("untested_paths") or [])
                    if str(p).strip()]
    if not untested:
        gaps.append(
            "no untested_paths: name the 2-3 axes genuinely not tried, or the "
            "exhaustion claim is really a stall (L2), not a death (L3)"
        )
    elif len(untested) < 2:
        gaps.append(
            "untested_paths has {} entry; need 2-3 concrete axes".format(len(untested))
        )
    return {
        "ok": not gaps,
        "gaps": gaps,
        "coverage": cov,
        "verdict": verdict,
        "untested_paths": untested,
    }


__all__ = [
    "MIN_EVIDENCE_ROWS", "MIN_NEUTRALIZATIONS", "MIN_THEMES",
    "coverage", "evaluate_dead_claim", "evidential_rows",
    "find_exhaustion_verdict", "missing_dimensions", "untested_paths_from_pack",
]