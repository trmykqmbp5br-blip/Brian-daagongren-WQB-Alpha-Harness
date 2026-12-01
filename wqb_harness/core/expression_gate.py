"""Unified expression gate — the single last line of defense for ALL generation paths.

Every expression that reaches ``run_wave`` (whether from compile-spec, evolve-payout,
or a hand-written wave JSON) must pass this gate at execution time, because a wave
file may sit for hours while the 90-day field ban list changes. Reuses the existing
``core.ast_corrector`` and ``check_fields_allowed``; adds the hard rules the review
found missing on the evolve/wave paths (A2 / F1):

  - group_backfill count <= max_group_backfill (default 2)
  - no second-layer weapon stacked over an already-weaponized core
  - expression length <= max_expression_chars
  - AST parse + operator whitelist + field existence + 90-day ban + VECTOR bare-use

Fails CLOSED: a bad expression is rejected with a clear error reason.
No platform submission capability lives here.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.storage import StorageManager

logger = logging.getLogger("wqb_harness.expression_gate")

# Weapons constituting a "first layer"; wrapping one over another is the
# "stacked weapon" anti-pattern the KB warns against (winsorize(quantile(...))) .
_WEAPON_OPS = ("winsorize", "quantile", "trade_when", "hump", "reverse")


@dataclass
class GateConfig:
    max_group_backfill: int = 2
    max_expression_chars: int = 400
    forbid_stacked_weapons: bool = True
    validate_ast: bool = True
    validate_fields: bool = True
    operators_registry_path: Path = DEFAULT_DATA_DIR / "operators_registry.json"


@dataclass
class GateResult:
    ok: bool
    expression: str
    errors: list[str] = field(default_factory=list)
    used_fields: set[str] = field(default_factory=set)
    used_operators: set[str] = field(default_factory=set)


def gate_config_from_cfg(cfg: dict[str, Any] | None = None) -> GateConfig:
    full = cfg if cfg is not None else load_settings()
    raw = (full.get("expression_gate", {}) or {})
    return GateConfig(
        max_group_backfill=int(raw.get("max_group_backfill", 2)),
        max_expression_chars=int(raw.get("max_expression_chars", 400)),
        forbid_stacked_weapons=bool(raw.get("forbid_stacked_weapons", True)),
        validate_ast=bool(raw.get("validate_ast", True)),
        validate_fields=bool(raw.get("validate_fields", True)),
    )


def count_group_backfill(expr: str) -> int:
    return len(re.findall(r"\bgroup_backfill\s*\(", expr or "", flags=re.IGNORECASE))


def _count_weapon_layers(expr: str) -> int:
    """Approximate weapon nesting depth (distinct paren-nesting levels of weapon calls).

    A single top-level weapon over a bare signal is depth 1; a second weapon
    wrapped over an already-weaponized core gives >=2 distinct depths and is rejected.
    """
    if not expr:
        return 0
    hits: list[tuple[int, str]] = []
    for op in _WEAPON_OPS:
        for m in re.finditer(r"\b" + op + r"\s*\(", expr, flags=re.IGNORECASE):
            prefix = expr[: m.start()]
            depth = prefix.count("(") - prefix.count(")")
            hits.append((depth, op))
    return len({d for d, _ in hits})


def check_expression(
    expr: str,
    *,
    storage: StorageManager | None = None,
    region: str = "DEU",
    delay: int = 1,
    cfg: dict[str, Any] | None = None,
    gate_cfg: GateConfig | None = None,
) -> GateResult:
    """Fail-closed validation of one expression. Pure validation, no submission."""
    gc = gate_cfg or gate_config_from_cfg(cfg)
    errors: list[str] = []
    used_fields: set[str] = set()
    used_operators: set[str] = set()

    if not isinstance(expr, str) or not expr.strip():
        return GateResult(False, str(expr), ["empty expression"])
    if len(expr) > gc.max_expression_chars:
        errors.append("expression length %d > %d" % (len(expr), gc.max_expression_chars))

    gb = count_group_backfill(expr)
    if gb > gc.max_group_backfill:
        errors.append("group_backfill count %d > %d" % (gb, gc.max_group_backfill))

    if gc.forbid_stacked_weapons and _count_weapon_layers(expr) >= 2:
        errors.append("stacked weapon layer detected (second weapon wrapped over core)")

    if gc.validate_ast:
        try:
            from wqb_harness.core.ast_corrector import (
                extract_identifiers,
                load_operator_whitelist,
                repair_expression,
            )
            from wqb_harness.core.operator_contracts import validate_operator_contracts
            repaired, _repairs = repair_expression(expr)
            used_operators, used_fields = extract_identifiers(repaired)
            whitelist = load_operator_whitelist(gc.operators_registry_path)
            if whitelist:
                unknown = sorted(used_operators - whitelist)
                if unknown:
                    errors.append("disallowed/hallucinated operators: " + ", ".join(unknown))
            # Beyond signature arity: placeholder-window + keyword enum/range contracts.
            errors.extend(validate_operator_contracts(repaired))
        except SyntaxError as exc:
            errors.append("AST SyntaxError: " + str(exc.msg))
        except Exception as exc:  # pragma: no cover - defensive
            errors.append("AST validation error: " + str(exc))

    if gc.validate_fields and storage is not None and used_fields:
        try:
            cache_fields = _cached_field_ids(storage, region, delay, used_fields)
            missing = sorted(used_fields - cache_fields)
            if missing:
                errors.append("fields not in datafields_cache: " + ", ".join(missing))
            allowed = storage.check_fields_allowed(used_fields, region=region)
            if not allowed.get("allowed", True):
                errors.append("; ".join(allowed.get("reasons") or ["90-day field ban"]))
        except Exception as exc:  # pragma: no cover - defensive
            errors.append("field validation error: " + str(exc))

    return GateResult(not errors, expr, errors, used_fields, used_operators)


def _cached_field_ids(
    storage: StorageManager, region: str, delay: int, candidates: Iterable[str]
) -> set[str]:
    wanted = sorted(set(candidates))
    if not wanted:
        return set()
    placeholders = ",".join("?" for _ in wanted)
    sql = "SELECT field_id FROM datafields_cache WHERE region=? AND delay=? AND field_id IN (" + placeholders + ")"
    with storage._connect() as conn:
        rows = conn.execute(sql, [region.upper(), int(delay)] + wanted).fetchall()
    return {str(r["field_id"]) for r in rows}


def enforce_expression_gate(
    expressions: Iterable[str],
    *,
    storage: StorageManager | None = None,
    region: str = "DEU",
    delay: int = 1,
    cfg: dict[str, Any] | None = None,
    gate_cfg: GateConfig | None = None,
    source: str = "wave",
) -> tuple[list[str], list[GateResult]]:
    """Gate a batch; return (accepted_expressions, all_results). Fails closed."""
    accepted: list[str] = []
    results: list[GateResult] = []
    for expr in expressions:
        res = check_expression(
            str(expr), storage=storage, region=region, delay=delay,
            cfg=cfg, gate_cfg=gate_cfg,
        )
        results.append(res)
        if res.ok:
            accepted.append(str(expr))
        else:
            logger.warning("[expression_gate] REJECTED (%s) %s: %s", source,
                           str(expr)[:80], "; ".join(res.errors))
    return accepted, results


__all__ = [
    "GateConfig", "GateResult", "gate_config_from_cfg", "count_group_backfill",
    "check_expression", "enforce_expression_gate",
]
