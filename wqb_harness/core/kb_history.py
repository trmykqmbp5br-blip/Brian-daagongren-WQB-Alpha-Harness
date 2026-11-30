"""T17: versioned knowledge-base writes with rollback."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


def write_with_history(path: Path, new_content: str, *, actor: str, reason: str = "", kb_root: Path | None = None) -> Path:
    """Write new content, snapshot the old version, append a changelog line."""
    path = Path(path)
    root = Path(kb_root) if kb_root else path.parents[1]
    history_root = root / ".history"
    rel_text = str(path.relative_to(root)).replace("\\", "/") if path.is_relative_to(root) else path.name
    rel = Path(rel_text)
    archive_dir = history_root / rel.parent
    archive_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if path.exists():
        old = path.read_text(encoding="utf-8")
        (archive_dir / (stamp + "_" + actor + ".md")).write_text(old, encoding="utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new_content, encoding="utf-8")
    changelog = history_root / "CHANGELOG.jsonl"
    with changelog.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({
            "ts": stamp, "path": rel_text, "actor": actor,
            "reason": reason, "rev": stamp,
        }, ensure_ascii=False) + "\n")
    return path


def list_versions(rel_path: str, *, kb_root: Path) -> list[dict[str, Any]]:
    changelog = Path(kb_root) / ".history" / "CHANGELOG.jsonl"
    if not changelog.exists():
        return []
    out = []
    for line in changelog.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("path") == rel_path:
            out.append(row)
    return out


def rollback(rel_path: str, rev: str, *, kb_root: Path) -> Path:
    """Restore a prior revision (the rollback itself creates a new version)."""
    root = Path(kb_root)
    archive = root / ".history" / Path(rel_path).parent / (rev + "_rollback.md")
    # Rollback target is the archived snapshot taken at rev; if absent, use any snapshot with that stamp.
    if not archive.exists():
        candidates = sorted((root / ".history" / Path(rel_path).parent).glob(rev + "_*.md"))
        if not candidates:
            raise FileNotFoundError("No archived revision " + rev + " for " + rel_path)
        archive = candidates[-1]
    target = root / rel_path
    return write_with_history(target, archive.read_text(encoding="utf-8"), actor="rollback", reason="rollback to " + rev, kb_root=root)
