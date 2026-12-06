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

import ast
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.storage import StorageManager

logger = logging.getLogger("wqb_harness.expression_gate")

# Built-in platform GROUP fields (not stored in datafields_cache). Using one as a
# numeric/time-series input is a classic late-rejection: "Grouping data used outside
# of group operator". Group fields are legal only as a group argument or in densify().
_BUILTIN_GROUP_FIELDS = {
    "market", "sector", "industry", "subindustry", "country",
    "exchange", "currency", "region",
}
_GROUP_ARG_OPS = (
    "densify", "group_rank", "group_zscore", "group_neutralize", "group_mean",
    "group_backfill", "group_extra", "group_stddev", "group_scale",
    "group_cartesian_product", "group_max", "group_min", "group_sum",
    "group_count", "group_median", "group_percentage", "group_vector_proj",
    "bucket",
)

# Weapons constituting a "first layer"; wrapping one over another is the
# "stacked weapon" anti-pattern the KB warns against (winsorize(quantile(...))) .
_WEAPON_OPS = ("winsorize", "quantile", "trade_when", "hump", "reverse")

# KB 44174743998999 / 26054361848343: bucket / densify / group_cartesian_product
# and the six bare grouping ids are REAL Group-typed values. group_rank /
# group_zscore / group_neutralize return Matrix and must stay legal everywhere.
GROUP_CONSTRUCTORS = frozenset({"bucket", "densify", "group_cartesian_product"})
GROUP_BARE_IDS = frozenset({
    "market", "sector", "industry", "subindustry", "country", "exchange",
})
_MATRIX_ARITH_OPS = frozenset({
    "add", "subtract", "multiply", "divide", "power", "signed_power",
})
_MATRIX_NUMERIC_OPS = frozenset({
    "rank", "zscore", "normalize", "scale", "winsorize", "quantile",
})

# A vec_* op maps VECTOR -> MATRIX. Its arguments must stay in vector space:
# only these element-wise scalar functions are allowed to pass the vec context
# through (e.g. vec_avg(abs(v))). Any other call resets it to False.
_VECTOR_ELEMENTWISE_OPS = frozenset({"abs", "log", "sqrt", "sign"})
_EVENT_EXPR_OPS = frozenset({
    "is_nan", "is_invalid", "is_nil",
})
# Matrix-producing / Matrix-only ops that must never appear INSIDE a vec_* call.
# ts_backfill(vec_max(field), d) is the correct order; vec_max(ts_...) is not.
_NON_VECTOR_IN_VEC_OPS = frozenset({
    "rank", "group_rank", "zscore", "group_zscore", "winsorize", "scale",
    "quantile", "trade_when", "normalize", "reverse", "hump",
}) | _EVENT_EXPR_OPS


@dataclass
class GateConfig:
    max_group_backfill: int = 2
    max_expression_chars: int = 400
    max_total_operators: int = 24
    max_distinct_operators: int = 16
    forbid_stacked_weapons: bool = True
    forbid_bare_vector: bool = True
    validate_ast: bool = True
    validate_fields: bool = True
    use_fastplus: bool = True
    # RISK-10: ``py-fastplus`` ships dated operator signatures; a locally lagging
    # version must never hard-block an expression the platform already accepts.
    fastplus_strict: bool = False
    slot_type: str | None = None
    operators_registry_path: Path = DEFAULT_DATA_DIR / "operators_registry.json"


@dataclass
class GateResult:
    ok: bool
    expression: str
    errors: list[str] = field(default_factory=list)
    used_fields: set[str] = field(default_factory=set)
    used_operators: set[str] = field(default_factory=set)
    repaired_expression: str = ""
    warnings: list[str] = field(default_factory=list)


def gate_config_from_cfg(cfg: dict[str, Any] | None = None) -> GateConfig:
    full = cfg if cfg is not None else load_settings()
    raw = (full.get("expression_gate", {}) or {})
    return GateConfig(
        max_group_backfill=int(raw.get("max_group_backfill", 2)),
        max_expression_chars=int(raw.get("max_expression_chars", 400)),
        max_total_operators=int(raw.get("max_total_operators", 24)),
        max_distinct_operators=int(raw.get("max_distinct_operators", 16)),
        forbid_stacked_weapons=bool(raw.get("forbid_stacked_weapons", True)),
        forbid_bare_vector=bool(raw.get("forbid_bare_vector", True)),
        validate_ast=bool(raw.get("validate_ast", True)),
        validate_fields=bool(raw.get("validate_fields", True)),
        use_fastplus=bool(raw.get("use_fastplus", True)),
        fastplus_strict=bool(raw.get("fastplus_strict", False)),
    )


def _fastplus_precheck(expr: str) -> tuple[list[str], dict[str, list[str]]]:
    """Optional Rust-backed FastExpression pre-check (py-fastplus).

    Returns (errors, fields_by_type). Any import/parse problem is advisory only:
    the existing AST + operator-contract gate below remains authoritative.
    """
    errors: list[str] = []
    fields: dict[str, list[str]] = {}
    try:
        import fastplus  # type: ignore
    except Exception:
        return errors, fields
    try:
        alpha = fastplus.parse(expr)
    except Exception as exc:
        msg = [ln.strip() for ln in str(exc).strip().splitlines() if ln.strip()]
        detail = next((ln[2:].strip() for ln in reversed(msg) if ln.startswith("= ")), "")
        if not detail and msg:
            detail = msg[-1]
        # Rust parser localizes diagnostics via the OS locale; keep logs ASCII-clean.
        detail = detail.encode("ascii", "replace").decode("ascii")
        errors.append("fastplus: " + (detail[:300] or type(exc).__name__))
        return errors, fields
    try:
        raw = getattr(alpha, "fields", {}) or {}
        for k in ("matrix", "vector", "group"):
            fields[k] = [str(x) for x in (raw.get(k) or [])]
    except Exception:
        pass
    return errors, fields


