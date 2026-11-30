"""Unit tests for Task 1: Pluggable LLM Clients, Instant/Reasoning Guardrails, and Prompts."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from wqb_harness.core.llm_client import (
    AntigravityCLILLMClient,
    GeminiLLMClient,
    LLMOutputValidationError,
    MockLLMClient,
    OpenAICompatibleLLMClient,
)
from wqb_harness.core.prompts import (
    BareSignalBatchResponse,
    FinalReviewResponse,
    build_bare_signal_prompts,
)


def test_instant_disables_thinking_and_reasoning_enables_thinking() -> None:
    openai_client = OpenAICompatibleLLMClient()
    gemini_client = GeminiLLMClient()

    instant_prof = openai_client.resolve_profile("bare_signal_instant")
    review_prof = openai_client.resolve_profile("review_reasoning")

    assert instant_prof["enable_thinking"] is False
    assert instant_prof["thinking_budget"] == 0
    assert instant_prof["reasoning_effort"] == "none"

    assert review_prof["enable_thinking"] is True
    assert review_prof["thinking_budget"] > 0
    assert review_prof["reasoning_effort"] != "none"

    oa_instant_payload = openai_client.build_request_payload(instant_prof, "sys", "usr")
    oa_review_payload = openai_client.build_request_payload(review_prof, "sys", "usr")
    assert oa_instant_payload["reasoning_effort"] == "none"
    assert oa_review_payload["reasoning_effort"] == "medium"

    gem_instant_payload = gemini_client.build_request_payload(instant_prof, "sys", "usr")
    gem_review_payload = gemini_client.build_request_payload(review_prof, "sys", "usr")
    assert gem_instant_payload["generationConfig"]["thinkingConfig"]["thinkingBudget"] == 0
    assert gem_review_payload["generationConfig"]["thinkingConfig"]["thinkingBudget"] == 4096


def test_json_validation_retries_and_raises_clear_error_on_exhaustion() -> None:
    # 1 bad JSON -> 1 valid JSON -> succeeds on retry
    good_payload = {
        "signals": [
            {
                "expression": "rank(assets / sales)",
                "hypothesis": "Capital intensity mean reversion",
                "economic_mechanism": "Asset turnover efficiency",
                "fields": ["assets", "sales"],
            }
        ]
    }
    mock_ok = MockLLMClient(responses=["not valid json {{{", good_payload])
    result = mock_ok.generate_structured("bare_signal_instant", "sys", "usr", BareSignalBatchResponse)
    assert len(result.signals) == 1
    assert len(mock_ok.call_history) == 2
    assert "VALIDATION RETRY" in mock_ok.call_history[1]["user_prompt"]

    # Always malformed (max_retries=2 -> 3 total attempts) -> raises LLMOutputValidationError
    mock_bad = MockLLMClient(responses=["broken 1", "broken 2", '{"counter_arguments_and_risks": ["only one"]}'])
    with pytest.raises(LLMOutputValidationError) as exc_info:
        mock_bad.generate_structured("review_reasoning", "sys", "usr", FinalReviewResponse)
    assert "failed after 3 attempts" in str(exc_info.value)


def test_antigravity_cli_always_passes_disable_slash_commands() -> None:
    captured_cmds: list[list[str]] = []

    def fake_runner(cmd: list[str], **_kwargs: Any) -> Any:
        captured_cmds.append(cmd)
        return SimpleNamespace(
            returncode=0,
            stdout='{"signals": [{"expression": "ebitda / assets", "hypothesis": "ROA", "economic_mechanism": "Profitability", "fields": ["ebitda", "assets"]}]}',
            stderr="",
        )

    cli_client = AntigravityCLILLMClient(runner=fake_runner)
    res = cli_client.generate_structured("bare_signal_instant", "sys", "use ebitda / assets", BareSignalBatchResponse)

    assert len(res.signals) == 1
    assert len(captured_cmds) == 1
    cmd = captured_cmds[0]
    assert "--print" in cmd
    assert "--print-timeout=0s" in cmd
    assert "--disable-slash-commands" in cmd


def test_bare_signal_prompt_strips_secondary_metadata() -> None:
    _sys, user_prompt = build_bare_signal_prompts(
        dataset_id="fundamental6",
        allowed_basic_ops=["rank", "divide"],
        fields=[
            {
                "id": "assets",
                "description": "Total Assets",
                "coverage": 0.99,
                "userCount": 5000,
                "alphaCount": 12000,
            }
        ],
        target_count=10,
    )
    assert "assets" in user_prompt
    assert "Total Assets" in user_prompt
    assert "coverage" not in user_prompt
    assert "userCount" not in user_prompt
    assert "alphaCount" not in user_prompt
