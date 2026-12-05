"""T11: automatic LLM task solving from task envelopes (no human mailbox).

Fixes schema mismatches for `symptom_optimization` (`OptimizationBatchResponse`)
and `knowledge_distillation` (`DistillationBatchResponse`), and injects sanitized
`envelope.payload` into the LLM prompt so field descriptions, prescriptions,
blockers, and breakthrough records are actually seen by the model.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from wqb_harness.core.llm_client import BaseLLMClient
from wqb_harness.core.prompts import (
    BareSignalBatchResponse,
    FinalAuditBatchResponse,
    build_bare_signal_prompts,
    sanitize_fields_for_prompt,
)
from wqb_harness.core.task_exchange import TaskExchange

logger = logging.getLogger(__name__)


def _mock_quick_sharpe_line() -> float:
    """The QUICK candidate line, read from config (never a literal in a prompt).

    A mock response is still a template that a real session may copy, so it must not
    carry a frozen threshold: the shipped value moved 1.25 -> 0.80 and every doc or
    prompt that restated it silently went stale.
    """
    try:
        from wqb_harness.core.config import load_settings

        return float((load_settings().get("quick_mode") or {}).get(
            "candidate_min_sharpe", 0.80))
    except Exception:  # noqa: BLE001 - a mock must never crash on config load
        return 0.80


def _mock_slots(
    *,
    expected_conv: int,
    expected_exp: int,
    pid: str,
    tsig: str,
    expr: str,
    conv_tactics: tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    """Build schema-valid mock slots honoured the envelope's declared split."""
    conv = conv_tactics or ("quantile", "winsorize", "hump", "trade_when")
    slots: list[dict[str, Any]] = []
    idx = 1
    for i in range(expected_conv):
        tactic = conv[i % len(conv)]
        ex = (
            f"quantile({expr}, driver='gaussian')" if tactic == "quantile"
            else f"winsorize({expr}, std=3)" if tactic == "winsorize"
            else f"hump({expr}, hump=0.01)" if tactic == "hump"
            else f"trade_when({expr}, {expr}, -1)"
        )
        rationale = f"KB-guided {tactic} repair per prescription."
        slots.append({
            "slot_index": idx, "slot_type": "convergent", "prescription_id": pid,
            "tactic_signature": tsig, "expression": ex, "rationale": rationale,
        })
        idx += 1
    for i in range(expected_exp):
        slots.append({
            "slot_index": idx, "slot_type": "exploration", "prescription_id": None,
            "tactic_signature": f"explore_{i + 1}",
            "expression": f"quantile({expr}, driver='cauchy')" if i % 2 == 0
                          else f"ts_zscore({expr}, 20)",
            "rationale": "Free controlled exploration slot.",
        })
        idx += 1
    return slots


class AutoSolveError(RuntimeError):
    """Raised when the LLM cannot produce a schema-valid result."""


def _resolve_model_map() -> dict[str, type[BaseModel]]:
    from wqb_harness.pipelines.auto_evolve_payout import EvolvePlanResponse
    from wqb_harness.pipelines.delta_distiller import DistillationBatchResponse
    from wqb_harness.pipelines.hypothesis_compiler import HypothesisSpecResponse
    from wqb_harness.pipelines.symptom_optimizer import OptimizationBatchResponse

    return {
        "seed_generation": BareSignalBatchResponse,
        "hypothesis_spec": HypothesisSpecResponse,
        "final_audit": FinalAuditBatchResponse,
        "symptom_optimization": OptimizationBatchResponse,
        "evolve_plan": EvolvePlanResponse,
        "knowledge_distillation": DistillationBatchResponse,
    }


_RULEBOOK_HINT = (
    " context.kb_pyramid.rulebooks carries the authoritative rule handbooks "
    "(routing/Genius counting, expression hygiene, agent discipline & AQP, and the "
    "region chapter when one exists). Treat them as binding detail: cite or obey them "
    "rather than re-deriving rules from memory."
)