def _route_fastplus(
    gc: GateConfig,
    fp_errors: list[str],
    errors: list[str],
    warnings: list[str],
) -> None:
    """Route py-fastplus diagnostics to errors or warnings (RISK-10).

    The Rust parser lags behind the platform when WQB adds operators/overloads, so by
    default a fastplus parse failure is only ADVISORY: the AST + operator-contract
    gate stays authoritative. Set ``expression_gate.fastplus_strict: true`` to keep
    the old hard-blocking behaviour.
    """
    if not fp_errors:
        return
    if gc.fastplus_strict:
        errors.extend(fp_errors)
        return
    for msg in fp_errors:
        advisory = f"advisory: {msg}"
        warnings.append(advisory)
        logger.warning("[expression_gate] %s", advisory)


def count_group_backfill(expr: str) -> int:
    return len(re.findall(r"\bgroup_backfill\s*\(", expr or "", flags=re.IGNORECASE))


def _count_weapon_layers(expr: str) -> int:
    """True AST weapon nesting depth (P1-1).

    The old implementation counted DISTINCT paren depths of weapon calls, so two
    SIBLING weapons (``add(winsorize(a), rank(winsorize(b)))``) produced two depths
    and were killed as "stacked", while a weapon stacked through an intermediate
    variable was invisible. Nesting is a parent/child property, so it is computed on
    the AST: a weapon whose any descendant is itself a weapon is depth 2+.

    Returns the maximum weapon nesting depth (0 = no weapon at all).
    """
    if not expr or not expr.strip():
        return 0
    try:
        from wqb_harness.core.ast_corrector import _parse_fastexpr

        tree, _ = _parse_fastexpr(expr)
    except Exception:  # noqa: BLE001 - unparsable input is handled by the AST gate
        return 0
    weapons = {op.lower() for op in _WEAPON_OPS}
    env: dict[str, int] = {}

    def _depth(node: ast.AST | None) -> int:
        if node is None:
            return 0
        if isinstance(node, ast.Name):
            return env.get(node.id, 0)
        if isinstance(node, ast.Assign):
            # ``x = quantile(f1, ...); winsorize(x)`` must count as depth 2.
            value_depth = _depth(node.value)
            for target in node.targets:
                if isinstance(target, ast.Name):
                    env[target.id] = value_depth
            return value_depth
        if isinstance(node, ast.Call):
            children = list(node.args) + [kw.value for kw in node.keywords]
            child_depth = max((_depth(c) for c in children), default=0)
            fname = ""
            if isinstance(node.func, ast.Name):
                fname = node.func.id.lower()
            elif isinstance(node.func, ast.Attribute):
                fname = node.func.attr.lower()
            return child_depth + 1 if fname in weapons else child_depth
        # Generic traversal for binary/unary/ternary/comprehension nodes.
        child_depth = 0
        for child in ast.iter_child_nodes(node):
            child_depth = max(child_depth, _depth(child))
        return child_depth

    max_depth = 0
    for stmt in ast.walk(tree):
        max_depth = max(max_depth, _depth(stmt))
    return max_depth


def _check_constant_weight_and_offset(expr: str) -> list[str]:
    """AST hard block: constant signal weights and tiny "+0.001" NaN offsets.

    Two anti-patterns the KB bans but nothing enforced:
      * ``0.5*a + 0.5*b`` / ``multiply(0.5, x)`` inside a linear combination -
        hand-picked weights fit the sample, not the effect.
      * ``x + 0.001`` - a micro constant added to rescue NaN / shift a rank.

    Legal forms are explicitly preserved: ``-1 * x`` (sign flip), operator
    PARAMETERS such as ``std=3`` / ``constant=0`` / ``factor=0.5``, ``add(a, b)``
    style equal-weight fusion, and mathematically motivated offsets like
    ``add(x, 1)`` or ``log(1 + abs(x))``.
    """
    errors: list[str] = []
    if not expr or not expr.strip():
        return errors
    try:
        from wqb_harness.core.ast_corrector import _parse_fastexpr

        tree, _ = _parse_fastexpr(expr)
    except Exception:  # noqa: BLE001 - unparsable input is rejected elsewhere
        return errors

    def _const(node: ast.AST) -> float | None:
        """Numeric literal (incl. unary +/-), never a bool or a name."""
        if isinstance(node, ast.Constant) and not isinstance(node.value, bool):
            if isinstance(node.value, (int, float)):
                return float(node.value)
            return None
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            inner = _const(node.operand)
            if inner is None:
                return None
            return -inner if isinstance(node.op, ast.USub) else inner
        return None

    def _is_linear_parent(parent: ast.AST | None) -> bool:
        if parent is None:
            return False
        if isinstance(parent, (ast.Add, ast.Sub)):
            return True
        if isinstance(parent, ast.BinOp) and isinstance(parent.op, (ast.Add, ast.Sub)):
            return True
        if isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name):
            return parent.func.id.lower() in {"add", "subtract"}
        return False

    # Build a parent map so a "*" inside an add/subtract is recognised as a weight.
    parents: dict[int, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node

    for node in ast.walk(tree):
        parent = parents.get(id(node))
        # --- constant signal weight: c * expr inside a linear combination ------
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Div)):
            if _is_linear_parent(parent):
                for side in (node.left, node.right):
                    val = _const(side)
                    if val is None:
                        continue
                    # -1 is the sign flip, 1 / 0 are identity and must survive.
                    if val in (1.0, -1.0, 0.0):
                        continue
                    if float(val).is_integer():
                        continue
                    errors.append(
                        f"constant signal weight {val:g} in a linear combination "
                        "(use add()/rank fusion instead of hand-picked weights)"
                    )
                    break
        # --- multiply(c, expr) / divide(expr, c) as a weighted term -----------
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fname = node.func.id.lower()
            if fname in {"multiply", "divide", "multiply_both"} and _is_linear_parent(parent):
                cands = list(node.args)
                for arg in cands:
                    val = _const(arg)
                    if val is None or val in (1.0, -1.0, 0.0):
                        continue
                    if float(val).is_integer():
                        continue
                    errors.append(
                        f"constant signal weight {val:g} inside {fname}() in a linear "
                        "combination (use add()/rank fusion instead)"
                    )
                    break
        # --- tiny rescue offset: x + 0.001 -------------------------------------
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            for side in (node.left, node.right):
                val = _const(side)
                if val is None or val == 0.0:
                    continue
                if 0.0 < abs(val) <= 0.05:
                    errors.append(
                        f"micro constant offset {val:g} added to a signal "
                        "(a NaN rescue offset is banned; fix the NaN source instead)"
                    )
                    break
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fname = node.func.id.lower()
            if fname in {"add", "subtract"}:
                for arg in node.args:
                    val = _const(arg)
                    if val is None or val == 0.0:
                        continue
                    if 0.0 < abs(val) <= 0.05:
                        errors.append(
                            f"micro constant offset {val:g} inside {fname}() "
                            "(a NaN rescue offset is banned; fix the NaN source instead)"
                        )
                        break
    return errors


