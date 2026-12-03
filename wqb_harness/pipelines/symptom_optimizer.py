"""Task 4: Symptom Diagnoser & config-driven convergent/exploration Optimizer.

Slot counts (2+2 by default) live in settings.yaml -> symptom_optimizer and are
resolved per-envelope by :func:`resolve_slot_split`; Pydantic only validates
per-slot semantics so historical 3+1 envelopes stay ingestible.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from wqb_harness.core.ast_corrector import (
    check_same_axis_neutralization,
    load_operator_whitelist,
    repair_and_validate,
)
from wqb_harness.core.batch_policy import MIN_BATCH_SIZE, chunk_expressions, resolve_batch_size
from wqb_harness.core.config import DEFAULT_DATA_DIR, get_region_config, load_settings
from wqb_harness.core.gates import evaluate_ra_checks
from wqb_harness.core.kb_store import KBStore, normalize_symptom_code
from wqb_harness.core.local_corr import compute_local_self_corr
from wqb_harness.core.models import SimSettings
from wqb_harness.core.optimization_guard import check_candidate_optimization_guard
from wqb_harness.core.prompts import sanitize_fields_for_prompt
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.core.task_exchange import TaskExchange, TaskResultValidationError
from wqb_harness.core.wqb_adapter import WQBAdapter
from wqb_harness.pipelines.enhancer import SimBudgetTracker

logger = logging.getLogger(__name__)

def resolve_slot_split(
    cfg: dict[str, Any],
    *,
    total_slots: int = 4,
    available_prescriptions: int = 0,
) -> tuple[int, int]:
    """Resolve (convergent, exploration) slot counts from config + KB availability.

    Default 2+2 for a 4-slot batch, 4+4 for 8. When `adaptive_slot_fallback`
    is on and the current mother matched fewer prescriptions than the target
    convergent count, the remainder is handed to free exploration (1+3 / 0+4)
    so the AI is not forced to pad weak KB templates.
    """
    opt = cfg.get("symptom_optimizer") or {}
    base_conv = int(opt.get("convergent_slots", 2))
    base_exp = int(opt.get("exploration_slots", 2))
    scale = max(1, int(total_slots) // max(1, base_conv + base_exp))
    target_conv = min(int(total_slots), base_conv * scale)
    if bool(opt.get("adaptive_slot_fallback", True)):
        target_conv = min(target_conv, max(0, int(available_prescriptions)))
    return target_conv, int(total_slots) - target_conv


_SYMPTOM_PRIORITY: list[str] = [
    "LOW_SUB_UNIVERSE_SHARPE",
    "LOW_ROBUST_UNIVERSE_SHARPE",
    "LOW_2Y_SHARPE",
    "IS_LADDER_SHARPE",
    "HIGH_TURNOVER",
    "CONCENTRATED_WEIGHT",
    "PROD_CORRELATION",
    "SELF_CORRELATION",
    "LOW_MARGIN",
    "LOW_FITNESS",
    "WEAK_SHARPE_WITH_POTENTIAL",
]


class OptimizationSlot(BaseModel):
    """Single slot inside a 4-slot or 8-slot symptom-driven optimization response."""

    slot_index: int = Field(..., ge=1, le=8)
    slot_type: Literal["convergent", "exploration"]
    prescription_id: str | None = None
    tactic_signature: str = Field(..., min_length=1)
    expression: str = Field(..., min_length=1)
    rationale: str = Field(..., min_length=1)


class OptimizationBatchResponse(BaseModel):
    """4- or 8-slot optimization schema; slot COUNT split is validated at ingest.

    The Pydantic layer only enforces per-slot semantics so that historical 3+1 /
    6+2 envelopes remain valid. The exact convergent/exploration split for this
    mother comes from `expected_*_slots` in the envelope context and is checked
    by `ingest_optimize` / `ingest_evolve_task`.
    """

    shared_settings_override: dict[str, Any] = Field(default_factory=dict)
    slots: list[OptimizationSlot] = Field(..., min_length=4, max_length=8)

    @model_validator(mode="after")
    def _validate_slot_semantics(self) -> "OptimizationBatchResponse":
        n_total = len(self.slots)
        if n_total not in (4, 8):
            raise ValueError(f"Optimization batch must contain exactly 4 or 8 slots, got {n_total}")

        ordered = sorted(self.slots, key=lambda s: s.slot_index)
        expected_indices = list(range(1, n_total + 1))
        indices = [s.slot_index for s in ordered]
        if indices != expected_indices:
            raise ValueError(f"slots must have slot_index {expected_indices} exactly, got {indices}")

        for slot in ordered:
            if slot.slot_type == "convergent":
                if not slot.prescription_id or not slot.prescription_id.strip():
                    raise ValueError(
                        f"Convergent slot {slot.slot_index} must cite a non-empty prescription_id from the task menu"
                    )
            elif slot.slot_type == "exploration":
                if slot.prescription_id is not None and slot.prescription_id.strip():
                    raise ValueError(
                        f"Exploration slot {slot.slot_index} must set prescription_id to null/None"
                    )

        self.slots = ordered
        return self


class OptimizationIngestSummary(BaseModel):
    """Structured summary returned after simulating and Delta-Gating an optimization batch."""

    task_id: str
    parent_alpha_id: str
    symptom_code: str
    sims_spent: int = 4
    run_ids: list[int] = Field(default_factory=list)
    delta_gate_passed_count: int = 0
    promoted_blockers: list[str] = Field(default_factory=list)
    child_alpha_ids: list[str] = Field(default_factory=list)


def diagnose_alpha_symptoms(
    alpha_row: dict[str, Any],
    region_cfg: dict[str, Any],
    cfg: dict[str, Any] | None = None,
) -> list[str]:
    """Deterministically diagnose prioritized symptom codes from RA checks, margin, and Sharpe."""
    full_cfg = cfg if cfg is not None else load_settings()
    strict_names = set(full_cfg.get("ra_strict_check_names", []))
    supported = set(full_cfg.get("symptom_optimizer", {}).get("supported_symptoms", _SYMPTOM_PRIORITY))
    min_parent_sharpe = float(full_cfg.get("symptom_optimizer", {}).get("min_parent_sharpe", 0.80))

    raw_checks = alpha_row.get("checks_json")
    checks: list[dict[str, Any]] = []
    if isinstance(raw_checks, str) and raw_checks.strip():
        try:
            checks = json.loads(raw_checks)
        except json.JSONDecodeError:
            checks = []
    elif isinstance(raw_checks, list):
        checks = raw_checks

    _, failed_names, _ = evaluate_ra_checks(checks, strict_names)
    detected: set[str] = set()

    for name in failed_names:
        norm = normalize_symptom_code(name)
        if norm in supported:
            detected.add(norm)

    for chk in checks or []:
        if not isinstance(chk, dict):
            continue
        cname = normalize_symptom_code(str(chk.get("name") or ""))
        cres = str(chk.get("result") or "").strip().upper()
        if cname == "PROD_CORRELATION" and cres in {"FAIL", "WARNING"} and "PROD_CORRELATION" in supported:
            detected.add("PROD_CORRELATION")

    prod_corr_val = alpha_row.get("prod_corr")
    if prod_corr_val is not None and float(prod_corr_val) >= 0.65 and "PROD_CORRELATION" in supported:
        detected.add("PROD_CORRELATION")

    margin_val = alpha_row.get("margin")
    margin_min = float(region_cfg.get("margin_min_bps", 10.0))
    if margin_val is not None and float(margin_val) < margin_min and "LOW_MARGIN" in supported:
        detected.add("LOW_MARGIN")

    sharpe_val = alpha_row.get("sharpe")
    if (
        not detected
        and sharpe_val is not None
        and min_parent_sharpe <= float(sharpe_val) < 1.25
        and "WEAK_SHARPE_WITH_POTENTIAL" in supported
    ):
        detected.add("WEAK_SHARPE_WITH_POTENTIAL")

    ordered = [sym for sym in _SYMPTOM_PRIORITY if sym in detected]
    # Also include any additional supported symptoms not in static priority list
    for sym in sorted(detected):
        if sym not in ordered:
            ordered.append(sym)
    return ordered[:2]


def build_failure_attribution(
    alpha_row: dict[str, Any],
    region_cfg: dict[str, Any],
    probe_profiles: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build attribution-first diagnostic summary (failed checks, yearly stability, field probes)."""
    raw_checks = alpha_row.get("checks_json")
    checks: list[dict[str, Any]] = []
    if isinstance(raw_checks, str) and raw_checks.strip():
        try:
            checks = json.loads(raw_checks) or []
        except Exception:
            checks = []
    elif isinstance(raw_checks, list):
        checks = raw_checks

    failed_checks: list[dict[str, Any]] = []
    for c in checks:
        if not isinstance(c, dict):
            continue
        res = str(c.get("result") or "").strip().upper()
        if res not in {"FAIL", "WARNING"}:
            continue
        val = c.get("value")
        lim = c.get("limit")
        gap: float | None = None
        if isinstance(val, (int, float)) and isinstance(lim, (int, float)):
            gap = round(float(val) - float(lim), 4)
        failed_checks.append(
            {
                "name": str(c.get("name") or "").upper(),
                "result": res,
                "value": val,
                "limit": lim,
                "gap": gap,
            }
        )

    raw_yearly = alpha_row.get("yearly_stats_json")
    yearly: list[dict[str, Any]] = []
    if isinstance(raw_yearly, str) and raw_yearly.strip():
        try:
            yearly = json.loads(raw_yearly) or []
        except Exception:
            yearly = []
    elif isinstance(raw_yearly, list):
        yearly = raw_yearly

    sharpes_by_year: list[float] = []
    for y in yearly:
        if isinstance(y, dict) and y.get("sharpe") is not None:
            try:
                sharpes_by_year.append(float(y["sharpe"]))
            except (TypeError, ValueError):
                pass

    yearly_summary = {
        "years_count": len(sharpes_by_year),
        "negative_sharpe_years": sum(1 for s in sharpes_by_year if s < 0.0),
        "recent_2y_sharpe": round(sum(sharpes_by_year[-2:]) / len(sharpes_by_year[-2:]), 3) if sharpes_by_year[-2:] else None,
        "early_sharpe": round(sum(sharpes_by_year[:-2]) / len(sharpes_by_year[:-2]), 3) if sharpes_by_year[:-2] else None,
    }

    field_diagnostics: list[dict[str, Any]] = []
    if probe_profiles:
        expr_str = str(alpha_row.get("canonical_expression") or alpha_row.get("expression") or "")
        try:
            from wqb_harness.core.ast_corrector import extract_identifiers
            _, used_fields = extract_identifiers(expr_str)
        except Exception:
            used_fields = set()
        for fid in sorted(used_fields):
            prof = probe_profiles.get(fid)
            if prof:
                field_diagnostics.append(
                    {
                        "field_id": fid,
                        "coverage": prof.get("coverage"),
                        "update_frequency": prof.get("update_frequency"),
                        "has_outliers": bool(prof.get("has_outliers", False)),
                    }
                )

    return {
        "failed_or_warning_checks": failed_checks,
        "yearly_summary": yearly_summary,
        "margin_min_bps": float(region_cfg.get("margin_min_bps", 10.0)),
        "field_diagnostics": field_diagnostics,
    }