def _system_prompt_for(task_type: str) -> str:
    if task_type == "seed_generation":
        return (
            "You are a WorldQuant BRAIN quantitative researcher (GM Stage-0). "
            "Design pure, simple 1-2 field bare economic signals using ONLY allowed_basic_operators and provided fields. "
            "Keep every signal to 2-4 basic ops with at most one ts_* layer; no constant weights/offsets; "
            "VECTOR fields must use vec_* operators. "
            "Always provide an economic hypothesis and falsifiable negative_control. "
            "The envelope intentionally contains NO rulebooks - do not look for them; purity beats completeness here."
        )
    if task_type == "hypothesis_spec":
        return (
            "You are an AEGIS/AlphaForge Stage-1 Hypothesis Architect embedded in wqb_harness. "
            "Ground your Spec in context.kb_pyramid, prioritize clean 2-5 op signals (do NOT pad ops for Lesson 61 during QUICK exploration), cite KB prescriptions, "
            "and declare a concrete falsification_rule."
            + _RULEBOOK_HINT
        )
    if task_type in {"symptom_optimization", "evolve_plan"}:
        return (
            "You are a KB-governed Alpha Optimization Specialist. "
            "Follow the exact convergent/exploration slot counts specified in context/mother "
            "(expected_convergent_slots + expected_exploration_slots; default 2+2, may be 1+3 or 0+4); "
            "convergent slots must cite an allowed prescription_id and exploration slots must set prescription_id=null; "
            "never use blocked_tactic_signatures, and strip crowded exposure on PROD_CORRELATION."
            + _RULEBOOK_HINT
        )
    if task_type == "final_audit":
        # AGENTS.md Station 3 promises a pre-submit redundancy ABLATION, but the prompt
        # never asked for one, so the stage silently skipped it. Keep the discipline in
        # the prompt so the handbook and the runtime agree.
        return (
            "You are a skeptical WorldQuant BRAIN Final Auditor. "
            "Conduct a two-sided economic debate with >=2 concrete counter_arguments_and_risks. "
            "Before signing off, run a PRE-SUBMIT REDUNDANCY ABLATION on the expression: name every "
            "operator and data field that does not carry independent economic weight, and state "
            "whether dropping each one (compress-expr / plain removal) is expected to leave the "
            "signal intact. Only sign off when the remaining operators and fields are each "
            "load-bearing, because the Genius tie-breaker divides by the average operator and field "
            "count. Then write a concise 3-part platform_description: "
            "'Idea: ...; Rationale for data used: ...; Rationale for operators used: ...'."
            + _RULEBOOK_HINT
        )
    if task_type == "knowledge_distillation":
        return (
            "You are an AEGIS Knowledge Distiller. Distill verified Delta-Gate breakthroughs into reusable "
            "{x} operator_pattern prescriptions with quantified before/after evidence and clear boundaries."
            + _RULEBOOK_HINT
        )
    return "You are a precise WQ BRAIN research assistant." + _RULEBOOK_HINT