# ----------------------------------------------------------------------
# R: anti-blend / cross-frequency static gates (shared by precheck + sim).
# Deterministic AST checks; never consult IS numbers and never guess from
# partial metadata - an UNKNOWN scope simply contributes no evidence.
# ----------------------------------------------------------------------
_ADD_SUB_NAMES = frozenset({"add", "subtract"})
_Z_FAMILY = frozenset({"zscore", "ts_zscore", "group_zscore", "normalize"})
_R_FAMILY = frozenset({"rank", "ts_rank", "group_rank", "quantile"})
_SLOW_FIELD_PREFIXES = ("fnd",)
_DAILY_FIELD_NAMES = frozenset({
    "returns", "close", "open", "high", "low", "volume", "vwap",
    "adv", "adv5", "adv10", "adv20",
})
_DAILY_FIELD_PREFIXES = ("adv", "one_day_total_return", "daily_return")
_SLOW_DESC_HINTS = ("quarter", "annual", "fiscal", "yearly", "季频", "年频")


def _call_name(node):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return str(node.func.id).lower()
    return ""


def _is_addsub(node):
    return (
        _call_name(node) in _ADD_SUB_NAMES
        or (isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)))
    )


def _addsub_operands(node):
    if isinstance(node, ast.Call):
        return [a for a in node.args if not isinstance(a, ast.keyword)]
    if isinstance(node, ast.BinOp):
        return [node.left, node.right]
    return []


def _contains_addsub(node):
    return any(_is_addsub(n) for n in ast.walk(node))


def _norm_family(node):
    """Outermost normalisation family of one side of an add/subtract node."""
    name = _call_name(node)
    if name in _Z_FAMILY:
        return "Z"
    if name in _R_FAMILY:
        return "R"
    if _is_addsub(node):
        fams = {_norm_family(op) for op in _addsub_operands(node)}
        fams.discard("")
        if len(fams) == 1:
            return fams.pop()
    return ""


def _number_literal(node):
    if isinstance(node, ast.Constant) and not isinstance(node.value, bool):
        if isinstance(node.value, (int, float)):
            return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        inner = _number_literal(node.operand)
        if inner is not None:
            return -inner if isinstance(node.op, ast.USub) else inner
    return None


def _window_of(node):
    kws = {str(k.arg).lower(): k.value for k in node.keywords if k.arg}
    for key in ("d", "lookback", "window", "days"):
        if key in kws:
            val = _number_literal(kws[key])
            if val is not None:
                return val
    if len(node.args) >= 3:
        return _number_literal(node.args[2])
    return None


def _all_call_names(tree):
    return {n for n in (_call_name(x) for x in ast.walk(tree)) if n}


def _field_names_in(node, op_names):
    return {
        n.id for n in ast.walk(node)
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
        and n.id not in op_names and n.id.lower() not in _BUILTIN_GROUP_FIELDS
    }


def _field_meta(storage, fields):
    """field_id -> (dataset_id, category, description); empty when no catalogue."""
    if storage is None or not fields:
        return {}
    try:
        names = sorted(fields)
        marks = ",".join("?" for _ in names)
        with storage._connect() as conn:
            rows = conn.execute(
                "SELECT field_id, dataset_id, category, description FROM datafields_cache "
                "WHERE field_id IN (" + marks + ")", names,
            ).fetchall()
        return {
            str(r["field_id"]): (
                str(r["dataset_id"] or ""), str(r["category"] or ""),
                str(r["description"] or ""),
            )
            for r in rows
        }
    except Exception:  # noqa: BLE001 - catalogue is an optional accelerator
        return {}


def _is_slow_field(field, meta):
    low = field.lower()
    if low.startswith(_SLOW_FIELD_PREFIXES):
        return True
    ds, cat, desc = meta.get(field, ("", "", ""))
    if cat.lower() == "fundamental" or ds.lower().startswith("fnd"):
        return True
    d = desc.lower()
    return any(hint in d for hint in _SLOW_DESC_HINTS)


def _is_daily_field(field, meta):
    low = field.lower()
    if low in _DAILY_FIELD_NAMES or low.startswith(_DAILY_FIELD_PREFIXES):
        return True
    ds, cat, _desc = meta.get(field, ("", "", ""))
    return cat.lower() == "pv" or ds.lower().startswith("pv")


def _raw_field_operand(node):
    """Field id when 'node' is a raw field (optionally ts_backfill-wrapped)."""
    cur = node
    if _call_name(cur) == "ts_backfill" and cur.args:
        cur = cur.args[0]
    if isinstance(cur, ast.Name) and isinstance(cur.ctx, ast.Load):
        return cur.id
    return ""


