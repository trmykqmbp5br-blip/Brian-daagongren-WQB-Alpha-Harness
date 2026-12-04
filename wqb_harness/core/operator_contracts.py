# Operator contract validation beyond raw WQB signature arity.
#
# Loads explicit contracts from config/operator_contracts.yaml and validates:
#   - minimum total argument count per operator (closes the placeholder gap);
#   - enum values for keyword arguments (driver in gaussian/cauchy/uniform);
#   - numeric ranges for keyword arguments (std, hump, sigma, lookback);
#   - a global max_total_args ceiling (e.g. scale_down: 1).
#
# Parsing reuses ast_corrector._fastexpr_to_python so FastExpr constructs
# (ternary, logical ops, semicolon statements) parse under mode=exec.
# Returns error strings; never raises on malformed input.
from __future__ import annotations

import ast
import logging
from pathlib import Path
from typing import Any

import yaml

from wqb_harness.core.config import PACKAGE_ROOT

logger = logging.getLogger("wqb_harness.operator_contracts")

_CONTRACTS_PATH = PACKAGE_ROOT / "config" / "operator_contracts.yaml"


def load_contracts(path: str | Path | None = None) -> dict[str, Any]:
    p = Path(path) if path else _CONTRACTS_PATH
    if not p.is_file():
        return {}
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            raise ValueError(f"expected mapping in {p}")
        return data
    except Exception as exc:
        logger.warning("failed to load operator contracts from %s: %s", p, exc)
        return {}


def _extract_number(node: ast.AST) -> float | None:
    """Extract a numeric literal incl. signed constants; bool is not numeric."""
    if isinstance(node, ast.Constant):
        val = node.value
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return None
        return float(val)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        if isinstance(node.operand, ast.Constant):
            val = node.operand.value
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                return None
            return -float(val) if isinstance(node.op, ast.USub) else float(val)
    return None


def _enum_value(node: ast.AST, local_names: set[str]) -> str | None:
    """Extract an enum literal from a quoted string OR a bare identifier."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name) and node.id not in local_names:
        return node.id
    return None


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
    # dict[op] -> per-operator ceiling; a bare int is a global fallback.
    raw_max = c.get("max_total_args", 0) or 0
    if isinstance(raw_max, dict):
        max_args_map: dict[str, int] = {str(k): int(v) for k, v in raw_max.items()}
        max_args_global = 0
    else:
        max_args_map = {}
        max_args_global = int(raw_max)
    if not (min_args_map or enum_map or range_map or max_args_map or max_args_global):
        return []

    from wqb_harness.core.ast_corrector import _fastexpr_to_python

    source, _ = _fastexpr_to_python(repaired_expr)
    try:
        tree = ast.parse(source, mode="exec")
    except SyntaxError:
        return []  # syntax handled upstream by expression_gate

    local_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    local_names.add(target.id)

    errors: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        op = node.func.id
        if op == "__wqb_ternary__":
            continue  # internal FastExpr helper, not a platform operator
        total_args = len(node.args) + len(node.keywords)

        cap = max_args_map.get(op, max_args_global)
        if cap and total_args > cap:
            errors.append(
                "operator '" + op + "' has " + str(total_args)
                + " argument(s), exceeds max_total_args " + str(cap),
            )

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
            if val is None:
                continue
            literal = _enum_value(val, local_names)
            allowed_lower = [str(x).lower() for x in allowed]
            if literal is None:
                if isinstance(val, ast.Name) and val.id in local_names:
                    continue
                errors.append(
                    "operator '" + op + "' keyword '" + kw_name
                    + "' is not a static enum literal; allowed " + str(list(allowed)),
                )
            elif literal.lower() not in allowed_lower:
                errors.append(
                    "operator '" + op + "' keyword '" + kw_name + "'="
                    + repr(literal) + " not in " + str(list(allowed)),
                )

        for kw_name, bounds in (range_map.get(op) or {}).items():
            val = kw_by_name.get(kw_name)
            if val is None:
                continue
            if isinstance(val, ast.Constant) and isinstance(val.value, bool):
                errors.append(
                    "operator '" + op + "' keyword '" + kw_name + "' must be numeric, got "
                    + repr(val.value),
                )
                continue
            number = _extract_number(val)
            if number is None:
                if isinstance(val, ast.Name) and val.id in local_names:
                    continue
                errors.append(
                    "operator '" + op + "' keyword '" + kw_name + "' must be numeric",
                )
                continue
            if len(bounds) == 2:
                lo, hi = float(bounds[0]), float(bounds[1])
                if not (lo <= number <= hi):
                    errors.append(
                        "operator '" + op + "' keyword '" + kw_name + "'=" + str(number)
                        + " outside [" + str(bounds[0]) + ", " + str(bounds[1]) + "]",
                    )
    return errors


__all__ = ["load_contracts", "validate_operator_contracts"]