def build_dry_run_mock_handler(exchange: TaskExchange) -> Any:
    """Deterministic offline handler for ``solve-task --dry-run`` using envelope payload."""

    def _handle(_profile: str, _sys: str, user_prompt: str, response_model: type[BaseModel]) -> BaseModel:
        payload: dict[str, Any] = {}
        marker = "\n\nPayload:\n"
        if marker in user_prompt:
            rest = user_prompt.split(marker, 1)[1]
            raw_json = rest.split("\n\nOutput schema", 1)[0].strip()
            try:
                payload = json.loads(raw_json)
            except Exception:
                payload = {}

        env_sha = ""
        ctx_obj: dict[str, Any] = {}
        ctx_marker = "\n\nContext:\n"
        if ctx_marker in user_prompt and marker in user_prompt:
            ctx_raw = user_prompt.split(ctx_marker, 1)[1].split(marker, 1)[0].strip()
            try:
                ctx_obj = json.loads(ctx_raw)
                env_sha = str(ctx_obj.get("envelope_sha256") or "")
            except Exception:
                pass

        name = response_model.__name__
        if name == "BareSignalBatchResponse":
            fids = [str(f.get("id")) for f in (payload.get("fields") or []) if f.get("id")]
            f0 = fids[0] if fids else "f1"
            f1 = fids[1] if len(fids) > 1 else f0
            return response_model.model_validate({
                "signals": [
                    {
                        "expression": f"ts_rank({f0}, 20)",
                        "hypothesis": f"Mean reversion in {f0}",
                        "economic_mechanism": "Short-term dislocation unwind",
                        "fields": [f0],
                        "negative_control": "Fails if shuffled",
                    },
                    {
                        "expression": f"divide({f0}, add(abs({f1}), 1.0))",
                        "hypothesis": f"Normalized {f0} vs {f1}",
                        "economic_mechanism": "Scale-adjusted fundamental ratio",
                        "fields": [f0, f1] if f1 != f0 else [f0],
                        "negative_control": "Fails under random sign",
                    },
                ]
            })
        if name == "HypothesisSpecResponse":
            fids = [str(f.get("id")) for f in (payload.get("fields") or []) if f.get("id")]
            while len(fids) < 2 and fids:
                fids.append(fids[0])
            p1 = fids[:2] or ["f1", "f2"]
            p2 = fids[2:4] or p1
            return response_model.model_validate({
                "envelope_sha256": env_sha,
                "spec_name": f"mock_{payload.get('dataset_id', 'ds')}",
                "slot_type": "PURE_ATOM",
                "economic_thesis": "Relative value and momentum dislocation across clean dataset signals.",
                # V5: the threshold comes from settings, never restated here. The old
                # hard-coded 1.25 was copied verbatim out of this mock into a real
                # hypothesis card, and it no longer matches candidate_min_sharpe.
                "falsification_rule": (
                    "Reject if Quick Sharpe < "
                    + str(_mock_quick_sharpe_line())
                    + " or negative control outperforms."
                ),
                "kb_citations": ["DT-WQR-001"],
                "rationale": "Grounded in Pyramid KB Level 1-4 rules using normalized ts_rank and zscore.",
                "pillars": {"p1": p1, "p2": p2},
                "custom_templates": [
                    "add(ts_zscore(ts_rank(group_neutralize(ts_delta({field}, 5), sector), 20), 60), winsorize(ts_rank(ts_decay_linear(ts_mean(abs({field}), 10), 5), 20), std=3))"
                ],
                "grid": {"decay": [6], "neutralization": ["INDUSTRY"], "truncation": [0.03]},
            })
        if name == "OptimizationBatchResponse":
            prescs = payload.get("prescriptions") or []
            pid = str(prescs[0].get("prescription_id") or "DT-WQR-001") if prescs else "DT-WQR-001"
            tsig = str(prescs[0].get("tactic_signature") or "wqr_ts_rank_126_group_rank_subind") if prescs else "wqr_mock"
            p_expr = str((payload.get("parent_alpha") or {}).get("expression") or "rank(f1)")
            slots = _mock_slots(
                expected_conv=int(ctx_obj.get("expected_convergent_slots", 3)),
                expected_exp=int(ctx_obj.get("expected_exploration_slots", 1)),
                pid=pid, tsig=tsig, expr=p_expr,
            )
            return response_model.model_validate({"slots": slots})
        if name == "EvolvePlanResponse":
            pair_decs = [
                {"pair_id": str(p["pair_id"]), "approved": True, "rationale": "Orthogonal economic pair."}
                for p in (payload.get("rule_b_candidates") or [])
            ]
            parent_prescs = []
            for m in (payload.get("mothers") or []):
                prescs = m.get("prescriptions") or []
                pid = str(prescs[0].get("prescription_id") or "DT-WQR-013") if prescs else "DT-WQR-013"
                tsig = str(prescs[0].get("tactic_signature") or "wqr_prodcorr_vector_neut_ortho") if prescs else "wqr_mock"
                expr = str(m.get("expression") or "rank(f1)")
                parent_prescs.append({
                    "parent_alpha_id": str(m["alpha_id"]),
                    "slots": _mock_slots(
                        expected_conv=int(m.get("expected_convergent_slots", 3)),
                        expected_exp=int(m.get("expected_exploration_slots", 1)),
                        pid=pid, tsig=tsig, expr=expr,
                    ),
                })
            return response_model.model_validate({
                "envelope_sha256": env_sha,
                "pair_decisions": pair_decs,
                "parent_prescriptions": parent_prescs,
            })
        if name == "FinalAuditBatchResponse":
            cands = payload.get("candidates") or []
            return response_model.model_validate({
                "reviews": [
                    {
                        "alpha_id": str(c["alpha_id"]),
                        "review": {
                            "economic_explanation": "Captures cross-sectional mispricing with controlled risk.",
                            "high_value_meaning": "High values indicate attractive risk-adjusted quality.",
                            "long_short_rationale": "Long top quantile, short bottom quantile within peer group.",
                            "counter_arguments_and_risks": ["Macro regime shift risk", "Crowding compression risk"],
                            "verdict": "RECOMMEND",
                            "platform_description": "Idea: cross-sectional mispricing; Rationale for data used: clean dataset signal; Rationale for operators used: rank and winsorize.",
                        },
                    }
                    for c in cands
                ]
            })
        if name == "DistillationBatchResponse":
            bths = payload.get("breakthroughs") or []
            return response_model.model_validate({
                "entries": [
                    {
                        "run_id": int(b["run_id"]),
                        "title": f"Verified {b.get('symptom_code', 'OPT')} Prescription",
                        "symptom": str(b.get("symptom_code") or "WEAK_SHARPE_WITH_POTENTIAL"),
                        "tactic_signature": str(b.get("tactic_signature") or "distilled_tactic"),
                        "operator_pattern": "quantile({x}, driver='gaussian')",
                        "evidence": "Verified positive Delta-Gate breakthrough.",
                        "boundary": "Apply to non-dead signals in target region.",
                        "target_scope": "region_category",
                    }
                    for b in bths
                ]
            })
        raise AutoSolveError(f"No dry-run mock template for {name}")

    return _handle