def _raw_diff_combo(nodes):
    """True for (a_up - a_dn) + (b_up - b_dn): one add over raw subtract pairs."""
    if not nodes or len(nodes) > 3:
        return False
    adds = [
        n for n in nodes
        if _call_name(n) == "add" or (isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add))
    ]
    if not adds:
        return False
    # Only the OUTER combination node may hold nested legs; the inner legs
    # themselves are raw-field subtracts.
    for node in adds:
        for operand in _addsub_operands(node):
            if not _is_addsub(operand):
                return False
    if len(adds) == 1 and len(nodes) == 3:
        subs = [n for n in nodes if not _is_addsub(n) or n not in adds]
        return len(subs) == 2 and all(_is_addsub(op) for op in _addsub_operands(adds[0]))
    return len(adds) == 1 and len(nodes) == 1


def _check_cross_freq_short_corr(tree, op_names, storage):
    meta = _field_meta(storage, _field_names_in(tree, op_names))
    for node in ast.walk(tree):
        if _call_name(node) not in ("ts_corr", "ts_covariance"):
            continue
        window = _window_of(node)
        if window is None or window >= 126:
            continue
        if len(node.args) < 2:
            continue
        left = _field_names_in(node.args[0], op_names)
        right = _field_names_in(node.args[1], op_names)
        if ((any(_is_slow_field(f, meta) for f in left)
             and any(_is_daily_field(f, meta) for f in right))
                or (any(_is_daily_field(f, meta) for f in left)
                    and any(_is_slow_field(f, meta) for f in right))):
            return ["CROSS_FREQ_SHORT_CORR: slow fundamental vs daily price/return "
                    "in short window d<126"]
    return []


def _check_noop_wrappers(expr: str, *, mode: str = "") -> list[str]:
    """KB 45155172103063 / 44349557269655: bitwise no-op wrappers.

    winsorize() over a bounded rank/zscore family and signed_power() over a
    rank/zscore family change nothing (rank already lives in [0,1] / is
    sign-invariant). Advisory WARN normally; hard REJECT in --mode repair,
    where such a leg would burn one of the 16 polish slots for zero gain.
    """
    if not expr or not expr.strip():
        return []
    _NOOP = {
        "winsorize": {"rank", "group_rank", "quantile", "zscore",
                      "group_zscore", "ts_zscore", "trade_when"},
        "signed_power": {"rank", "group_rank", "zscore", "group_zscore"},
    }
    try:
        from wqb_harness.core.ast_corrector import _parse_fastexpr

        tree, _ = _parse_fastexpr(expr)
    except Exception:  # noqa: BLE001 - handled by the AST gate
        return []

    def _name(node):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                return node.func.id.lower()
            if isinstance(node.func, ast.Attribute):
                return node.func.attr.lower()
        return ""

    out: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        outer = _name(node)
        if outer not in _NOOP or not node.args:
            continue
        inner = _name(node.args[0])
        if inner in _NOOP[outer]:
            out.append(
                "NOOP_WRAPPER_WARN: " + outer + "(" + inner + "(...)) "
                "is a bitwise no-op (KB 45155172103063/44349557269655)"
            )
    return out


def _check_anti_blend(expr, storage):
    """ADD_BLEND_OVERFLOW / SCALE_MISMATCH_IN_ADD / CROSS_FREQ_SHORT_CORR."""
    try:
        from wqb_harness.core.ast_corrector import _parse_fastexpr

        tree, _ = _parse_fastexpr(expr)
    except Exception:  # noqa: BLE001 - unparsable input is rejected elsewhere
        return []
    op_names = _all_call_names(tree)
    errors = _check_cross_freq_short_corr(tree, op_names, storage)

    nodes = [n for n in ast.walk(tree) if _is_addsub(n)]
    if not nodes:
        return errors

    all_fields = set()
    for node in nodes:
        all_fields |= _field_names_in(node, op_names)
    meta = _field_meta(storage, all_fields)

    def _bucket(field):
        ds, _cat, _desc = meta.get(field, ("", "", ""))
        if ds:
            return ds
        low = field.lower()
        if low in _DAILY_FIELD_NAMES or low.startswith(_DAILY_FIELD_PREFIXES):
            return "pv"
        for stem in ("fnd", "anl", "est", "mdl", "oth", "nws", "snt"):
            if low.startswith(stem):
                return stem
        return low.split("_")[0]

    buckets = {_bucket(f) for f in all_fields}
    cross_dataset = len(buckets) >= 2
    same_dataset = bool(all_fields) and len(buckets) == 1
    exception = same_dataset and _raw_diff_combo(nodes)

    def _scale_safe(node):
        """Operand is on a COMMON scale: a normalised signal, a raw field, or
        a nested arithmetic basket of such terms. Only a normalisation WRAPPING
        an add/subtract (zscore(add(...))) is NOT scale-safe: that stacks a
        second normalisation over a blend, the exact casserole signature.
        """
        name = _call_name(node)
        if name in (_Z_FAMILY | _R_FAMILY):
            return not any(_is_addsub(c) for c in node.args)
        if _is_addsub(node):
            return all(_scale_safe(op) for op in _addsub_operands(node))
        return True  # raw field

    uniform = bool(nodes) and all(_scale_safe(op)
                                  for n in nodes for op in _addsub_operands(n))
    both_nested = any(
        sum(1 for op in _addsub_operands(n) if _contains_addsub(op)) >= 2
        for n in nodes
    )
    if both_nested and (cross_dataset or not uniform) and not exception:
        errors.append(
            "ADD_BLEND_OVERFLOW: both sides of an add/subtract are nested "
            "arithmetic branches (multi-leg blend)"
        )
    limit = 3 if exception else 2
    if len(nodes) > limit and (cross_dataset or not uniform):
        errors.append(
            "ADD_BLEND_OVERFLOW: add/subtract count " + str(len(nodes)) + " > " + str(limit)
        )
    categories = {cat for _ds, cat, _desc in meta.values() if cat}
    if len(categories) >= 3:
        errors.append(
            "ADD_BLEND_OVERFLOW: expression spans " + str(len(categories))
            + " data categories (max 2)"
        )

    for node in nodes:
        families = [_norm_family(op) for op in _addsub_operands(node)]
        if "Z" in families and "R" in families:
            errors.append(
                "SCALE_MISMATCH_IN_ADD: cannot combine zscore-family with rank-family"
            )
            break
    return errors



