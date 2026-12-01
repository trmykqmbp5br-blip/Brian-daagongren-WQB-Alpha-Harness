"""Operator contract validation beyond raw WQB signature arity.

The official registry writes symbolic defaults (e.g. ``ts_backfill(x, lookback = d)``)
where ``d`` is a placeholder meaning "supply a window", so the generic signature
parser marks that argument optional. It also never checks keyword *values*
(e.g. ``driver="bogus"``). This module loads explicit contracts from
``config/operator_contracts.yaml`` and validates a repaired FastExpr AST:

  - minimum total argument count per operator (closes the placeholder gap);
  - enum values for keyword arguments (driver in gaussian/cauchy/uniform);
  - numeric ranges for keyword arguments (std, hump, sigma, lookback).

Returns human-readable error strings; never raises on malformed input (the
AST repair in expression_gate already handles syntax errors).
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import yaml

from wqb_harness.core.config import PACKAGE_ROOT

_CONTRACTS_PATH = PACKAGE_ROOT / "config" / "operator_contracts.yaml"


def load_contracts(path: str | Path | None = None) -> dict[str, Any]:
    p = Path(path) if path else _CONTRACTS_PATH
    if not p.is_file():
        return {}
    try:
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def validate_operator_contracts(
    repaired_expr: str,
    *,
    contracts: dict[str, Any] | None = None,
) -> list[str]:
    """Validate one repaired FastExpr against the explicit operator contracts."""
    c = contracts if contracts is not None else load_contracts()
    if not c or not repaired_expr.strip():
        return []
    min_args_map: dict[str, int] = {str(k): int(v) for k, v in (c.get("min_total_args") or {}).items()}
    enum_map: dict[str, dict[str, list[str]]] = c.get("enum_keywords") or {}
    range_map: dict[str, dict[str, list[float]]] = c.get("range_keywords") or {}
    if not (min_args_map or enum_map or range_map):
        return []

    try:
        # repaired_expr is already Python-parseable (ternary -> __wqb_ternary__).
        tree = ast.parse(repaired_expr, mode="eval")
    except SyntaxError:
        return []  # syntax handled upstream by expression_gate

    errors: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        op = node.func.id
        total_args = len(node.args) + len(node.keywords)

        required = min_args_map.get(op)
        if required is not None and total_args < required:
            errors.append(
                "operator '" + op + "' requires at least " + str(required)
                + " argument(s), got " + str(total_args),
            )

        kw_by_name: dict[str, ast.expr] = {}
        positional_names: list[str] = list((c.get("positional_names") or {}).get(op, []) or [])
        for idx, arg in enumerate(node.args):
            if idx < len(positional_names):
                kw_by_name[positional_names[idx]] = arg
        for kw in node.keywords:
            if kw.arg:
                kw_by_name[kw.arg] = kw.value

        for kw_name, allowed in (enum_map.get(op) or {}).items():
            val = kw_by_name.get(kw_name)
            if not isinstance(val, ast.Constant) or not isinstance(val.value, str):
                continue  # non-literal -> cannot statically decide; leave to platform
            if val.value.lower() not in [str(x).lower() for x in allowed]:
                errors.append(
                    "operator '" + op + "' keyword '" + kw_name + "'="
                    + repr(val.value) + " not in " + str(list(allowed)),
                )

        for kw_name, bounds in (range_map.get(op) or {}).items():
            val = kw_by_name.get(kw_name)
            if not isinstance(val, ast.Constant) or isinstance(val.value, bool):
                continue
            if not isinstance(val.value, (int, float)):
                errors.append(
                    "operator '" + op + "' keyword '" + kw_name + "' must be numeric, got "
                    + repr(val.value),
                )
                continue
            if len(bounds) == 2:
                lo, hi = float(bounds[0]), float(bounds[1])
                if not (lo <= float(val.value) <= hi):
                    errors.append(
                        "operator '" + op + "' keyword '" + kw_name + "'=" + str(val.value)
                        + " outside [" + str(bounds[0]) + ", " + str(bounds[1]) + "]",
                    )
    return errors


__all__ = ["load_contracts", "validate_operator_contracts"]
