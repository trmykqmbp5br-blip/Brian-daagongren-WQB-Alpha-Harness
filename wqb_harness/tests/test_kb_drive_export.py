from pathlib import Path
import subprocess
from wqb_harness.core.kb_drive_export import export_kb_markdown


def test_export_creates_md_mirror(tmp_path: Path) -> None:
    kb = tmp_path / "kb"
    (kb / "decision_trees").mkdir(parents=True)
    (kb / "decision_trees" / "TREE.md").write_text("# tree", encoding="utf-8")
    (kb / "memory").mkdir()
    (kb / "memory" / "NOTE.md").write_text("# note", encoding="utf-8")
    (kb / "cache.db").write_bytes(b"x" * 100)  # must be skipped
    dest = tmp_path / "export"

    first = export_kb_markdown(kb_dir=kb, export_dir=dest)
    assert first["copied"] == 2
    assert (dest / "decision_trees" / "TREE.md").read_text(encoding="utf-8") == "# tree"
    assert not (dest / "cache.db").exists()

    second = export_kb_markdown(kb_dir=kb, export_dir=dest)
    assert second["skipped"] == 2
    assert second["copied"] == 0

    (kb / "memory" / "NOTE.md").write_text("# note v2", encoding="utf-8")
    third = export_kb_markdown(kb_dir=kb, export_dir=dest)
    assert third["copied"] == 1
    assert (dest / "memory" / "NOTE.md").read_text(encoding="utf-8") == "# note v2"