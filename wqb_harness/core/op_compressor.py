"""ZX39697 Lossless OP Compressor & BRAIN Complexity/Routing Analyzer.

Implements deterministic, PnL-preserving AST rewrites from ZX39697's post
("如何白嫖低OP avg？一份OP无损压缩清单") and AlphaForge Lesson 61's PPA
auto-routing boundary check (`distinct_ops <= 8 and fields <= 3` on Delay-1 EQUITY).

Never invents fields or alters signal direction.

Three DIFFERENT counts exist and must not be conflated (audit finding #1):

  - `total_calls`         : every operator OCCURRENCE, incl. `ts_backfill`/`group_backfill`.
                            The platform's own `operatorCount` field is THIS number
                            (KB 44865497657367: "平台显示原生 operatorCount 为 9" while the
                            exempted count was 8 because one `ts_backfill` was present).
  - `distinct_ops`        : distinct operator NAMES, backfill included (AST estimate).
  - `genius_distinct_ops` : distinct operator NAMES with backfill EXEMPT. This is the value
                            the admission rules actually use:
                              * Power Pool / PPA entry: "唯一算子数量 <= 8"
                                (KB 42973293006231 official docs, 44529018842775,
                                45243923553815)
                              * Lesson 61 forced-route trap: "唯一算子 <= 8 且 字段 <= 3"
                                (KB 45027857179415)
  - `ppa_calls`           : backfill-exempt CALL count. NOT an admission rule - the old
                            code used it as the PPA ceiling and so rejected legal
                            expressions that reuse few operators many times.
"""
from __future__ import annotations

import ast
import copy
from dataclasses import dataclass, field
from typing import Any

from wqb_harness.core.ast_corrector import (
    _parse_fastexpr,
    _unparse_fastexpr_node,
    count_total_operators,
    estimate_operator_count,
    extract_identifiers,
    repair_expression,
)

_EXEMPT_BACKFILL_OPS: frozenset[str] = frozenset({"ts_backfill", "group_backfill"})
# KB 42973293006231: the <= 3 field cap excludes these grouping identifiers.
_GROUP_FIELD_NAMES: frozenset[str] = frozenset(
    {"market", "sector", "industry", "subindustry", "country", "exchange"}
)
_MONOTONIC_WRAPPERS: frozenset[str] = frozenset({"rank", "group_rank", "ts_rank", "quantile"})
_REDUNDANT_INNER_SCALE_OPS: frozenset[str] = frozenset({"rank", "zscore", "scale", "normalize"})


@dataclass(frozen=True)
class ComplexityMetrics:
    distinct_ops: int            # distinct op names, backfill included
    genius_distinct_ops: int     # distinct op names, backfill EXEMPT  <- admission rule
    total_calls: int             # every op occurrence  == platform operatorCount
    ppa_calls: int               # backfill-exempt CALL count (routing probe only)
    field_count: int             # non-group fields (group identifiers excluded)
    ppa_eligible: bool
    ppa_forced_route: bool


@dataclass
class CompressionResult:
    original: str
    compressed: str
    changed: bool
    applied_rules: list[str] = field(default_factory=list)
    before: ComplexityMetrics | None = None
    after: ComplexityMetrics | None = None


def _collect_op_counts(tree: ast.AST) -> tuple[set[str], int, int]:
    """Return `(distinct_ops, total_calls, backfill_calls)` from a parsed AST."""
    ops: set[str] = set()
    total = 0
    backfill = 0
    bin_map = {ast.Add: "add", ast.Sub: "subtract", ast.Mult: "multiply", ast.Div: "divide"}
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
            fn = "if_else" if node.func.id == "__wqb_ternary__" else node.func.id
            ops.add(fn)
            total += 1
            if fn in _EXEMPT_BACKFILL_OPS:
                backfill += 1
        elif isinstance(node, ast.BinOp) and type(node.op) in bin_map:
            ops.add(bin_map[type(node.op)])
            total += 1
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            if not isinstance(node.operand, ast.Constant):
                ops.add("reverse")
                total += 1
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            ops.add("not")
            total += 1
        elif isinstance(node, ast.BoolOp):
            ops.add("and" if isinstance(node.op, ast.And) else "or")
            total += max(1, len(node.values) - 1)
        elif isinstance(node, ast.Compare):
            for cmp_op in node.ops:
                if type(cmp_op) in cmp_map:
                    ops.add(cmp_map[type(cmp_op)])
            total += len(node.ops)
    return ops, total, backfill