def _check_group_type_in_matrix_op(expr: str) -> list[str]:
    """Reject real Group-typed values in positions that require a Matrix number.

    bucket / densify / group_cartesian_product and the six bare grouping ids
    return GROUP; arithmetic and numeric operators need MATRIX. group_rank /
    group_zscore / group_neutralize return MATRIX and are explicitly NOT touched,
    including their second (group) slot, which legitimately accepts bucket/densify.
    """
    try:
        from wqb_harness.core.ast_corrector import _parse_fastexpr

        tree, _ = _parse_fastexpr(expr)
    except Exception:  # noqa: BLE001 - unparsable input is rejected elsewhere
        return []

    # Ops whose non-group operands must be Matrix. Every ts_* numeric op counts;
    # group_* ops are excluded (their group slot is deliberately Group-typed).
    numeric_ops = set(_MATRIX_ARITH_OPS) | set(_MATRIX_NUMERIC_OPS)

    def _is_group_value(node: ast.AST) -> str:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = str(node.func.id).lower()
            if name in GROUP_CONSTRUCTORS:
                return name
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id.lower() in GROUP_BARE_IDS:
                return node.id
        return ""

    errors: list[str] = []

    def _check_op(name: str, operands: list[ast.AST]) -> None:
        for operand in operands:
            gv = _is_group_value(operand)
            if gv:
                errors.append(
                    f"GROUP_TYPE_IN_MATRIX_OP: {name} expects Matrix but got Group ({gv})"
                )

    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            _check_op(type(node.op).__name__.lower(), [node.left, node.right])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = str(node.func.id).lower()
            if name in numeric_ops:
                _check_op(name, list(node.args))
            elif name.startswith("ts_"):
                # ts_* numeric operators: every positional arg is a numeric input;
                # the optional window is a literal and never a Group value.
                _check_op(name, list(node.args))
    # One concise line per distinct violation keeps precheck output tight.
    return sorted(set(errors))


def _check_vector_scope(expr: str) -> list[str]:
    """Pure-AST vector/matrix boundary guards (no datafields_cache needed).

    1) NON_VECTOR_OP_INSIDE_VEC: a vec_* call must not contain a Matrix op.
       vec_* maps VECTOR -> MATRIX, so ts_*/group_*/rank/zscore/winsorize/
       scale/quantile/trade_when inside it are structurally impossible.
    2) EVENT_INPUT_IN_TS_BACKFILL: ts_backfill's first argument must be a
       numeric expression, not a comparison / logic / is_nan event node.
    """
    try:
        from wqb_harness.core.ast_corrector import _parse_fastexpr
        tree, _ = _parse_fastexpr(expr)
    except Exception:  # noqa: BLE001 - syntax errors are reported upstream
        return []

    errors: list[str] = []

    def _op_name(node: ast.AST) -> str:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            return str(node.func.id).lower()
        return ""

    def _vec_depth(node: ast.AST, depth: int) -> None:
        """Walk with a vec_* depth counter (element-wise ops keep the depth)."""
        if isinstance(node, ast.Call):
            fn = _op_name(node)
            inside = depth > 0
            if inside and (
                fn.startswith("ts_")
                or fn.startswith("group_")
                or fn in _NON_VECTOR_IN_VEC_OPS
            ):
                errors.append(
                    "NON_VECTOR_OP_INSIDE_VEC: '" + fn
                    + "' inside vec_* produces/accepts MATRIX; use "
                    + "ts_backfill(vec_max(field), d) order instead"
                )
            child_depth = depth + 1 if fn.startswith("vec_") else (
                depth if fn in _VECTOR_ELEMENTWISE_OPS else 0
            )
            for arg in node.args:
                _vec_depth(arg, child_depth)
            for kw in node.keywords:
                _vec_depth(kw.value, child_depth)
            return
        if isinstance(node, (ast.Compare, ast.BoolOp)) and depth > 0:
            errors.append(
                "NON_VECTOR_OP_INSIDE_VEC: comparison/logic op inside vec_* "
                "is event/Matrix typed; mask before vec_* instead"
            )
        for child in ast.iter_child_nodes(node):
            _vec_depth(child, depth)

    _vec_depth(tree, 0)

    def _is_event_expr(node: ast.AST) -> bool:
        return (
            isinstance(node, (ast.Compare, ast.BoolOp))
            or (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not))
            or (isinstance(node, ast.Call) and _op_name(node) in _EVENT_EXPR_OPS)
        )

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _op_name(node) == "ts_backfill":
            first = node.args[0] if node.args else None
            if first is None:
                for kw in node.keywords:
                    if kw.arg in {"x", "input", "field", "data"}:
                        first = kw.value
                        break
            if first is not None and _is_event_expr(first):
                errors.append(
                    "EVENT_INPUT_IN_TS_BACKFILL: ts_backfill does not support "
                    "event inputs (comparison/logic/is_nan); compute a numeric "
                    "signal first"
                )

    return sorted(set(errors))


def _normalize_lesson61_mode(value: "str | bool") -> str:
    """Map the public switch onto hard / warn / off (bool kept for back-compat)."""
    if isinstance(value, bool):
        return "hard" if value else "warn"
    mode = str(value or "hard").strip().lower()
    return mode if mode in {"hard", "warn", "off"} else "hard"


