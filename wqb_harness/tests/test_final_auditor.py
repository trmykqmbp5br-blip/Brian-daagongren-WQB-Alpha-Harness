"""Unit tests for Task 4: FinalAuditorPipeline (paired Rank/Sign, seen-field SC gate, AI reject, reports)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from wqb_harness.core.llm_client import MockLLMClient
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import WQBAdapter
from wqb_harness.pipelines.enhancer import SimBudgetTracker
from wqb_harness.pipelines.final_auditor import FinalAuditorPipeline


def _make_cum_pnl(daily: np.ndarray, start: str = "2023-01-02") -> dict[str, float]:
    dates = pd.bdate_range(start=start, periods=len(daily) + 1)
    cum = np.concatenate([[0.0], np.cumsum(daily)])
    return {d.strftime("%Y-%m-%d"): float(v) for d, v in zip(dates, cum)}


def _corr_vector(base: np.ndarray, target_corr: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    b = base - base.mean()
    b = b / np.linalg.norm(b)
    n = rng.normal(0, 1, size=len(base))
    n = n - n.mean()
    n = n - np.dot(n, b) * b
    n = n / np.linalg.norm(n)
    return target_corr * b + np.sqrt(1.0 - target_corr**2) * n


class _AuditMockAdapter(WQBAdapter):
    def __init__(self, tmp_path: Path, pnl_by_id: dict[str, dict[str, float]], *, prod_corr: float = 0.35) -> None:
        super().__init__(data_dir=tmp_path, session=object(), legacy_root=tmp_path)
        self.pnl_by_id = pnl_by_id
        self.prod_corr = prod_corr
        self.submitted_batches: list[list[str]] = []
        self.marked_blue: list[tuple[str, str]] = []
        self._cnt = 0

    def get_alpha_pnl(self, alpha_id: str) -> dict[str, float]:
        return dict(self.pnl_by_id.get(alpha_id, {}))

    def get_datafields(self, *_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
        return [
            {"id": "f_a", "description": "Field A", "type": "MATRIX"},
            {"id": "f_b", "description": "Field B", "type": "MATRIX"},
            {"id": "f_c", "description": "Field C", "type": "MATRIX"},
            {"id": "f_seen", "description": "Seen Field", "type": "MATRIX"},
            {"id": "f_fresh", "description": "Fresh Field", "type": "MATRIX"},
        ]

    def submit_multi_simulation(
        self, expressions: list[str], shared_settings: SimSettings, **_kwargs: Any
    ) -> list[SimResult]:
        assert len(expressions) == 4
        self.submitted_batches.append(list(expressions))
        res: list[SimResult] = []
        for expr in expressions:
            self._cnt += 1
            res.append(
                SimResult(
                    alpha_id=f"RS{self._cnt:05d}",
                    expression=expr,
                    settings=shared_settings,
                    sharpe=1.5,
                    fitness=1.0,
                    turnover=0.15,
                    margin_bps=15.0,
                    long_count=200,
                    short_count=200,
                    checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
                )
            )
        return res

    def check_prod_correlation(self, alpha_id: str) -> float:
        return self.prod_corr

    def mark_alpha_blue(self, alpha_id: str, description: str) -> bool:
        self.marked_blue.append((alpha_id, description))
        return True


def _review_payload(verdict: str) -> dict[str, Any]:
    return {
        "economic_explanation": "盈利能力改善带动未来超额收益",
        "high_value_meaning": "值越大代表资产回报率越高",
        "long_short_rationale": "做多高盈利质量公司，做空低质量公司",
        "counter_arguments_and_risks": [
            "可能受特定行业周期或会计口径变化驱动",
            "极端财报异常值可能夸大历史回测表现",
        ],
        "verdict": verdict,
        "platform_description": "Profitability efficiency factor based on fundamental ratio.",
    }


def test_paired_and_single_rank_sign_batches_verdict_reject_and_reports(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "state.db")
    settings = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")

    rng = np.random.default_rng(11)
    os_ret = rng.normal(0, 1, size=300)
    storage.upsert_os_alpha_pnl(
        alpha_id="OS001", region="USA", universe="TOP3000", delay=1,
        expression="rank(close)", submitted_at="2025-01-01", pnl_series=_make_cum_pnl(os_ret),
    )

    pnl_map: dict[str, dict[str, float]] = {}
    for idx, (aid, expr) in enumerate([("ALP_A", "f_a"), ("ALP_B", "f_b"), ("ALP_C", "f_c")], start=1):
        pnl_map[aid] = _make_cum_pnl(_corr_vector(os_ret, 0.15, seed=100 + idx))
        storage.record_sim_result(
            SimResult(
                alpha_id=aid, expression=expr, settings=settings,
                sharpe=2.0 - idx * 0.1, fitness=1.2, turnover=0.14, margin_bps=18.0,
                long_count=200, short_count=200, checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
                yearly_stats=[{"year": 2024, "sharpe": 1.7}],
            ),
            dataset_id="fundamental6",
            tier=1,
        )

    adapter = _AuditMockAdapter(tmp_path, pnl_map, prod_corr=0.35)
    # T12: recommended alphas become PENDING_REVIEW (no automatic blue marking).
    mock_llm = MockLLMClient(
        responses=[
            _review_payload("RECOMMEND"),
            _review_payload("REJECT"),
            _review_payload("CAUTION"),
        ]
    )

    auditor = FinalAuditorPipeline(adapter, storage, mock_llm, reports_dir=tmp_path / "reports")
    report = auditor.run("USA", "fundamental6", budget=SimBudgetTracker(8), skip_prod_corr=False, dry_run=False)

    # Verify exact-4 batches: 1 pair [rank(A), sign(A), rank(B), sign(B)] + 1 single [rank(C), sign(C), zscore(C), ts_decay_linear(C, 5)]
    assert len(adapter.submitted_batches) == 2
    assert adapter.submitted_batches[0] == ["rank(f_a)", "sign(f_a)", "rank(f_b)", "sign(f_b)"]
    assert adapter.submitted_batches[1] == ["rank(f_c)", "sign(f_c)", "zscore(f_c)", "ts_decay_linear(f_c, 5)"]
    # Original expressions must never be re-submitted
    all_submitted = [e for b in adapter.submitted_batches for e in b]
    assert "f_a" not in all_submitted and "f_b" not in all_submitted and "f_c" not in all_submitted

    # Verify REJECT never calls mark_alpha_blue, and submit_alpha does not exist
    assert not hasattr(adapter, "submit_alpha")
    marked_ids = [aid for aid, _ in adapter.marked_blue]
    assert marked_ids == []  # T12: no automatic blue marking
    assert all(it.status in {"PENDING_REVIEW", "REJECTED"} for it in report.items)
    assert report.marked_blue_count == 0  # T12: humans approve via review page
    assert report.rejected_count == 1

    # Verify Markdown + CSV reports exist on disk
    assert Path(report.markdown_report_path).is_file()
    assert Path(report.csv_report_path).is_file()
    md_text = Path(report.markdown_report_path).read_text(encoding="utf-8")
    assert "反面质疑与潜在风险" in md_text
    assert "ALP_A" in md_text and "ALP_B" in md_text and "ALP_C" in md_text


def test_seen_field_blocks_self_corr_045_while_fresh_field_allows_045(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "state.db")
    settings = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")

    # Mark f_seen as submitted 120 days ago -> seen_fields (triggers 0.40 strict SelfCorr cap)
    old_date = (datetime.now(timezone.utc) - timedelta(days=120)).isoformat()
    storage.record_submitted_field_usage(region="USA", field_ids=["f_seen"], alpha_id="OS_OLD", submitted_at=old_date)

    rng = np.random.default_rng(55)
    os_ret = rng.normal(0, 1, size=400)
    storage.upsert_os_alpha_pnl(
        alpha_id="OS001", region="USA", universe="TOP3000", delay=1,
        expression="rank(close)", submitted_at=old_date, pnl_series=_make_cum_pnl(os_ret),
    )

    # Both candidates have exact SelfCorr = 0.45 against OS001
    pnl_045 = _make_cum_pnl(_corr_vector(os_ret, 0.45, seed=77))
    pnl_map = {"ALP_SEEN": pnl_045, "ALP_FRESH": pnl_045}

    for aid, expr in [("ALP_SEEN", "rank(f_seen)"), ("ALP_FRESH", "rank(f_fresh)")]:
        storage.record_sim_result(
            SimResult(
                alpha_id=aid, expression=expr, settings=settings,
                sharpe=1.8, fitness=1.1, turnover=0.12, margin_bps=16.0,
                long_count=200, short_count=200, checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
            ),
            dataset_id="fundamental6",
            tier=1,
        )

    adapter = _AuditMockAdapter(tmp_path, pnl_map)
    mock_llm = MockLLMClient(responses=[_review_payload("RECOMMEND")])

    auditor = FinalAuditorPipeline(adapter, storage, mock_llm, reports_dir=tmp_path / "reports")
    report = auditor.run("USA", "fundamental6", budget=SimBudgetTracker(4), skip_prod_corr=True, dry_run=False)

    by_id = {it.alpha_id: it for it in report.items}
    assert by_id["ALP_SEEN"].uses_seen_field is True
    assert by_id["ALP_SEEN"].status == "REJECTED"
    assert any("0.40" in r for r in by_id["ALP_SEEN"].rejection_reasons)

    assert by_id["ALP_FRESH"].uses_seen_field is False
    assert by_id["ALP_FRESH"].status == "PENDING_REVIEW"
    assert report.passed_stage4_1_local == 1
