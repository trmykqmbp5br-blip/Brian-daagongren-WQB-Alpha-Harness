"""RELAY L2 must aggregate on expression SHAPE, not on the meaningless template_id."""
from __future__ import annotations

from pathlib import Path

from wqb_harness.core.config import load_settings
from wqb_harness.core.expr_shape import expression_shape
from wqb_harness.core.storage import StorageManager
from wqb_harness.pipelines.hypothesis_compiler import build_relay_session_feedback

CFG = load_settings()


def test_shape_separates_over_smoothing() -> None:
    """The failure mode this harness measured must be its own visible bucket."""
    clean = expression_shape("ts_rank(ts_backfill(f1, 63), 20)")
    smeared = expression_shape(
        "ts_rank(ts_delta(ts_mean(ts_backfill(f1, 63), 20), 5), 60)"
    )
    assert clean["width"] == 1 and clean["ts_depth"] == 1
    assert clean["bucket"] == "1f/ts/raw"
    assert smeared["ts_depth"] >= 3
    assert smeared["bucket"] == "1f/deep-ts/raw"


def test_shape_counts_width_and_family() -> None:
    wide = expression_shape(
        "add(rank(divide(ts_backfill(a,63), ts_backfill(b,63))), "
        "rank(divide(ts_backfill(c,63), ts_backfill(d,63))))"
    )
    assert wide["width"] == 4
    assert wide["ts_depth"] == 0
    assert wide["bucket"] == "4-5f/flat/xsec"

    grouped = expression_shape(
        "group_neutralize(add(rank(ts_zscore(ts_backfill(a,63),60)), "
        "rank(ts_mean(ts_backfill(b,63),10))), sector)"
    )
    assert grouped["has_group"] is True
    assert "grp" in grouped["bucket"]


def test_unparseable_expression_gets_its_own_bucket() -> None:
    s = expression_shape("this is ((( not valid")
    assert s["bucket"] == "unparsed"


def _mk(tmp_path: Path) -> StorageManager:
    return StorageManager(db_path=tmp_path / "r.db", config=CFG)


def _add(st: StorageManager, aid: str, expr: str, sharpe: float,
         template_id: str | None, checks: str = "[]") -> None:
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
            "region, delay, universe, neutralization, decay, truncation, dataset_id, sharpe, "
            "status, created_at, template_id, checks_json, fail_ra_count) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (aid, aid, expr, expr, "DEU", 1, "TOP500", "INDUSTRY", 6, 0.03, "ds1",
             sharpe, "QUICK_SIMULATED", "2026-12-03 04:00:00", template_id, checks, 0),
        )


def test_l2_buckets_by_shape_not_template_id(tmp_path: Path) -> None:
    """template_id is NULL for ~99% of rows; the old L2 collapsed to unspecified."""
    st = _mk(tmp_path)
    for i in range(6):
        _add(st, f"smear{i}",
             f"ts_rank(ts_delta(ts_mean(ts_backfill(f{i}, 63), 20), 5), 60)", 0.2, None)
    for i in range(4):
        _add(st, f"wide{i}",
             f"add(rank(divide(ts_backfill(a{i},63), ts_backfill(b{i},63))), "
             f"rank(divide(ts_backfill(c{i},63), ts_backfill(d{i},63))))", 1.4, None)

    fb = build_relay_session_feedback(st, region="DEU", delay=1)
    stats = {row["shape"]: row for row in fb["template_stats"]}
    assert "unspecified" not in stats
    assert "1f/deep-ts/raw" in stats
    assert stats["1f/deep-ts/raw"]["trials"] == 6
    assert "4-5f/flat/xsec" in stats
    assert stats["4-5f/flat/xsec"]["trials"] == 4
    # the productive shape must rank above the smeared one
    assert fb["template_stats"][0]["shape"] == "4-5f/flat/xsec"


def test_l2_surfaces_shape_in_markdown(tmp_path: Path) -> None:
    st = _mk(tmp_path)
    _add(st, "x", "ts_rank(ts_backfill(f1, 63), 20)", 1.3, None)
    _add(st, "y", "ts_rank(ts_backfill(f2, 63), 20)", 1.2, None)
    _add(st, "z", "ts_rank(ts_backfill(f3, 63), 20)", 1.1, None)
    _add(st, "w", "ts_rank(ts_backfill(f4, 63), 20)", 1.0, None)
    md = build_relay_session_feedback(st, region="DEU", delay=1)["digest_markdown"]
    assert "L2 Shape Hit-Rates" in md
    assert "1f/ts/raw" in md
    assert "unspecified" not in md