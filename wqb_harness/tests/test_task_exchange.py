"""Unit tests for Task 1: TaskExchange file-mailbox engine, schema embedding, validation, and archiving."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wqb_harness.core.prompts import BareSignalBatchResponse, FinalReviewResponse
from wqb_harness.core.task_exchange import TaskExchange, TaskResultValidationError


def test_task_envelope_embeds_schema_and_writes_task_file(tmp_path: Path) -> None:
    exchange = TaskExchange(tasks_dir=tmp_path / "tasks", archive_completed=True)
    env = exchange.create_envelope(
        task_type="seed_generation",
        context={"region": "USA", "dataset_id": "fundamental6"},
        instructions=["Keep signals simple"],
        payload={"fields": [{"id": "assets", "description": "Total Assets"}]},
        response_model=BareSignalBatchResponse,
    )

    assert env.task_id.startswith("seed_generation_")
    assert "properties" in env.output_schema
    assert "signals" in env.output_schema["properties"]

    task_path = exchange.write_task(env, quiet=True)
    assert task_path.is_file()
    loaded = exchange.load_envelope(task_path)
    assert loaded.task_id == env.task_id
    assert loaded.expected_result_path == env.expected_result_path
    assert exchange.list_pending_tasks() == [task_path]


def test_load_and_validate_strips_markdown_fences_and_archives_pair(tmp_path: Path) -> None:
    exchange = TaskExchange(tasks_dir=tmp_path / "tasks", archive_completed=True)
    env = exchange.create_envelope(
        task_type="seed_generation",
        context={"region": "USA"},
        instructions=[],
        payload={},
        response_model=BareSignalBatchResponse,
    )
    task_path = exchange.write_task(env, quiet=True)
    result_path = Path(env.expected_result_path)

    # Host accidentally wraps JSON in ```json ... ``` markdown fences
    fenced_json = (
        "```json\n"
        + json.dumps(
            {
                "signals": [
                    {
                        "expression": "ebitda / assets",
                        "hypothesis": "Higher ROA outperforms",
                        "economic_mechanism": "Capital efficiency",
                        "fields": ["ebitda", "assets"],
                    }
                ]
            },
            ensure_ascii=False,
        )
        + "\n```\n"
    )
    result_path.write_text(fenced_json, encoding="utf-8")

    parsed = exchange.load_and_validate_result(result_path, BareSignalBatchResponse)
    assert len(parsed.signals) == 1
    assert parsed.signals[0].expression == "ebitda / assets"

    arch_task, arch_res = exchange.archive_task_pair(task_path, result_path)
    assert arch_task is not None and arch_task.is_file()
    assert arch_res is not None and arch_res.is_file()
    assert arch_task.parent == exchange.archive_dir
    assert arch_res.parent == exchange.archive_dir
    assert not task_path.exists()
    assert not result_path.exists()


def test_invalid_json_or_missing_fields_raises_precise_validation_error(tmp_path: Path) -> None:
    exchange = TaskExchange(tasks_dir=tmp_path / "tasks")

    # 1. Broken JSON syntax
    bad_syntax = tmp_path / "bad_syntax.json"
    bad_syntax.write_text('{"signals": [invalid}', encoding="utf-8")
    with pytest.raises(TaskResultValidationError) as exc1:
        exchange.load_and_validate_result(bad_syntax, BareSignalBatchResponse)
    assert "Invalid JSON syntax" in str(exc1.value)

    # 2. Missing required fields & fewer than 2 counter_arguments_and_risks
    bad_schema = tmp_path / "bad_schema.json"
    bad_schema.write_text(
        json.dumps(
            {
                "economic_explanation": "test",
                "high_value_meaning": "high",
                "long_short_rationale": "long good",
                "counter_arguments_and_risks": ["only one risk"],
                "verdict": "RECOMMEND",
                "platform_description": "short desc",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(TaskResultValidationError) as exc2:
        exchange.load_and_validate_result(bad_schema, FinalReviewResponse)
    assert "counter_arguments_and_risks" in str(exc2.value)
    assert any("counter_arguments_and_risks" in e["path"] for e in exc2.value.field_errors)
