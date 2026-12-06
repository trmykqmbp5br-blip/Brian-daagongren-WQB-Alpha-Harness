"""Deterministic Pre-Simulation Optimization Guard & Negative-Signal Flipper.

Converted from `D:\\打工人\\.agents\\skills\\wq-brain-alpha-optimization-v1\\reference.md`
with conflict-arbitrated thresholds:
  - Operator count ceiling: <= 8 for early stages (Tier 0-2), <= 12 for optimization/fusion.
  - Stage A Fine-Tune Gate: blocks pure numeric parameter tweaks unless parent Sharpe > 1.40 & Fitness > 0.90.
  - Strong negative signal preservation (`CAND_NEG` -> `reverse(expr)`).
  - ATOM single-dataset lock (prevents accidental cross-dataset field mixing unless unlocked).
  - Frequent-operator crowding & Theme A-F diversity diagnostics.
"""
from __future__ import annotations

import ast
import copy
from typing import Any, Iterable

from wqb_harness.core.ast_corrector import (
    _parse_fastexpr,
    count_total_operators,
    estimate_operator_count,
    extract_identifiers,
    repair_expression,
)
from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimResult

THEME_OPERATORS: dict[str, set[str]] = {
    "A_conditional_freeze": {"trade_when", "keep", "if_else", "nan_mask"},
    "B_denoise_backfill": {
        "days_from_last_change",
        "filter",
        "group_backfill",
        "hump",
        "hump_decay",
        "jump_decay",
        "kth_element",
        "last_diff_value",
        "ts_backfill",
    },
    "C_tail_truncation": {
        "clamp",
        "left_tail",
        "nan_out",
        "pasteurize",
        "purify",
        "replace",
        "right_tail",
        "tail",
        "truncate",
        "winsorize",
        "quantile",
        "ts_quantile",
        "normalize",
        "bucket",
    },
    "D_orthogonal_projection": {
        "group_multi_regression",
        "group_vector_neut",
        "group_vector_proj",
        "multi_regression",
        "regression_neut",
        "regression_proj",
        "ts_poly_regression",
        "ts_regression",
        "ts_theilsen",
        "ts_vector_neut",
        "ts_vector_proj",
        "vector_neut",
        "vector_proj",
        "group_neutralize",
    },
    "E_correlation_structure": {
        "ts_co_kurtosis",
        "ts_co_skewness",
        "ts_corr",
        "ts_covariance",
        "ts_partial_corr",
        "ts_triple_corr",
    },
    "F_turnover_scale": {
        "inst_pnl",
        "inst_tvr",
        "one_side",
        "rank_by_side",
        "scale",
        "scale_down",
        "ts_scale",
        "ts_delta_limit",
        "ts_target_tvr_decay",
        "ts_target_tvr_delta_limit",
        "ts_target_tvr_hump",
    },
}

FREQUENT_OPERATORS: set[str] = {
    "ts_sum",
    "ts_mean",
    "rank",
    "zscore",
    "winsorize",
    "ts_std_dev",
    "scale",
    "round",
    "trade_when",
    # P1-5: the glued-together workhorses were missing, so a batch made entirely of
    # backfilled arithmetic counted as "novel" and the >=30% non-frequent rule
    # could never bite.
    "ts_backfill",
    "add",
    "subtract",
    "multiply",
    "divide",
    # P1-5: comparison / boolean operators are trivial syntax, now that
    # extract_identifiers counts infix forms. Without them any trade_when(...) with
    # a condition scored as "novel" purely for using ">".
    # BUG: this listed the synthetic token "compare", which extract_identifiers no
    # longer emits (and which is not a registry operator). The real comparison
    # names are what a trade_when gate actually uses.
    "less",
    "less_equal",
    "greater",
    "greater_equal",
    "equal",
    "not_equal",
    "and",
    "or",
    "not",
}

_HARD_DISQUALIFYING_CHECKS: set[str] = {"CONCENTRATED_WEIGHT", "UNITS"}


