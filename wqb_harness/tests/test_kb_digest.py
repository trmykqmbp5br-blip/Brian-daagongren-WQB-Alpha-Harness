import time
from pathlib import Path
from wqb_harness.core.kb_digest import build_volumes, count_chars


def _mk_kb(tmp_path: Path) -> Path:
    kb = tmp_path / "kb"
    (kb / "decision_trees").mkdir(parents=True)
    (kb / "decision_trees" / "TREE.md").write_text("# TREE\ncore rule", encoding="utf-8")
    (kb / "playbooks").mkdir()
    (kb / "playbooks" / "PLAY.md").write_text("# PLAY\nplaybook", encoding="utf-8")
    forum = kb / "memory" / "forum_insights"
    forum.mkdir(parents=True)
    (forum / "f1.md").write_text("A" * 30, encoding="utf-8")
    (forum / "f2.md").write_text("B" * 30, encoding="utf-8")
    return kb


def test_core_rules_get_dedicated_volume(tmp_path: Path) -> None:
    kb = _mk_kb(tmp_path)
    out = tmp_path / "export"
    vols = build_volumes(kb_dir=kb, export_dir=out, max_chars=100)
    assert vols[0]["file"] == "00_core_rules.md"
    text = (out / "00_core_rules.md").read_text(encoding="utf-8")
    assert "decision_trees/TREE.md" in text
    assert "playbooks/PLAY.md" in text
    assert "forum_insights/f1.md" not in text


def test_forum_packs_at_document_boundaries(tmp_path: Path) -> None:
    kb = _mk_kb(tmp_path)
    out = tmp_path / "export"
    # max_chars=50: each forum doc 30 chars -> one doc per volume
    vols = build_volumes(kb_dir=kb, export_dir=out, max_chars=50)
    forum_vols = [v for v in vols if v["file"].startswith("forum_insights_")]
    assert len(forum_vols) == 2
    assert all(v["chars"] < 200 for v in forum_vols)
    for v in forum_vols:
        assert "forum_insights/f" in (out / v["file"]).read_text(encoding="utf-8")


def test_stale_digest_files_pruned(tmp_path: Path) -> None:
    kb = _mk_kb(tmp_path)
    out = tmp_path / "export"
    build_volumes(kb_dir=kb, export_dir=out, max_chars=1000)
    (out / "forum_insights_99.md").write_text("stale", encoding="utf-8")
    build_volumes(kb_dir=kb, export_dir=out, max_chars=1000)
    assert not (out / "forum_insights_99.md").exists()


def test_incremental_writes_only_changed_volume(tmp_path: Path) -> None:
    kb = _mk_kb(tmp_path)
    out = tmp_path / "export"
    build_volumes(kb_dir=kb, export_dir=out, max_chars=50)
    before = {p.name: p.stat().st_mtime_ns for p in out.glob("*.md")}
    time.sleep(0.05)
    # unchanged rebuild must not touch any file
    build_volumes(kb_dir=kb, export_dir=out, max_chars=50)
    after = {p.name: p.stat().st_mtime_ns for p in out.glob("*.md")}
    assert before == after
    # add one new forum doc; only ONE volume should change
    (kb / "memory/forum_insights" / "f3.md").write_text("C" * 30, encoding="utf-8")
    build_volumes(kb_dir=kb, export_dir=out, max_chars=50)
    final = {p.name: p.stat().st_mtime_ns for p in out.glob("*.md")}
    changed = [n for n in set(before) | set(final) if before.get(n) != final.get(n)]
    assert len(changed) == 1


def test_count_chars_counts_every_character() -> None:
    assert count_chars("你好 world") == 8