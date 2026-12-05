"""Regression tests: Layer 2 must be visible, ingestible and fail-closed."""
from __future__ import annotations

import json
import subprocess
from datetime import timedelta
import sys
from pathlib import Path

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.kb_sync import KBSyncManager


def _sandbox(tmp_path):
    cfg = dict(load_settings())
    cfg["knowledge_base"] = dict(cfg["knowledge_base"])
    db = tmp_path / "idx.db"
    cfg["knowledge_base"]["fts_index_path"] = str(db)
    store = KBStore(kb_dir=tmp_path / "kb", fts_index_path=str(db), config=cfg)
    return cfg, store


def test_kb_status_reports_layers(tmp_path):
    """Layer 1 must be non-empty, but its SIZE is not a contract.

    The old assertion pinned ">= 4 canonical docs", which was really pinning the
    five campaign-derived canonical files. Those were removed on purpose (see
    knowledge/canonical/POLICY.md), so the test now asserts the STRUCTURE: the
    canonical policy and the skeleton library are present, Layer 2 is empty, and
    search correctly reports itself as not ready.
    """
    _cfg, store = _sandbox(tmp_path)
    st = store.kb_status()
    assert st["layer1_count"] >= 2
    files = [str(f).replace("\\", "/") for f in st["layer1_files"]]
    assert "canonical/POLICY.md" in files
    assert "templates/verified_skeletons.md" in files
    assert st["layer2_items"] == 0
    assert st["ready_for_search"] is False


def test_kb_sync_then_search_finds_item(tmp_path):
    cfg, store = _sandbox(tmp_path)
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "post1.md").write_text(
        "# ProdCorr reduction\n\nCluster near-duplicate candidates before "
        "spending platform ProdCorr quota.\n" * 3, encoding="utf-8")
    mgr = KBSyncManager(store, config=cfg)
    res = mgr.sync(source_dir=corpus)
    assert int(res.get("imported_items") or 0) >= 1
    assert store.kb_status()["layer2_items"] >= 1
    rows = store.search_summary("ProdCorr", top=5, explore=0)
    assert rows and "ProdCorr" in rows[0]["title"]


def _run(args):
    return subprocess.run(
        [sys.executable, "-m", "wqb_harness.cli", *args],
        check=False, capture_output=True, text=True,
    )


def test_kb_search_fails_closed_on_empty_layer2(tmp_path, monkeypatch):
    """An empty index must NOT look like 'no relevant posts'."""
    cfg, _store = _sandbox(tmp_path)
    # Point the real CLI at an empty sandbox DB via env is not supported, so
    # exercise the guard through the parser entry point directly.
    from wqb_harness.core import kb_store as kbmod
    monkeypatch.setattr(kbmod.KBStore, "kb_status", lambda self: {
        "layer1_count": 6, "layer2_items": 0, "ready_for_search": False,
        "layer2_db": str(tmp_path / "idx.db"), "layer2_db_exists": False,
        "layer1_files": [], "layer1_dir": "", "layer2_error": "",
    })
    from wqb_harness import cli
    rc = cli.main(["kb", "search", "anything"])
    assert rc == 3


def test_kb_get_accepts_knowledge_prefix():
    from wqb_harness import cli
    assert cli.main(["kb", "get", "knowledge/canonical/POLICY.md", "--lines", "1:2"]) == 0
    assert cli.main(["kb", "get", "canonical/POLICY.md", "--lines", "1:2"]) == 0


def test_kb_sync_requires_source_dir():
    from wqb_harness import cli
    assert cli.main(["kb", "sync"]) == 2


def test_kb_parser_exposes_status_and_sync():
    from wqb_harness.cli import build_parser
    p = build_parser()
    # parse the new subcommands to prove they are registered
    assert p.parse_args(["kb", "status"]).kb_cmd == "status"
    assert p.parse_args(["kb", "sync", "--source-dir", "x"]).kb_cmd == "sync"


def test_kb_status_accepts_json_flag():
    """Edge 2: kb status --json must be registered and emit parseable JSON."""
    from wqb_harness.cli import build_parser
    args = build_parser().parse_args(["kb", "status", "--json"])
    assert args.kb_cmd == "status" and args.json is True
    # Default form still parses with json=False.
    assert build_parser().parse_args(["kb", "status"]).json is False


