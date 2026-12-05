"""Axis identity for the L2 rotation gate (strengthen axis / freeze axis).

The unit a miner should PIVOT is neither a formula (L1, too narrow - 8 legs and
you are done) nor a dataset (L3, too wide - one bad week must not condemn a
library). It is the AXIS: the field family it reads, the operator topology it
uses, and the neutralisation it is projected on. Three consecutive batches that
produce nothing on the same axis mean "stop tuning this axis", not "the data is
dead". This module is the single definition of that identity so brief, precheck
and the rotation red line cannot disagree about what an axis is.
"""
from __future__ import annotations

from typing import Any

from wqb_harness.core.optimization_guard import (
    THEME_OPERATORS,
    expression_topology_skeleton,
    extract_identifiers,
)

# Fields that are grouping/plumbing rather than signal carriers: two expressions
# that differ only in one of these are still the same field family.
_GROUPING_FIELDS = frozenset({
    "sector", "industry", "subindustry", "market", "country", "exchange",
    "currency", "densify", "bucket", "group",
})


def field_family(expression: str, fields: Any = None) -> str:
    """Coarse family of the fields an expression reads (sorted, joined).

    Uses the identifier extractor unless the caller already has the field set, so
    a ledger row and a fresh draft resolve to the same family string.
    """
    got = fields
    if got is None:
        try:
            _ops, got = extract_identifiers(expression)
        except Exception:  # noqa: BLE001 - an unparsable expression has no family
            return "unparsed"
    names = sorted({str(f).strip().lower() for f in (got or []) if str(f).strip()})
    names = [n for n in names if n not in _GROUPING_FIELDS]
    return "+".join(names) if names else "unparsed"


def expression_themes(expression: str, ops: Any = None) -> set[str]:
    """Which of the six THEME_OPERATORS families this expression touches."""
    used = ops
    if used is None:
        try:
            used, _fields = extract_identifiers(expression)
        except Exception:  # noqa: BLE001
            return set()
    used = {str(o) for o in (used or [])}
    return {name for name, members in THEME_OPERATORS.items() if used & members}


def axis_signature(
    expression: str,
    settings: dict[str, Any] | None = None,
    *,
    fields: Any = None,
    ops: Any = None,
) -> dict[str, str]:
    """The identity of one axis: field family x topology skeleton x neutralisation.

    Deliberately ignores windows, decay and truncation: those are PARAMETERS of an
    axis, and "change the window" is exactly the pseudo-mutation this gate exists
    to stop. topology_skeleton already normalises field names and numbers away, so
    two expressions that differ only by a swapped field share a topology.
    """
    settings = settings or {}
    try:
        topo = expression_topology_skeleton(expression)
    except Exception:  # noqa: BLE001
        topo = "unparsed"
    neut = str(settings.get("neutralization") or "SUBINDUSTRY").strip().upper()
    return {
        "field_family": field_family(expression, fields),
        "topology": topo,
        "neutralization": neut,
    }


def axis_key(sig: dict[str, str]) -> str:
    """Stable single-string key for a signature (dict order independent)."""
    return "|".join(
        (
            str(sig.get("field_family") or "unparsed"),
            str(sig.get("topology") or "unparsed"),
            str(sig.get("neutralization") or "SUBINDUSTRY"),
        )
    )


def _readable_topo(topo: str, *, limit: int = 60) -> str:
    """Turn an ast.dump topology into the operator chain a human can read.

    The raw dump is unreadable in an alert ("Module(body=[Expr(value=...") and
    truncating it hands the operator a fragment that explains nothing. The call
    names ARE the topology, so surface those in order of first appearance.
    """
    # ast.dump() emits func=Name(id='rank', ...) for every call. The id payload is
    # extracted with find(), not a regex: the parentheses and quotes in the dump
    # are regex syntax, and escaping them correctly through an edit landed as
    # literal backslashes twice. A scan cannot be mis-escaped.
    names: list[str] = []
    marker = "func=Name(id='"
    pos = 0
    while True:
        start = topo.find(marker, pos)
        if start < 0:
            break
        start += len(marker)
        end = topo.find("'", start)
        if end < 0:
            break
        name = topo[start:end]
        if name:
            names.append(name)
        pos = end + 1
    if not names:
        compact = topo.replace(" ", "")[:limit]
        return compact or "unparsed"
    seen: list[str] = []
    for name in names:
        if name not in seen:
            seen.append(name)
    chain = "->".join(seen)
    return chain if len(chain) <= limit else chain[:limit] + "..."


def axis_label(sig: dict[str, str], *, max_topo: int = 60) -> str:
    """Human-readable axis for an alert, keeping the field family intact."""
    topo = _readable_topo(str(sig.get("topology") or "unparsed"), limit=max_topo)
    return "{} / {} / {}".format(
        sig.get("field_family") or "unparsed", topo,
        sig.get("neutralization") or "SUBINDUSTRY",
    )


__all__ = [
    "axis_key", "axis_label", "axis_signature", "expression_themes", "field_family",
]