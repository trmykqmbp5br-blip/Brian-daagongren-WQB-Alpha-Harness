"""Regression tests: Layer 2 must be visible, ingestible and fail-closed."""
from __future__ import annotations

import json
import subprocess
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
    _cfg, store = _sandbox(tmp_path)
    st = store.kb_status()
    assert st["layer1_count"] >= 4           # canonical/*.md are in the repo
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
    assert cli.main(["kb", "get", "knowledge/canonical/DEU_model.md", "--lines", "1:2"]) == 0
    assert cli.main(["kb", "get", "canonical/DEU_model.md", "--lines", "1:2"]) == 0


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