def measure_expression_complexity(expr: str, *, delay: int = 1) -> ComplexityMetrics:
    """Measure unique operators, total calls, non-group field count, and PPA routing.

    The three counts returned are deliberately kept separate: the platform's
    ``operatorCount`` equals ``total_calls``, while the PPA admission rule ("唯一算子数量
    <= 8") reads ``genius_distinct_ops``. Conflating them (the pre-audit behaviour)
    both mis-measured Genius diversity and over-rejected legal PPA expressions.
    """
    repaired, _ = repair_expression(expr)
    tree, _ = _parse_fastexpr(repaired)
    ops, total_calls, backfill_calls = _collect_op_counts(tree)
    _, fields = extract_identifiers(repaired)
    distinct_ops = estimate_operator_count(repaired)
    genius_distinct = len(ops - _EXEMPT_BACKFILL_OPS)
    ppa_calls = max(0, total_calls - backfill_calls)
    # KB 42973293006231 / 44529018842775: "唯一数据字段数量 <= 3（不含分组字段）".
    # extract_identifiers already drops market/sector/industry/subindustry/country/exchange;
    # this is a belt-and-braces filter so a future refactor cannot reintroduce them.
    field_count = len(
        {str(f) for f in fields if str(f).strip().lower() not in _GROUP_FIELD_NAMES}
    )
    is_d1 = int(delay) == 1
    # PPA admission is UNIQUE OPERATOR COUNT <= 8 (not call count) and <= 3 non-group fields.
    ppa_eligible = is_d1 and genius_distinct <= 8 and field_count <= 3
    # AlphaForge Lesson 61: Delay-1 equity alphas with <=8 unique ops & <=3 fields are
    # routed to PPA by the platform regardless of the requested channel.
    ppa_forced_route = is_d1 and genius_distinct <= 8 and field_count <= 3
    return ComplexityMetrics(
        distinct_ops=distinct_ops,
        genius_distinct_ops=genius_distinct,
        total_calls=count_total_operators(repaired),
        ppa_calls=ppa_calls,
        field_count=field_count,
        ppa_eligible=ppa_eligible,
        ppa_forced_route=ppa_forced_route,
    )


def _is_call(node: ast.AST, name: str | None = None) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and (name is None or node.func.id == name)
    )


def _const_num(node: ast.AST) -> float | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub)
        and isinstance(node.operand, ast.Constant)
        and isinstance(node.operand.value, (int, float))
        and not isinstance(node.operand.value, bool)
    ):
        return -float(node.operand.value)
    return None


def _ast_equal(a: ast.AST, b: ast.AST) -> bool:
    return ast.dump(a, include_attributes=False) == ast.dump(b, include_attributes=False)