def test_sibling_invalidation_is_unconditional():
    """Edge 1: invalidation must NOT be gated on the OS sync result.

    stage==OS is already verified before this point, so the alpha is in the
    production pool even if sync_os_alphas blips. Gating on sync_ok would leave
    siblings holding a pre-submission green light precisely on the failure path.
    """
    src = Path("wqb_harness/web/server.py").read_text(encoding="utf-8")
    assert "if sync_ok:" not in src, "invalidation must not be gated on sync_ok"
    # The call itself must remain present exactly once in the approve flow.
    assert src.count("ctx.invalidate_sibling_selfcorr(") == 1


def test_invalidate_works_even_when_called_after_sync_failure(tmp_path):
    """Edge 1 behaviour: invalidation succeeds without any sync precondition."""
    from wqb_harness.web.server import HarnessAppContext

    camp = tmp_path / "camp"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    for aid in ("A1", "A2"):
        (audits / f"selfcorr_{aid}.json").write_text('{"max_corr": 0.1}', encoding="utf-8")
    ctx = HarnessAppContext(config=load_settings())
    # Simulate the sync-failure branch: nothing was synced, invalidation still runs.
    done = ctx.invalidate_sibling_selfcorr(camp=camp, alpha_id="A1", region="USA")
    assert done == ["A2"]
    assert not (audits / "selfcorr_A2.json").exists()


def test_markdown_frontmatter_import_preserves_identity(tmp_path):
    """Real forum exports carry YAML frontmatter; the old importer used the
    literal first line ("---") as the title, collapsing every post onto the same
    name and discarding item_id/votes/tags."""
    cfg, store = _sandbox(tmp_path)
    post = tmp_path / "forum_10263359151383_sample.md"
    fm = ("---\n"
          'title: "[BRAIN TIPS] densify and group operators"\n'
          "type: forum_insight\n"
          "item_id: 10263359151383\n"
          "votes: 7\n"
          "tags: [forum, python_alpha_and_tracks]\n"
          "---\n\n"
          "# Body heading\n\n"
          "The densify(x) operator re-indexes grouping fields.\n")
    post.write_text(fm, encoding="utf-8")
    mgr = KBSyncManager(store, config=cfg)
    assert mgr.import_markdown_file(post) == 1
    with store._connect_fts() as conn:
        row = conn.execute(
            "SELECT item_id, title, vote_count, source_type FROM community_items"
        ).fetchone()
    assert row["item_id"] == "10263359151383"   # real platform id, not an md5
    assert row["title"].startswith("[BRAIN TIPS] densify")
    assert row["vote_count"] == 7
    assert row["source_type"] == "forum"
    # The frontmatter block must NOT leak into the searchable body.
    with store._connect_fts() as conn:
        body = conn.execute("SELECT qa_summary FROM community_items").fetchone()[0]
    assert not body.startswith("---")


def test_kb_get_does_not_duplicate_heading(tmp_path):
    """Forum exports already store the title as the body heading; kb get must not
    prepend it a second time."""
    cfg, store = _sandbox(tmp_path)
    post = tmp_path / "forum_22222222222222_dup.md"
    post.write_text(
        "---\n"
        'title: "Dup Check"\n'
        "item_id: 22222222222222\n"
        "votes: 0\n"
        "---\n\n"
        "# Dup Check\n\nBody line.\n",
        encoding="utf-8",
    )
    mgr = KBSyncManager(store, config=cfg)
    mgr.import_markdown_file(post)
    text = store.read_community_item_slice("22222222222222", 1, 10)
    assert text.count("# Dup Check") == 1, text


def test_cleaning_pipeline_still_available():
    """Fetch/clean must stay available on this branch."""
    from wqb_harness.core.forum_cleaner import (
        clean_forum_post_deterministic,
        is_water_comment,
    )
    from wqb_harness.core.kb_sync import KBSyncManager
    assert hasattr(KBSyncManager, "auto_clean_community_corpus")
    assert hasattr(KBSyncManager, "import_local_directory")
    res = clean_forum_post_deterministic(
        title="tips", body="rank(close) reduces turnover by smoothing the signal.",
        vote_count=5,
    )
    assert res.keep is True and res.clean_title == "tips"
    assert is_water_comment("谢谢分享") is True


# --- weekly refresh (control-plane, replaces the dead planner path) ----------

