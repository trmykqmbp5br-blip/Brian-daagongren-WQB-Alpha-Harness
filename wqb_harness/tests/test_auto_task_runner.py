"""T11 auto LLM task runner tests (offline)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.llm_client import MockLLMClient
from wqb_harness.core.prompts import BareSignalBatchResponse
from wqb_harness.core.task_exchange import TaskExchange, generate_task_id
from wqb_harness.pipelines.auto_task_runner import AutoSolveError, AutoTaskRunner


def _exchange(tmp_path: Path) -> TaskExchange:
    return TaskExchange(tasks_dir=tmp_path, config=load_settings())


def _seed_task(ex: TaskExchange, result_path: Path) -> Path:
    env = {
        "task_id": generate_task_id("seed_generation"),
        "task_type": "seed_generation",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "context": {"region": "USA", "dataset": "fundamental6"},
        "instructions": ["Return bare signals"],
        "payload": {},
        "output_schema": {"signals": []},
        "expected_result_path": str(result_path),
    }
    import json
    task = ex.tasks_dir / (env["task_id"] + ".json")
    task.write_text(json.dumps(env), encoding="utf-8")
    return task


def test_auto_solve_valid_result(tmp_path: Path) -> None:
    ex = _exchange(tmp_path)
    result_path = tmp_path / "result.json"
    task = _seed_task(ex, result_path)
    good = BareSignalBatchResponse(signals=[])
    llm = MockLLMClient(responses=[good])
    runner = AutoTaskRunner(ex, llm, load_settings())
    out = runner.solve(task)
    assert out == result_path and out.exists()


def test_auto_solve_retries_invalid_then_valid(tmp_path: Path) -> None:
    ex = _exchange(tmp_path)
    result_path = tmp_path / "result2.json"
    task = _seed_task(ex, result_path)
    llm = MockLLMClient(responses=["{not json}", BareSignalBatchResponse(signals=[])])
    runner = AutoTaskRunner(ex, llm, load_settings())
    assert runner.solve(task).exists()


def test_auto_solve_persists_task_on_failure(tmp_path: Path) -> None:
    ex = _exchange(tmp_path)
    result_path = tmp_path / "result3.json"
    task = _seed_task(ex, result_path)
    llm = MockLLMClient(responses=["still invalid"])
    runner = AutoTaskRunner(ex, llm, load_settings())
    with pytest.raises(AutoSolveError):
        runner.solve(task)
    assert task.exists()
