"""Task 3: Local AST Syntax Corrector, Vector Field Expander, and Same-Axis Neutralization Guard.

Parses WorldQuant BRAIN FastExpr expressions via Python's ``ast`` module with a lightweight
FastExpr preprocessor supporting ternary (``cond ? a : b``), C-style logical operators
(``&&``, ``||``, ``!``), and semicolon-separated multi-statement assignments.
"""
from __future__ import annotations

import ast
import copy
import itertools
from functools import lru_cache
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from wqb_harness.core.config import DEFAULT_DATA_DIR
from wqb_harness.core.models import SyntaxCheckResult

ALIAS_MAP: dict[str, str] = {
    "ts_moving_average": "ts_mean",
    "ts_avg": "ts_mean",
    "moving_average": "ts_mean",
    "decay_linear": "ts_decay_linear",
    "ts_decay_exponential": "ts_decay_exp_window",
    "ts_decay_exp": "ts_decay_exp_window",
    "sub": "subtract",
    "div": "divide",
    "mul": "multiply",
    "neg": "reverse",
    "std": "ts_std_dev",
    "ts_std": "ts_std_dev",
}

WINDOW_SYNONYMS: set[str] = {"d", "d1", "day", "days", "lookback", "window", "time"}
GROUP_IDENTIFIERS: set[str] = {"market", "sector", "industry", "subindustry", "country", "exchange"}
DEFAULT_VEC_OPS: list[str] = ["vec_avg", "vec_sum", "vec_stddev", "vec_max", "vec_min"]
_IGNORED_IDENTIFIERS: set[str] = {
    "true",
    "false",
    "nan",
    "none",
    "inf",
    "__wqb_ternary__",
}

# BUG: extract_identifiers used to emit the single synthetic token "compare" for
# every ast.Compare node, but "compare" is NOT a name in operators_registry.json
# (which lists less / less_equal / greater / greater_equal / equal / not_equal).
# Every expression containing a comparison - i.e. every trade_when(...) gate - was
# therefore reported as "Hallucinated/disallowed operators: compare" and rejected
# by precheck before it could ever reach the platform. One real registry name per
# ast.cmpop, so the operator whitelist sees what the platform actually accepts.
_COMPARE_OP_NAMES: dict[type, str] = {
    ast.Lt: "less",
    ast.LtE: "less_equal",
    ast.Gt: "greater",
    ast.GtE: "greater_equal",
    ast.Eq: "equal",
    ast.NotEq: "not_equal",
    ast.In: "equal",
    ast.NotIn: "not_equal",
}


# ----------------------------------------------------------------------
# FastExpr <-> Python AST Preprocessor / Postprocessor
# ----------------------------------------------------------------------


def _replace_logical_outside_quotes(expr: str) -> tuple[str, bool]:
    """Convert FastExpr ``&&``, ``||``, and unary ``!`` (not ``!=``) outside string literals."""
    out: list[str] = []
    i = 0
    n = len(expr)
    in_quote: str | None = None
    used_c_logic = False

    while i < n:
        ch = expr[i]
        if in_quote:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(expr[i + 1])
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch in ("'", '"'):
            in_quote = ch
            out.append(ch)
            i += 1
            continue

        if expr[i : i + 2] == "&&":
            out.append(" and ")
            used_c_logic = True
            i += 2
            continue
        if expr[i : i + 2] == "||":
            out.append(" or ")
            used_c_logic = True
            i += 2
            continue
        if ch == "!" and (i + 1 >= n or expr[i + 1] != "="):
            out.append(" not ")
            used_c_logic = True
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out), used_c_logic


def _convert_ternary_segment(segment: str) -> str:
    """Convert top-level ``cond ? true_expr : false_expr`` inside a single expression segment."""
    depth = 0
    in_quote: str | None = None
    q_idx = -1
    c_idx = -1
    ternary_nesting = 0

    for i, ch in enumerate(segment):
        if in_quote:
            if ch == in_quote and (i == 0 or segment[i - 1] != "\\"):
                in_quote = None
            continue
        if ch in ("'", '"'):
            in_quote = ch
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif depth == 0:
            if ch == "?":
                if q_idx == -1:
                    q_idx = i
                else:
                    ternary_nesting += 1
            elif ch == ":" and q_idx != -1:
                if ternary_nesting == 0:
                    c_idx = i
                    break
                ternary_nesting -= 1

    if q_idx != -1 and c_idx != -1:
        cond = _convert_ternary_recursive(segment[:q_idx].strip())
        true_part = _convert_ternary_recursive(segment[q_idx + 1 : c_idx].strip())
        false_part = _convert_ternary_recursive(segment[c_idx + 1 :].strip())
        return f"__wqb_ternary__({cond}, {true_part}, {false_part})"

    return _convert_ternary_inside_parens(segment)


