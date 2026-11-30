"""Unit tests for Task 2: SeedGeneratorPipeline (field filtering, payload hygiene, vector expansion)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from wqb_harness.core.llm_client import MockLLMClient
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import WQBAdapter
from wqb_harness.pipelines.seed_generator import SeedGeneratorPipeline


class _StubAdapter(WQBAdapter):
    def __init__(self, fields: list[dict[str, Any]], tmp_path: Path) -> None:
        super().__init__(data_dir=tmp_path, session=object(), legacy_root=tmp_path)
        self._fields = fields

    def get_datafields(self, region: str, delay: int, universe: str, dataset_id: str, **_kwargs: Any) -> list[dict[str, Any]]:
        return list(self._fields)


def _extract_fields_block_from_prompt(user_prompt: str) -> list[dict[str, Any]]:
    json_start = user_prompt.index("{")
    payload = json.loads(user_prompt[json_start:])
    return payload["fields"]


def test_seed_generator_strips_metadata_filters_banned_and_low_coverage(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "state.db")
    now = datetime.now(timezone.utc)
    recent_date = (now - timedelta(days=10)).isoformat()
    old_dates = [(now - timedelta(days=120 + i * 10)).isoformat() for i in range(3)]

    # Mark f_banned within 90d, and f_heavy as >= 3 old submissions
    storage.record_submitted_field_usage(region="USA", field_ids=["f_banned"], alpha_id="A1", submitted_at=recent_date)
    for idx, dt in enumerate(old_dates):
        storage.record_submitted_field_usage(region="USA", field_ids=["f_heavy"], alpha_id=f"H{idx}", submitted_at=dt)

    fields = [
        {"id": "f_banned", "description": "Recently submitted field", "type": "MATRIX", "coverage": 0.99, "userCount": 500},
        {"id": "f_low_cov", "description": "Sparse field", "type": "MATRIX", "coverage": 0.25, "userCount": 100},
        {"id": "f_empty_desc", "description": "   ", "type": "MATRIX", "coverage": 0.95, "userCount": 100},
        {"id": "f_good_1", "description": "Operating income", "type": "MATRIX", "coverage": 0.92, "userCount": 900, "alphaCount": 4000},
        {"id": "f_good_2", "description": "Total assets", "type": "MATRIX", "coverage": 0.88, "userCount": 800, "alphaCount": 3500},
        {"id": "f_heavy", "description": "Heavily used metric", "type": "MATRIX", "coverage": 0.95, "userCount": 999},
    ]
    adapter = _StubAdapter(fields, tmp_path)

    mock_llm = MockLLMClient(
        responses=[
            {
                "signals": [
                    {
                        "expression": "rank(f_good_1 / f_good_2)",
                        "hypothesis": "Operating return on assets",
                        "economic_mechanism": "Profitability efficiency",
                        "fields": ["f_good_1", "f_good_2"],
                    },
                    {
                        # Even if LLM hallucinated a banned field, post-LLM guard blocks it
                        "expression": "rank(f_banned)",
                        "hypothesis": "Should be blocked by 90d ban",
                        "economic_mechanism": "Test",
                        "fields": ["f_banned"],
                    },
                    {
                        # Expression using ONLY heavy fields is dropped
                        "expression": "rank(f_heavy)",
                        "hypothesis": "All heavy should be dropped",
                        "economic_mechanism": "Test",
                        "fields": ["f_heavy"],
                    },
                ]
            }
        ]
    )

    pipeline = SeedGeneratorPipeline(adapter, storage, mock_llm)
    summary = pipeline.run("USA", 1, "TOP3000", "fundamental6", category="fundamental")

    # Verify LLM prompt contained ONLY id & description, and excluded f_banned / f_low_cov / f_empty_desc
    assert len(mock_llm.call_history) == 1
    sent_fields = _extract_fields_block_from_prompt(mock_llm.call_history[0]["user_prompt"])
    sent_ids = {f["id"] for f in sent_fields}
    assert "f_banned" not in sent_ids
    assert "f_low_cov" not in sent_ids
    assert "f_empty_desc" not in sent_ids
    assert {"f_good_1", "f_good_2"}.issubset(sent_ids)
    for item in sent_fields:
        assert set(item.keys()) == {"id", "description"}

    assert summary.banned_90d_rejected_count == 1
    assert summary.all_heavy_rejected_count == 1
    assert summary.inserted_seed_count == 1


def test_seed_generator_expands_vector_fields_up_to_3_variants(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "state.db")
    fields = [
        {"id": "v_news_sent", "description": "News sentiment vector", "type": "VECTOR", "coverage": 0.90},
        {"id": "assets", "description": "Total assets", "type": "MATRIX", "coverage": 0.95},
    ]
    adapter = _StubAdapter(fields, tmp_path)
    mock_llm = MockLLMClient(
        responses=[
            {
                "signals": [
                    {
                        "expression": "ts_avg(v_news_sent, window=5) / assets",
                        "hypothesis": "Sentiment normalized by firm size",
                        "economic_mechanism": "Information diffusion",
                        "fields": ["v_news_sent", "assets"],
                    }
                ]
            }
        ]
    )

    pipeline = SeedGeneratorPipeline(adapter, storage, mock_llm)
    summary = pipeline.run("USA", 1, "TOP3000", "news12")

    # AST repaired ts_avg(..., window=5) -> ts_mean(..., 5) AND expanded bare VECTOR field into 3 scalar seeds
    assert summary.syntax_repaired_count == 1
    assert summary.vec_expanded_count == 3
    assert summary.inserted_seed_count == 3

    seeds = storage.fetch_pending_seeds(region="USA", delay=1, universe="TOP3000", dataset_id="news12")
    assert len(seeds) == 3
    exprs = [s["expression"] for s in seeds]
    assert exprs == [
        "ts_mean(vec_avg(v_news_sent), 5) / assets",
        "ts_mean(vec_sum(v_news_sent), 5) / assets",
        "ts_mean(vec_stddev(v_news_sent), 5) / assets",
    ]