class _LosslessSimplifier(ast.NodeTransformer):
    """Single-pass AST transformer applying ZX39697 lossless simplifications."""

    def __init__(
        self,
        existing_ops: set[str],
        *,
        preserve_ppa_cap: bool,
        ppa_calls: int,
        genius_distinct: int = 0,
    ) -> None:
        self.existing_ops = set(existing_ops)
        self.preserve_ppa_cap = preserve_ppa_cap
        self.ppa_calls = ppa_calls
        self.genius_distinct = int(genius_distinct)  # diagnostic only (see _can_add_call)
        self.rules: list[str] = []

    def _note(self, rule: str) -> None:
        if rule not in self.rules:
            self.rules.append(rule)

    def _can_add_call(self, delta_calls: int = 1) -> bool:
        """Refuse a rewrite that would grow the operator CALL count past 8.

        This is intentionally STRICTER than the platform: PPA admission is a
        unique-operator cap (see ``measure_expression_complexity``), but the platform's
        own ``operatorCount`` - and therefore the Genius average-operator figure - is the
        call count (KB 44865497657367). Keeping the rewrite budget at the call level
        preserves the tie-breaker position the compressor was tuned for; relaxing it is
        a scoring experiment, not an admission fix.
        """
        if not self.preserve_ppa_cap:
            return True
        if self.ppa_calls <= 8 and (self.ppa_calls + delta_calls) > 8:
            return False
        self.ppa_calls += delta_calls
        return True

    def visit_Call(self, node: ast.Call) -> ast.AST:  # noqa: C901
        node = self.generic_visit(node)  # type: ignore[assignment]
        if not isinstance(node.func, ast.Name):
            return node
        fn = node.func.id

        # 1. signed_power(x, 1) -> x ; power(x, 1) -> x
        if fn in {"signed_power", "power"} and len(node.args) == 2 and not node.keywords:
            exp = _const_num(node.args[1])
            if exp == 1.0:
                self._note(f"strip_{fn}_exp1")
                return node.args[0]

        # 2. Monotonic wrapper stripping inside rank / group_rank / ts_rank / quantile
        if fn in _MONOTONIC_WRAPPERS and node.args:
            inner = node.args[0]
            if _is_call(inner) and isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name):
                if inner.func.id in _REDUNDANT_INNER_SCALE_OPS and len(inner.args) == 1 and not inner.keywords:
                    # Only strip quantile inner scale if quantile is plain monotonic (no custom driver change)
                    if fn != "quantile" or inner.func.id in {"rank", "zscore", "scale", "normalize"}:
                        self._note(f"strip_monotonic_{inner.func.id}_in_{fn}")
                        node.args[0] = inner.args[0]
                        return node

        # 3. if_else(not(cond), x, y) -> if_else(cond, y, x)
        if fn == "if_else" and len(node.args) == 3 and not node.keywords:
            cond, t_br, f_br = node.args
            if _is_call(cond, "not") and isinstance(cond, ast.Call) and len(cond.args) == 1:
                self._note("if_else_drop_not")
                return ast.Call(func=node.func, args=[cond.args[0], f_br, t_br], keywords=[])
            if isinstance(cond, ast.UnaryOp) and isinstance(cond.op, ast.Not):
                self._note("if_else_drop_not")
                return ast.Call(func=node.func, args=[cond.operand, f_br, t_br], keywords=[])

            # if_else(greater(x, c), x, c) -> max(x, c)
            if _is_call(cond, "greater") and isinstance(cond, ast.Call) and len(cond.args) == 2:
                if _ast_equal(cond.args[0], t_br) and _ast_equal(cond.args[1], f_br):
                    self._note("if_else_greater_to_max")
                    return ast.Call(func=ast.Name(id="max", ctx=ast.Load()), args=[t_br, f_br], keywords=[])
                if _ast_equal(cond.args[0], f_br) and _ast_equal(cond.args[1], t_br):
                    self._note("if_else_greater_to_min")
                    return ast.Call(func=ast.Name(id="min", ctx=ast.Load()), args=[f_br, t_br], keywords=[])

        # 4. max(min(x, hi), lo) -> clamp(x, lo, hi)
        if fn == "max" and len(node.args) == 2 and not node.keywords:
            a, b = node.args
            if _is_call(a, "min") and isinstance(a, ast.Call) and len(a.args) == 2 and not a.keywords:
                self._note("max_min_to_clamp")
                return ast.Call(
                    func=ast.Name(id="clamp", ctx=ast.Load()),
                    args=[a.args[0], b, a.args[1]],
                    keywords=[],
                )

        # 5. less(a, b) -> greater(b, a) when greater already used
        if fn == "less" and "greater" in self.existing_ops and len(node.args) == 2 and not node.keywords:
            self._note("less_to_greater")
            return ast.Call(func=ast.Name(id="greater", ctx=ast.Load()), args=[node.args[1], node.args[0]], keywords=[])
        if fn == "less_equal" and "greater_equal" in self.existing_ops and len(node.args) == 2 and not node.keywords:
            self._note("less_equal_to_greater_equal")
            return ast.Call(
                func=ast.Name(id="greater_equal", ctx=ast.Load()), args=[node.args[1], node.args[0]], keywords=[]
            )

        # 6. add(a, reverse(b)) -> subtract(a, b) ; add(reverse(a), b) -> subtract(b, a)
        if fn == "add" and len(node.args) == 2 and not node.keywords:
            a, b = node.args
            if _is_call(b, "reverse") and isinstance(b, ast.Call) and len(b.args) == 1:
                self._note("add_reverse_to_subtract")
                return ast.Call(func=ast.Name(id="subtract", ctx=ast.Load()), args=[a, b.args[0]], keywords=[])
            if _is_call(a, "reverse") and isinstance(a, ast.Call) and len(a.args) == 1:
                self._note("add_reverse_to_subtract")
                return ast.Call(func=ast.Name(id="subtract", ctx=ast.Load()), args=[b, a.args[0]], keywords=[])

        # 7. reverse(x) -> subtract(0, x) or multiply(-1, x) when those already exist
        if fn == "reverse" and len(node.args) == 1 and not node.keywords:
            if "subtract" in self.existing_ops:
                self._note("reverse_to_subtract_zero")
                return ast.Call(
                    func=ast.Name(id="subtract", ctx=ast.Load()),
                    args=[ast.Constant(value=0), node.args[0]],
                    keywords=[],
                )
            if "multiply" in self.existing_ops:
                self._note("reverse_to_multiply_neg1")
                return ast.Call(
                    func=ast.Name(id="multiply", ctx=ast.Load()),
                    args=[ast.Constant(value=-1), node.args[0]],
                    keywords=[],
                )

        # 8. subtract(x, ts_delay(x, d)) -> ts_delta(x, d) ; subtract(x, ts_mean(x, d)) -> ts_av_diff(x, d)
        if fn == "subtract" and len(node.args) == 2 and not node.keywords:
            a, b = node.args
            if _is_call(b, "ts_delay") and isinstance(b, ast.Call) and len(b.args) == 2 and not b.keywords:
                if _ast_equal(a, b.args[0]):
                    self._note("sub_ts_delay_to_ts_delta")
                    return ast.Call(
                        func=ast.Name(id="ts_delta", ctx=ast.Load()), args=[a, b.args[1]], keywords=[]
                    )
            if _is_call(b, "ts_mean") and isinstance(b, ast.Call) and len(b.args) == 2 and not b.keywords:
                if _ast_equal(a, b.args[0]) and "ts_mean" not in (self.existing_ops - {"ts_mean"}):
                    self._note("sub_ts_mean_to_ts_av_diff")
                    return ast.Call(
                        func=ast.Name(id="ts_av_diff", ctx=ast.Load()), args=[a, b.args[1]], keywords=[]
                    )

        # 9. sqrt(x) -> power(x, 0.5), inverse(x) -> power(x, -1) when power already exists
        if fn == "sqrt" and "power" in self.existing_ops and len(node.args) == 1 and not node.keywords:
            self._note("sqrt_to_power_05")
            return ast.Call(
                func=ast.Name(id="power", ctx=ast.Load()),
                args=[node.args[0], ast.Constant(value=0.5)],
                keywords=[],
            )
        if fn == "inverse" and "power" in self.existing_ops and len(node.args) == 1 and not node.keywords:
            self._note("inverse_to_power_neg1")
            return ast.Call(
                func=ast.Name(id="power", ctx=ast.Load()),
                args=[node.args[0], ast.Constant(value=-1)],
                keywords=[],
            )

        # 10. power(x, 2) -> multiply(x, x) when multiply already exists
        if fn == "power" and "multiply" in self.existing_ops and len(node.args) == 2 and not node.keywords:
            if _const_num(node.args[1]) == 2.0:
                self._note("power2_to_multiply")
                return ast.Call(
                    func=ast.Name(id="multiply", ctx=ast.Load()),
                    args=[node.args[0], copy.deepcopy(node.args[0])],
                    keywords=[],
                )

        # 11. add(a, b) -> subtract(a, subtract(0, b)) ONLY when subtract exists & PPA cap won't break
        if (
            fn == "add"
            and "subtract" in self.existing_ops
            and len(node.args) == 2
            and not node.keywords
            and self._can_add_call(1)
        ):
            self._note("add_to_double_subtract")
            inner_neg = ast.Call(
                func=ast.Name(id="subtract", ctx=ast.Load()),
                args=[ast.Constant(value=0), node.args[1]],
                keywords=[],
            )
            return ast.Call(
                func=ast.Name(id="subtract", ctx=ast.Load()),
                args=[node.args[0], inner_neg],
                keywords=[],
            )

        return node


