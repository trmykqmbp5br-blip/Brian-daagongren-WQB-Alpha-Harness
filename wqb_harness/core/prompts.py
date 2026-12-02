"""Task 1: Minimalist GM Bare-Signal Prompt, Two-Sided Audit Prompt, and Pydantic Schemas."""
from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class BareSignalItem(BaseModel):
    """Single bare-signal seed proposed by the Instant LLM."""

    expression: str = Field(..., min_length=1)
    hypothesis: str = Field(..., min_length=1)
    economic_mechanism: str = ""
    negative_control: str = ""
    fields: list[str] = Field(default_factory=list)


class BareSignalBatchResponse(BaseModel):
    """Structured batch response for Prompt A (Bare Signal Generation)."""

    signals: list[BareSignalItem] = Field(default_factory=list)


class FinalReviewResponse(BaseModel):
    """Structured response for Prompt B (Two-Sided Debate & Final Audit)."""

    economic_explanation: str = Field(..., min_length=1)
    high_value_meaning: str = Field(..., min_length=1)
    long_short_rationale: str = Field(..., min_length=1)
    counter_arguments_and_risks: list[str] = Field(..., min_length=2)
    # AGENTS.md Station 3 mandates a pre-submit redundancy ablation. Optional so task
    # results produced before this was wired still validate.
    redundant_terms: list[str] = Field(default_factory=list)
    verdict: Literal["RECOMMEND", "CAUTION", "REJECT"]
    platform_description: str = Field(..., min_length=1, max_length=300)

    @field_validator("counter_arguments_and_risks")
    @classmethod
    def _validate_risks(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if isinstance(item, str) and item.strip()]
        if len(cleaned) < 2:
            raise ValueError("counter_arguments_and_risks must contain at least 2 concrete risk points")
        return cleaned

    @field_validator("platform_description")
    @classmethod
    def _validate_description(cls, value: str) -> str:
        text = " ".join(value.split()).strip()
        if not text:
            raise ValueError("platform_description must be non-empty")
        if len(text) > 300:
            raise ValueError(f"platform_description exceeds 300 characters (got {len(text)})")
        return text


class FinalAuditItem(BaseModel):
    """Single audited alpha entry inside a batch zero-Key audit result."""

    alpha_id: str = Field(..., min_length=1)
    review: FinalReviewResponse


class FinalAuditBatchResponse(BaseModel):
    """Batch response schema for zero-Key ``ingest-audit``."""

    reviews: list[FinalAuditItem] = Field(..., min_length=1)


def sanitize_fields_for_prompt(fields: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Strip all secondary metadata (coverage, userCount, alphaCount, etc.), keeping strictly id + description."""
    return [
        {
            "id": str(f.get("id", "")).strip(),
            "description": str(f.get("description", "")).strip(),
        }
        for f in fields
        if str(f.get("id", "")).strip() and str(f.get("description", "")).strip()
    ]


def build_bare_signal_prompts(
    *,
    dataset_id: str,
    allowed_basic_ops: list[str],
    fields: list[dict[str, Any]],
    target_count: int = 30,
) -> tuple[str, str]:
    """Build Prompt A (system_prompt, user_prompt) following the 4 GM minimalist principles."""
    clean_fields = sanitize_fields_for_prompt(fields)

    system_prompt = (
        "You are a quantitative alpha researcher designing bare financial signals in WorldQuant BRAIN FastExpr.\n"
        "Follow these 4 strict rules:\n"
        "1. Be creative and diverse: cover distinct economic mechanisms (valuation, growth, momentum, quality, "
        "accruals, leverage, efficiency, expectations, volatility/liquidity).\n"
        "2. Keep expressions simple and pure: prefer 1-2 core fields and basic arithmetic or simple time-series "
        "operators; avoid deep nesting or over-engineered templates.\n"
        "3. Use ONLY the provided basic operators and provided field IDs. Never invent operators or field names.\n"
        "4. Every signal must carry a clear, falsifiable economic hypothesis and mechanism.\n"
        "Return ONLY valid JSON matching the exact schema:\n"
        '{"signals": [{"expression": "...", "hypothesis": "...", "economic_mechanism": "...", "fields": ["..."]}]}'
    )

    user_payload = {
        "dataset_id": dataset_id,
        "target_signal_count": int(target_count),
        "allowed_basic_operators": list(allowed_basic_ops),
        "fields": clean_fields,
    }
    user_prompt = (
        f"Generate approximately {int(target_count)} diverse, simple bare-signal alpha hypotheses for dataset "
        f"`{dataset_id}` using ONLY the operators and fields below.\n"
        f"{json.dumps(user_payload, ensure_ascii=False, indent=2)}"
    )
    return system_prompt, user_prompt


def build_final_review_prompts(
    *,
    alpha_id: str,
    expression: str,
    field_descriptions: list[dict[str, str]],
    metrics: dict[str, Any],
    yearly_stats: list[dict[str, Any]] | None = None,
) -> tuple[str, str]:
    """Build Prompt B (system_prompt, user_prompt) enforcing two-sided economic debate."""
    system_prompt = (
        "You are a skeptical Chief Risk Officer and Senior Quant Reviewer auditing a WorldQuant BRAIN Alpha.\n"
        "Guard against post-hoc rationalization: you MUST present BOTH the economic rationale AND at least "
        "2 specific, concrete counter-arguments / failure modes / spurious-signal risks (e.g., outlier domination, "
        "sector/style exposure, accounting regime shifts, narrow year concentration, data-snooping risk).\n"
        "If the economic mechanism is weak or risks dominate, return verdict='REJECT'.\n"
        "BEFORE signing off, run a PRE-SUBMIT REDUNDANCY ABLATION: list in 'redundant_terms' every operator\n"
        "and data field that does NOT carry independent economic weight, and say whether the signal would\n"
        "survive dropping it. The Genius tie-breaker divides by the average operator and field count, so a\n"
        "load-bearing-only expression ranks better than a padded one.\n"
        "Return ONLY valid JSON matching the exact schema:\n"
        "{\n"
        '  "economic_explanation": "中文简洁经济学解释",\n'
        '  "high_value_meaning": "因子值越大代表什么",\n'
        '  "long_short_rationale": "做多高分/做空低分的合理性",\n'
        '  "counter_arguments_and_risks": ["具体反面质疑与风险1", "具体反面质疑与风险2"],\n'
        '  "redundant_terms": ["可删除且信号不受影响的算子或字段（消融候选）"],\n'
        '  "verdict": "RECOMMEND | CAUTION | REJECT",\n'
        '  "platform_description": "Three-part English <= 300 chars: Idea: ...; Rationale for data used: ...; Rationale for operators used: ..."\n'
        "}"
    )

    payload = {
        "alpha_id": alpha_id,
        "expression": expression,
        "fields": sanitize_fields_for_prompt(field_descriptions),
        "metrics": metrics,
        "yearly_stats": yearly_stats or [],
    }
    user_prompt = (
        "Conduct a rigorous two-sided audit of the following candidate Alpha and output the required JSON:\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )
    return system_prompt, user_prompt
