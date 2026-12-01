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


class AutoSolveError(RuntimeError):
    """Raised when the LLM cannot produce a schema-valid result."""


def _resolve_model_map() -> dict[str, type[BaseModel]]:
    from wqb_harness.pipelines.delta_distiller import DistillationBatchResponse
    from wqb_harness.pipelines.symptom_optimizer import OptimizationBatchResponse

    return {
        "seed_generation": BareSignalBatchResponse,
        "final_audit": FinalAuditBatchResponse,
        "symptom_optimization": OptimizationBatchResponse,
        "knowledge_distillation": DistillationBatchResponse,
    }


class AutoTaskRunner:
    def __init__(self, exchange: TaskExchange, llm: BaseLLMClient, cfg: dict[str, Any]) -> None:
        self.exchange = exchange
        self.llm = llm
        self.cfg = cfg

    @staticmethod
    def _profile_for(task_type: str) -> str:
        if task_type == "seed_generation":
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
        sys_prompt = "You are a precise WQ BRAIN research assistant."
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
            context_text = json.dumps(envelope.context, ensure_ascii=False, default=str)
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