def _convert_ternary_inside_parens(segment: str) -> str:
    """Recursively transform ternaries nested inside parentheses/brackets/braces."""
    out: list[str] = []
    i = 0
    n = len(segment)
    in_quote: str | None = None

    while i < n:
        ch = segment[i]
        if in_quote:
            out.append(ch)
            if ch == in_quote and (i == 0 or segment[i - 1] != "\\"):
                in_quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            in_quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "(":
            # Find matching ')'
            depth = 1
            j = i + 1
            sub_quote: str | None = None
            while j < n and depth > 0:
                c = segment[j]
                if sub_quote:
                    if c == sub_quote and segment[j - 1] != "\\":
                        sub_quote = None
                elif c in ("'", '"'):
                    sub_quote = c
                elif c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
                j += 1
            if depth == 0:
                inner = segment[i + 1 : j - 1]
                # Split top-level comma arguments and transform each
                parts = _split_top_level(inner, ",")
                transformed_parts = [_convert_ternary_recursive(p) for p in parts]
                out.append("(" + ", ".join(transformed_parts) + ")")
                i = j
                continue
        out.append(ch)
        i += 1

    return "".join(out)


def _split_top_level(text: str, sep: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    in_quote: str | None = None
    for i, ch in enumerate(text):
        if in_quote:
            buf.append(ch)
            if ch == in_quote and (i == 0 or text[i - 1] != "\\"):
                in_quote = None
            continue
        if ch in ("'", '"'):
            in_quote = ch
            buf.append(ch)
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if ch == sep and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def _convert_ternary_recursive(segment: str) -> str:
    stripped = segment.strip()
    if "?" not in stripped:
        return stripped
    # Preserve assignment LHS if present (e.g. "x = a > 0 ? b : c")
    assign_match = re.match(r"^([a-zA-Z_][a-zA-Z0-9_]*\s*=\s*)(.+)$", stripped, flags=re.DOTALL)
    if assign_match and not stripped.startswith(("==", "!=", "<=", ">=")):
        lhs, rhs = assign_match.group(1), assign_match.group(2)
        if not rhs.startswith("="):
            return lhs + _convert_ternary_segment(rhs)
    return _convert_ternary_segment(stripped)


def _fastexpr_to_python(expr: str) -> tuple[str, bool]:
    """Translate FastExpr constructs into Python-parseable syntax."""
    replaced, used_c_logic = _replace_logical_outside_quotes(expr.strip())
    if "?" not in replaced:
        return replaced, used_c_logic
    statements = _split_top_level(replaced, ";")
    converted = [_convert_ternary_recursive(s) for s in statements if s.strip()]
    return "; ".join(converted), used_c_logic


def _unparse_fastexpr_node(node: ast.AST, *, restore_c_logic: bool = False) -> str:
    """Unparse an AST node back into clean FastExpr string."""
    if isinstance(node, ast.Module):
        rendered = [_unparse_fastexpr_node(stmt, restore_c_logic=restore_c_logic) for stmt in node.body]
        return "; ".join(rendered)
    if isinstance(node, ast.Expr):
        return _unparse_fastexpr_node(node.value, restore_c_logic=restore_c_logic)
    if isinstance(node, ast.Assign):
        targets = " = ".join(_unparse_fastexpr_node(t, restore_c_logic=restore_c_logic) for t in node.targets)
        val = _unparse_fastexpr_node(node.value, restore_c_logic=restore_c_logic)
        return f"{targets} = {val}"

    # Render helper __wqb_ternary__(cond, t, f) back to (cond ? t : f)
    raw = _render_ast_with_ternary(node, restore_c_logic=restore_c_logic)
    return raw


def _render_ast_with_ternary(node: ast.AST, *, restore_c_logic: bool = False) -> str:
    """Custom recursive serializer handling __wqb_ternary__ and optional C-style logic."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "__wqb_ternary__":
        if len(node.args) == 3:
            c = _render_ast_with_ternary(node.args[0], restore_c_logic=restore_c_logic)
            t = _render_ast_with_ternary(node.args[1], restore_c_logic=restore_c_logic)
            f = _render_ast_with_ternary(node.args[2], restore_c_logic=restore_c_logic)
            return f"({c} ? {t} : {f})"

    if isinstance(node, ast.BoolOp) and restore_c_logic:
        op_str = " && " if isinstance(node.op, ast.And) else " || "
        return op_str.join(_render_ast_with_ternary(v, restore_c_logic=restore_c_logic) for v in node.values)

    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not) and restore_c_logic:
        return f"!{_render_ast_with_ternary(node.operand, restore_c_logic=restore_c_logic)}"

    if isinstance(node, ast.Call):
        func_str = _render_ast_with_ternary(node.func, restore_c_logic=restore_c_logic)
        args_str = [_render_ast_with_ternary(a, restore_c_logic=restore_c_logic) for a in node.args]
        kw_str = [
            f"{kw.arg}={_render_ast_with_ternary(kw.value, restore_c_logic=restore_c_logic)}"
            for kw in node.keywords
            if kw.arg is not None
        ]
        return f"{func_str}({', '.join(args_str + kw_str)})"

    if isinstance(node, ast.BinOp):
        # Defer to ast.unparse when no nested ternary/C-logic exists inside
        has_special = any(
            (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id == "__wqb_ternary__")
            or (restore_c_logic and isinstance(sub, (ast.BoolOp, ast.Not)))
            for sub in ast.walk(node)
        )
        if not has_special:
            return ast.unparse(node)
        op_map = {
            ast.Add: "+",
            ast.Sub: "-",
            ast.Mult: "*",
            ast.Div: "/",
            ast.Mod: "%",
            ast.Pow: "**",
        }
        op_sym = op_map.get(type(node.op), "+")
        left = _render_ast_with_ternary(node.left, restore_c_logic=restore_c_logic)
        right = _render_ast_with_ternary(node.right, restore_c_logic=restore_c_logic)
        return f"{left} {op_sym} {right}"

    return ast.unparse(node)


# ----------------------------------------------------------------------
# AST Repair Transformer
# ----------------------------------------------------------------------


class _FastExprRepairTransformer(ast.NodeTransformer):
    """AST transformer applying alias mapping, keyword/positional fixes, and group quote stripping."""

    def __init__(self) -> None:
        self.repairs: list[str] = []

    def visit_Call(self, node: ast.Call) -> ast.AST:
        # First repair children bottom-up
        node = self.generic_visit(node)
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            return node

        orig_name = node.func.id
        if orig_name in ALIAS_MAP:
            mapped = ALIAS_MAP[orig_name]
            node.func.id = mapped
            self.repairs.append(f"alias:{orig_name}->{mapped}")

        fn = node.func.id

        # Normalize ts_* (and jump_decay/kth_element) window keyword synonyms to positional
        if fn.startswith("ts_") or fn in {"jump_decay", "kth_element"}:
            new_keywords: list[ast.keyword] = []
            for kw in node.keywords:
                if kw.arg in WINDOW_SYNONYMS:
                    # Insert window as positional arg (position 1 for unary ts_*, else append)
                    node.args.append(kw.value)
                    self.repairs.append(f"window_kw:{fn}:{kw.arg}->positional")
                else:
                    new_keywords.append(kw)
            node.keywords = new_keywords

        # Enforce mandatory keyword arguments for specific WQB operators
        if fn == "winsorize":
            self._promote_positionals_to_kws(node, [(1, "std")], fn=fn)
        elif fn == "hump":
            self._promote_positionals_to_kws(node, [(1, "hump")], fn=fn)
        elif fn == "quantile":
            # quantile(x, "cauchy", 1.0) -> quantile(x, driver='cauchy', sigma=1.0)
            self._promote_positionals_to_kws(node, [(1, "driver"), (2, "sigma")], fn=fn)
        elif fn == "kth_element":
            self._promote_positionals_to_kws(node, [(2, "k")], fn=fn)
        elif fn == "jump_decay":
            self._promote_positionals_to_kws(node, [(2, "sensitivity"), (3, "force")], fn=fn)
            existing_kws = {kw.arg for kw in node.keywords}
            if "sensitivity" not in existing_kws:
                node.keywords.append(ast.keyword(arg="sensitivity", value=ast.Constant(value=0.5)))
                self.repairs.append("default_kw:jump_decay:sensitivity=0.5")
            if "force" not in existing_kws:
                node.keywords.append(ast.keyword(arg="force", value=ast.Constant(value=0.1)))
                self.repairs.append("default_kw:jump_decay:force=0.1")

        # Group operator quote stripping: group_neutralize(x, "subindustry") -> group_neutralize(x, subindustry)
        if fn.startswith("group_"):
            for idx, arg in enumerate(node.args):
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    lowered = arg.value.strip().lower()
                    if lowered in GROUP_IDENTIFIERS:
                        node.args[idx] = ast.Name(id=lowered, ctx=ast.Load())
                        self.repairs.append(f"strip_group_quote:{fn}:{arg.value}->{lowered}")
            for kw in node.keywords:
                if isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    lowered = kw.value.value.strip().lower()
                    if lowered in GROUP_IDENTIFIERS:
                        kw.value = ast.Name(id=lowered, ctx=ast.Load())
                        self.repairs.append(f"strip_group_quote:{fn}:{kw.value.id}")

        return node

    def _promote_positionals_to_kws(
        self,
        node: ast.Call,
        specs: list[tuple[int, str]],
        *,
        fn: str,
    ) -> None:
        existing_kws = {kw.arg for kw in node.keywords}
        promoted: list[ast.keyword] = []
        indices_to_remove: set[int] = set()
        for pos_index, kw_name in sorted(specs, key=lambda item: item[0]):
            if pos_index < len(node.args):
                indices_to_remove.add(pos_index)
                if kw_name not in existing_kws:
                    promoted.append(ast.keyword(arg=kw_name, value=node.args[pos_index]))
                    existing_kws.add(kw_name)
                    self.repairs.append(f"pos_to_kw:{fn}:{kw_name}")
        if indices_to_remove:
            node.args = [arg for idx, arg in enumerate(node.args) if idx not in indices_to_remove]
            node.keywords = promoted + node.keywords


# ----------------------------------------------------------------------
# Public Functions (§4.3)
# ----------------------------------------------------------------------


@lru_cache(maxsize=4096)
def _parse_fastexpr_cached(expr: str) -> tuple[str, bool]:
    py_expr, used_c_logic = _fastexpr_to_python(expr)
    return py_expr, used_c_logic


def _parse_fastexpr(expr: str) -> tuple[ast.Module, bool]:
    """Parse FastExpr into an AST.

    The text -> python rewrite is memoised (pure function of the string), because a
    single gate pass parses the same expression several times: once for the operator
    count, once for the skeleton, once for the field list. The returned tree is a
    fresh object every call, so callers may still mutate/rewrite it freely.
    """
    py_expr, used_c_logic = _parse_fastexpr_cached(str(expr))
    tree = ast.parse(py_expr, mode="exec")
    return tree, used_c_logic


def extract_identifiers(expr: str) -> tuple[set[str], set[str]]:
    """Return ``(used_operators, used_fields)`` from a FastExpr expression.

    Excludes locally assigned variables in multi-statement expressions and built-in
    group identifiers (``market``, ``sector``, ``industry``, ``subindustry``, ``country``, ``exchange``).
    """
    tree, _ = _parse_fastexpr(expr)
    used_operators: set[str] = set()
    assigned_vars: set[str] = set()
    loaded_names: set[str] = set()

    # P1-5: infix arithmetic is an OPERATOR too. An expression written as
    # "a + b" used to contribute zero operators, so operator-crowding / diversity
    # counts under-reported infix expressions and the batch looked more diverse
    # than it was. Mapped onto the canonical FastExpr operator names.
    _INFIX_OP_NAMES = {
        ast.Add: "add", ast.Sub: "subtract",
        ast.Mult: "multiply", ast.Div: "divide",
        ast.Pow: "signed_power", ast.Mod: "modulo",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id != "__wqb_ternary__":
                used_operators.add(node.func.id)
        elif isinstance(node, ast.BinOp) and type(node.op) in _INFIX_OP_NAMES:
            used_operators.add(_INFIX_OP_NAMES[type(node.op)])
        elif isinstance(node, ast.Compare):
            # BUG: this used to emit the single synthetic token "compare", which is
            # NOT a name in operators_registry.json. Every expression containing a
            # comparison - i.e. every trade_when(...) gate - was therefore reported
            # as "Hallucinated/disallowed operators: compare" and rejected by
            # precheck before it could ever reach the platform. The registry has one
            # operator per comparison form; map each ast.cmpop onto the real name.
            for op in node.ops:
                _cmp = _COMPARE_OP_NAMES.get(type(op))
                if _cmp:
                    used_operators.add(_cmp)
                else:  # pragma: no cover - future Python cmpop
                    used_operators.add("equal")
        elif isinstance(node, ast.IfExp):
            used_operators.add("if_else")
        elif isinstance(node, ast.BoolOp):
            used_operators.add("and" if isinstance(node.op, ast.And) else "or")
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            used_operators.add("not")
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assigned_vars.add(target.id)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            loaded_names.add(node.id)

    used_fields = {
        name
        for name in (loaded_names - used_operators - assigned_vars)
        if name.lower() not in GROUP_IDENTIFIERS and name.lower() not in _IGNORED_IDENTIFIERS
    }
    return used_operators, used_fields


def repair_expression(expr: str) -> tuple[str, list[str]]:
    """Repair common FastExpr syntax issues using AST transformations.

    Returns:
        ``(repaired_expression, list_of_applied_repairs)``
    """
    tree, used_c_logic = _parse_fastexpr(expr)
    transformer = _FastExprRepairTransformer()
    repaired_tree = transformer.visit(tree)
    ast.fix_missing_locations(repaired_tree)
    repaired_str = _unparse_fastexpr_node(repaired_tree, restore_c_logic=used_c_logic)
    repairs = list(transformer.repairs)
    # Dynamic decay-alias fallback: a registry that lacks ts_decay_exp_window.
    # P2-4: the downgrade must also DROP the ``factor`` argument - ts_decay_linear
    # has no such parameter, so the old string swap produced an expression the
    # platform rejects ("unknown parameter factor"). Done on the AST, not on text.
    if "ts_decay_exp_window" in repaired_str:
        from wqb_harness.core.config import DEFAULT_DATA_DIR

        whitelist = load_operator_whitelist(DEFAULT_DATA_DIR / "operators_registry.json")
        if whitelist and "ts_decay_exp_window" not in whitelist and "ts_decay_linear" in whitelist:
            repaired_str = _downgrade_decay_exp_to_linear(repaired_str)
            repairs.append("alias:ts_decay_exp_window->ts_decay_linear(registry fallback)")
    return repaired_str, repairs


def _downgrade_decay_exp_to_linear(expr: str) -> str:
    """Rewrite ts_decay_exp_window(x, d[, factor=c]) -> ts_decay_linear(x, d)."""
    try:
        tree, _ = _parse_fastexpr(expr)
    except Exception:  # noqa: BLE001 - unparsable: fall back to a bare rename
        return str(expr).replace("ts_decay_exp_window", "ts_decay_linear")

    class _DecayDowngrade(ast.NodeTransformer):
        def visit_Call(self, node: ast.Call):  # noqa: N802 - ast protocol
            self.generic_visit(node)
            if isinstance(node.func, ast.Name) and node.func.id == "ts_decay_exp_window":
                node.func = ast.Name(id="ts_decay_linear", ctx=ast.Load())
                # Keep the signal and ONE window argument only.
                node.args = list(node.args[:2])
                node.keywords = [
                    kw for kw in node.keywords
                    if kw.arg in {"d", "window", "days", "n"}
                ][:1]
            return node

    try:
        new_tree = _DecayDowngrade().visit(tree)
        ast.fix_missing_locations(new_tree)
        return _unparse_fastexpr_node(new_tree, restore_c_logic=False)
    except Exception:  # noqa: BLE001
        return str(expr).replace("ts_decay_exp_window", "ts_decay_linear")


def load_operator_whitelist(registry_path: str | Path) -> set[str]:
    """Load official operator names from ``data/operators_registry.json``."""
    path = Path(registry_path)
    if not path.is_file():
        return set()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("operators") or raw.get("results") or []
    names: set[str] = set()
    for item in raw:
        if isinstance(item, dict) and item.get("name"):
            scope = str(item.get("scope") or "REGULAR").upper()
            if "REGULAR" in scope or scope in {"ALL", "", "NAN"}:
                names.add(str(item["name"]))
        elif isinstance(item, str):
            names.add(item)
    return names


@dataclass
class OperatorSignature:
    """Parsed call signature derived directly from official WQB `/operators` `definition`."""

    name: str
    min_args: int = 0
    max_args: int | None = None
    variadic: bool = False
    param_names: list[str] = field(default_factory=list)
    optional_keywords: set[str] = field(default_factory=set)
    temporal_indices: tuple[int, ...] = ()
    temporal_keywords: set[str] = field(default_factory=set)
    scope: str = "REGULAR"


_TEMPORAL_PARAM_NAMES: set[str] = {"d", "lookback", "days", "window"}


def parse_operator_definition(item: dict[str, Any]) -> OperatorSignature | None:
    """Dynamically parse an official WQB operator record into an ``OperatorSignature``."""
    name = str(item.get("name") or "").strip()
    if not name:
        return None
    raw_def = item.get("definition")
    if not isinstance(raw_def, str) or not raw_def.strip():
        return None

    scope = str(item.get("scope") or "REGULAR").strip().upper()
    # Normalize smart quotes and multiline `or` alternatives (e.g. `bucket(...) or bucket(...)`)
    cleaned_def = raw_def.replace("“", '"').replace("”", '"').replace("’", "'")
    variants = [v.strip() for v in re.split(r"\bor\b", cleaned_def) if v.strip()]

    call_variants: list[str] = []
    pattern = re.compile(rf"\b{re.escape(name)}\s*\(", flags=re.IGNORECASE)
    for variant in variants:
        for m in pattern.finditer(variant):
            start_paren = m.end() - 1
            depth = 0
            in_q: str | None = None
            for idx in range(start_paren, len(variant)):
                ch = variant[idx]
                if in_q:
                    if ch == in_q and variant[idx - 1] != "\\":
                        in_q = None
                    continue
                if ch in ("'", '"'):
                    in_q = ch
                    continue
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        call_variants.append(variant[start_paren + 1 : idx])
                        break

    if not call_variants:
        # Pure infix definition like `input1 < input2` -> binary operator callable with 2 args
        inputs = re.findall(r"\binput\s*\d+\b", cleaned_def, flags=re.IGNORECASE)
        if len(inputs) >= 2:
            return OperatorSignature(
                name=name,
                min_args=2,
                max_args=2,
                param_names=["input1", "input2"],
                scope=scope,
            )
        return None

    min_required_list: list[int] = []
    max_total_list: list[int | None] = []
    variadic_any = False
    merged_param_names: list[str] = []
    merged_optional_kws: set[str] = set()
    temporal_pos: set[int] = set()
    temporal_kws: set[str] = set()

    for arg_str in call_variants:
        tokens = [t.strip() for t in _split_top_level(arg_str, ",") if t.strip()]
        req_count = 0
        total_count = 0
        is_var = False
        for pos_idx, tok in enumerate(tokens):
            if ".." in tok:
                is_var = True
                # e.g. `y ..` still counts `y` as a required positional argument before `..`
                prefix = tok.replace(".", "").strip()
                if prefix and "=" not in prefix:
                    req_count += 1
                    total_count += 1
                    pname = re.sub(r"\s+", "", prefix)
                    if pname not in merged_param_names:
                        merged_param_names.append(pname)
                continue

            if "=" in tok:
                lhs = tok.split("=", 1)[0].strip()
                pname = re.sub(r"\s+", "", lhs)
                merged_optional_kws.add(pname)
                if pname not in merged_param_names:
                    merged_param_names.append(pname)
                total_count += 1
                if pname.lower() in _TEMPORAL_PARAM_NAMES or "d" == tok.split("=", 1)[1].strip().lower():
                    temporal_pos.add(pos_idx)
                    temporal_kws.add(pname)
            else:
                # Required positional parameter (handle `input 3`, `rank(x)`, `1`)
                req_count += 1
                total_count += 1
                pname = re.sub(r"\s+", "", tok)
                if "(" in pname:
                    pname = f"arg{pos_idx}"
                if pname not in merged_param_names:
                    merged_param_names.append(pname)
                if pname.lower() in _TEMPORAL_PARAM_NAMES:
                    temporal_pos.add(pos_idx)
                    temporal_kws.add(pname)

        min_required_list.append(req_count)
        max_total_list.append(None if is_var else total_count)
        variadic_any = variadic_any or is_var

    max_args_final: int | None
    if variadic_any or any(m is None for m in max_total_list):
        max_args_final = None
    else:
        max_args_final = max(m for m in max_total_list if m is not None)

    return OperatorSignature(
        name=name,
        min_args=min(min_required_list) if min_required_list else 0,
        max_args=max_args_final,
        variadic=variadic_any,
        param_names=merged_param_names,
        optional_keywords=merged_optional_kws,
        temporal_indices=tuple(sorted(temporal_pos)),
        temporal_keywords=temporal_kws,
        scope=scope,
    )


def load_operator_signatures(registry_path: str | Path | None = None) -> dict[str, OperatorSignature]:
    """Load and parse all official operator signatures from ``operators_registry.json``."""
    path = Path(registry_path) if registry_path is not None else (DEFAULT_DATA_DIR / "operators_registry.json")
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("operators") or raw.get("results") or []
    sigs: dict[str, OperatorSignature] = {}
    for item in raw:
        if isinstance(item, dict):
            parsed = parse_operator_definition(item)
            if parsed is not None:
                sigs[parsed.name] = parsed
    return sigs


def validate_ast_against_signatures(
    tree: ast.AST,
    signatures: dict[str, OperatorSignature],
) -> list[str]:
    """Validate AST function calls against official WQB operator arity, scope, and keyword names."""
    if not signatures:
        return []
    errors: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        fn = node.func.id
        if fn == "__wqb_ternary__" or fn not in signatures:
            continue
        sig = signatures[fn]
        if sig.scope and "REGULAR" not in sig.scope and sig.scope not in {"ALL", "NAN"}:
            errors.append(f"INACCESSIBLE_OPERATOR: Operator '{fn}' has scope '{sig.scope}' (not allowed in REGULAR FastExpr)")
            continue

        pos_count = len(node.args)
        kw_names = [kw.arg for kw in node.keywords if kw.arg is not None]
        total_passed = pos_count + len(kw_names)

        # Required parameters can be satisfied positionally or by named keyword (e.g. ts_backfill(x, 60))
        if total_passed < sig.min_args:
            errors.append(
                f"Operator '{fn}' requires at least {sig.min_args} argument(s), got {total_passed}"
            )
        if not sig.variadic and sig.max_args is not None and total_passed > sig.max_args:
            errors.append(
                f"Operator '{fn}' accepts at most {sig.max_args} argument(s), got {total_passed}"
            )

        allowed_kw_names = set(sig.param_names) | sig.optional_keywords
        if allowed_kw_names:
            bad_kws = [k for k in kw_names if k not in allowed_kw_names]
            if bad_kws:
                errors.append(
                    f"Operator '{fn}' received invalid keyword argument(s) {bad_kws}; "
                    f"allowed: {sorted(allowed_kw_names)}"
                )
    return errors


def estimate_operator_count(expr: str) -> int:
    """Estimate WQB platform `operatorCount` using the canonical distinct-operator rule.

    - Each distinct function call counts once (ternary `?:` counts as `if_else`).
    - Direct arithmetic/comparison/boolean operators count once per distinct operator type,
      avoiding double-counting when functional equivalents (`add`, `subtract`, `multiply`, `divide`)
      already appear.
    """
    tree, _ = _parse_fastexpr(expr)
    ops: set[str] = set()
    bin_map = {
        ast.Add: "add",
        ast.Sub: "subtract",
        ast.Mult: "multiply",
        ast.Div: "divide",
    }
    cmp_map = {
        ast.Gt: "greater",
        ast.GtE: "greater_equal",
        ast.Lt: "less",
        ast.LtE: "less_equal",
        ast.Eq: "equal",
        ast.NotEq: "not_equal",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            ops.add("if_else" if node.func.id == "__wqb_ternary__" else node.func.id)
        elif isinstance(node, ast.BinOp) and type(node.op) in bin_map:
            ops.add(bin_map[type(node.op)])
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            # Ignore negative numeric literals like `-1`, count `-field` as `reverse`
            if not isinstance(node.operand, ast.Constant):
                ops.add("reverse")
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            ops.add("not")
        elif isinstance(node, ast.BoolOp):
            ops.add("and" if isinstance(node.op, ast.And) else "or")
        elif isinstance(node, ast.Compare):
            for cmp_op in node.ops:
                if type(cmp_op) in cmp_map:
                    ops.add(cmp_map[type(cmp_op)])
    return len(ops)


def count_total_operators(expr: str) -> int:
    """Count total operator occurrences in a FastExpr expression (not deduplicated).

    Used to enforce the hard WQB platform/submission ceiling (<= 20 total operators).
    """
    tree, _ = _parse_fastexpr(expr)
    total = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            total += 1
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            total += 1
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            if not isinstance(node.operand, ast.Constant):
                total += 1
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            total += 1
        elif isinstance(node, ast.BoolOp):
            total += max(1, len(node.values) - 1)
        elif isinstance(node, ast.Compare):
            total += len(node.ops)
    return total


def extract_temporal_windows(
    expr: str,
    *,
    operators_registry_path: str | Path | None = None,
) -> list[int]:
    """Extract temporal lookback windows (`d` / `lookback`) without misclassifying scalar constants."""
    try:
        repaired, _ = repair_expression(expr)
        tree, _ = _parse_fastexpr(repaired)
    except SyntaxError:
        return []

    sigs = load_operator_signatures(operators_registry_path)
    windows: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        fn = node.func.id
        sig = sigs.get(fn)
        if sig is not None:
            for idx in sig.temporal_indices:
                if idx < len(node.args) and isinstance(node.args[idx], ast.Constant):
                    val = node.args[idx].value
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        windows.append(int(val))
            for kw in node.keywords:
                if kw.arg in sig.temporal_keywords and isinstance(kw.value, ast.Constant):
                    val = kw.value.value
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        windows.append(int(val))
        elif fn.startswith("ts_"):
            # Fallback when registry is absent: last positional int arg on ts_* calls
            if len(node.args) >= 2 and isinstance(node.args[-1], ast.Constant):
                val = node.args[-1].value
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    windows.append(int(val))
    return sorted(set(windows))


def repair_and_validate(
    expr: str,
    *,
    allowed_operators: Iterable[str] | None = None,
    allowed_fields: Iterable[str] | None = None,
    operators_registry_path: str | Path | None = None,
    validate_signatures: bool = True,
    max_operator_count: int | None = None,
) -> SyntaxCheckResult:
    """Repair a FastExpr expression and validate operators, official signatures, & fields."""
    try:
        repaired, repairs = repair_expression(expr)
        used_ops, used_fields = extract_identifiers(repaired)
        repaired_tree, _ = _parse_fastexpr(repaired)
        op_count = estimate_operator_count(repaired)
        windows = extract_temporal_windows(repaired, operators_registry_path=operators_registry_path)
    except SyntaxError as exc:
        return SyntaxCheckResult(
            valid=False,
            original_expression=expr,
            repaired_expression=expr,
            errors=[f"SyntaxError: {exc.msg} (offset {exc.offset})"],
        )

    op_whitelist: set[str] | None = None
    if allowed_operators is not None:
        op_whitelist = set(allowed_operators)
    elif operators_registry_path is not None:
        loaded = load_operator_whitelist(operators_registry_path)
        if loaded:
            op_whitelist = loaded

    field_whitelist: set[str] | None = set(allowed_fields) if allowed_fields is not None else None

    errors: list[str] = []
    if op_whitelist is not None:
        unknown_ops = sorted(used_ops - op_whitelist)
        if unknown_ops:
            errors.append(f"Hallucinated/disallowed operators: {', '.join(unknown_ops)}")

    if validate_signatures:
        sigs = load_operator_signatures(operators_registry_path)
        errors.extend(validate_ast_against_signatures(repaired_tree, sigs))

    if max_operator_count is not None and op_count > int(max_operator_count):
        errors.append(f"Operator count {op_count} exceeds ceiling {int(max_operator_count)}")

    if field_whitelist is not None:
        unknown_fields = sorted(used_fields - field_whitelist)
        if unknown_fields:
            errors.append(f"Hallucinated/disallowed fields: {', '.join(unknown_fields)}")

    return SyntaxCheckResult(
        valid=len(errors) == 0,
        original_expression=expr,
        repaired_expression=repaired,
        used_operators=used_ops,
        used_fields=used_fields,
        repairs=repairs,
        errors=errors,
        operator_count=op_count,
        temporal_windows=windows,
    )


def expand_vector_fields(
    expr: str,
    vector_fields: set[str],
    vec_ops: list[str] | None = None,
    *,
    cartesian: bool = False,
) -> list[str]:
    """Expand bare VECTOR fields whose direct AST parent is not a ``vec_*`` call.

    Args:
        expr: FastExpr expression string.
        vector_fields: Set of field IDs whose WQB type is ``VECTOR``.
        vec_ops: List of vector aggregation operators (e.g., ``["vec_avg", "vec_sum"]``).
        cartesian: If False (default), applies the same ``vec_*`` operator consistently across
            all bare vector fields in a variant; if True, generates the cartesian product across
            distinct bare vector fields.
    """
    if not vector_fields:
        return [expr]

    ops = list(vec_ops) if vec_ops else list(DEFAULT_VEC_OPS)
    tree, used_c_logic = _parse_fastexpr(expr)

    # Build parent map to detect whether a vector field is already directly inside vec_*()
    parent_map: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parent_map[child] = parent

    bare_vector_names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in vector_fields:
            parent = parent_map.get(node)
            is_wrapped = (
                isinstance(parent, ast.Call)
                and isinstance(parent.func, ast.Name)
                and parent.func.id.startswith("vec_")
            )
            if not is_wrapped and node.id not in bare_vector_names:
                bare_vector_names.append(node.id)

    if not bare_vector_names:
        return [expr]

    class _VectorWrapper(ast.NodeTransformer):
        def __init__(self, op_by_field: dict[str, str]) -> None:
            self.op_by_field = op_by_field
            self._parent_stack: list[ast.AST] = []

        def visit(self, node: ast.AST) -> ast.AST:
            self._parent_stack.append(node)
            try:
                return super().visit(node)
            finally:
                self._parent_stack.pop()

        def visit_Name(self, node: ast.Name) -> ast.AST:
            if isinstance(node.ctx, ast.Load) and node.id in self.op_by_field:
                parent = self._parent_stack[-2] if len(self._parent_stack) >= 2 else None
                already_vec = (
                    isinstance(parent, ast.Call)
                    and isinstance(parent.func, ast.Name)
                    and parent.func.id.startswith("vec_")
                )
                if not already_vec:
                    vec_op = self.op_by_field[node.id]
                    return ast.Call(
                        func=ast.Name(id=vec_op, ctx=ast.Load()),
                        args=[ast.Name(id=node.id, ctx=ast.Load())],
                        keywords=[],
                    )
            return node

    if cartesian and len(bare_vector_names) > 1:
        mappings = [dict(zip(bare_vector_names, combo)) for combo in itertools.product(ops, repeat=len(bare_vector_names))]
    else:
        mappings = [{fname: op for fname in bare_vector_names} for op in ops]

    expanded: list[str] = []
    for mapping in mappings:
        cloned = copy.deepcopy(tree)
        wrapped = _VectorWrapper(mapping).visit(cloned)
        ast.fix_missing_locations(wrapped)
        expanded.append(_unparse_fastexpr_node(wrapped, restore_c_logic=used_c_logic))
    return expanded


def check_same_axis_neutralization(expr: str, settings_neutralization: str) -> bool:
    """Return True if ``expr`` contains ``group_neutralize(..., <grp>)`` matching ``settings_neutralization``.

    Prevents double neutralization along the same grouping axis (which destroys signal).
    """
    target_axis = settings_neutralization.strip().upper()
    if not target_axis or target_axis == "NONE":
        return False

    try:
        tree, _ = _parse_fastexpr(expr)
    except SyntaxError:
        return False

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "group_neutralize":
            group_arg: ast.AST | None = None
            if len(node.args) >= 2:
                group_arg = node.args[1]
            else:
                for kw in node.keywords:
                    if kw.arg in {"group", "g"}:
                        group_arg = kw.value
                        break
            if isinstance(group_arg, ast.Name) and group_arg.id.strip().upper() == target_axis:
                return True
            if (
                isinstance(group_arg, ast.Constant)
                and isinstance(group_arg.value, str)
                and group_arg.value.strip().upper() == target_axis
            ):
                return True
    return False