def check_expression(
    expr: str,
    *,
    storage: StorageManager | None = None,
    region: str = "DEU",
    delay: int = 1,
    universe: str | None = None,
    instrument_type: str = "EQUITY",
    slot_type: str | None = None,
    cfg: dict[str, Any] | None = None,
    gate_cfg: GateConfig | None = None,
    enforce_lesson61: str | bool = "hard",
    strict_catalogue: bool = False,
    mode: str = "",
) -> GateResult:
    """Fail-closed validation of one expression. Pure validation, no submission.

    ``enforce_lesson61`` selects how the platform Power-Pool force-route boundary
    (Lesson 61) is handled:

      * "hard" - a violation is an ERROR. Use for FULL promotion and submission,
        where a mis-routed alpha really does cost a 403 against the PPA quota.
      * "warn" - recorded in ``warnings`` only. Use during QUICK exploration: the
        routing decision is made by the PLATFORM at submit time, so refusing to
        simulate the expression earlier only removes candidates from the funnel
        without protecting anything.
      * "off"  - not evaluated at all.

    A plain bool is still accepted for callers that predate the mode
    (``True`` -> "hard", ``False`` -> "warn").
    """
    gc = gate_cfg or gate_config_from_cfg(cfg)
    errors: list[str] = []
    warnings: list[str] = []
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

    # P1-1: constant signal weights and micro NaN offsets (AST-level, deterministic).
    errors.extend(_check_constant_weight_and_offset(expr))

    # R: anti-blend / cross-frequency gates -- shared by precheck and sim.
    errors.extend(_check_anti_blend(expr, storage))

    # KB 45155172103063 / 44349557269655: no-op wrappers burn repair slots.
    _noop = _check_noop_wrappers(expr, mode=str(mode or ""))
    if str(mode or "").strip().lower() == "repair":
        errors.extend(_noop)
    else:
        warnings.extend(_noop)

    # KB 44174743998999: real Group values must not enter Matrix-only operands.
    errors.extend(_check_group_type_in_matrix_op(expr))

    # Pure-AST vector/matrix boundary guards: independent of datafields_cache,
    # so a cache miss can never let a structurally invalid vec_*/ts_backfill
    # expression through to the simulator.
    errors.extend(_check_vector_scope(expr))

    repaired_for_fields = expr
    if gc.validate_ast:
        try:
            from wqb_harness.core.ast_corrector import (
                _parse_fastexpr,
                count_total_operators,
                estimate_operator_count,
                extract_identifiers,
                load_operator_signatures,
                load_operator_whitelist,
                repair_expression,
                validate_ast_against_signatures,
            )
            from wqb_harness.core.operator_contracts import validate_operator_contracts
            repaired, _repairs = repair_expression(expr)
            repaired_for_fields = repaired
            # fastplus has dated operator signatures (e.g. ts_backfill only takes a
            # positional window). Run it on the project-normalized expression so
            # supported keyword forms (lookback=63) are not false-rejected.
            if gc.use_fastplus:
                fp_errors, _fp_fields = _fastplus_precheck(repaired)
                _route_fastplus(gc, fp_errors, errors, warnings)
            used_operators, used_fields = extract_identifiers(repaired)
            bad_groups = _find_misused_group_fields(repaired_for_fields)
            if bad_groups:
                errors.append("GROUP field(s) used outside group operator: " + ", ".join(sorted(bad_groups)))
            whitelist = load_operator_whitelist(gc.operators_registry_path)
            if whitelist:
                unknown = sorted(used_operators - whitelist)
                if unknown:
                    errors.append("disallowed/hallucinated operators: " + ", ".join(unknown))
            tree, _ = _parse_fastexpr(repaired)
            sigs = load_operator_signatures(gc.operators_registry_path)
            if sigs:
                errors.extend(validate_ast_against_signatures(tree, sigs))
            # Beyond signature arity: placeholder-window + keyword enum/range contracts.
            errors.extend(validate_operator_contracts(repaired))
            total_ops = count_total_operators(repaired)
            if gc.max_total_operators > 0 and total_ops > gc.max_total_operators:
                errors.append("total operator count %d > %d" % (total_ops, gc.max_total_operators))
            distinct_ops = estimate_operator_count(repaired)
            if gc.max_distinct_operators > 0 and distinct_ops > gc.max_distinct_operators:
                errors.append("distinct operator count %d > %d" % (distinct_ops, gc.max_distinct_operators))
        except SyntaxError as exc:
            errors.append("AST SyntaxError: " + str(exc.msg))
        except Exception as exc:  # pragma: no cover - defensive
            errors.append("AST validation error: " + str(exc))
    elif gc.max_total_operators > 0 or gc.max_distinct_operators > 0:
        try:
            from wqb_harness.core.ast_corrector import (
                count_total_operators,
                estimate_operator_count,
            )
            total_ops = count_total_operators(expr)
            if gc.max_total_operators > 0 and total_ops > gc.max_total_operators:
                errors.append("total operator count %d > %d" % (total_ops, gc.max_total_operators))
            distinct_ops = estimate_operator_count(expr)
            if gc.max_distinct_operators > 0 and distinct_ops > gc.max_distinct_operators:
                errors.append("distinct operator count %d > %d" % (distinct_ops, gc.max_distinct_operators))
        except SyntaxError:
            pass
        if gc.use_fastplus:
            fp_errors, _fp_fields = _fastplus_precheck(expr)
            _route_fastplus(gc, fp_errors, errors, warnings)

    l61 = _normalize_lesson61_mode(enforce_lesson61)
    # "off" disables ONLY the Lesson 61 force-route check; the PPA admission cap is a
    # separate rule and must keep firing on PPA requests regardless of the mode.
    eff_slot = str(slot_type or gc.slot_type or "").strip().upper()
    if eff_slot and not any("SyntaxError" in e or "AST" in e for e in errors):
        try:
            from wqb_harness.core.op_compressor import measure_expression_complexity
            cm = measure_expression_complexity(repaired_for_fields, delay=int(delay))
            # Lesson 61 is a PLATFORM routing fact about a D1 alpha, not a property of the
            # channel we asked for: the platform force-routes on <=8 unique ops AND <=3
            # non-group fields regardless. RA was previously not checked at all, so
            # PPA-forced alphas reached the submit queue carrying slot_type=RA.
            if l61 != "off" and eff_slot and eff_slot != "PPA" \
                    and int(delay) == 1 and cm.ppa_forced_route:
                lesson61_msg = (
                    "PPA forced-route trap (Lesson 61): Delay-1 non-PPA slot "
                    f"(slot={eff_slot}) requires genius_distinct_ops > 8 or "
                    f"field_count > 3 (got ops={cm.genius_distinct_ops}, fields={cm.field_count})"
                )
                if l61 == "hard":
                    errors.append(lesson61_msg)
                else:
                    warnings.append(lesson61_msg + " [deferred: exploration mode]")
            elif eff_slot == "PPA":
                if int(delay) != 1:
                    errors.append(f"PPA slot requires delay=1, got delay={delay}")
                # KB 42973293006231 / 44529018842775 / 45243923553815: Power Pool entry is
                # "唯一算子数量 <= 8 且 唯一非分组字段 <= 3" - a UNIQUE-operator cap, not a
                # call cap. Judging by call count rejected expressions such as
                # add(add(..., rank(a)), rank(b)) that are perfectly legal on the platform.
                if cm.genius_distinct_ops > 8 or cm.field_count > 3:
                    errors.append(
                        "PPA slot requires unique_ops <= 8 and non_group_fields <= 3 "
                        f"(got unique_ops={cm.genius_distinct_ops}, fields={cm.field_count})"
                    )
        except Exception:
            pass

    # BUGFIX: field validation used to require an injected storage, and the plain
    # `wqb precheck` path never supplied one - so it was dead code. A typo'd field
    # name (measured: EUR/D1 `mdl26_arm_score_change_30`) therefore sailed through
    # precheck, burned a simulation slot, and only failed on the platform 30 min later.
    # When a catalogue exists for this (region, delay, universe) it is authoritative;
    # with no catalogue we stay silent rather than guess.
    # NOTE: this runs for BOTH the storage-less and storage-injected paths. The
    # original guard was gated on `storage is None`, so as soon as a caller passed
    # a StorageManager (which `wqb sim --live` does, for MD5 history) the catalogue
    # check silently switched off - measured by a GLB batch that used
    # `anl69_ltg_dif_best_eeps_nxt_yr`, a field that exists in EUR but not GLB,
    # passing precheck and then ERRORing on the platform with all siblings cancelled.
    if gc.validate_fields and used_fields:
        # One connection, one catalogue check, one field-type/Vector/ban check.
        # The two blocks used to open the same DB twice and the except branch
        # assigned `{}` where a set is expected (BUG-C).
        _sm = storage
        try:
            if _sm is None:
                from wqb_harness.core.storage import StorageManager as _SM

                _sm = _SM(config=cfg)
            with _sm._connect() as _conn:
                _rows = _conn.execute(
                    "SELECT field_id FROM datafields_cache "
                    "WHERE region = ? AND delay = ? AND universe = ? AND instrument_type = ?",
                    (str(region).upper(), int(delay), str(universe or "").upper(),
                     str(instrument_type).upper()),
                ).fetchall()
                # Only trust the catalogue when EVERY dataset in this scope was
                # synced completely. A partial sync must never invent a false FAIL.
                _snap = _conn.execute(
                    "SELECT COUNT(*) AS n, SUM(CASE WHEN is_complete = 1 THEN 1 ELSE 0 END) AS ok "
                    "FROM dataset_snapshots WHERE region = ? AND delay = ? AND universe = ? "
                    "AND instrument_type = ?",
                    (str(region).upper(), int(delay), str(universe or "").upper(),
                     str(instrument_type).upper()),
                ).fetchone()
            catalogue = {str(row["field_id"]) for row in _rows}
            if _snap is None or int(_snap["n"] or 0) == 0 or int(_snap["ok"] or 0) != int(_snap["n"]):
                catalogue = set()
        except Exception:  # noqa: BLE001 - catalogue is an optional accelerator
            catalogue = set()
        if catalogue:
            unknown = sorted(str(f) for f in used_fields if str(f) not in catalogue)
            if unknown:
                errors.append("fields not in the synced catalogue: " + ", ".join(unknown))
        elif not catalogue:
            # FIX(V3): a missing/partial catalogue is no longer a silent pass.
            scope = f"{region}/{delay}/{universe or ''}"
            msg = "field catalogue not synced for " + scope + "; run 'uv run wqb state sync-fields' first"
            if strict_catalogue:
                errors.append(msg)
            else:
                warnings.append(msg + " [catalogue check SKIPPED]")

        # FIX(V2): the field-types / bare-VECTOR / 90-day ban checks must run on
        # BOTH main paths (wqb precheck and wqb sim). _sm is always resolved above
        # (injected storage or a fresh StorageManager); gate on _sm, not on the
        # caller having injected storage.
        if _sm is not None:
            try:
                field_types = _cached_field_types(
                    _sm, region, delay, used_fields, universe=universe, instrument_type=instrument_type
                )
                missing = sorted(used_fields - set(field_types.keys()))
                if missing:
                    # A missing field-types cache is an UNKNOWN scope, not a proven
                    # invalid field: fail-closed only on an explicitly synced
                    # catalogue or when strict_catalogue was requested.
                    if strict_catalogue:
                        errors.append("fields not in datafields_cache: " + ", ".join(missing))
                    else:
                        warnings.append("fields not in datafields_cache: " + ", ".join(missing))
                if gc.forbid_bare_vector:
                    vector_fields = {f for f, ft in field_types.items() if ft.upper() == "VECTOR"}
                    if vector_fields:
                        bare = _find_bare_vector_fields(repaired_for_fields, vector_fields)
                        if bare:
                            errors.append(
                                "bare VECTOR field(s) must be wrapped in vec_*(): "
                                + ", ".join(sorted(bare))
                            )
                allowed = _sm.check_fields_allowed(used_fields, region=region, delay=delay)
                if not allowed.get("allowed", True):
                    errors.append("; ".join(allowed.get("reasons") or ["90-day field ban"]))
            except Exception as exc:  # pragma: no cover - defensive
                errors.append("field validation error: " + str(exc))
    return GateResult(
        not errors,
        expr,
        errors,
        used_fields,
        used_operators,
        repaired_expression=repaired_for_fields,
        warnings=warnings,
    )


