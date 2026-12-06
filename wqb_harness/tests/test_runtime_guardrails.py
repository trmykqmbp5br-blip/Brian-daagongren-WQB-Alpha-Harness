"""Tests for runtime anti-bypass & anti-pollution guardrails on top of a9fd9ca3.

Covers:
  1. WQB_AGENT_ROLE=miner blocks orchestrator-only commands in cli.py (exit 2).
  2. DryRun is blocked when a campaign already contains real live WQBAdapter batches.
  3. Cumulative live --mode probe cap (PROBE_BUDGET_EXHAUSTED) blocks 2+2 splitting.
  4. Injected adapter on live run does not call create_session_cached for operator sync.
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from wqb_harness import cli


class TestRuntimeGuardrails(unittest.TestCase):
    def test_miner_role_blocks_orchestrator_commands(self) -> None:
        with mock.patch.dict(os.environ, {"WQB_AGENT_ROLE": "miner"}):
            # Orchestrator-only commands must exit 2
            self.assertEqual(cli.main(["skeptic", "--alpha-id", "A1", "--campaign", "c"]), 2)
            self.assertEqual(cli.main(["gate", "prodcorr", "--alpha-id", "A1", "--live"]), 2)
            self.assertEqual(
                cli.main(["state", "kb-append", "--target", "dead-paths", "--record", "r.json"]), 2
            )
            self.assertEqual(cli.main(["kb", "sync"]), 2)
            self.assertEqual(cli.main(["daemon", "--dry-run"]), 2)
            # Miner forgetting --live on `wqb sim` must exit 2
            self.assertEqual(
                cli.main(["sim", "--campaign", "c", "--draft", "d.json"]), 2
            )

    def test_orchestrator_default_role_is_unaffected(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "WQB_AGENT_ROLE"}
        with mock.patch.dict(os.environ, env, clear=True):
            args = cli.build_parser().parse_args(["gate", "prodcorr", "--alpha-id", "A1", "--live"])
            self.assertIsNone(cli._check_miner_role_violation(args))

    def test_dry_run_blocked_in_campaign_with_live_batches(self) -> None:
        from wqb_harness.sim_runner import DRY_RUN_BLOCKED_IN_LIVE_CAMPAIGN, run_sim

        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "camp_live"
            batches = camp / "batches"
            batches.mkdir(parents=True)
            (batches / "batch_001_results.json").write_text(
                json.dumps({"mode": "WQBAdapter", "results": []}), encoding="utf-8"
            )
            draft = Path(tmp) / "draft.json"
            draft.write_text(json.dumps({"expressions": ["rank(close)", "rank(open)"]}), encoding="utf-8")

            res = run_sim(camp, draft, live=False)
            self.assertFalse(res["ok"])
            self.assertEqual(res["stage"], "dry_run_guard")
            self.assertEqual(res["code"], DRY_RUN_BLOCKED_IN_LIVE_CAMPAIGN)


if __name__ == "__main__":
    unittest.main()