def compress_expression(
    expr: str,
    *,
    delay: int = 1,
    preserve_ppa_cap: bool = True,
    max_passes: int = 4,
) -> CompressionResult:
    """Apply ZX39697 lossless OP compression while respecting PPA's <=8 call boundary."""
    repaired, _ = repair_expression(expr)
    before = measure_expression_complexity(repaired, delay=delay)
    current = repaired
    all_rules: list[str] = []

    for _ in range(max(1, int(max_passes))):
        tree, used_c_logic = _parse_fastexpr(current)
        ops, total_calls, backfill_calls = _collect_op_counts(tree)
        ppa_calls = max(0, total_calls - backfill_calls)
        simplifier = _LosslessSimplifier(
            ops,
            preserve_ppa_cap=preserve_ppa_cap,
            ppa_calls=ppa_calls,
            genius_distinct=len(ops - _EXEMPT_BACKFILL_OPS),
        )
        new_tree = simplifier.visit(tree)
        ast.fix_missing_locations(new_tree)
        candidate = _unparse_fastexpr_node(new_tree, restore_c_logic=used_c_logic)
        for r in simplifier.rules:
            if r not in all_rules:
                all_rules.append(r)
        if candidate == current:
            break
        current = candidate

    after = measure_expression_complexity(current, delay=delay)
    # Compression must never PUSH an alpha into the Lesson 61 force-route band.
    # Shortening the distinct-operator set is exactly what rules like
    # add_to_double_subtract / strip_monotonic_zscore_in_rank do, so a legal 9-op
    # 3-field alpha can be "optimised" down to 7 ops and become PPA-forced. Refusing
    # the rewrite keeps the expression admissible instead of silently re-routing it.
    if (not before.ppa_forced_route) and after.ppa_forced_route:
        return CompressionResult(
            original=expr,
            compressed=repaired,
            changed=False,
            applied_rules=list(all_rules) + ["ABORT_route_downgrade"],
            before=before,
            after=before,
        )
    return CompressionResult(
        original=expr,
        compressed=current,
        changed=(current != expr),
        applied_rules=all_rules,
        before=before,
        after=after,
    )


__all__ = [
    "ComplexityMetrics",
    "CompressionResult",
    "compress_expression",
    "measure_expression_complexity",
]
