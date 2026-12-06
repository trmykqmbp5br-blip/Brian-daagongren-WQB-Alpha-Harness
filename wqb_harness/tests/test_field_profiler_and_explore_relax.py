"""Unit tests for Field Semantic Profile JSON v2 & Unified Explore Gate Relaxation."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from wqb_harness import cli
from wqb_harness.core.field_profiler import (
    export_dataset_profile,
    read_profile_slice,
    validate_field_taxonomy,
)


def _seed_test_db(db_path: Path, *, add_extra_field: bool = False) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS datafields_cache (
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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS fields_banned (
                region TEXT NOT NULL,
                delay INTEGER NOT NULL,
                field_id TEXT NOT NULL
            )
            """
        )
        conn.execute("DELETE FROM datafields_cache")
        conn.execute("DELETE FROM fields_banned")
        rows = [
            ("EUR", 1, "TOP2500", "EQUITY", "anl69", "anl69_eps_rev", "MATRIX", 0.92, 0.98,
             "1M EPS consensus revision", "analyst", 4, 12, 1.4, json.dumps({"dateCoverage": 0.98})),
            ("EUR", 1, "TOP2500", "EQUITY", "anl69", "anl69_eps_disp", "MATRIX", 0.0, 0.95,
             "EPS forecast dispersion", "analyst", 0, 0, 1.4, json.dumps({"dateCoverage": 0.95})),
            # user_count=5 (<10) BUT alpha_count=500 (>200) -> MUST be crowded, NOT low!
            ("EUR", 1, "TOP2500", "EQUITY", "anl69", "anl69_news_vec", "VECTOR", 0.45, 0.90,
             "Analyst note sentiment vector", "analyst", 5, 500, 1.4, json.dumps({"dateCoverage": 0.90})),
        ]
        if add_extra_field:
            rows.append(
                ("EUR", 1, "TOP2500", "EQUITY", "anl69", "anl69_new_target", "MATRIX", 0.88, 0.96,
                 "Consensus target price", "analyst", 2, 5, 1.4, json.dumps({"dateCoverage": 0.96}))
            )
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
        conn.execute("INSERT INTO fields_banned (region, delay, field_id) VALUES ('EUR', 1, 'anl69_news_vec')")
        conn.commit()


class TestFieldProfilerAndExploreRelax(unittest.TestCase):
    def test_v2_profiler_facts_crowding_banned_stale_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_path = Path(tmp)
            db = tmp_path / "state.db"
            out_dir = tmp_path / "profiles"
            _seed_test_db(db)

            rc = cli.main([
                "state", "export-field-index",
                "--region", "EUR", "--delay", "1", "--universe", "TOP2500",
                "--dataset", "anl69", "--db", str(db), "--out-dir", str(out_dir),
            ])
            self.assertEqual(rc, 0)
            pfile = out_dir / "EUR_1_TOP2500" / "anl69.json"
            doc = json.loads(pfile.read_text(encoding="utf-8"))

            # No static recommended_ops that anchor LLM into homogeneous formulas
            for info in doc["fields"].values():
                self.assertNotIn("recommended_ops", info)

            # user_count=5 & alpha_count=500 MUST be crowded + banned=True
            self.assertEqual(doc["fields"]["anl69_news_vec"]["crowding_tier"], "crowded")
            self.assertTrue(doc["fields"]["anl69_news_vec"]["banned"])
            self.assertEqual(doc["summary"]["banned_count"], 1)
            self.assertEqual(doc["fields"]["anl69_eps_disp"]["crowding_pct"], 0.0)
            self.assertEqual(doc["fields"]["anl69_news_vec"]["crowding_pct"], 100.0)

            # Graceful fallback when categories is empty: returns non-banned fields sorted by crowding_pct
            fb = read_profile_slice(pfile)
            self.assertEqual(fb["fallback_mode"], "no_taxonomy_sorted_by_crowding")
            self.assertNotIn("anl69_news_vec", fb["fields"])
            self.assertEqual(list(fb["fields"].keys()), ["anl69_eps_disp", "anl69_eps_rev"])

            # Merge valid taxonomy
            good_tax = {
                "categories": [
                    {
                        "name": "盈利预期与分歧",
                        "economic_meaning": "衡量卖方一致预期边际修正及分析师分歧度",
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

            # Re-export after platform adds a new field -> taxonomy_stale MUST flip to True!
            _seed_test_db(db, add_extra_field=True)
            export_dataset_profile(
                region="EUR", delay=1, universe="TOP2500", dataset_id="anl69",
                db_path=db, out_dir=out_dir,
            )
            doc2 = json.loads(pfile.read_text(encoding="utf-8"))
            self.assertTrue(doc2["summary"]["taxonomy_stale"])
            self.assertFalse(doc2["summary"]["has_taxonomy"])

    def test_v2_unified_explore_gate_no_small_batch_loophole(self) -> None:
        from wqb_harness.core.optimization_guard import evaluate_explore_batch_diversity

        # 5-leg all-same-bucket batch MUST still be blocked under unified max_bucket_share=0.65 (no <6 loophole)
        five_same_bucket = [
            "rank(ts_delta(close, 20))",  # single non-frequent op -> 0.20 ratio
            "rank(ts_mean(volume, 20))",
            "rank(ts_mean(returns, 10))",
            "rank(ts_mean(open, 15))",
            "rank(ts_mean(high, 10))",
        ]
        res_blocked = evaluate_explore_batch_diversity(
            five_same_bucket,
            max_bucket_share=0.65,
            min_non_frequent_expr_ratio=0.30,
            non_frequent_enforce="warn",
            min_distinct_themes=1,
        )
        self.assertFalse(res_blocked["ok"])
        self.assertTrue(any("bucket" in e for e in res_blocked["errors"]))
        # Non-frequent ratio emits warning, NOT error
        self.assertTrue(any("non-frequent" in w for w in res_blocked["warnings"]))
        self.assertFalse(any("non-frequent" in e for e in res_blocked["errors"]))

        # 8-leg batch with 5 in one bucket (5/8 = 0.625 <= 0.65) passes with non-frequent warning only
        eight_balanced = five_same_bucket + [
            "rank(close / open)",
            "group_neutralize(returns, subindustry)",
            "rank(volume / adv20)",
        ]
        res_ok = evaluate_explore_batch_diversity(
            eight_balanced,
            max_bucket_share=0.65,
            min_non_frequent_expr_ratio=0.30,
            non_frequent_enforce="warn",
            min_distinct_themes=1,
        )
        self.assertTrue(res_ok["ok"], res_ok["errors"])


if __name__ == "__main__":
    unittest.main()
