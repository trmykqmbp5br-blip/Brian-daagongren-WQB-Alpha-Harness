"""Regression tests for the 12 business/control-plane logic fixes (commit e4be7d1b audit)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from wqb_harness.ast_sandbox import (
    dataset_topology_usage,
    precheck_batch,
    record_fingerprint,
)
from wqb_harness.confirmation_desk import (
    _end_gate_dimension,
    _next_cmd,
    _ppa_dimension,
    build_health_card,
)
from wqb_harness.core.action_queue import build_action_queue
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.op_compressor import compress_expression
from wqb_harness.core.precheck_token import issue_token
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import write_signed_audit
from wqb_harness.pipelines.alpha_submitter import preflight_check_alpha
from wqb_harness.quality_gate import end_gate, ppa_eligibility, screen, selfcorr
from wqb_harness.sim_runner import build_precheck_kwargs, run_sim


class TestBusinessLogicAuditFixes(unittest.TestCase):
    def _full_settings(self, region: str = "USA") -> SimSettings:
        return SimSettings(
            region=region,
            universe="TOP3000",
            delay=1,
            neutralization="SUBINDUSTRY",
            decay=0,
            truncation=0.08,
            simulation_mode="FULL",
        )

    def _healthy_pnl(self, start_year: int = 2018, n: int = 40) -> dict[str, float]:
        return {f"{start_year + (i // 12):04d}-{(i % 12) + 1:02d}-01": float(i * 100.0) for i in range(n)}

    # ------------------------------------------------------------------
    # 1. PPA POWER_POOL_CORRELATION == FAIL must never be confirmed/PASS
    # ------------------------------------------------------------------
    def test_ppa_ppc_fail_never_confirmed_or_pass(self) -> None:
        sim = SimResult(
            alpha_id="PPA_FAIL_1",
            expression="rank(close)",
            settings=self._full_settings(),
            sharpe=1.8,
            fitness=1.2,
            turnover=0.20,
            margin_bps=12.0,
            pnl_series=self._healthy_pnl(),
            yearly_stats=[
                {"year": y, "sharpe": 1.6, "drawdown": 0.05}
                for y in range(2018, 2024)
            ],
            classifications=[{"id": "POWER_POOL:POWER_POOL_ELIGIBLE", "name": "Power Pool Alpha"}],
            checks=[
                {"name": "LOW_SHARPE", "result": "PASS"},
                {"name": "POWER_POOL_CORRELATION", "result": "FAIL", "value": 0.72},
            ],
        )
        elig = ppa_eligibility(sim)
        self.assertEqual(elig["status"], "FAIL")
        self.assertFalse(elig["confirmed"])

        eg = end_gate(sim, channel="PPA")
        self.assertEqual(eg["verdict"], "CLOSE")
        self.assertEqual(eg["ppa_eligibility_verdict"], "CLOSE")

        with tempfile.TemporaryDirectory() as td:
            camp = Path(td)
            audits = camp / "audits"
            audits.mkdir(parents=True, exist_ok=True)
            # Simulate an earlier signed end-gate UNKNOWN(ppa_unconfirmed) + refreshed FAIL
            write_signed_audit(
                audits / "end-gate_PPA_FAIL_1.json",
                {"verdict": "UNKNOWN", "unknown_sources": ["ppa_unconfirmed"]},
            )
            write_signed_audit(
                audits / "ppa_eligibility_PPA_FAIL_1.json",
                {**elig, "alpha_id": "PPA_FAIL_1", "channel": "PPA", "refreshed": True},
            )
            eg_dim = _end_gate_dimension({"channel": "PPA"}, "PPA_FAIL_1", camp)
            ppa_dim = _ppa_dimension({"channel": "PPA"}, "PPA_FAIL_1", camp)
            self.assertEqual(eg_dim["status"], "REJECT")
            self.assertEqual(ppa_dim["status"], "REJECT")

    # ------------------------------------------------------------------
    # 2. screen() PPA UNCONFIRMED must NOT swallow soft_fails in FULL mode
    # ------------------------------------------------------------------
    def test_screen_ppa_unconfirmed_does_not_swallow_soft_fails(self) -> None:
        sim = SimResult(
            alpha_id="PPA_SOFTFAIL_1",
            expression="rank(close)",
            settings=self._full_settings(),
            sharpe=0.70,
            fitness=0.40,
            turnover=0.20,
            margin_bps=12.0,
            pnl_series=self._healthy_pnl(),
            classifications=[],
            checks=[
                {"name": "LOW_SHARPE", "result": "FAIL", "value": 0.70},
                {"name": "POWER_POOL_CORRELATION", "result": "PENDING"},
            ],
        )
        res = screen([sim], channel="PPA")
        self.assertEqual(res["verdict"], "REJECT")
        self.assertEqual(res["kept"], [])
        self.assertEqual(len(res["rejected"]), 1)
        self.assertIn("LOW_SHARPE", res["rejected"][0]["reasons"])

    # ------------------------------------------------------------------
    # 3. selfcorr() must fail-closed (UNKNOWN) on non-overlapping PnL
    # ------------------------------------------------------------------
    def test_selfcorr_non_overlapping_pnl_returns_unknown(self) -> None:
        cand = SimResult(
            alpha_id="SC_NO_OVERLAP",
            expression="rank(close)",
            settings=self._full_settings(),
            pnl_series={f"2024-01-{d:02d}": float(d * 10) for d in range(1, 20)},
        )
        os_pnls = {
            "OS_OLD_1": {f"2018-01-{d:02d}": float(d * 5) for d in range(1, 20)},
        }
        res = selfcorr(cand, os_pnls)
        self.assertEqual(res["verdict"], "UNKNOWN")
        self.assertIsNone(res["max_corr"])
        self.assertEqual(res["missing_count"], 1)

    # ------------------------------------------------------------------
    # 4. op_compressor must NOT strip cross-sectional rank/zscore inside ts_rank
    # ------------------------------------------------------------------
    def test_op_compressor_preserves_cross_sectional_inside_ts_rank(self) -> None:
        for expr in (
            "ts_rank(rank(close), 20)",
            "ts_rank(zscore(close), 20)",
            "ts_rank(scale(close), 20)",
            "ts_rank(normalize(close), 20)",
        ):
            res = compress_expression(expr)
            self.assertEqual(res.compressed.replace(" ", ""), expr.replace(" ", ""))
        # Pure cross-sectional nested rank(zscore(close)) still compresses losslessly
        res_cs = compress_expression("rank(zscore(close))")
        self.assertEqual(res_cs.compressed.replace(" ", ""), "rank(close)")

    # ------------------------------------------------------------------
    # 5. build_precheck_kwargs respects channel="PPA" -> FULL sim_mode
    # ------------------------------------------------------------------
    def test_build_precheck_kwargs_respects_ppa_channel(self) -> None:
        draft = {"expressions": ["rank(close)"], "settings": {"region": "USA", "delay": 1}}
        kw_ra = build_precheck_kwargs(draft, channel="RA", mode="probe")
        kw_ppa = build_precheck_kwargs(draft, channel="PPA", mode="probe")
        self.assertEqual(kw_ra["sim_mode"], "QUICK")
        self.assertEqual(kw_ppa["sim_mode"], "FULL")

    # ------------------------------------------------------------------
    # 6. precheck_batch hypothesis index alignment + record_fingerprint topology bump
    # ------------------------------------------------------------------
    def test_precheck_hypothesis_alignment_and_topology_bump(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fp_db = Path(td) / "fp.sqlite"
            draft = {
                "settings": {"region": "USA", "universe": "TOP3000", "delay": 1, "dataset_id": "mdl_test"},
                "batch": [
                    {"expression": "rank(close)", "hypothesis": "hyp_zero_long_close_momentum_test"},
                    {"expression": "zscore(volume)", "hypothesis": "hyp_one_volume_surprise_test"},
                ],
            }
            rep = precheck_batch(draft, channel="RA", mode="probe", fingerprint_db=fp_db)
            self.assertEqual(len(rep.items), 2)
            self.assertEqual(rep.items[0].hypothesis, "hyp_zero_long_close_momentum_test")
            self.assertEqual(rep.items[1].hypothesis, "hyp_one_volume_surprise_test")

            record_fingerprint(
                rep.items[0].md5, "rank(close)",
                fingerprint_db=fp_db, settings=self._full_settings(),
                sim_mode="FULL", dataset_id="mdl_test",
            )
            usage = dataset_topology_usage("mdl_test", fingerprint_db=fp_db)
            self.assertTrue(sum(usage.values()) >= 1)

    # ------------------------------------------------------------------
    # 7. _next_cmd stops on hard-failed selfcorr (even if prodcorr unmeasured)
    #    and stops on PPA PENDING_REVIEW
    # ------------------------------------------------------------------
    def test_next_cmd_no_infinite_loop_on_failed_sc_or_pending_review(self) -> None:
        camp = Path("campaigns/dummy")
        dims_sc_fail = {
            "base_gate": {"status": "PASS", "evidence": {}},
            "end_gate": {"status": "PASS", "evidence": {}},
            "pc_sc": {
                "status": "REJECT",
                "evidence": {
                    "needs_measurement": True,
                    "channel": "RA",
                    "prod_corr": None,
                    "power_pool_corr": None,
                    "local_sc": 0.85,
                    "pc_limit": 0.70,
                    "ppac_limit": 0.50,
                    "sc_limit": 0.50,
                    "reasons": ["prod_corr missing/invalid: None", "local_sc=0.8500 >= limit 0.50"],
                },
            },
            "robust": {"status": "PASS", "evidence": {}},
            "skeptic": {"status": "PASS", "evidence": {}},
            "ppa": {"status": "NOT_APPLICABLE", "evidence": {}},
        }
        self.assertEqual(_next_cmd("A1", camp, dims_sc_fail, {"channel": "RA"}), "STOP_REJECTED")

        dims_ppa_pending = {
            "base_gate": {"status": "PASS", "evidence": {}},
            "end_gate": {"status": "PASS", "evidence": {}},
            "pc_sc": {"status": "PASS", "evidence": {"channel": "PPA"}},
            "robust": {"status": "PASS", "evidence": {}},
            "skeptic": {"status": "PASS", "evidence": {}},
            "ppa": {"status": "PENDING_REVIEW", "evidence": {}},
        }
        self.assertEqual(_next_cmd("A2", camp, dims_ppa_pending, {"channel": "PPA"}), "HUMAN_REVIEW_PENDING")

    # ------------------------------------------------------------------
    # 8. end_gate SIGNAL_EXPIRED_2Y sorts years and filters zero-dd stubs
    # ------------------------------------------------------------------
    def test_end_gate_signal_expired_sorts_years_and_ignores_zero_dd_stub(self) -> None:
        # Reverse-chronological years where recent 2 years (2023, 2022) are strong (2.0),
        # oldest 2 years (2018, 2019) are weak (0.2), plus a 2024 zero-dd placeholder stub.
        sim = SimResult(
            alpha_id="EG_ORDER_1",
            expression="rank(close)",
            settings=self._full_settings(),
            sharpe=1.8,
            fitness=1.2,
            turnover=0.20,
            margin_bps=12.0,
            pnl_series=self._healthy_pnl(),
            yearly_stats=[
                {"year": 2024, "sharpe": 0.0, "drawdown": 0.0},
                {"year": 2023, "sharpe": 2.0, "drawdown": 0.04},
                {"year": 2022, "sharpe": 1.9, "drawdown": 0.05},
                {"year": 2021, "sharpe": 1.5, "drawdown": 0.06},
                {"year": 2020, "sharpe": 1.4, "drawdown": 0.06},
                {"year": 2019, "sharpe": 0.2, "drawdown": 0.10},
                {"year": 2018, "sharpe": 0.2, "drawdown": 0.10},
            ],
        )
        eg = end_gate(sim, channel="RA")
        self.assertFalse(eg["diagnostics"].get("signal_expired_2y", False))

    # ------------------------------------------------------------------
    # 9. action_queue skips already-upgraded QUICK exprs & UNKNOWN mode & flipped negative exprs
    # ------------------------------------------------------------------
    def test_action_queue_upgrade_dedup_unknown_mode_and_neg_flip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            camp = Path(td)
            (camp / "batches").mkdir(parents=True)
            (camp / "batches" / "batch_001_results.json").write_text(
                json.dumps({
                    "settings": {"simulation_mode": "QUICK"},
                    "results": [
                        {"alpha_id": "Q1", "settings": {"simulation_mode": "QUICK"}},
                    ],
                }),
                encoding="utf-8",
            )
            (camp / "batches" / "batch_002_results.json").write_text(
                json.dumps({
                    "settings": {"simulation_mode": "FULL"},
                    "results": [
                        {"alpha_id": "F1", "settings": {"simulation_mode": "FULL"}},
                    ],
                }),
                encoding="utf-8",
            )
            (camp / "alpha-index.tsv").write_text(
                "\n".join([
                    "alpha_id\tsharpe\tfitness\tgate_status\tnext_action\texpression",
                    "Q1\t1.50\t1.00\t\t\trank(close)",
                    "F1\t1.55\t1.05\t\t\trank(close)",
                    "U1\t1.60\t1.10\t\t\tzscore(volume)",
                    "NEG1\t-1.20\t0.80\t\t\t-rank(open)",
                    "POS1\t1.20\t0.80\t\t\trank(open)",
                ]),
                encoding="utf-8",
            )
            q = build_action_queue(camp)
            self.assertEqual([x["alpha_id"] for x in q["pending_promote"]], [])
            self.assertEqual([x["alpha_id"] for x in q["pending_certify"]], ["F1"])
            self.assertEqual([x["alpha_id"] for x in q["pending_flip"]], [])

    # ------------------------------------------------------------------
    # 10. preflight_check_alpha enforces power_pool_corr and passes effective channel
    # ------------------------------------------------------------------
    def test_preflight_check_alpha_checks_ppac_and_channel(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "test.sqlite"
            storage = StorageManager(db_path=db_path)
            with storage._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO alphas_record (
                        md5_hash, alpha_id, expression, canonical_expression,
                        region, universe, delay, neutralization, decay, truncation,
                        status, fail_ra_count, prod_corr, prod_corr_at,
                        power_pool_corr, slot_type, turnover, margin, self_corr
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), ?, ?, ?, ?, ?)
                    """,
                    (
                        "md5_ppa_1", "PPA_SUB_1", "rank(close)", "rank(close)",
                        "USA", "TOP3000", 1, "SUBINDUSTRY", 0, 0.08,
                        "SIMULATED", 0, 0.40,
                        0.62, "PPA", 0.20, 12.0, 0.20,
                    ),
                )
            ok, errs, _ = preflight_check_alpha(storage, "PPA_SUB_1", allow_ppa_route=True)
            self.assertFalse(ok)
            self.assertTrue(any("power_pool_corr" in e for e in errs))

    # ------------------------------------------------------------------
    # 11. run_sim with precheck_token + in-memory parent_alpha_id preserves draft SHA256
    # ------------------------------------------------------------------
    def test_run_sim_with_parent_alpha_id_does_not_break_precheck_token(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            camp = Path(td) / "camp"
            camp.mkdir()
            draft_path = camp / "draft.json"
            draft_path.write_text(
                json.dumps({
                    "settings": {"region": "USA", "universe": "TOP3000", "delay": 1},
                    "expressions": ["rank(close)", "rank(open)"],
                }),
                encoding="utf-8",
            )
            tok = issue_token(
                draft_path, channel="RA",
                verdict={"total": 2, "passed": 2, "rejected": 0, "ok": True},
                mode="diagnose",
            )
            fake_adapter = MagicMock()
            fake_adapter.submit_multi_simulation.return_value = [
                SimResult(alpha_id="A_1", expression="rank(close)", settings=self._full_settings()),
                SimResult(alpha_id="A_2", expression="rank(open)", settings=self._full_settings()),
            ]
            hist_db = Path(td) / "hist.sqlite"
            st = StorageManager(db_path=hist_db)
            st.upsert_datafields_cache(
                region="USA", delay=1, universe="TOP3000", dataset_id="pv1",
                fields=[
                    {"id": "close", "dataset_id": "pv1", "type": "MATRIX", "coverage": 0.99, "description": "close"},
                    {"id": "open", "dataset_id": "pv1", "type": "MATRIX", "coverage": 0.99, "description": "open"},
                ],
            )
            res = run_sim(
                camp, draft_path, channel="RA", adapter=fake_adapter,
                live=True, mode="diagnose",
                fingerprint_db=Path(td) / "fp.sqlite",
                db=hist_db,
                slot_token_dir=Path(td) / "slots",
                precheck_token=tok["nonce"],
                token_channel="RA",
                token_mode="diagnose",
                parent_alpha_id="PARENT_99",
            )
            self.assertTrue(res["ok"], f"run_sim failed: {res}")
            # Draft on disk must remain unmodified (no parent_alpha_id written)
            on_disk = json.loads(draft_path.read_text(encoding="utf-8"))
            self.assertNotIn("parent_alpha_id", on_disk)



    # ------------------------------------------------------------------
    # 12. _cli_sync_os uses total OS count (not incremental synced_count) for verified_empty
    # ------------------------------------------------------------------
    def test_sync_os_incremental_zero_does_not_mark_non_empty_region_verified_empty(self) -> None:
        from wqb_harness import state_gov

        with tempfile.TemporaryDirectory() as td:
            fake_root = Path(td)
            fake_adapter = MagicMock()
            fake_adapter.sync_os_alphas.return_value = 0  # all existing OS rows are fresh
            fake_storage = MagicMock()
            fake_storage.get_os_alpha_ids.return_value = ["OS_1", "OS_2", "OS_3"]

            args = SimpleNamespace(regions=["USA"], stale_days=7, force=False)
            with (
                patch.object(state_gov, "REPO_ROOT", fake_root),
                patch("wqb_harness.core.auth.create_session_cached", return_value=MagicMock()),
                patch("wqb_harness.core.wqb_adapter.WQBAdapter", return_value=fake_adapter),
                patch("wqb_harness.core.storage.StorageManager", return_value=fake_storage),
            ):
                rc = state_gov._cli_sync_os(args)
            self.assertEqual(rc, 0)
            wm = json.loads((fake_root / ".state" / "os_sync_state.json").read_text(encoding="utf-8"))
            self.assertEqual(wm["regions"]["USA"]["os_count"], 3)
            self.assertEqual(wm["regions"]["USA"]["synced_count"], 0)
            self.assertFalse(wm["regions"]["USA"]["verified_empty"])


if __name__ == "__main__":
    unittest.main()