def evaluate_explore_batch_diversity(
    expressions: list[str],
    *,
    delay: int = 1,
    known_template_skeletons: set[str] | None = None,
    cooldown_buckets: set[str] | None = None,
    hot_skeleton_counts: dict[str, int] | None = None,
    max_template_ratio: float = 0.50,
    max_bucket_share: float = 0.50,
    min_non_frequent_expr_ratio: float = 0.30,
    min_distinct_themes: int = 2,
    max_skeleton_recent_reuse: int = 4,
    bucket_min_batch_size: int = 1,
    non_frequent_enforce: str = "hard",
) -> dict[str, Any]:
    """T2.2(V10): deterministic AST diversity + local novelty rejection gate.

    Only meaningful for explore mode. The template ratio is judged by comparing
    OPERATOR-TOPOLOGY skeletons to known_template_skeletons (never the AI-authored
    source field), and Shinka-style local novelty rejects cooldown buckets and
    over-reused skeletons outright.
    """
    from wqb_harness.core.expr_shape import expression_shape

    n = len(expressions)
    errors: list[str] = []
    warnings: list[str] = []
    skeletons: list[str] = []
    buckets: list[str] = []
    themes: set[str] = set()
    non_freq = 0
    templates = 0

    known = known_template_skeletons or set()
    cooldown = cooldown_buckets or set()
    hot = hot_skeleton_counts or {}

    for expr in expressions:
        text = str(expr or "")
        # L3: template share and hot-skeleton reuse are judged on the OPERATOR
        # TOPOLOGY skeleton (fields normalised away). Using the field-preserving
        # skeleton let a single template masquerade as dozens of novel ones just by
        # swapping field names.
        try:
            sk = expression_topology_skeleton(text)
        except Exception:
            sk = ""
        skeletons.append(sk)
        if sk in known:
            templates += 1
        try:
            bucket = str(expression_shape(text, delay=int(delay)).get("bucket") or "unparsed")
        except Exception:
            bucket = "unparsed"
        buckets.append(bucket)
        if bucket in cooldown:
            errors.append("explore expression rejected: bucket " + bucket + " is in cooldown")
        reuse = int(hot.get(sk, 0) or 0)
        if reuse >= int(max_skeleton_recent_reuse):
            errors.append("explore expression rejected: skeleton reused " + str(reuse) + " times recently")
        try:
            from wqb_harness.core.ast_corrector import extract_identifiers
            ops, _fields = extract_identifiers(text)
            op_set = {str(o).lower() for o in ops}
        except Exception:
            op_set = set()
        if any(o not in FREQUENT_OPERATORS for o in op_set):
            non_freq += 1
        for theme, op_names in THEME_OPERATORS.items():
            if op_set & {o.lower() for o in op_names}:
                themes.add(theme)

    if n:
        tpl_ratio = templates / n
        if tpl_ratio > float(max_template_ratio):
            errors.append("explore batch template skeleton ratio " + str(round(tpl_ratio, 2)) + " > " + str(max_template_ratio))
        counts: dict[str, int] = {}
        for b in buckets:
            counts[b] = counts.get(b, 0) + 1
        for b, c in counts.items():
            if c / n > float(max_bucket_share):
                msg = "explore bucket " + b + " share " + str(round(c / n, 2)) + " > " + str(max_bucket_share)
                if n >= int(bucket_min_batch_size):
                    errors.append(msg)
                else:
                    warnings.append(msg)
        if non_freq / n < float(min_non_frequent_expr_ratio):
            nf_msg = "explore batch non-frequent operator ratio " + str(round(non_freq / n, 2)) + " < " + str(min_non_frequent_expr_ratio)
            if str(non_frequent_enforce).strip().lower() == "warn":
                warnings.append(nf_msg)
            else:
                errors.append(nf_msg)
        _want_themes = int(min_distinct_themes)
        # Caller opting into <=1 theme (small focused batches) means no hard
        # theme floor: bucket-share / non-freq guards still apply.
        needed = 0 if _want_themes <= 1 else (1 if n < 4 else _want_themes)
        if len(themes) < needed:
            # A bare "covers 1 themes < 2" is unactionable: the theme table lives in
            # this module, which the constitution forbids a mining agent from reading.
            # Name what was found, what each expression contributed, and the cheapest
            # fix - otherwise the only way forward is to bypass the gate entirely.
            per_expr = []
            for expr in expressions:
                try:
                    _ops, _ = extract_identifiers(str(expr or ""))
                    _hit = sorted(
                        name for name, ops in THEME_OPERATORS.items()
                        if {str(o).lower() for o in _ops} & {o.lower() for o in ops}
                    )
                except Exception:  # noqa: BLE001
                    _hit = []
                per_expr.append(str(expr or "")[:40] + "=>" + (",".join(_hit) or "none"))
            # §6.2: the error must be self-explanatory. The theme table lives in
            # THIS module, which the constitution forbids a mining agent from
            # reading, so a bare "covers 0 themes" is a deadlock: the only way
            # forward was to bypass the gate. Name the available families WITH
            # their representative operators.
            def _family_hint(name: str) -> str:
                ops = sorted(THEME_OPERATORS.get(name) or ())
                return name + "(" + "/".join(ops[:4]) + ")"

            missing = sorted(set(THEME_OPERATORS) - themes)
            errors.append(
                "explore batch covers " + str(len(themes)) + " theme(s) < " + str(needed)
                + "; hit=" + (",".join(sorted(themes)) or "none")
                + "; per-expression: " + " | ".join(per_expr[:8])
                + "; available=" + ", ".join(_family_hint(n) for n in sorted(THEME_OPERATORS))
                + "; cheapest fix: add a leg using "
                + ", ".join(_family_hint(n) for n in missing[:3])
            )

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "passed": not errors,
        "template_ratio": (templates / n) if n else 0.0,
        "bucket_counts": {b: buckets.count(b) for b in set(buckets)},
        "themes": sorted(themes),
        "non_frequent_ratio": (non_freq / n) if n else 0.0,
        "rejected_buckets": sorted(cooldown & set(buckets)),
    }



