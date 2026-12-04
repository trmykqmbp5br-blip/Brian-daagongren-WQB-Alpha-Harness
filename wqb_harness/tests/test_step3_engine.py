"""Step 3 acceptance: dry-run end-to-end + hardening tests."""
import json

from wqb_harness.ast_sandbox import precheck_from_file
from wqb_harness.core.auth import (
    _load_cached_cookies,
    create_session_cached,
    invalidate_session_cache,
)
from wqb_harness.ledger_digest import refresh_index, save_current, verify_current
from wqb_harness.sim_runner import run_sim


def _draft(path, exprs):
    path.write_text(json.dumps({"expressions": exprs}), encoding="utf-8")
    return path


def test_dry_run_end_to_end(tmp_path):
    """sim -> digest -> CURRENT.json with SHA256, all facts on disk only."""
    camp = tmp_path / "campaign"
    draft = _draft(tmp_path / "draft.json", ["ts_rank(close, 20)", "ts_rank(volume, 20)"])
    fp = str(tmp_path / "fp.sqlite")

    result = run_sim(camp, draft, channel="PPA", fingerprint_db=fp)
    assert result["ok"] is True
    assert result["simulated"] == 2
    assert (camp / "batches" / "batch_001_results.json").is_file()

    summary = refresh_index(camp)
    assert summary["rows"] == 2
    assert (camp / "alpha-index.tsv").is_file()
    assert (camp / "batch_log.md").read_text(encoding="utf-8").count("\n") <= 3

    cur = save_current(camp)
    assert cur["bytes"] < 20 * 1024
    assert verify_current(camp) is True


def test_precheck_failure_stops_before_sim(tmp_path):
    """A rejected draft never reaches the adapter / results file."""
    camp = tmp_path / "campaign"
    draft = _draft(tmp_path / "draft.json", ["ts_zzz_fake(close, 10)", "ts_rank(close, 5)"])
    result = run_sim(camp, draft, channel="RA", fingerprint_db=str(tmp_path / "fp.sqlite"))
    assert result["ok"] is False
    assert result["stage"] == "precheck"
    assert not (camp / "batches").exists() or not list((camp / "batches").glob("*.json"))


def test_session_cache_double_check_and_invalidate(tmp_path, monkeypatch):
    """Concurrent-style: a second call reuses the cache; invalidate drops it."""
    cache = tmp_path / "brain_session.json"
    calls = {"n": 0}

    class FakeSession:
        def __init__(self):
            import requests
            self.cookies = requests.cookies.RequestsCookieJar()

    def fake_create(cfg, **kwargs):
        calls["n"] += 1
        s = FakeSession()
        s.cookies.set("sid", "abc")
        return s

    monkeypatch.setattr("wqb_harness.core.auth.create_session", fake_create)
    s1 = create_session_cached({}, cache_path=cache, session_factory=FakeSession)
    s2 = create_session_cached({}, cache_path=cache, session_factory=FakeSession)
    assert calls["n"] == 1  # second call reused the cache (double-check)
    assert s2.cookies.get("sid") == "abc"
    assert invalidate_session_cache(cache) is True
    assert _load_cached_cookies(cache, 1e9) is None


def test_precheck_then_sim_does_not_self_kill(tmp_path):
    """Regression: precheck passes, then sim on the same draft must still pass."""
    camp = tmp_path / "campaign"
    draft = _draft(tmp_path / "draft.json", ["ts_rank(close, 20)", "ts_rank(volume, 20)"])
    fp = str(tmp_path / "fp.sqlite")

    first = precheck_from_file(draft, channel="PPA", fingerprint_db=fp)
    assert first.ok is True
    second = run_sim(camp, draft, channel="PPA", fingerprint_db=fp)
    assert second["ok"] is True, second  # must NOT be an MD5 self-kill


def test_index_has_region_and_sanitizes_tsv(tmp_path):
    """Regression: region/universe/delay come from nested settings; no TSV breaks."""
    camp = tmp_path / "campaign"
    draft = _draft(tmp_path / "draft.json", ["ts_rank(close, 20)", "ts_rank(volume, 20)"])
    fp = str(tmp_path / "fp.sqlite")

    result = run_sim(camp, draft, channel="PPA", fingerprint_db=fp)
    assert result["ok"] is True
    refresh_index(camp)
    lines = (camp / "alpha-index.tsv").read_text(encoding="utf-8").splitlines()
    header = lines[0].split("\t")
    assert "region" in header and "universe" in header and "delay" in header
    row = dict(zip(header, lines[1].split("\t")))
    # Default sim region from settings.yaml; explicit regions flow through too.
    assert row["region"] == "USA"
    assert row["universe"] == "TOP3000"
    assert row["delay"] == "1"
    # No row may contain a raw tab/newline beyond the column separators.
    assert all(len(line.split("\t")) == len(header) for line in lines)
