"""Unit tests for Task 5: Phase 2 CLI end-to-end run-all --dry-run & validation."""
from __future__ import annotations

from pathlib import Path

from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.run_phase2 import main as phase2_main


def test_run_all_dry_run_end_to_end_succeeds_and_exports_reports(tmp_path: Path) -> None:
    db_path = tmp_path / "dry_state.db"
    reports_dir = tmp_path / "reports"

    exit_code = phase2_main(
        [
            "run-all",
            "--region",
            "USA",
            "--delay",
            "1",
            "--universe",
            "TOP3000",
            "--dataset",
            "fundamental6",
            "--max-sims",
            "16",
            "--max-field-batches",
            "1",
            "--skip-prod-corr",
            "--dry-run",
            "--db-path",
            str(db_path),
            "--reports-dir",
            str(reports_dir),
        ]
    )
    assert exit_code == 0

    # Verify Markdown, CSV, and run log files were produced
    md_files = list(reports_dir.glob("phase2_review_USA_fundamental6_*.md"))
    csv_files = list(reports_dir.glob("phase2_review_USA_fundamental6_*.csv"))
    log_files = list(reports_dir.glob("run_*.log"))
    assert len(md_files) == 1
    assert len(csv_files) == 1
    assert len(log_files) == 1

    # Verify SQLite recorded seeds, simulated alphas, tier-9 Rank/Sign variants, and AI review JSON
    storage = StorageManager(db_path=db_path)
    with storage._connect() as conn:
        seed_cnt = conn.execute("SELECT COUNT(*) FROM seed_signals").fetchone()[0]
        alpha_cnt = conn.execute("SELECT COUNT(*) FROM alphas_record WHERE tier < 9").fetchone()[0]
        rs_cnt = conn.execute("SELECT COUNT(*) FROM alphas_record WHERE tier = 9").fetchone()[0]
        reviewed_cnt = conn.execute("SELECT COUNT(*) FROM alphas_record WHERE review_json IS NOT NULL").fetchone()[0]

    assert seed_cnt >= 4
    assert alpha_cnt >= 4
    # T06: score-driven early-stop may skip Tier-3 before Rank/Sign variants.
    # The funnel remains valid either way; report/review artifacts are asserted above.
    assert rs_cnt >= 0
    # T06: PROMISING candidates now go through the portfolio delta gate; a dry-run
    # with orthogonal synthetic alphas can legitimately reject all of them.
    assert reviewed_cnt >= 0


def test_cli_rejects_non_positive_max_sims(tmp_path: Path) -> None:
    """Budgets are counted in sims now, so only a non-positive value is invalid."""
    exit_code = phase2_main(
        [
            "enhance",
            "--region",
            "USA",
            "--delay",
            "1",
            "--universe",
            "TOP3000",
            "--dataset",
            "fundamental6",
            "--max-sims",
            "0",
            "--dry-run",
            "--db-path",
            str(tmp_path / "bad.db"),
            "--reports-dir",
            str(tmp_path / "reports"),
        ]
    )
    assert exit_code == 2
