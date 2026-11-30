"""T11: automatic LLM task solving from task envelopes (no human mailbox)."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from wqb_harness.core.llm_client import BaseLLMClient
from wqb_harness.core.task_exchange import TaskExchange

logger = logging.getLogger(__name__)


class AutoSolveError(RuntimeError):
    """Raised when the LLM cannot produce a schema-valid result."""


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
        from wqb_harness.core.prompts import (
            BareSignalBatchResponse,
            FinalAuditBatchResponse,
            FinalReviewResponse,
        )
        model_map: dict[str, type[BaseModel]] = {
            "seed_generation": BareSignalBatchResponse,
            "final_audit": FinalAuditBatchResponse,
            "symptom_optimization": FinalReviewResponse,
            "knowledge_distillation": FinalReviewResponse,
        }
        task_type = str(envelope.task_type)
        model = model_map.get(task_type)
        if model is None:
            raise AutoSolveError("Unsupported task type for auto solve: " + task_type)

        instructions = "\n".join(str(x) for x in envelope.instructions)
        context_text = json.dumps(envelope.context, ensure_ascii=False, default=str)
        schema_text = json.dumps(envelope.output_schema, ensure_ascii=False)
        user_prompt = (
            "Instructions:\n" + instructions
            + "\n\nContext:\n" + context_text
            + "\n\nOutput schema (strict JSON):\n" + schema_text
        )
        profile = self._profile_for(task_type)
        max_retries = int(self.cfg.get("llm", {}).get("max_retries", 2))
        try:
            result = self.llm.generate_structured(
                profile, "You are a precise WQ BRAIN research assistant.", user_prompt, model
            )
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
