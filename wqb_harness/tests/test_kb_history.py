"""T17 KB versioning tests (offline)."""
from __future__ import annotations

from pathlib import Path

from wqb_harness.core.kb_history import list_versions, rollback, write_with_history


def test_write_history_and_rollback(tmp_path: Path) -> None:
    kb = tmp_path / "kb"
    doc = kb / "decision_trees" / "MASTER.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("v1", encoding="utf-8")
    write_with_history(doc, "v2", actor="distiller", reason="new prescription", kb_root=kb)
    assert doc.read_text(encoding="utf-8") == "v2"
    versions = list_versions("decision_trees/MASTER.md", kb_root=kb)
    assert len(versions) == 1 and versions[0]["actor"] == "distiller"
    rev = versions[0]["rev"]
    rollback("decision_trees/MASTER.md", rev, kb_root=kb)
    assert doc.read_text(encoding="utf-8") == "v1"
    assert len(list_versions("decision_trees/MASTER.md", kb_root=kb)) == 2
