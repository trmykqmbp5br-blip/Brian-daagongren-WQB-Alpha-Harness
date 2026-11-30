"""Unit tests for Phase B: Account Pyramid Radar, 6-Step Field Prober, and Semantic Field Clustering."""
from __future__ import annotations

from pathlib import Path

from wqb_harness.pipelines.account_radar import rank_pyramid_opportunities
from wqb_harness.pipelines.enhancer import SimBudgetTracker
from wqb_harness.pipelines.field_prober import (
    FieldProberPipeline,
    build_field_probe_batch,
    classify_probe_metrics,
)
from wqb_harness.pipelines.harness_cli import main as cli_main
from wqb_harness.pipelines.run_phase2 import DryRunWQBAdapter
from wqb_harness.pipelines.seed_generator import _bucket_fields, classify_field_semantic_domain
from wqb_harness.core.config import load_settings
from wqb_harness.core.storage import StorageManager


def test_pyramid_opportunity_ranking_prefers_high_multiplier_underfilled_slots() -> None:
    opps = rank_pyramid_opportunities(
        multipliers=[
            {"region": "EUR", "category": "analyst", "multiplier": 1.6},
            {"region": "USA", "category": "fundamental", "multiplier": 1.1},
        ],
        submitted_counts={("USA", "fundamental"): 12, ("EUR", "analyst"): 0},
        configured_regions=["USA", "EUR"],
    )
    assert opps[0].region == "EUR"
    assert opps[0].category == "analyst"
    assert opps[0].multiplier == 1.6
    assert opps[0].priority_score > opps[1].priority_score


def test_field_prober_exact_4_batches_and_frequency_classification(tmp_path: Path) -> None:
    batch_vec = build_field_probe_batch("sent_vec", is_vector=True)
    assert len(batch_vec) == 4
    assert batch_vec[0] == "vec_avg(sent_vec)"
    assert "ts_std_dev(vec_avg(sent_vec), 66)" in batch_vec[3]

    q_prof = classify_probe_metrics(
        field_id="fnd6_ebitda",
        field_type="MATRIX",
        universe_size=3000,
        base_ls_count=2700,
        nonzero_long_count=2650,
        std5_ls_count=250,    # < 65% weekly change
        std66_ls_count=2500,  # >= 50% quarterly change -> MONTHLY_OR_QUARTERLY
    )
    assert q_prof.update_frequency == "MONTHLY_OR_QUARTERLY"
    assert "ts_backfill" in q_prof.recommended_ops

    storage = StorageManager(db_path=tmp_path / "state.db")
    adapter = DryRunWQBAdapter(data_dir=tmp_path, config=load_settings())
    adapter.attach_storage(storage)
    prober = FieldProberPipeline(adapter, storage)
    summary = prober.run(
        region="USA",
        delay=1,
        universe="TOP3000",
        dataset_id="fundamental6",
        budget=SimBudgetTracker(8),
        limit_fields=2,
    )
    assert summary.fields_probed == 2
    assert summary.sims_spent == 8
    stored = storage.get_field_probe_profiles(region="USA", dataset_id="fundamental6")
    assert len(stored) == 2


def test_semantic_field_clustering_and_cli_radar_and_probe(tmp_path: Path) -> None:
    fields = [
        {"id": "z_revenue", "description": "Total quarterly sales revenue"},
        {"id": "a_close", "description": "Daily closing stock price"},
        {"id": "b_cogs", "description": "Cost of goods sold"},
        {"id": "m_volume", "description": "Daily trading volume"},
    ]
    assert classify_field_semantic_domain(fields[0])[0] == "01_income_profitability"
    assert classify_field_semantic_domain(fields[2])[0] == "01_income_profitability"

    batches = _bucket_fields(fields, set(), batch_size=2, max_heavy_ratio=0.2)
    # Revenue and COGS must cluster together in Batch 1 despite z_ vs b_ alphabetical distance!
    batch1_ids = {f["id"] for f in batches[0]}
    assert batch1_ids == {"b_cogs", "z_revenue"}

    rc_radar = cli_main(["radar", "--db-path", str(tmp_path / "cli.db"), "--reports-dir", str(tmp_path / "rep"), "--dry-run"])
    assert rc_radar == 0
    rc_probe = cli_main(
        [
            "probe-fields",
            "--region", "USA",
            "--universe", "TOP3000",
            "--dataset", "fundamental6",
            "--limit-fields", "1",
            "--max-sims", "4",
            "--db-path", str(tmp_path / "cli.db"),
            "--reports-dir", str(tmp_path / "rep"),
            "--dry-run",
        ]
    )
    assert rc_probe == 0