class _NumericMasker(ast.NodeTransformer):
    """Replace numeric constants with a canonical placeholder to compare structural AST skeletons."""

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return ast.Name(id="__NUM__", ctx=ast.Load())
        return node

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:
        node = self.generic_visit(node)
        if (
            isinstance(node, ast.UnaryOp)
            and isinstance(node.op, (ast.USub, ast.UAdd))
            and isinstance(node.operand, ast.Name)
            and node.operand.id == "__NUM__"
        ):
            return ast.Name(id="__NUM__", ctx=ast.Load())
        return node


def expression_structural_skeleton(expr: str) -> str:
    """Return a parameter-invariant structural skeleton string for an expression."""
    repaired, _ = repair_expression(expr)
    tree, _ = _parse_fastexpr(repaired)
    masked = _NumericMasker().visit(copy.deepcopy(tree))
    ast.fix_missing_locations(masked)
    return ast.dump(masked, include_attributes=False)


def expression_topology_skeleton(expr: str) -> str:
    """Operator-topology skeleton: numbers AND field names normalised away.

    L3: ``expression_structural_skeleton`` masks numeric constants but KEEPS field
    names, so swapping one field produced a "brand new" skeleton. The GLB campaign
    reused ``ts_av_diff(ts_min_max_diff(...))`` 46 times out of 74 rows (62%) and
    never tripped the template / hot-skeleton gate, because every copy carried a
    different field name.

    This topology view is what the template-share and hot-skeleton caps must use:
    data fields become ``$F1, $F2, ...`` (first-appearance order), group fields
    collapse to ``$G``, constants to ``__NUM__``.
    """
    from wqb_harness.core.ast_corrector import GROUP_IDENTIFIERS

    group_fields = {str(g).lower() for g in GROUP_IDENTIFIERS}
    repaired, _ = repair_expression(expr)
    tree, _ = _parse_fastexpr(repaired)
    masked = _NumericMasker().visit(copy.deepcopy(tree))

    op_names: set[str] = set()
    for node in ast.walk(masked):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            op_names.add(node.func.id)
    assigned: set[str] = set()
    for node in ast.walk(masked):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assigned.add(target.id)
    kw_names: set[str] = set()
    for node in ast.walk(masked):
        if isinstance(node, ast.Call):
            for kw in node.keywords:
                if kw.arg:
                    kw_names.add(kw.arg)

    field_slots: dict[str, str] = {}

    class _FieldNormalizer(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name):  # noqa: N802 - ast protocol
            name = node.id
            if name == "__NUM__" or name in op_names or name in assigned or name in kw_names:
                return node
            low = name.lower()
            if low in group_fields:
                return ast.Name(id="$G", ctx=node.ctx)
            if low not in field_slots:
                field_slots[low] = f"$F{len(field_slots) + 1}"
            return ast.Name(id=field_slots[low], ctx=node.ctx)

    normalized = _FieldNormalizer().visit(masked)
    ast.fix_missing_locations(normalized)
    return ast.dump(normalized, include_attributes=False)


