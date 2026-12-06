"""Tests for Stage-0 Bare-Field Radar, Anti-Leak Action Queue, and Thin CLI Accelerators."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from wqb_harness import cli
from wqb_harness.core.action_queue import build_action_queue, render_action_queue_lines
from wqb_harness.core.field_radar import build_radar_draft


class TestBusinessWorkflowAccelerators(unittest.TestCase):
    def test_action_queue_surfaces_promote_certify_repair_and_flip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "camp"
            (camp / "batches").mkdir(parents=True)
            (camp / "audits").mkdir(parents=True)

            # Batch 1: QUICK mode for A_QUICK; FULL mode for A_FULL
            (camp / "batches" / "batch_001_results.json").write_text(
                json.dumps({
                    "settings": {"simulation_mode": "QUICK"},
                    "results": [{"alpha_id": "A_QUICK"}],
                }),
                encoding="utf-8",
            )
            (camp / "batches" / "batch_002_results.json").write_text(
                json.dumps({
                    "settings": {"simulation_mode": "FULL"},
                    "results": [{"alpha_id": "A_FULL"}],
                }),
                encoding="utf-8",
            )
            # Mark end_gate done for A_FULL, leaving selfcorr + robust pending
            (camp / "audits" / "end_gate_A_FULL.json").write_text("{}", encoding="utf-8")

            tsv = "\n".join([
                "alpha_id\texpression\tregion\tuniverse\tdelay\tsharpe\tfitness\tturnover\tmargin_bps\trank_score\tgate_status\tnext_action",
                "A_QUICK\trank(close)\tUSA\tTOP3000\t1\t1.35\t0.90\t0.15\t12.0\t1.21\t\t",
                "A_FULL\trank(open)\tUSA\tTOP3000\t1\t1.60\t1.10\t0.12\t14.0\t1.76\tPASS\t",
                "A_REP\trank(high)\tUSA\tTOP3000\t1\t0.88\t0.50\t0.14\t11.0\t0.44\t\t",
                "A_FLIP\trank(low)\tUSA\tTOP3000\t1\t-1.45\t-0.80\t0.11\t-10.0\t-1.16\t\t",
                "DRY12345\trank(volume)\tUSA\tTOP3000\t1\t1.99\t1.50\t0.14\t16.0\t2.98\t\t",
            ]) + "\n"
            (camp / "alpha-index.tsv").write_text(tsv, encoding="utf-8")

            q = build_action_queue(camp)
            self.assertEqual(q["total_live_rows"], 4)  # DRY12345 ignored
            self.assertEqual([x["alpha_id"] for x in q["pending_promote"]], ["A_QUICK"])
            self.assertEqual([x["alpha_id"] for x in q["pending_certify"]], ["A_FULL"])
            self.assertEqual(q["pending_certify"][0]["missing"], ["selfcorr", "robust"])
            self.assertEqual([x["alpha_id"] for x in q["pending_repair"]], ["A_REP"])
            self.assertEqual([x["alpha_id"] for x in q["pending_flip"]], ["A_FLIP"])

            lines = render_action_queue_lines(q)
            self.assertTrue(any("action_queue=promote:1 certify:1 repair:1 flip:1" in ln for ln in lines))

    def test_stage0_radar_wraps_vector_and_excludes_banned_and_sparse(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            profile = {
                "scope": {"region": "GLB", "delay": 1, "universe": "TOPDIV3000", "dataset_id": "anl69"},
                "fields": {
                    "f_vec": {
                        "type": "VECTOR", "description": "Analyst sentiment vector",
                        "coverage_regime": "event_sparse", "crowding_tier": "low", "crowding_pct": 10.0,
                        "banned": False,
                    },
                    "f_mat": {
                        "type": "MATRIX", "description": "EPS revision",
                        "coverage_regime": "core_daily", "crowding_tier": "virgin", "crowding_pct": 0.0,
                        "banned": False,
                    },
                    "f_ban": {
                        "type": "MATRIX", "description": "Banned field",
                        "coverage_regime": "core_daily", "crowding_tier": "low", "crowding_pct": 5.0,
                        "banned": True,
                    },
                    "f_sparse": {
                        "type": "MATRIX", "description": "Sparse field",
                        "coverage_regime": "sparse_both", "crowding_tier": "low", "crowding_pct": 2.0,
                        "banned": False,
                    },
                },
            }
            pfile = tmp_path / "anl69.json"
            pfile.write_text(json.dumps(profile), encoding="utf-8")
            out_draft = tmp_path / "radar.json"

            rc = cli.main(["radar", "--profile", str(pfile), "--out", str(out_draft), "--channel", "PPA"])
            self.assertEqual(rc, 0)
            draft = json.loads(out_draft.read_text(encoding="utf-8"))
            self.assertTrue(draft["radar"])
            self.assertEqual(draft["settings"]["simulation_mode"], "FULL")
            self.assertEqual(draft["settings"]["neutralization"], "COUNTRY")
            exprs = [it["expression"] for it in draft["batch"]]
            self.assertEqual(exprs, ["ts_backfill(f_mat, 66)", "ts_backfill(vec_avg(f_vec), 66)"])

    def test_miner_role_blocks_run_batch_without_live(self) -> None:
        with mock.patch.dict(os.environ, {"WQB_AGENT_ROLE": "miner"}):
            rc = cli.main(["run-batch", "--campaign", "c", "--draft", "d.json"])
            self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
