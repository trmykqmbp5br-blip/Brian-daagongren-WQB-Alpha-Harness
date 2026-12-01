"""Tests for pure-Python bulk field syncer and local dataset field inspection."""
from __future__ import annotations

from pathlib import Path

import pytest

from wqb_harness.pipelines import field_syncer as fs
from wqb_harness.pipelines.harness_cli import main as harness_main
from wqb_harness.tests.test_payout_workflow import _mkdb, _seed_fields


def test_parse_target() -> None:
    assert fs.parse_target("deu/0/top500") == ("DEU", 0, "TOP500")
    with pytest.raises(ValueError, match="Invalid sync target"):
        fs.parse_target("DEU/0")
    with pytest.raises(ValueError, match="Invalid delay"):
        fs.parse_target("DEU/abc/TOP500")


def test_sync_target_fields_caches_and_skips_fresh(tmp_path: Path, monkeypatch) -> None:
    st = _mkdb(tmp_path)

    class _MockAdapter:
        http = object()
        def _ensure_session(self) -> None:
            return None

    monkeypatch.setattr(fs, "get_datasets", lambda http, **kw: [{"id": "ds_test"}])
    monkeypatch.setattr(
        fs,
        "get_datafields",
        lambda http, **kw: [
            {"id": "f_alpha", "type": "MATRIX", "coverage": 0.95, "description": "test field"},
            {"id": "f_vec", "type": "VECTOR", "coverage": 0.80, "description": "vec field"},
        ],
    )

    res1 = fs.sync_target_fields(_MockAdapter(), st, region="DEU", delay=0, universe="TOP500")
    assert res1["datasets_synced"] == 1
    assert res1["fields_upserted"] == 2
    assert res1["skipped_fresh"] == 0

    # Second call with skip_fresh=True skips already-cached dataset
    res2 = fs.sync_target_fields(_MockAdapter(), st, region="DEU", delay=0, universe="TOP500", skip_fresh=True)
    assert res2["datasets_synced"] == 0
    assert res2["skipped_fresh"] == 1


def test_cli_sync_fields_dry_run_and_mining_brief_dataset(tmp_path: Path, capsys) -> None:
    db = tmp_path / "sync.db"
    st = _mkdb(tmp_path, "sync.db")
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "VECTOR", "ds1")])

    rc1 = harness_main(["sync-fields", "--dry-run", "--db-path", str(db), "--targets", "DEU/0/TOP500"])
    assert rc1 == 0
    capsys.readouterr()

    rc2 = harness_main(["mining-brief", "--dry-run", "--db-path", str(db), "--region", "DEU", "--delay", "1", "--dataset", "ds1"])
    assert rc2 == 0
    out = capsys.readouterr().out
    assert "Local Cached Fields: `ds1`" in out
    assert "`f1`" in out
    assert "`f2`" in out