class SymptomOptimizerPipeline:
    """Zero-Key symptom-driven constrained optimizer enforcing 3 convergent + 1 exploration slots."""

    def __init__(
        self,
        adapter: WQBAdapter,
        storage: StorageManager,
        kb_store: KBStore,
        exchange: TaskExchange,
        *,
        config: dict[str, Any] | None = None,
    ) -> None:
        self.adapter = adapter
        self.storage = storage
        self.kb_store = kb_store
        self.exchange = exchange
        self.cfg = config if config is not None else load_settings()

    def _resolve_op_whitelist(self) -> set[str]:
        ast_cfg = self.cfg.get("ast_and_vector", {})
        basic = set(ast_cfg.get("bare_signal_basic_ops", []))
        vecs = set(ast_cfg.get("default_vec_ops", []))
        reg_path = getattr(self.adapter, "operators_cache_path", DEFAULT_DATA_DIR / "operators_registry.json")
        reg = load_operator_whitelist(reg_path)
        return (reg | vecs) if reg else (basic | vecs | {"winsorize", "hump", "group_zscore", "quantile", "bucket"})

    def _select_parent_alpha(
        self,
        region: str,
        dataset_id: str,
        *,
        alpha_id: str | None = None,
    ) -> dict[str, Any] | None:
        opt_cfg = self.cfg.get("symptom_optimizer", {})
        min_sharpe = float(opt_cfg.get("min_parent_sharpe", 0.80))
        max_rounds = int(opt_cfg.get("max_rounds_per_parent", 2))
        parent_rank_by = str(opt_cfg.get("parent_rank_by", "portfolio_score"))

        if alpha_id:
            row = self.storage.get_alpha_by_id(alpha_id)
            if row is None:
                raise ValueError(f"Parent alpha '{alpha_id}' not found in alphas_record")
            rounds_done = self.storage.count_optimization_rounds(alpha_id)
            if rounds_done >= max_rounds:
                raise ValueError(
                    f"Parent alpha '{alpha_id}' has already reached max_rounds_per_parent={max_rounds}"
                )
            return row

        candidates = self.storage.fetch_alphas_by_tier(
            region=region,
            dataset_id=dataset_id,
            exclude_tiers=[9],
            min_sharpe=min_sharpe,
            unaudited_only=True,
        )
        region_cfg = get_region_config(self.cfg, region)
        if parent_rank_by == "portfolio_score":
            candidates = sorted(
                candidates,
                key=lambda r: (r.get("portfolio_score") is not None, r.get("portfolio_score") or 0.0),
                reverse=True,
            )

        # Prefer candidates with concrete diagnosed symptoms & remaining rounds
        fallback_row: dict[str, Any] | None = None
        for row in candidates:
            aid = row.get("alpha_id")
            if not aid:
                continue
            if self.storage.count_optimization_rounds(str(aid)) >= max_rounds:
                continue
            syms = diagnose_alpha_symptoms(row, region_cfg, self.cfg)
            if syms:
                return row
            if fallback_row is None:
                fallback_row = row
        return fallback_row

    def _fetch_companion_fields(
        self,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        *,
        limit: int = 15,
    ) -> list[dict[str, str]]:
        tiers = self.storage.get_submitted_field_tiers(region)
        banned = set(tiers["banned_90d"])
        min_cov = float(self.cfg.get("phase2", {}).get("field_min_coverage", 0.50))
        try:
            raw_fields = self.adapter.get_datafields(region, delay, universe, dataset_id)
        except Exception:
            return []

        eligible: list[dict[str, Any]] = []
        for f in raw_fields:
            fid = str(f.get("id", "")).strip()
            if not fid or fid in banned:
                continue
            desc = str(f.get("description", "") or "").strip()
            if not desc:
                continue
            cov = f.get("coverage")
            if cov is not None:
                try:
                    if float(cov) < min_cov:
                        continue
                except (TypeError, ValueError):
                    pass
            eligible.append(f)

        eligible.sort(key=lambda item: str(item["id"]))
        return sanitize_fields_for_prompt(eligible[:limit])

    def prepare_optimize(
        self,
        *,
        region: str,
        dataset_id: str,
        category: str = "",
        alpha_id: str | None = None,
        atom_single_dataset_lock: bool | None = None,
        batch_slots: int = 4,
        dry_run: bool = False,
    ) -> Path | None:
        """Select parent alpha, diagnose symptoms, retrieve KB prescriptions + blockers, and export task."""
        if batch_slots not in (4, 8):
            raise ValueError(f"batch_slots must be 4 or 8, got {batch_slots}")
        reg_upper = region.upper()
        cat_clean = category or dataset_id
        region_cfg = get_region_config(self.cfg, reg_upper)

        parent_row = self._select_parent_alpha(reg_upper, dataset_id, alpha_id=alpha_id)
        if parent_row is None:
            logger.info("[SymptomOpt] No eligible parent alpha found for %s/%s.", reg_upper, dataset_id)
            return None

        atom_escape = False
        try:
            from wqb_harness.pipelines.auto_evolve_payout import detect_atom_escape_datasets
            atom_escape = dataset_id in detect_atom_escape_datasets(
                self.storage, region=reg_upper, delay=int(parent_row.get("delay", 1)),
            )
        except Exception:
            atom_escape = False

        if atom_single_dataset_lock is not None:
            atom_lock = bool(atom_single_dataset_lock)
        elif atom_escape:
            atom_lock = False
        else:
            atom_lock = bool(self.cfg.get("anti_overfit_and_dedup", {}).get("atom_single_dataset_lock", True))

        parent_aid = str(parent_row["alpha_id"])
        symptoms = diagnose_alpha_symptoms(parent_row, region_cfg, self.cfg)
        primary_symptom = symptoms[0] if symptoms else "WEAK_SHARPE_WITH_POTENTIAL"
        rounds_done = self.storage.count_optimization_rounds(parent_aid)

        kb_res = self.kb_store.retrieve_for_symptom(
            region=reg_upper,
            category=cat_clean,
            symptom=primary_symptom,
            query_hint=str(parent_row.get("canonical_expression") or parent_row.get("expression") or ""),
        )
        # If no prescriptions matched WEAK_SHARPE_WITH_POTENTIAL, pull baseline prescriptions for fallback
        prescriptions = list(kb_res.prescriptions)
        if not prescriptions:
            fallback_kb = self.kb_store.retrieve_for_symptom(
                region=reg_upper, category=cat_clean, symptom="LOW_SUB_UNIVERSE_SHARPE"
            )
            prescriptions = list(fallback_kb.prescriptions)

        companion_fields = self._fetch_companion_fields(
            reg_upper,
            int(parent_row.get("delay", 1)),
            str(parent_row.get("universe", "TOP3000")),
            dataset_id,
            limit=15,
        )
        if not atom_lock:
            try:
                with self.storage._connect() as conn:
                    other_rows = conn.execute(
                        """
                        SELECT field_id, description FROM datafields_cache
                        WHERE region = ? AND delay = ? AND dataset_id != ?
                          AND description IS NOT NULL AND description != ''
                        LIMIT 10
                        """,
                        (reg_upper, int(parent_row.get("delay", 1)), dataset_id),
                    ).fetchall()
                seen_cf = {str(c.get("id")) for c in companion_fields}
                for fid_r, desc_r in other_rows:
                    if str(fid_r) not in seen_cf:
                        companion_fields.append({"id": str(fid_r), "description": str(desc_r)})
            except Exception:
                pass

        evo_sample = self.storage.sample_evolution_context(reg_upper, top_k=5, random_k=20)
        evolution_benchmarks = {
            "top_benchmarks": [
                {
                    "alpha_id": r.get("alpha_id"),
                    "expression": r.get("expression"),
                    "sharpe": r.get("sharpe"),
                    "fitness": r.get("fitness"),
                    "fail_ra_count": r.get("fail_ra_count"),
                    "prod_corr": r.get("prod_corr"),
                }
                for r in evo_sample.get("top_benchmarks", [])
            ],
            "random_history": [
                {
                    "alpha_id": r.get("alpha_id"),
                    "expression": r.get("expression"),
                    "sharpe": r.get("sharpe"),
                    "fitness": r.get("fitness"),
                    "fail_ra_count": r.get("fail_ra_count"),
                    "prod_corr": r.get("prod_corr"),
                }
                for r in evo_sample.get("random_history", [])
            ],
        }
        crowded_list: list[str] = []
        crowded_path = Path(self.storage.db_path).parent / "prodcorr_crowded_families.json"
        if crowded_path.is_file():
            try:
                cdata = json.loads(crowded_path.read_text(encoding="utf-8"))
                if isinstance(cdata, dict):
                    crowded_list = [str(k) for k in cdata.keys()][:20]
            except Exception:
                pass
        prodcorr_feedback = {
            "parent_prod_corr": parent_row.get("prod_corr"),
            "crowded_families": crowded_list,
            "atom_escape_triggered": atom_escape,
        }
        all_dataset_field_ids: list[str] = []
        try:
            raw_ds_fields = self.adapter.get_datafields(
                reg_upper,
                int(parent_row.get("delay", 1)),
                str(parent_row.get("universe", "TOP3000")),
                dataset_id,
            )
            all_dataset_field_ids = sorted({str(f.get("id", "")).strip() for f in raw_ds_fields if f.get("id")})
        except Exception:
            all_dataset_field_ids = []

        allowed_pids = [p.prescription_id for p in prescriptions]
        blocked_sigs = [b.tactic_signature for b in kb_res.blockers]
        exp_conv, exp_exp = resolve_slot_split(
            self.cfg, total_slots=batch_slots,
            available_prescriptions=len(prescriptions),
        )
        parent_expr_str = str(parent_row.get("canonical_expression") or parent_row["expression"])
        probe_map = {
            str(p["field_id"]): dict(p)
            for p in self.storage.get_field_probe_profiles(region=reg_upper, dataset_id=dataset_id)
            if p.get("field_id")
        }
        attribution = build_failure_attribution(parent_row, region_cfg, probe_map)

        env = self.exchange.create_envelope(
            task_type="symptom_optimization",
            context={
                "region": reg_upper,
                "category": cat_clean,
                "dataset_id": dataset_id,
                "parent_alpha_id": parent_aid,
                "parent_expression": parent_expr_str,
                "parent_tier": int(parent_row.get("tier", 0)),
                "atom_single_dataset_lock": atom_lock,
                "batch_slots": batch_slots,
                "expected_convergent_slots": exp_conv,
                "expected_exploration_slots": exp_exp,
                "dataset_field_ids": all_dataset_field_ids,
                "parent_settings": {
                    "region": parent_row["region"],
                    "universe": parent_row["universe"],
                    "delay": int(parent_row["delay"]),
                    "neutralization": parent_row["neutralization"],
                    "decay": int(parent_row["decay"]),
                    "truncation": float(parent_row["truncation"]),
                    "max_trade": parent_row.get("max_trade", "OFF"),
                },
                "parent_metrics": {
                    "sharpe": parent_row.get("sharpe"),
                    "fitness": parent_row.get("fitness"),
                    "margin_bps": parent_row.get("margin"),
                    "fail_ra_count": int(parent_row.get("fail_ra_count", 0)),
                    "self_corr": parent_row.get("self_corr"),
                },
                "diagnosed_symptoms": symptoms or [primary_symptom],
                "primary_symptom": primary_symptom,
                "round_number": rounds_done + 1,
                "allowed_prescription_ids": allowed_pids,
                "blocked_tactic_signatures": blocked_sigs,
                "kb_pyramid": self.kb_store.build_pyramid_context(
                    region=reg_upper,
                    delay=int(parent_row["delay"]),
                    category=cat_clean,
                    slot_type=str(parent_row.get("slot_type") or "RA"),
                    query_hint="symptom_optimization",
                ),
            },
            instructions=[
                f"Design EXACTLY {batch_slots} child expressions sharing one shared_settings.",
                f"Produce {exp_conv} convergent + {exp_exp} exploration slots (context.expected_convergent_slots + expected_exploration_slots); "
                + ("No KB prescription matched; use the exploration slots for free structured exploration."
                   if exp_conv == 0 else
                   "Convergent slots must cite an allowed prescription_id from payload.prescriptions."),
                "Do NOT perform pure numeric parameter fine-tuning unless parent Sharpe > 1.40 & Fitness > 0.90; apply structural upgrades.",
                "Every exploration slot MUST have slot_type='exploration' and prescription_id=null; may use companion_fields.",
                f"ATOM single-dataset lock is {'ENABLED (only same-dataset fields allowed)' if atom_lock else 'UNLOCKED'}.",
                "NEVER use any tactic_signature listed in payload.blockers, and avoid same-axis double neutralization.",
                "Return strict JSON matching output_schema.",
            ],
            payload={
                "parent_alpha": {
                    "alpha_id": parent_aid,
                    "expression": parent_expr_str,
                    "sharpe": parent_row.get("sharpe"),
                    "fitness": parent_row.get("fitness"),
                    "turnover": parent_row.get("turnover"),
                    "margin_bps": parent_row.get("margin"),
                    "fail_ra_count": int(parent_row.get("fail_ra_count", 0)),
                    "diagnosed_symptoms": symptoms or [primary_symptom],
                },
                "failure_attribution": attribution,
                "prescriptions": [p.model_dump() for p in prescriptions],
                "blockers": [b.model_dump() for b in kb_res.blockers],
                "companion_fields_for_slot4": companion_fields,
                "evolution_benchmarks": evolution_benchmarks,
                "prodcorr_feedback": prodcorr_feedback,
            },
            response_model=OptimizationBatchResponse,
        )
        dry_flag = f"--max-sims {batch_slots} --dry-run" if dry_run else f"--max-sims {batch_slots}"
        task_path = self.exchange.write_task(env, extra_ingest_flags=dry_flag)
        logger.info(
            "[SymptomOpt] Prepared opt task for parent=%s symptom=%s (prescriptions=%d, blockers=%d) -> %s",
            parent_aid,
            primary_symptom,
            len(prescriptions),
            len(kb_res.blockers),
            task_path,
        )
        return task_path

    def ingest_optimize(
        self,
        *,
        result_path: Path,
        budget: SimBudgetTracker,
        task_path: Path | None = None,
        dry_run: bool = False,
    ) -> OptimizationIngestSummary:
        """Strictly validate 3+1 slots, submit the batch, record runs & trigger Delta Gate."""
        resolved_task = task_path if task_path is not None else self.exchange.find_matching_task_path(result_path)
        if resolved_task is None or not resolved_task.is_file():
            raise TaskResultValidationError(
                f"Could not locate matching opt_task_*.json for {result_path}. Pass --task explicitly."
            )

        envelope = self.exchange.load_envelope(resolved_task)
        parsed = self.exchange.load_and_validate_result(result_path, OptimizationBatchResponse)

        ctx = envelope.context
        region_upper = str(ctx["region"]).upper()
        category = str(ctx.get("category") or ctx["dataset_id"])
        dataset_id = str(ctx["dataset_id"])
        parent_aid = str(ctx["parent_alpha_id"])
        parent_tier = int(ctx.get("parent_tier", 0))
        primary_symptom = str(ctx["primary_symptom"]).upper()
        allowed_pids = set(ctx.get("allowed_prescription_ids") or [])
        blocked_sigs = {str(s).strip().lower() for s in (ctx.get("blocked_tactic_signatures") or [])}

        # Validate the envelope-declared convergent/exploration split. Historical
        # envelopes without the keys fall back to resolve_slot_split() using config
        # and the allowed prescription count (never a hard-coded 3+1).
        # Only enforce when the envelope explicitly declares the split. Historical
        # envelopes (3+1 / 6+2) have no keys and stay ingestible unchanged.
        if "expected_convergent_slots" in ctx and "expected_exploration_slots" in ctx:
            exp_conv = int(ctx["expected_convergent_slots"])
            exp_exp = int(ctx["expected_exploration_slots"])
            got_conv = sum(1 for s in parsed.slots if s.slot_type == "convergent")
            got_exp = sum(1 for s in parsed.slots if s.slot_type == "exploration")
            if (got_conv, got_exp) != (exp_conv, exp_exp):
                raise TaskResultValidationError(
                    f"Slot split mismatch: expected {exp_conv} convergent + {exp_exp} exploration "
                    f"slots, got {got_conv} + {got_exp}"
                )

        # Enforce max_rounds_per_parent before spending quota
        max_rounds = int(self.cfg.get("symptom_optimizer", {}).get("max_rounds_per_parent", 2))
        if self.storage.count_optimization_rounds(parent_aid) >= max_rounds:
            raise TaskResultValidationError(
                f"Parent alpha '{parent_aid}' already reached max_rounds_per_parent={max_rounds}; cannot optimize further."
            )

        # Build shared SimSettings (all 4 slots MUST share one SimSettings)
        base_settings_dict = dict(ctx["parent_settings"])
        for k, v in (parsed.shared_settings_override or {}).items():
            if k in {"neutralization", "decay", "truncation", "max_trade"} and v is not None:
                base_settings_dict[k] = v
        shared_settings = SimSettings(**base_settings_dict)

        op_whitelist = self._resolve_op_whitelist()
        parent_expr_ctx = str(
            ctx.get("parent_expression")
            or (envelope.payload.get("parent_alpha") or {}).get("expression")
            or ""
        )
        parent_metrics_ctx = ctx.get("parent_metrics") or {}
        atom_lock_ctx = bool(ctx.get("atom_single_dataset_lock", True))
        ds_field_ids = list(ctx.get("dataset_field_ids") or [])
        # Include parent core fields in allowed dataset set so synthetic test fields always pass ATOM lock
        if ds_field_ids and parent_expr_ctx:
            try:
                from wqb_harness.core.ast_corrector import extract_identifiers as _ext_ids

                _, p_flds = _ext_ids(parent_expr_ctx)
                ds_field_ids = sorted(set(ds_field_ids) | p_flds)
            except Exception:
                pass

        validation_errors: list[str] = []
        repaired_exprs: list[str] = []
        md5_hashes: list[str] = []

        for slot in parsed.slots:
            if slot.slot_type == "convergent" and allowed_pids and slot.prescription_id not in allowed_pids:
                validation_errors.append(
                    f"Slot {slot.slot_index}: prescription_id '{slot.prescription_id}' is NOT in allowed task menu {sorted(allowed_pids)}"
                )

            if slot.tactic_signature.strip().lower() in blocked_sigs:
                validation_errors.append(
                    f"Slot {slot.slot_index}: tactic_signature '{slot.tactic_signature}' is blacklisted in Layer 1 Blockers"
                )

            syn = repair_and_validate(slot.expression, allowed_operators=op_whitelist)
            if not syn.valid:
                validation_errors.append(f"Slot {slot.slot_index}: AST/operator check failed: {'; '.join(syn.errors)}")
                continue

            repaired = syn.repaired_expression
            guard_ok, guard_errs, _ = check_candidate_optimization_guard(
                parent_expr=parent_expr_ctx or None,
                child_expr=repaired,
                stage="optimize",
                parent_sharpe=parent_metrics_ctx.get("sharpe"),
                parent_fitness=parent_metrics_ctx.get("fitness"),
                allowed_dataset_fields=ds_field_ids if ds_field_ids else None,
                atom_single_dataset_lock=atom_lock_ctx,
                require_core_field_retention=False,
                cfg=self.cfg,
            )
            if not guard_ok:
                for g_err in guard_errs:
                    validation_errors.append(f"Slot {slot.slot_index}: {g_err}")

            if check_same_axis_neutralization(repaired, shared_settings.neutralization):
                validation_errors.append(
                    f"Slot {slot.slot_index}: same-axis double neutralization conflict with settings.neutralization={shared_settings.neutralization}"
                )

            field_chk = self.storage.check_fields_allowed(syn.used_fields, region_upper)
            if not field_chk["allowed"]:
                validation_errors.append(
                    f"Slot {slot.slot_index}: uses banned 90-day field(s): {', '.join(field_chk['banned_fields'])}"
                )

            md5_val = compute_alpha_md5(repaired, shared_settings)
            if md5_val in md5_hashes:
                validation_errors.append(f"Slot {slot.slot_index}: duplicate expression within the 4-slot batch")
            repaired_exprs.append(repaired)
            md5_hashes.append(md5_val)

        existing_md5s = self.storage.get_existing_md5_set(md5_hashes)
        if existing_md5s:
            for idx, m in enumerate(md5_hashes, start=1):
                if m in existing_md5s:
                    validation_errors.append(f"Slot {idx}: expression+settings MD5 already exists in alphas_record")

        if validation_errors:
            raise TaskResultValidationError(
                "Optimization batch rejected before simulation (0 quota spent):\n"
                + "\n".join(f"  - {err}" for err in validation_errors)
            )

        needed_sims = len(repaired_exprs)
        if not budget.can_spend(needed_sims):
            raise RuntimeError(f"Insufficient simulation budget: remaining={budget.remaining()}, required={needed_sims}")

        budget.spend(needed_sims)
        sim_results = []
        # A 3+1 (4-slot) or 6+2 (8-slot) prescription is a BUSINESS unit; the transport
        # unit is the region batch window. Split through chunk_expressions so a window
        # like GLB's 5 turns 8 slots into 5+3 instead of 5+... or, worse, a stray
        # single-expression batch that the adapter refuses outright.
        batch_size = min(
            resolve_batch_size(self.cfg, region_upper),
            max(MIN_BATCH_SIZE, needed_sims),
        )
        groups, leftover = chunk_expressions(
            repaired_exprs, batch_size, min_size=MIN_BATCH_SIZE
        )
        if leftover:
            raise RuntimeError(
                f"slot layout produced a sub-minimum batch ({len(leftover)} expression(s)); "
                f"refusing to simulate a single alpha (batch window floor={MIN_BATCH_SIZE})"
            )
        for group in groups:
            sim_results.extend(
                self.adapter.submit_multi_simulation(group, shared_settings)
            )

        strict_names = set(self.cfg.get("ra_strict_check_names", []))
        os_pnls = self.storage.get_os_pnls(region_upper)
        rolling_years = int(self.cfg.get("correlation", {}).get("pnl_rolling_years", 4))
        parent_metrics = ctx.get("parent_metrics") or {}
        child_tier = min(parent_tier + 1, 3)

        # Optional Delta Gate evaluator (Task 5)
        try:
            from wqb_harness.pipelines.delta_distiller import DeltaDistillerPipeline

            distiller: Any = DeltaDistillerPipeline(self.storage, self.kb_store, self.exchange, config=self.cfg)
        except ImportError:
            distiller = None

        run_ids: list[int] = []
        child_ids: list[str] = []
        delta_passed_cnt = 0
        promoted_blockers: list[str] = []

        for slot, repaired, sim in zip(parsed.slots, repaired_exprs, sim_results):
            fail_ra_count, _, _ = evaluate_ra_checks(sim.checks, strict_names)
            child_sc = 0.0
            if sim.pnl_series and os_pnls:
                child_sc, _ = compute_local_self_corr(
                    sim.pnl_series, os_pnls, rolling_years=rolling_years, pnl_is_cumulative=True
                )

            self.storage.record_sim_result(
                sim,
                canonical_expression=repaired,
                dataset_id=dataset_id,
                parent_alpha_id=parent_aid,
                fail_ra_count=fail_ra_count,
                self_corr=child_sc,
                status="ERROR" if sim.raw_error else "SIMULATED",
                tier=child_tier,
            )

            run_record_dict = {
                "task_id": envelope.task_id,
                "region": region_upper,
                "category": category,
                "dataset_id": dataset_id,
                "parent_alpha_id": parent_aid,
                "symptom_code": primary_symptom,
                "slot_index": slot.slot_index,
                "slot_type": slot.slot_type,
                "prescription_id": slot.prescription_id,
                "tactic_signature": slot.tactic_signature,
                "child_expression": repaired,
                "child_alpha_id": sim.alpha_id,
                "parent_sharpe": parent_metrics.get("sharpe"),
                "child_sharpe": sim.sharpe,
                "parent_margin_bps": parent_metrics.get("margin_bps"),
                "child_margin_bps": sim.margin_bps,
                "parent_fail_ra_count": parent_metrics.get("fail_ra_count"),
                "child_fail_ra_count": fail_ra_count,
                "parent_self_corr": parent_metrics.get("self_corr"),
                "child_self_corr": child_sc,
            }

            gate_passed = False
            if distiller is not None:
                gate_passed, _reason, promoted_sig = distiller.evaluate_and_track_streak(run_record_dict)
                if promoted_sig:
                    promoted_blockers.append(promoted_sig)

            rid = self.storage.record_optimization_run(
                **run_record_dict,
                delta_gate_passed=gate_passed,
                distilled=False,
            )
            run_ids.append(rid)
            if sim.alpha_id:
                child_ids.append(sim.alpha_id)
            if gate_passed:
                delta_passed_cnt += 1

        self.exchange.archive_task_pair(resolved_task, result_path)
        return OptimizationIngestSummary(
            task_id=envelope.task_id,
            parent_alpha_id=parent_aid,
            symptom_code=primary_symptom,
            sims_spent=needed_sims,
            run_ids=run_ids,
            delta_gate_passed_count=delta_passed_cnt,
            promoted_blockers=promoted_blockers,
            child_alpha_ids=child_ids,
        )