def _cached_field_types(
    storage: StorageManager,
    region: str,
    delay: int,
    candidates: Iterable[str],
    *,
    universe: str | None = None,
    instrument_type: str = "EQUITY",
) -> dict[str, str]:
    wanted = sorted(set(candidates))
    if not wanted:
        return {}
    reg = region.upper()
    dly = int(delay)
    placeholders = ",".join("?" for _ in wanted)
    with storage._connect() as conn:
        if universe:
            univ = universe.upper()
            inst = instrument_type.upper()
            has_scope = conn.execute(
                "SELECT 1 FROM datafields_cache WHERE region=? AND delay=? AND universe=? AND instrument_type=? LIMIT 1",
                (reg, dly, univ, inst),
            ).fetchone()
            if has_scope is not None:
                sql = (
                    "SELECT field_id, field_type FROM datafields_cache "
                    "WHERE region=? AND delay=? AND universe=? AND instrument_type=? AND field_id IN (" + placeholders + ")"
                )
                rows = conn.execute(sql, [reg, dly, univ, inst] + wanted).fetchall()
                return {str(r["field_id"]): str(r["field_type"] or "MATRIX").upper() for r in rows}

        sql = (
            "SELECT field_id, field_type FROM datafields_cache "
            "WHERE region=? AND delay=? AND field_id IN (" + placeholders + ")"
        )
        rows = conn.execute(sql, [reg, dly] + wanted).fetchall()
    return {str(r["field_id"]): str(r["field_type"] or "MATRIX").upper() for r in rows}


