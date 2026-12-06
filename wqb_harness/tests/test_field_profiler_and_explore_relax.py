"""Unit tests for Field Semantic Profile JSON (SQLite -> JSON View) & Explore Gate Relaxation."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from wqb_harness import cli
from wqb_harness.core.field_profiler import (
    export_dataset_profile,
    merge_field_taxonomy,
    read_profile_slice,
    validate_field_taxonomy,
)


def _seed_test_db(db_path: Path) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE datafields_cache (
                region TEXT NOT NULL,
                delay INTEGER NOT NULL,
                universe TEXT NOT NULL,
                instrument_type TEXT NOT NULL DEFAULT 'EQUITY',
                dataset_id TEXT NOT NULL,
                field_id TEXT NOT NULL,
                field_type TEXT NOT NULL DEFAULT 'MATRIX',
                coverage REAL,
                date_coverage REAL,
                description TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT '',
                user_count INTEGER,
                alpha_count INTEGER,
                pyramid_multiplier REAL,
                raw_json TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        rows = [
            ("EUR", 1, "TOP2500", "EQUITY", "anl69", "anl69_eps_rev", "MATRIX", 0.92, 0.98,
             "1M EPS consensus revision", "analyst", 4, 12, 1.4, json.dumps({"dateCoverage": 0.98})),
            ("EUR", 1, "TOP2500", "EQUITY", "anl69", "anl69_eps_disp", "MATRIX", 0.0, 0.95,
             "EPS forecast dispersion", "analyst", 0, 0, 1.4, json.dumps({"dateCoverage": 0.95})),
            ("EUR", 1, "TOP2500", "EQUITY", "anl69", "anl69_news_vec", "VECTOR", 0.45, 0.90,
             "Analyst note sentiment vector", "analyst", 25, 260, 1.4, json.dumps({"dateCoverage": 0.90})),
        ]
        conn.executemany(
            """
            INSERT INTO datafields_cache
            (region, delay, universe, instrument_type, dataset_id, field_id, field_type,
             coverage, date_coverage, description, category, user_count, alpha_count,
             pyramid_multiplier, raw_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()


class TestFieldProfilerAndExploreRelax(unittest.TestCase):
    def test_export_merge_and_two_stage_slice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db = tmp_path / "state.db"
            out_dir = tmp_path / "profiles"
            _seed_test_db(db)

            # 1. Export via CLI
            rc = cli.main([
                "state", "export-field-index",
                "--region", "EUR", "--delay", "1", "--universe", "TOP2500",
                "--dataset", "anl69", "--db", str(db), "--out-dir", str(out_dir),
            ])
            self.assertEqual(rc, 0)
            pfile = out_dir / "EUR_1_TOP2500" / "anl69.json"
            self.assertTrue(pfile.is_file())
            doc = json.loads(pfile.read_text(encoding="utf-8"))
            self.assertEqual(doc["summary"]["total_fields"], 3)
            # coverage == 0 must be retained as unknown_probe_needed (forum_45126006645143)
            self.assertEqual(doc["fields"]["anl69_eps_disp"]["coverage_regime"], "unknown_probe_needed")
            self.assertEqual(doc["fields"]["anl69_eps_disp"]["crowding_tier"], "virgin")
            self.assertEqual(doc["fields"]["anl69_eps_rev"]["coverage_regime"], "core_daily")
            self.assertEqual(doc["fields"]["anl69_eps_rev"]["crowding_tier"], "low")
            self.assertEqual(doc["fields"]["anl69_news_vec"]["crowding_tier"], "crowded")
            self.assertTrue(doc["fields"]["anl69_news_vec"]["vector_wrap_required"])
            self.assertTrue(
                any("broker1" in p for p in doc["fields"]["anl69_news_vec"]["pitfalls"])
            )

            # 2. Verifier rejects missing / duplicate / fabricated field_ids
            raw_ids = {"anl69_eps_rev", "anl69_eps_disp", "anl69_news_vec"}
            bad_missing = {
                "categories": [{
                    "name": "盈利预期",
                    "economic_meaning": "衡量分析师盈利预期修正与分歧",
                    "field_ids": ["anl69_eps_rev"],
                }]
            }
            self.assertTrue(any("missing" in e for e in validate_field_taxonomy(raw_ids, bad_missing)))

            bad_dup_fake = {
                "categories": [
                    {
                        "name": "盈利预期",
                        "economic_meaning": "衡量分析师盈利预期修正与分歧",
                        "field_ids": ["anl69_eps_rev", "anl69_eps_disp", "fake_field_xyz"],
                    },
                    {
                        "name": "情绪文本",
                        "economic_meaning": "衡量研报情绪向量特征分布",
                        "field_ids": ["anl69_news_vec", "anl69_eps_rev"],
                    },
                ]
            }
            errs = validate_field_taxonomy(raw_ids, bad_dup_fake)
            self.assertTrue(any("duplicate" in e for e in errs))
            self.assertTrue(any("unknown/fabricated" in e for e in errs))

            # 3. Valid taxonomy merges cleanly via CLI
            good_tax = {
                "categories": [
                    {
                        "name": "盈利预期与分歧",
                        "economic_meaning": "衡量卖方一致预期边际修正及分析师分歧度",
                        "recommended_pairs": ["eps_rev vs eps_disp"],
                        "field_ids": ["anl69_eps_rev", "anl69_eps_disp"],
                    },
                    {
                        "name": "研报文本情绪",
                        "economic_meaning": "衡量分析师研报文本情绪向量强度",
                        "field_ids": ["anl69_news_vec"],
                    },
                ]
            }
            tax_path = tmp_path / "tax.json"
            tax_path.write_text(json.dumps(good_tax, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(
                cli.main(["state", "merge-field-taxonomy", "--profile", str(pfile), "--taxonomy", str(tax_path)]),
                0,
            )

            # 4. Context-safe two-stage read: directory vs slice
            directory = read_profile_slice(pfile)
            self.assertNotIn("fields", directory)
            self.assertEqual(len(directory["categories"]), 2)

            sliced = read_profile_slice(pfile, category="盈利预期与分歧", crowding="virgin")
            self.assertEqual(sliced["matched_count"], 1)
            self.assertEqual(list(sliced["fields"].keys()), ["anl69_eps_disp"])

            # CLI show-field-index runs cleanly
            self.assertEqual(cli.main(["state", "show-field-index", "--profile", str(pfile)]), 0)
            self.assertEqual(
                cli.main(["state", "show-field-index", "--profile", str(pfile), "--category", "研报文本情绪"]),
                0,
            )

    def test_explore_diversity_relaxation_parameters(self) -> None:
        from wqb_harness.core.optimization_guard import evaluate_explore_batch_diversity

        # Same-bucket 4-leg focused batch: warns instead of hard-blocking when bucket_min_batch_size=6
        four_same_bucket = [
            "rank(ts_delta(close, 20))",   # non-frequent op
            "rank(ts_mean(volume, 20))",
            "rank(ts_mean(returns, 10))",
            "rank(ts_mean(open, 15))",
        ]
        res_small = evaluate_explore_batch_diversity(
            four_same_bucket,
            max_bucket_share=0.65,
            bucket_min_batch_size=6,
            min_non_frequent_expr_ratio=0.30,
            non_frequent_enforce="warn",
            min_distinct_themes=1,
        )
        self.assertTrue(res_small["ok"], res_small["errors"])
        self.assertTrue(any("bucket" in w for w in res_small["warnings"]))
        self.assertTrue(any("non-frequent" in w for w in res_small["warnings"]))

        # 6-leg all-same-bucket batch still hard-blocks (> 0.65)
        six_same_bucket = four_same_bucket + [
            "rank(ts_delta(high, 10))",
            "rank(ts_delta(low, 10))",
        ]
        res_large = evaluate_explore_batch_diversity(
            six_same_bucket,
            max_bucket_share=0.65,
            bucket_min_batch_size=6,
            min_non_frequent_expr_ratio=0.30,
            non_frequent_enforce="warn",
            min_distinct_themes=1,
        )
        self.assertFalse(res_large["ok"])
        self.assertTrue(any("bucket" in e for e in res_large["errors"]))


if __name__ == "__main__":
    unittest.main()