def is_pure_parameter_finetune(parent_expr: str, child_expr: str) -> bool:
    """Return True if ``child_expr`` has the exact same operator/field AST skeleton as ``parent_expr``."""
    try:
        return expression_structural_skeleton(parent_expr) == expression_structural_skeleton(child_expr)
    except SyntaxError:
        return False


def passes_stage_b_finetune_gate(
    parent_sharpe: float | None,
    parent_fitness: float | None,
    *,
    min_sharpe: float = 1.40,
    min_fitness: float = 0.90,
    cfg: dict[str, Any] | None = None,
) -> bool:
    """Return True iff the parent qualifies for Stage B parameter fine-tuning.

    T07: thresholds fall back to official LOW_SHARPE/LOW_FITNESS limits when a config
    is supplied, multiplied by the configured factors (default 1.0).
    """
    if parent_sharpe is None or parent_fitness is None:
        return False
    guard_cfg = (cfg or {}).get("optimization_guard", {})
    mult_sharpe = float(guard_cfg.get("stage_a_sharpe_mult", 1.0))
    mult_fitness = float(guard_cfg.get("stage_a_fitness_mult", 1.0))
    return float(parent_sharpe) > min_sharpe * mult_sharpe and float(parent_fitness) > min_fitness * mult_fitness


def check_candidate_optimization_guard(
    *,
    parent_expr: str | None,
    child_expr: str,
    stage: str = "optimize",
    parent_sharpe: float | None = None,
    parent_fitness: float | None = None,
    allowed_dataset_fields: Iterable[str] | None = None,
    atom_single_dataset_lock: bool | None = None,
    require_core_field_retention: bool = True,
    cfg: dict[str, Any] | None = None,
) -> tuple[bool, list[str], list[str]]:
    """Run deterministic pre-simulation optimization guards on a candidate expression.

    Returns:
        ``(passed, blocking_errors, soft_warnings)``
    """
    full_cfg = cfg if cfg is not None else load_settings()
    anti_cfg = full_cfg.get("anti_overfit_and_dedup", {})

    max_op_early = int(anti_cfg.get("max_operator_count_early", 8))
    max_op_opt = int(anti_cfg.get("max_operator_count_optimize", 12))
    op_limit = max_op_early if stage in {"seed", "early", "tier0", "tier1", "tier2"} else max_op_opt
    max_total_ops = int(anti_cfg.get("max_total_operator_count", 20))
    atom_lock = (
        bool(atom_single_dataset_lock)
        if atom_single_dataset_lock is not None
        else bool(anti_cfg.get("atom_single_dataset_lock", True))
    )

    errors: list[str] = []
    warnings: list[str] = []

    try:
        repaired_child, _ = repair_expression(child_expr)
        _, child_fields = extract_identifiers(repaired_child)
        op_count = estimate_operator_count(repaired_child)
        total_op_count = count_total_operators(repaired_child)
    except SyntaxError as exc:
        return False, [f"SyntaxError: {exc.msg}"], []

    if op_count > op_limit:
        errors.append(f"Operator count {op_count} exceeds {stage} ceiling ({op_limit})")
    if max_total_ops > 0 and total_op_count > max_total_ops:
        errors.append(f"Total operator count {total_op_count} exceeds ceiling ({max_total_ops})")

    if parent_expr:
        try:
            repaired_parent, _ = repair_expression(parent_expr)
            _, parent_fields = extract_identifiers(repaired_parent)
        except SyntaxError:
            parent_fields = set()

        if require_core_field_retention and parent_fields and not (child_fields & parent_fields):
            errors.append(
                f"Core field freeze violated: child retained none of parent core fields {sorted(parent_fields)}"
            )

        if not passes_stage_b_finetune_gate(parent_sharpe, parent_fitness, cfg=full_cfg):
            if is_pure_parameter_finetune(parent_expr, child_expr):
                errors.append(
                    "Stage A forbids pure parameter fine-tuning when parent has not reached "
                    "Sharpe > 1.40 and Fitness > 0.90; apply a structural upgrade."
                )

    if atom_lock and allowed_dataset_fields is not None:
        allowed_set = set(allowed_dataset_fields)
        cross_fields = sorted(child_fields - allowed_set)
        if cross_fields:
            errors.append(
                f"ATOM single-dataset lock violated by cross-dataset fields: {cross_fields}. "
                "Unlock deep/fusion mode explicitly to mix datasets."
            )

    return len(errors) == 0, errors, warnings