def _find_bare_vector_fields(expr: str, vector_fields: set[str]) -> set[str]:
    """Return vector field IDs that appear outside a valid ``vec_*`` context.

    Only ``vec_*`` itself opens a vector context. Element-wise scalar ops
    (abs/log/sqrt/sign) and BinOp/UnaryOp pass the context through; every
    other call (ts_*, group_*, rank, ...) resets it to False. This prevents
    ``in_vec`` from leaking through a matrix-producing op such as
    ``rank(vec_avg(f))`` -> ``ts_delta(..., 5)``.
    """
    if not vector_fields:
        return set()
    try:
        from wqb_harness.core.ast_corrector import _parse_fastexpr
        tree, _ = _parse_fastexpr(expr)
    except SyntaxError:
        return set()

    bare: set[str] = set()

    def _walk(node: ast.AST, in_vec: bool) -> None:
        if isinstance(node, ast.Call):
            fn = node.func.id if isinstance(node.func, ast.Name) else ""
            if fn.startswith("vec_"):
                child_in_vec = True
            elif fn in _VECTOR_ELEMENTWISE_OPS:
                child_in_vec = in_vec
            else:
                child_in_vec = False
            for arg in node.args:
                _walk(arg, child_in_vec)
            for kw in node.keywords:
                _walk(kw.value, child_in_vec)
            return
        if isinstance(node, ast.Name) and node.id in vector_fields:
            if not in_vec:
                bare.add(node.id)
            return
        # BinOp / UnaryOp and all other structural nodes pass the current
        # context through unchanged.
        for child in ast.iter_child_nodes(node):
            _walk(child, in_vec)

    _walk(tree, False)
    return bare


def _find_misused_group_fields(expr: str) -> set[str]:
    """Return builtin GROUP fields appearing outside a group-argument position.

    A field is legal when it is a direct argument of a group_* / densify / bucket
    call; anywhere else (e.g. ``ts_delta(industry, 5)``) the platform rejects it.
    """
    try:
        from wqb_harness.core.ast_corrector import _parse_fastexpr
        tree, _ = _parse_fastexpr(expr)
    except SyntaxError:
        return set()

    misused: set[str] = set()

    def _walk(node: ast.AST, in_group_arg: bool) -> None:
        if isinstance(node, ast.Call):
            fn = node.func.id if isinstance(node.func, ast.Name) else ""
            is_group_op = fn in _GROUP_ARG_OPS or fn.startswith("group_")
            for arg in node.args:
                _walk(arg, in_group_arg or is_group_op)
            for kw in node.keywords:
                _walk(kw.value, in_group_arg or is_group_op)
            return
        if isinstance(node, ast.Name):
            if node.id in _BUILTIN_GROUP_FIELDS and not in_group_arg:
                misused.add(node.id)
            return
        for child in ast.iter_child_nodes(node):
            _walk(child, in_group_arg)

    _walk(tree, False)
    return misused


def enforce_expression_gate(
    expressions: Iterable[str],
    *,
    storage: StorageManager | None = None,
    region: str = "DEU",
    delay: int = 1,
    cfg: dict[str, Any] | None = None,
    gate_cfg: GateConfig | None = None,
    source: str = "wave",
    enforce_lesson61: str | bool = "hard",
) -> tuple[list[str], list[GateResult]]:
    """Gate a batch; return (accepted_expressions, all_results). Fails closed."""
    accepted: list[str] = []
    results: list[GateResult] = []
    for expr in expressions:
        res = check_expression(
            str(expr), storage=storage, region=region, delay=delay,
            cfg=cfg, gate_cfg=gate_cfg, enforce_lesson61=enforce_lesson61,
        )
        results.append(res)
        if res.ok:
            accepted.append(res.repaired_expression or str(expr))
        else:
            logger.warning("[expression_gate] REJECTED (%s) %s: %s", source,
                           str(expr)[:80], "; ".join(res.errors))
    return accepted, results


__all__ = [
    "GateConfig", "GateResult", "gate_config_from_cfg", "count_group_backfill",
    "check_expression", "enforce_expression_gate",
]