def test_weekly_due_slot_is_monday_beijing():
    from datetime import datetime, timezone
    from wqb_harness.kb_weekly import last_due_slot, is_due

    # Wednesday 2026-12-09 10:00 Beijing -> most recent slot is Mon 12-07 02:00.
    now = datetime(2026, 12, 9, 2, 0, tzinfo=timezone.utc)  # 10:00 Beijing
    slot = last_due_slot(now=now, weekday=0, hour=2)
    bj = slot.astimezone(timezone(timedelta(hours=8)))
    assert bj.weekday() == 0 and bj.hour == 2
    assert is_due(now=now, last_run=None, weekday=0, hour=2) is True
    assert is_due(now=now, last_run=slot, weekday=0, hour=2) is False
    # One week stale -> due again.
    assert is_due(now=now, last_run=slot - timedelta(days=8), weekday=0, hour=2) is True


def test_weekly_not_due_before_monday_slot():
    from datetime import datetime, timezone
    from wqb_harness.kb_weekly import is_due

    # Monday 2026-12-07 01:00 Beijing -> this week slot (02:00) not reached yet;
    # last served slot is Monday 11-30 02:00.
    now = datetime(2026, 12, 6, 17, 0, tzinfo=timezone.utc)  # 01:00 Beijing Mon
    last_week = datetime(2026, 11, 29, 18, 0, tzinfo=timezone.utc)  # 02:00 BJ Mon
    assert is_due(now=now, last_run=last_week, weekday=0, hour=2) is False


def test_weekly_run_is_idempotent(tmp_path):
    """A second call in the same slot must not re-import."""
    from datetime import datetime, timezone
    from wqb_harness.core.storage import StorageManager
    from wqb_harness.kb_weekly import run_weekly_sync

    cfg, store = _sandbox(tmp_path)
    cfg["daemon"] = dict(cfg.get("daemon") or {})
    cfg["daemon"].update({"kb_sync_weekly_enabled": True,
                          "kb_sync_weekday": 0, "kb_sync_hour": 2})
    storage = StorageManager(db_path=tmp_path / "state.db", config=cfg)
    now = datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc)  # Mon 11:00 Beijing

    calls = {"n": 0}

    class _StubManager:
        def __init__(self, *_a, **_k):
            self.external_sqlite_path = tmp_path / "nope.db"

        def sync(self, **_k):
            calls["n"] += 1
            return {"mode": "stub", "imported_items": 1}

    import wqb_harness.core.kb_sync as _kb_sync
    orig = _kb_sync.KBSyncManager
    _kb_sync.KBSyncManager = _StubManager
    try:
        first = run_weekly_sync(cfg=cfg, storage=storage, now=now, kb_store=store)
        assert first["ok"] is True and first["due"] is True
        second = run_weekly_sync(cfg=cfg, storage=storage, now=now, kb_store=store)
        assert second["ok"] is True and second["due"] is False
    finally:
        _kb_sync.KBSyncManager = orig
    # The schedule must prevent a second network round in the same slot.
    assert calls["n"] == 1


def test_weekly_respects_disabled_flag(tmp_path):
    from datetime import datetime, timezone
    from wqb_harness.kb_weekly import run_weekly_sync

    cfg, store = _sandbox(tmp_path)
    cfg["daemon"] = {"kb_sync_weekly_enabled": False}
    res = run_weekly_sync(cfg=cfg, storage=None,
                          now=datetime(2026, 12, 7, 3, tzinfo=timezone.utc),
                          kb_store=store)
    assert res["due"] is False and "disabled" in res["reason"]


def test_kb_sync_never_invokes_its_own_launcher():
    """Regression: resolving `wqb` to our own console script made KBSync call
    itself (`wqb auth login`), hanging the daemon forever."""
    from wqb_harness.core.kb_sync import KBSyncManager

    # Resolution must never return this project's own `wqb` shim. When the
    # external wqb-cli is installed it is pinned by distribution and run through
    # THIS interpreter, so the shim collision cannot matter.
    resolved = KBSyncManager._resolve_cli_binary("wqb")
    if resolved is not None:
        argv = resolved if isinstance(resolved, list) else [resolved]
        assert "-m" in argv and "wqb_cli" in argv, argv
        assert not any("wqb_harness" in a for a in argv), argv