class AutoTaskRunner:
    def __init__(self, exchange: TaskExchange, llm: BaseLLMClient, cfg: dict[str, Any]) -> None:
        self.exchange = exchange
        self.llm = llm
        self.cfg = cfg

    @staticmethod
    def _profile_for(task_type: str) -> str:
        if task_type in {"seed_generation", "hypothesis_spec"}:
            return "bare_signal_instant"
        return "review_reasoning"

    def solve(self, task_path: Path) -> Path:
        """Read envelope -> prompt LLM -> write expected_result_path -> validate."""
        task_path = Path(task_path)
        envelope = self.exchange.load_envelope(task_path)
        model_map = _resolve_model_map()

        task_type = str(envelope.task_type)
        model = model_map.get(task_type)
        if model is None:
            raise AutoSolveError("Unsupported task type for auto solve: " + task_type)

        profile = self._profile_for(task_type)
        sys_prompt = _system_prompt_for(task_type)
        payload_data = dict(getattr(envelope, "payload", None) or {})

        if task_type == "seed_generation" and payload_data.get("fields"):
            # GM rule: strip coverage/userCount/alphaCount, keep strictly id + description
            clean_fields = sanitize_fields_for_prompt(list(payload_data.get("fields") or []))
            sys_prompt, user_prompt = build_bare_signal_prompts(
                dataset_id=str(payload_data.get("dataset_id") or envelope.context.get("dataset_id") or ""),
                allowed_basic_ops=list(payload_data.get("allowed_basic_operators") or []),
                fields=clean_fields,
                target_count=int(payload_data.get("target_signal_count") or 30),
            )
        else:
            instructions = "\n".join(str(x) for x in envelope.instructions)
            ctx_with_sha = {**envelope.context, "envelope_sha256": envelope.envelope_sha256}
            context_text = json.dumps(ctx_with_sha, ensure_ascii=False, default=str)
            payload_text = json.dumps(payload_data, ensure_ascii=False, default=str)
            schema_text = json.dumps(envelope.output_schema, ensure_ascii=False)
            user_prompt = (
                "Instructions:\n" + instructions
                + "\n\nContext:\n" + context_text
                + "\n\nPayload:\n" + payload_text
                + "\n\nOutput schema (strict JSON):\n" + schema_text
            )

        try:
            result = self.llm.generate_structured(profile, sys_prompt, user_prompt, model)
        except Exception as exc:
            raise AutoSolveError("LLM generation failed: " + str(exc)) from exc

        payload = result.model_dump_json(indent=2)
        expected = Path(envelope.expected_result_path)
        expected.parent.mkdir(parents=True, exist_ok=True)
        expected.write_text(payload, encoding="utf-8")
        try:
            self.exchange.load_and_validate_result(expected, model)
        except Exception as exc:
            raise AutoSolveError("Result validation failed: " + str(exc)) from exc
        return expected