def analyze_batch_theme_diversity(expressions: list[str]) -> dict[str, Any]:
    """Analyze Theme A-F coverage and frequent-operator crowding across a 4- or 8-expression batch."""
    covered_themes: set[str] = set()
    freq_counts: dict[str, int] = {}

    for expr in expressions:
        try:
            ops, _ = extract_identifiers(expr)
        except SyntaxError:
            continue
        for theme_name, theme_ops in THEME_OPERATORS.items():
            if ops & theme_ops:
                covered_themes.add(theme_name)
        for op in (ops & FREQUENT_OPERATORS):
            freq_counts[op] = freq_counts.get(op, 0) + 1

    # Scale original 8-slot rule (max 2 repeats, >=4 themes) proportionally for 4-slot batches
    batch_n = max(1, len(expressions))
    max_repeats = max(2, (batch_n + 1) // 2)
    min_themes = 2 if batch_n <= 4 else 4

    crowded_ops = {op: cnt for op, cnt in freq_counts.items() if cnt > max_repeats}
    warnings: list[str] = []
    if len(covered_themes) < min_themes:
        warnings.append(
            f"Low operator theme diversity: covered {len(covered_themes)}/{min_themes} themes ({sorted(covered_themes)})"
        )
    if crowded_ops:
        warnings.append(f"Frequent operators over-represented in batch: {crowded_ops}")

    return {
        "covered_themes": sorted(covered_themes),
        "frequent_operator_counts": freq_counts,
        "crowded_operators": crowded_ops,
        "warnings": warnings,
    }


def extract_negative_signal_flips(
    results: Iterable[SimResult | dict[str, Any]],
    *,
    max_neg_sharpe: float = -1.20,
    max_neg_fitness: float = -0.50,
) -> list[dict[str, Any]]:
    """Identify strong negative signals (`CAND_NEG`) and return `CAND_SHORTFLIP` `reverse(expr)` items."""
    flips: list[dict[str, Any]] = []
    seen_exprs: set[str] = set()

    for item in results:
        if isinstance(item, SimResult):
            sharpe = item.sharpe
            fitness = item.fitness
            expr = item.expression
            checks = item.checks or []
            alpha_id = item.alpha_id
        else:
            sharpe = item.get("sharpe")
            fitness = item.get("fitness")
            expr = str(item.get("expression") or "")
            checks = item.get("checks") or []
            alpha_id = item.get("alpha_id")

        if sharpe is None or fitness is None or not expr.strip():
            continue
        if float(sharpe) > max_neg_sharpe or float(fitness) > max_neg_fitness:
            continue

        # Ensure no hard disqualifier (weight explosion or unit mismatch)
        has_hard_disqualifier = any(
            isinstance(c, dict)
            and str(c.get("result", "")).upper() == "FAIL"
            and str(c.get("name", "")).upper() in _HARD_DISQUALIFYING_CHECKS
            for c in checks
        )
        if has_hard_disqualifier:
            continue

        flipped = f"reverse({expr.strip()})"
        if flipped not in seen_exprs:
            seen_exprs.add(flipped)
            flips.append(
                {
                    "source_alpha_id": alpha_id,
                    "source_expression": expr.strip(),
                    "source_sharpe": float(sharpe),
                    "source_fitness": float(fitness),
                    "flipped_expression": flipped,
                    "label": "CAND_SHORTFLIP",
                }
            )
    return flips
