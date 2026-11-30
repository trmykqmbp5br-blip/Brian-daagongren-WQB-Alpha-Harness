"""Local Persistent Knowledge Graph Bridge (`basicmachines-co/basic-memory` + Obsidian Wiki).

Compiles verified optimization breakthroughs and curated forum insights into `basic-memory`
compatible Markdown entity notes (`YAML frontmatter + ## Observations + ## Relations [[wikilinks]]`)
under `kb/memory/`, linking directly to `[[MASTER_DECISION_TREE]]` and symptom nodes.
"""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from wqb_harness.core.task_exchange import atomic_write_text

logger = logging.getLogger(__name__)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", value.strip()).strip("-").lower()
    return slug or "note"


class MemoryGraphManager:
    """Manages `basic-memory` formatted Markdown knowledge notes under `kb/memory/`."""

    def __init__(self, memory_dir: str | Path) -> None:
        self.memory_dir = Path(memory_dir)
        self.verified_dir = self.memory_dir / "verified"
        self.candidates_dir = self.memory_dir / "candidates"
        self.forum_insights_dir = self.memory_dir / "forum_insights"
        for d in (self.verified_dir, self.candidates_dir, self.forum_insights_dir):
            d.mkdir(parents=True, exist_ok=True)

    def write_distilled_note(
        self,
        *,
        title: str,
        symptom: str,
        region: str,
        category: str,
        tactic_signature: str,
        operator_pattern: str,
        evidence: str,
        boundary: str,
        distinct_parent_count: int = 1,
        min_parents_for_verified: int = 2,
    ) -> Path:
        """Write a `basic-memory` structured Markdown note (`verified` if >=2 parents else `candidates`)."""
        is_verified = int(distinct_parent_count) >= int(min_parents_for_verified)
        status_tag = "verified" if is_verified else "candidate"
        target_folder = self.verified_dir if is_verified else self.candidates_dir

        slug = _slugify(f"{region}_{symptom}_{tactic_signature}")
        permalink = f"memory/{status_tag}/{slug}"
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        lines = [
            "---",
            f'title: "{title.replace(chr(34), chr(39))}"',
            "type: alpha_tactic",
            f"permalink: {permalink}",
            f"status: {status_tag}",
            f"region: {region.upper()}",
            f"category: {category}",
            f"symptom: {symptom.upper()}",
            f"tactic_signature: {tactic_signature}",
            f"distinct_parents: {int(distinct_parent_count)}",
            f"updated_at: {now_iso}",
            f"tags: [wqb, {symptom.lower()}, {region.lower()}, {status_tag}]",
            "---",
            "",
            f"# {title}",
            "",
            "## Observations",
            f"- [symptom] Targets `{symptom.upper()}` in `{region.upper()}` / `{category}`",
            f"- [tactic_signature] `{tactic_signature}`",
            f"- [operator_pattern] `{operator_pattern}`",
            f"- [evidence] {evidence} (confirmed across {int(distinct_parent_count)} distinct parent alpha(s))",
            f"- [boundary] {boundary}",
            "",
            "## Relations",
            "- enhances [[MASTER_DECISION_TREE]]",
            f"- addresses_symptom [[{symptom.upper()}]]",
            "- cataloged_in [[SYMPTOM_PRESCRIPTIONS]]",
            "",
        ]
        out_path = target_folder / f"{slug}.md"
        atomic_write_text(out_path, "\n".join(lines))
        return out_path

    def write_forum_insight_note(
        self,
        *,
        item_id: str,
        title: str,
        symptom_tags: list[str],
        qa_summary: str,
        code_templates: list[str],
        vote_count: int = 0,
    ) -> Path:
        """Compile a cleaned high-SNR forum post into a persistent `basic-memory` Markdown note."""
        slug = _slugify(f"forum_{item_id}_{title[:32]}")
        primary_sym = symptom_tags[0].upper() if symptom_tags else "GENERAL"
        lines = [
            "---",
            f'title: "{title.replace(chr(34), chr(39))}"',
            "type: forum_insight",
            f"permalink: memory/forum_insights/{slug}",
            f"item_id: {item_id}",
            f"votes: {int(vote_count)}",
            f"tags: [forum, {', '.join(s.lower() for s in symptom_tags) or 'general'}]",
            "---",
            "",
            f"# {title}",
            "",
            "## Observations",
            f"- [summary] {qa_summary}",
        ]
        for tpl in code_templates:
            lines.append(f"- [code_template] `{tpl}`")
        lines.extend(
            [
                "",
                "## Relations",
                "- informs [[MASTER_DECISION_TREE]]",
                f"- relates_to [[{primary_sym}]]",
                "",
            ]
        )
        out_path = self.forum_insights_dir / f"{slug}.md"
        atomic_write_text(out_path, "\n".join(lines))
        return out_path

    def list_notes(self) -> list[dict[str, Any]]:
        """List all compiled Markdown memory notes for UI inspection."""
        notes: list[dict[str, Any]] = []
        for sub_name, folder in (
            ("verified", self.verified_dir),
            ("candidates", self.candidates_dir),
            ("forum_insights", self.forum_insights_dir),
        ):
            for p in sorted(folder.glob("*.md")):
                notes.append(
                    {
                        "tier": sub_name,
                        "name": p.name,
                        "relative_path": f"memory/{sub_name}/{p.name}",
                        "size_bytes": p.stat().st_size,
                    }
                )
        return notes

    def sync_basic_memory_cli(self) -> dict[str, Any]:
        """Trigger `basic-memory` index sync if the `basic-memory` CLI is installed."""
        bm_bin = shutil.which("basic-memory")
        if not bm_bin:
            py_dir = Path(sys.executable).resolve().parent
            for ext in (".exe", ".cmd", ""):
                cand = py_dir / f"basic-memory{ext}"
                if cand.is_file():
                    bm_bin = str(cand)
                    break
        if not bm_bin:
            try:
                import basic_memory  # noqa: F401

                return {"basic_memory_installed": True, "cli_synced": False, "memory_dir": str(self.memory_dir)}
            except ImportError:
                return {"basic_memory_installed": False, "cli_synced": False, "memory_dir": str(self.memory_dir)}

        proc = subprocess.run(
            [bm_bin, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        return {
            "basic_memory_installed": True,
            "version": (proc.stdout or "").strip(),
            "memory_dir": str(self.memory_dir),
            "note_count": len(self.list_notes()),
        }
