from pathlib import Path
from wqb_harness.core.kb_digest import build_volumes, count_words


def test_count_words_cjk_and_ascii() -> None:
    assert count_words("你好 world_foo") == 3


def test_digest_merges_and_splits(tmp_path: Path) -> None:
    kb = tmp_path / "kb"; kb.mkdir()
    (kb / "a.md").write_text("# A\nhello", encoding="utf-8")
    (kb / "b.md").write_text("# B\nworld", encoding="utf-8")
    out = tmp_path / "export"
    vols = build_volumes(kb_dir=kb, export_dir=out, word_limit=3)
    # limit=3: "# A hello"=3, "# B world"=3 -> two volumes
    assert len(vols) == 2
    assert all(v["words"] <= 3 for v in vols)
    assert sorted(p.name for p in out.glob("*.md")) == ["kb_digest_vol_01.md", "kb_digest_vol_02.md"]
    assert "SOURCE: `kb/a.md`" in (out / "kb_digest_vol_01.md").read_text(encoding="utf-8")


def test_oversized_document_splits_into_multiple(tmp_path: Path) -> None:
    kb = tmp_path / "kb"; kb.mkdir()
    # 12 CJK chars in one doc, word_limit=5 -> at least 3 volumes
    (kb / "big.md").write_text("一二三四五六七八九十甲乙", encoding="utf-8")
    out = tmp_path / "export"
    vols = build_volumes(kb_dir=kb, export_dir=out, word_limit=5)
    assert len(vols) >= 3
    assert all(v["words"] <= 5 for v in vols)
    assert sum(v["words"] for v in vols) >= 12


def test_no_raw_md_left_in_export(tmp_path: Path) -> None:
    kb = tmp_path / "kb"; kb.mkdir()
    (kb / "a.md").write_text("hello", encoding="utf-8")
    out = tmp_path / "export"
    (out / "memory").mkdir(parents=True)
    (out / "memory" / "old_raw.md").write_text("old", encoding="utf-8")
    build_volumes(kb_dir=kb, export_dir=out, word_limit=500)
    assert (out / "memory" / "old_raw.md").exists() is False
    assert len(list(out.glob("*.md"))) == 1