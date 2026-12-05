"""Task 3: Dual-Layer Knowledge Base Store (Layer 1 Obsidian Markdown + Layer 2 SQLite FTS5).

Zero heavy ML/vector dependencies: Layer 2 uses Python's built-in SQLite FTS5 (BM25 + authority
+ recency decay) with AEGIS-style core + random exploration sampling for sub-100ms cold starts.
"""
from __future__ import annotations

import math
import random
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from wqb_harness.core.config import PACKAGE_ROOT, load_settings
from wqb_harness.core.memory_graph import MemoryGraphManager
from wqb_harness.core.task_exchange import atomic_write_text

_FTS_SCHEMA_SQL = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS community_items (
    item_id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL DEFAULT 'forum',
    title TEXT NOT NULL,
    symptom_tags TEXT NOT NULL DEFAULT '',
    keywords TEXT NOT NULL DEFAULT '',
    qa_summary TEXT NOT NULL DEFAULT '',
    code_templates TEXT NOT NULL DEFAULT '',
    vote_count INTEGER NOT NULL DEFAULT 0,
    comment_count INTEGER NOT NULL DEFAULT 0,
    post_date TEXT NOT NULL DEFAULT '',
    raw_url TEXT NOT NULL DEFAULT '',
    is_cleaned INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Curated forum comments, keyed by parent post id (补充施工 §3).
CREATE TABLE IF NOT EXISTS community_comments (
    item_id TEXT NOT NULL,
    comment_text TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (item_id, comment_text)
);

CREATE VIRTUAL TABLE IF NOT EXISTS community_fts USING fts5(
    item_id UNINDEXED,
    title,
    symptom_tags,
    keywords,
    qa_summary,
    code_templates
);
"""

_PLAYBOOK_HEADER_RE = re.compile(r"^###\s+\[([^\]]+)\]\s+([A-Z0-9_]+)\s*\|\s*(.+?)\s*$")
_BLOCKER_HEADER_RE = re.compile(r"^###\s+\[([^\]]+)\]\s+([^/]+?)\s*/\s*([A-Z0-9_]+)\s*\|\s*(.+?)\s*$")
_KV_RE = re.compile(r"^-\s+\*\*([^*]+)\*\*:\s*(.*)$")

CANONICAL_SYMPTOM_MAP: dict[str, str] = {
    "HIGH_PROD_CORR": "PROD_CORRELATION",
    "PROD_CORR": "PROD_CORRELATION",
    "PC_HIGH": "PROD_CORRELATION",
    "PROD_CORRELATION": "PROD_CORRELATION",
    "HIGH_SELF_CORR": "SELF_CORRELATION",
    "SELF_CORR": "SELF_CORRELATION",
    "SELF_CORRELATION": "SELF_CORRELATION",
    "IS_LADDER_SHARPE": "IS_LADDER_SHARPE",
    "LOW_IS_LADDER_SHARPE": "IS_LADDER_SHARPE",
    "SUB_UNIVERSE_SHARPE": "LOW_SUB_UNIVERSE_SHARPE",
    "ROBUST_UNIVERSE_SHARPE": "LOW_ROBUST_UNIVERSE_SHARPE",
    "WEIGHT_CONCENTRATION": "CONCENTRATED_WEIGHT",
}

SYMPTOM_COMPAT_ALIASES: dict[str, tuple[str, ...]] = {
    "PROD_CORRELATION": ("PROD_CORRELATION", "HIGH_PROD_CORR"),
    "SELF_CORRELATION": ("SELF_CORRELATION", "HIGH_SELF_CORR"),
    "IS_LADDER_SHARPE": ("IS_LADDER_SHARPE", "LOW_2Y_SHARPE"),
    "LOW_2Y_SHARPE": ("LOW_2Y_SHARPE", "IS_LADDER_SHARPE"),
}


def normalize_symptom_code(symptom: str) -> str:
    """Normalize symptom aliases (e.g., HIGH_PROD_CORR -> PROD_CORRELATION)."""
    raw = str(symptom or "").strip().upper()
    return CANONICAL_SYMPTOM_MAP.get(raw, raw)


class PlaybookEntry(BaseModel):
    """Structured prescription from Layer 1 Markdown playbook or Layer 2 FTS5 community hit."""

    prescription_id: str = ""
    symptom: str
    title: str
    region: str = "GLOBAL"
    category: str = "ALL"
    tactic_signature: str
    operator_pattern: str = ""
    evidence: str = ""
    boundary: str = ""
    source: str = "layer1"
    score: float = 1.0
    tags: str = ""          # Gap 2: compact tag string for TSV summary
    snippet_80c: str = ""   # Gap 2: <=80-char snippet for TSV summary


class BlockerRule(BaseModel):
    """Falsified tactic blacklist entry stored in ``kb/blockers/{REGION}_blockers.md``."""

    blocker_id: str = ""
    region: str
    category: str = "general"
    dataset_id: str = ""
    symptom: str
    tactic_signature: str
    fail_streak: int = 3
    reason: str = ""


class KBQueryResult(BaseModel):
    """Unified dual-layer retrieval output capped to protect host context window SNR."""

    region: str
    category: str
    symptom: str
    prescriptions: list[PlaybookEntry] = Field(default_factory=list)
    blockers: list[BlockerRule] = Field(default_factory=list)
    layer1_hits: int = 0
    layer2_hits: int = 0
    layer2_explore_hits: int = 0


def parse_playbook_markdown(text: str) -> list[PlaybookEntry]:
    """Losslessly parse Obsidian-compatible Layer 1 playbook markdown blocks."""
    entries: list[PlaybookEntry] = []
    current: dict[str, Any] | None = None

    def _flush() -> None:
        if current is None:
            return
        entries.append(
            PlaybookEntry(
                prescription_id=current["prescription_id"],
                symptom=current.get("symptom", current["header_symptom"]).upper(),
                title=current["title"],
                region=current.get("region", "GLOBAL").upper(),
                category=current.get("category", "ALL"),
                tactic_signature=current.get("tactic_signature", "").strip(),
                operator_pattern=current.get("operator_pattern", "").strip().strip("`"),
                evidence=current.get("evidence", "").strip(),
                boundary=current.get("boundary", "").strip(),
                source="layer1",
                score=1.0,
            )
        )

    for raw_line in text.splitlines():
        line = raw_line.strip()
        m_head = _PLAYBOOK_HEADER_RE.match(line)
        if m_head:
            _flush()
            current = {
                "prescription_id": m_head.group(1).strip(),
                "header_symptom": m_head.group(2).strip().upper(),
                "title": m_head.group(3).strip(),
            }
            continue
        if current is None:
            continue
        m_kv = _KV_RE.match(line)
        if not m_kv:
            continue
        key = m_kv.group(1).strip().lower()
        val = m_kv.group(2).strip()
        if key == "scope":
            m_reg = re.search(r"region=([^\s|]+)", val, flags=re.IGNORECASE)
            m_cat = re.search(r"category=([^\s|]+)", val, flags=re.IGNORECASE)
            if m_reg:
                current["region"] = m_reg.group(1).strip().upper()
            if m_cat:
                current["category"] = m_cat.group(1).strip()
        elif key == "symptom":
            current["symptom"] = val.upper()
        elif key == "tactic signature":
            current["tactic_signature"] = val
        elif key == "operator pattern":
            current["operator_pattern"] = val.strip("`")
        elif key == "evidence":
            current["evidence"] = val
        elif key == "boundary":
            current["boundary"] = val

    _flush()
    return entries


def render_playbook_markdown(entries: list[PlaybookEntry], header_title: str) -> str:
    """Render Layer 1 playbook entries into clean Obsidian-compatible Markdown."""
    lines: list[str] = [f"# {header_title}", ""]
    for e in entries:
        lines.extend(
            [
                f"### [{e.prescription_id}] {e.symptom.upper()} | {e.title}",
                f"- **Scope**: region={e.region.upper()} | category={e.category}",
                f"- **Symptom**: {e.symptom.upper()}",
                f"- **Tactic Signature**: {e.tactic_signature}",
                f"- **Operator Pattern**: `{e.operator_pattern}`",
                f"- **Evidence**: {e.evidence}",
                f"- **Boundary**: {e.boundary}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def parse_blocker_markdown(text: str) -> list[BlockerRule]:
    """Losslessly parse Layer 1 blocker blacklist markdown blocks."""
    rules: list[BlockerRule] = []
    current: dict[str, Any] | None = None

    def _flush() -> None:
        if current is None:
            return
        rules.append(
            BlockerRule(
                blocker_id=current["blocker_id"],
                region=current.get("region", "GLOBAL").upper(),
                category=current.get("category", current["header_category"]).strip(),
                dataset_id=current.get("dataset_id", "").strip(),
                symptom=current.get("symptom", current["header_symptom"]).upper(),
                tactic_signature=current.get("tactic_signature", current["header_tactic"]).strip(),
                fail_streak=int(current.get("fail_streak", 3)),
                reason=current.get("reason", "").strip(),
            )
        )

    for raw_line in text.splitlines():
        line = raw_line.strip()
        m_head = _BLOCKER_HEADER_RE.match(line)
        if m_head:
            _flush()
            current = {
                "blocker_id": m_head.group(1).strip(),
                "header_category": m_head.group(2).strip(),
                "header_symptom": m_head.group(3).strip().upper(),
                "header_tactic": m_head.group(4).strip(),
            }
            continue
        if current is None:
            continue
        if line.startswith("- **Region**:"):
            m_reg = re.search(r"\*\*Region\*\*:\s*([^|]+)", line)
            m_cat = re.search(r"\*\*Category\*\*:\s*([^|]+)", line)
            m_ds = re.search(r"\*\*Dataset\*\*:\s*(.+)$", line)
            if m_reg:
                current["region"] = m_reg.group(1).strip().upper()
            if m_cat:
                current["category"] = m_cat.group(1).strip()
            if m_ds:
                current["dataset_id"] = m_ds.group(1).strip()
            continue
        m_kv = _KV_RE.match(line)
        if not m_kv:
            continue
        key = m_kv.group(1).strip().lower()
        val = m_kv.group(2).strip()
        if key == "symptom":
            current["symptom"] = val.upper()
        elif key == "tactic signature":
            current["tactic_signature"] = val
        elif key == "fail streak":
            try:
                current["fail_streak"] = int(val)
            except ValueError:
                current["fail_streak"] = 3
        elif key == "reason":
            current["reason"] = val

    _flush()
    return rules


def render_blocker_markdown(rules: list[BlockerRule], region: str) -> str:
    """Render Layer 1 blocker rules into clean Obsidian-compatible Markdown."""
    lines: list[str] = [f"# {region.upper()} Falsified Tactic Blockers", ""]
    for r in rules:
        lines.extend(
            [
                f"### [{r.blocker_id}] {r.category} / {r.symptom.upper()} | {r.tactic_signature}",
                f"- **Region**: {r.region.upper()} | **Category**: {r.category} | **Dataset**: {r.dataset_id}",
                f"- **Symptom**: {r.symptom.upper()}",
                f"- **Tactic Signature**: {r.tactic_signature}",
                f"- **Fail Streak**: {int(r.fail_streak)}",
                f"- **Reason**: {r.reason}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def _recency_decay(post_date: str, now: datetime | None = None) -> float:
    """Compute exponential recency weight in (0, 1] with ~2-year half-life."""
    if not post_date or not post_date.strip():
        return 0.5
    ref = now or datetime.now(timezone.utc)
    try:
        text = post_date.strip()[:10]
        dt = datetime.fromisoformat(text).replace(tzinfo=timezone.utc)
        age_days = max(0.0, (ref - dt).days)
        return math.exp(-age_days / 730.0)
    except ValueError:
        return 0.5


def _build_fts_match_query(symptom: str, category: str = "", query_hint: str = "") -> str:
    raw_tokens = re.findall(
        r"[a-zA-Z0-9_]+",
        f"{symptom} {symptom.replace('_', ' ')} {category} {query_hint}",
    )
    # Keep distinct meaningful tokens (length >= 2)
    stop = {"the", "and", "for", "with", "all", "general", "of", "in", "to"}
    tokens: list[str] = []
    seen: set[str] = set()
    for tok in raw_tokens:
        low = tok.lower()
        if len(low) < 2 or low in stop or low in seen:
            continue
        seen.add(low)
        tokens.append(f'"{low}"')
    return " OR ".join(tokens[:16])


class KBStore:
    """Unified dual-layer Knowledge Base managing Layer 1 Markdown & Layer 2 SQLite FTS5."""

    def __init__(
        self,
        *,
        kb_dir: str | Path | None = None,
        fts_index_path: str | Path | None = None,
        config: dict[str, Any] | None = None,
    ) -> None:
        self.cfg = config if config is not None else load_settings()
        kb_cfg = self.cfg.get("knowledge_base", {})
        if kb_dir is not None:
            self.kb_dir = Path(kb_dir)
        else:
            self.kb_dir = PACKAGE_ROOT / str(kb_cfg.get("layer1_dir", "kb"))

        self.playbooks_dir = self.kb_dir / "playbooks"
        self.blockers_dir = self.kb_dir / "blockers"
        self.external_dir = self.kb_dir / "external"
        self.decision_trees_dir = self.kb_dir / "decision_trees"
        self.memory_dir = self.kb_dir / "memory"
        # On-demand handbooks that AGENTS.md points at (PPA/ATOM rules, expression
        # hygiene, agent discipline, GLB specifics). They used to be prose only - read
        # by a human or an AI that happened to open them - so an embedded AI never saw
        # them. load_rulebooks() below makes them part of the task envelope.
        self.rules_dir = self.kb_dir / "rules"
        self.playbooks_dir.mkdir(parents=True, exist_ok=True)
        self.blockers_dir.mkdir(parents=True, exist_ok=True)
        self.external_dir.mkdir(parents=True, exist_ok=True)
        self.decision_trees_dir.mkdir(parents=True, exist_ok=True)
        self.memory_graph = MemoryGraphManager(self.memory_dir)

        if fts_index_path is not None:
            self.fts_index_path = Path(fts_index_path)
        elif kb_dir is not None:
            self.fts_index_path = self.external_dir / "kb_index.db"
        else:
            self.fts_index_path = PACKAGE_ROOT / str(kb_cfg.get("fts_index_path", "kb/external/kb_index.db"))

        self.fts_index_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_fts_db()

    def _connect_fts(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.fts_index_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_fts_db(self) -> None:
        with self._connect_fts() as conn:
            conn.executescript(_FTS_SCHEMA_SQL)

    # ------------------------------------------------------------------
    # Layer 1: Playbooks & Blockers (Obsidian Markdown)
    # ------------------------------------------------------------------

    def _playbook_file_for(self, region: str, category: str) -> Path:
        reg = region.upper()
        cat = re.sub(r"[^a-zA-Z0-9_-]+", "_", (category or "general").strip().lower()) or "general"
        if reg == "GLOBAL":
            return self.playbooks_dir / "GLOBAL_general.md"
        if cat in {"all", "general"}:
            return self.playbooks_dir / f"{reg}_general.md"
        return self.playbooks_dir / f"{reg}_{cat}.md"

    def _blocker_file_for(self, region: str) -> Path:
        return self.blockers_dir / f"{region.upper()}_blockers.md"

    # ------------------------------------------------------------------
    # kb/rules handbooks (on-demand reference, now injected into envelopes)
    # ------------------------------------------------------------------

    def list_rulebook_files(self) -> list[Path]:
        """All ``kb/rules/*.md`` handbooks, excluding the README index.

        The README is a table of contents; injecting it into every task envelope would
        spend context on navigation instead of rules.
        """
        if not self.rules_dir.is_dir():
            return []
        return [
            p for p in sorted(self.rules_dir.glob("*.md"))
            if p.is_file() and p.name.lower() != "readme.md"
        ]

    def load_rulebooks(
        self,
        *,
        region: str = "",
        max_chars_per_file: int | None = None,
    ) -> list[dict[str, Any]]:
        """Load the rule handbooks as ``{name, path, content}`` entries.

        A handbook named ``region_<R>.md`` is region-scoped, so a DEU run does not pay
        for the GLB chapter and vice versa. An empty ``region`` returns every handbook.
        """
        reg_u = str(region or "").strip().upper()
        if max_chars_per_file is None:
            # Default from config so callers cannot accidentally inject unbounded text.
            kb_cfg = self.cfg.get("knowledge_base") or {}
            max_chars_per_file = int(kb_cfg.get("rulebook_max_chars", 6000))
        out: list[dict[str, Any]] = []
        for path in self.list_rulebook_files():
            stem = path.stem.lower()
            if reg_u and stem.startswith("region_") and stem != f"region_{reg_u.lower()}":
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            if max_chars_per_file is not None and int(max_chars_per_file) > 0:
                text = text[: int(max_chars_per_file)]
            out.append({"name": path.stem, "path": str(path), "content": text})
        return out

    def load_playbook_file(self, path: Path) -> list[PlaybookEntry]:
        if not path.is_file():
            return []
        return parse_playbook_markdown(path.read_text(encoding="utf-8"))

    def load_blockers(
        self,
        region: str,
        *,
        symptom: str | None = None,
        category: str | None = None,
    ) -> list[BlockerRule]:
        path = self._blocker_file_for(region)
        if not path.is_file():
            return []
        rules = parse_blocker_markdown(path.read_text(encoding="utf-8"))
        out: list[BlockerRule] = []
        sym_upper = normalize_symptom_code(symptom) if symptom else None
        cat_lower = category.strip().lower() if category else None
        for r in rules:
            if sym_upper and normalize_symptom_code(r.symptom) != sym_upper:
                continue
            if cat_lower and cat_lower not in {"all", "general"}:
                if r.category.strip().lower() not in {cat_lower, "all", "general", ""}:
                    continue
            out.append(r)
        return out

    def append_playbook_entry(self, entry: PlaybookEntry) -> Path:
        """Atomically append/deduplicate a Layer 1 playbook prescription to Markdown."""
        target = self._playbook_file_for(entry.region, entry.category)
        existing = self.load_playbook_file(target)

        # Auto-assign sequential ID if missing
        pid = entry.prescription_id.strip()
        existing_ids = {e.prescription_id for e in existing}
        if not pid:
            prefix = f"P-{entry.region.upper()}"
            seq = len(existing) + 1
            while f"{prefix}-{seq:03d}" in existing_ids:
                seq += 1
            pid = f"{prefix}-{seq:03d}"

        new_entry = entry.model_copy(
            update={
                "prescription_id": pid,
                "region": entry.region.upper(),
                "symptom": entry.symptom.upper(),
                "source": "layer1",
            }
        )

        # Replace if same ID or exact (symptom + tactic_signature) already exists
        replaced = False
        for i, old in enumerate(existing):
            if old.prescription_id == new_entry.prescription_id or (
                old.symptom.upper() == new_entry.symptom.upper()
                and old.tactic_signature == new_entry.tactic_signature
            ):
                existing[i] = new_entry
                replaced = True
                break
        if not replaced:
            existing.append(new_entry)

        title = f"{entry.region.upper()} {entry.category} Playbook"
        atomic_write_text(target, render_playbook_markdown(existing, title))
        return target

    def append_decision_tree_prescription(self, entry: PlaybookEntry) -> Path:
        """Promote a multi-parent verified tactic into `decision_trees/SYMPTOM_PRESCRIPTIONS.md`."""
        target = self.decision_trees_dir / "SYMPTOM_PRESCRIPTIONS.md"
        existing = self.load_playbook_file(target)
        existing_ids = {e.prescription_id for e in existing}
        pid = entry.prescription_id.strip()
        if not pid or not pid.startswith("DT-"):
            seq = len(existing) + 1
            while f"DT-OWN-{seq:03d}" in existing_ids:
                seq += 1
            pid = f"DT-OWN-{seq:03d}"

        new_entry = entry.model_copy(
            update={
                "prescription_id": pid,
                "symptom": entry.symptom.upper(),
                "source": "layer1",
            }
        )
        replaced = False
        for i, old in enumerate(existing):
            if old.symptom.upper() == new_entry.symptom.upper() and old.tactic_signature == new_entry.tactic_signature:
                existing[i] = new_entry
                replaced = True
                break
        if not replaced:
            existing.append(new_entry)

        atomic_write_text(
            target,
            render_playbook_markdown(existing, "Decision Tree Structured Prescriptions (wq-alpha-research + Evolved)"),
        )
        return target

    def list_editable_markdown_docs(self) -> list[dict[str, Any]]:
        """List editable Markdown files across `decision_trees/`, `playbooks/`, `blockers/`, and `memory/`."""
        docs: list[dict[str, Any]] = []
        root = self.kb_dir.resolve()
        for sub in ("decision_trees", "playbooks", "blockers", "memory"):
            folder = root / sub
            if not folder.is_dir():
                continue
            for p in sorted(folder.rglob("*.md")):
                rel = p.resolve().relative_to(root).as_posix()
                docs.append(
                    {
                        "group": sub,
                        "name": p.name,
                        "rel_path": rel,
                        "size_bytes": p.stat().st_size,
                    }
                )
        return docs

    def read_markdown_doc(self, rel_path: str) -> str:
        root = self.kb_dir.resolve()
        target = (root / rel_path).resolve()
        if root not in target.parents or target.suffix.lower() != ".md" or not target.is_file():
            raise ValueError(f"Invalid or missing KB markdown path: {rel_path}")
        return target.read_text(encoding="utf-8")

    def save_markdown_doc(self, rel_path: str, content: str) -> Path:
        root = self.kb_dir.resolve()
        target = (root / rel_path).resolve()
        if root not in target.parents or target.suffix.lower() != ".md":
            raise ValueError(f"Invalid KB markdown path: {rel_path}")
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(target, content)
        return target

    def upsert_blocker_rule(self, rule: BlockerRule) -> Path:
        """Atomically insert or update a falsified tactic in ``kb/blockers/{REGION}_blockers.md``."""
        target = self._blocker_file_for(rule.region)
        existing = parse_blocker_markdown(target.read_text(encoding="utf-8")) if target.is_file() else []

        key = (
            rule.region.upper(),
            rule.category.strip().lower(),
            rule.dataset_id.strip().lower(),
            rule.symptom.upper(),
            rule.tactic_signature.strip(),
        )
        matched_idx: int | None = None
        for idx, old in enumerate(existing):
            old_key = (
                old.region.upper(),
                old.category.strip().lower(),
                old.dataset_id.strip().lower(),
                old.symptom.upper(),
                old.tactic_signature.strip(),
            )
            if old_key == key:
                matched_idx = idx
                break

        bid = rule.blocker_id.strip()
        if not bid:
            if matched_idx is not None:
                bid = existing[matched_idx].blocker_id
            else:
                existing_ids = {r.blocker_id for r in existing}
                seq = len(existing) + 1
                while f"B-{rule.region.upper()}-{seq:03d}" in existing_ids:
                    seq += 1
                bid = f"B-{rule.region.upper()}-{seq:03d}"

        updated_rule = rule.model_copy(
            update={
                "blocker_id": bid,
                "region": rule.region.upper(),
                "symptom": rule.symptom.upper(),
            }
        )
        if matched_idx is not None:
            existing[matched_idx] = updated_rule
        else:
            existing.append(updated_rule)

        atomic_write_text(target, render_blocker_markdown(existing, rule.region))
        return target

    # ------------------------------------------------------------------
    # Layer 2: SQLite FTS5 Community Index
    # ------------------------------------------------------------------

    def upsert_community_item(
        self,
        *,
        item_id: str,
        source_type: str = "forum",
        title: str,
        symptom_tags: str = "",
        keywords: str = "",
        qa_summary: str = "",
        code_templates: str = "",
        vote_count: int = 0,
        comment_count: int = 0,
        post_date: str = "",
        raw_url: str = "",
        is_cleaned: int = 0,
    ) -> None:
        with self._connect_fts() as conn:
            conn.execute(
                """
                INSERT INTO community_items (
                    item_id, source_type, title, symptom_tags, keywords, qa_summary,
                    code_templates, vote_count, comment_count, post_date, raw_url, is_cleaned, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(item_id) DO UPDATE SET
                    source_type = excluded.source_type,
                    title = excluded.title,
                    symptom_tags = excluded.symptom_tags,
                    keywords = excluded.keywords,
                    qa_summary = excluded.qa_summary,
                    code_templates = excluded.code_templates,
                    vote_count = excluded.vote_count,
                    comment_count = excluded.comment_count,
                    post_date = excluded.post_date,
                    raw_url = excluded.raw_url,
                    is_cleaned = excluded.is_cleaned,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    item_id,
                    source_type,
                    title,
                    symptom_tags,
                    keywords,
                    qa_summary,
                    code_templates,
                    int(vote_count),
                    int(comment_count),
                    post_date,
                    raw_url,
                    int(is_cleaned),
                ),
            )
            conn.execute("DELETE FROM community_fts WHERE item_id = ?", (item_id,))
            conn.execute(
                "INSERT INTO community_fts (item_id, title, symptom_tags, keywords, qa_summary, code_templates) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (item_id, title, symptom_tags, keywords, qa_summary, code_templates),
            )

    def fetch_uncleaned_community_items(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect_fts() as conn:
            rows = conn.execute(
                "SELECT * FROM community_items WHERE is_cleaned = 0 ORDER BY vote_count DESC, item_id ASC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

    def search_layer2(
        self,
        symptom: str,
        *,
        category: str = "",
        query_hint: str = "",
        top_core: int | None = None,
        random_explore: int | None = None,
        rng_seed: int | None = None,
        now: datetime | None = None,
    ) -> tuple[list[PlaybookEntry], int]:
        """Hybrid BM25 + vote authority + recency decay retrieval with AEGIS random exploration."""
        kb_cfg = self.cfg.get("knowledge_base", {})
        n_core = int(top_core if top_core is not None else kb_cfg.get("layer2_top_core", 5))
        n_explore = int(random_explore if random_explore is not None else kb_cfg.get("layer2_random_explore", 2))

        match_expr = _build_fts_match_query(symptom, category=category, query_hint=query_hint)
        if not match_expr:
            return [], 0

        with self._connect_fts() as conn:
            try:
                rows = conn.execute(
                    """
                    SELECT ci.*, bm25(community_fts) AS bm25_raw
                    FROM community_fts
                    JOIN community_items ci ON ci.item_id = community_fts.item_id
                    WHERE community_fts MATCH ?
                    ORDER BY bm25_raw ASC
                    LIMIT 60
                    """,
                    (match_expr,),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = []

        if not rows:
            return [], 0

        scored: list[tuple[float, dict[str, Any]]] = []
        for row in rows:
            d = dict(row)
            bm25_pos = max(0.0, -float(d.get("bm25_raw") or 0.0))
            authority = math.log1p(max(0, int(d.get("vote_count") or 0)))
            recency = _recency_decay(str(d.get("post_date") or ""), now=now)
            cleaned_bonus = 1.0 if int(d.get("is_cleaned") or 0) == 1 else 0.0
            final_score = (bm25_pos + 0.6 * authority) * (0.5 + 0.5 * recency) + cleaned_bonus
            scored.append((final_score, d))

        scored.sort(key=lambda pair: (-pair[0], str(pair[1]["item_id"])))
        core_pairs = scored[:n_core]
        remainder = scored[n_core:]

        explore_pairs: list[tuple[float, dict[str, Any]]] = []
        if remainder and n_explore > 0:
            rng = random.Random(rng_seed)
            k = min(n_explore, len(remainder))
            explore_pairs = rng.sample(remainder, k)

        def _row_to_entry(score_val: float, row_dict: dict[str, Any], is_explore: bool) -> PlaybookEntry:
            iid = str(row_dict["item_id"])
            tactic_sig = re.sub(r"[^a-zA-Z0-9_+.-]+", "_", str(row_dict.get("keywords") or iid))[:48] or iid
            return PlaybookEntry(
                prescription_id=f"L2-{iid}",
                symptom=symptom.upper(),
                title=str(row_dict.get("title") or iid),
                region="COMMUNITY",
                category=category or "ALL",
                tactic_signature=tactic_sig,
                operator_pattern=str(row_dict.get("code_templates") or ""),
                evidence=str(row_dict.get("qa_summary") or row_dict.get("title") or "")[:240],
                boundary=f"Community source ({row_dict.get('source_type', 'forum')}, votes={row_dict.get('vote_count', 0)})",                tags=str(row_dict.get("keywords") or "")[:80],
                snippet_80c=str(row_dict.get("qa_summary") or row_dict.get("title") or "")[:80],
                source="layer2_explore" if is_explore else "layer2",
                score=round(score_val, 4),
            )

        out = [_row_to_entry(sc, d, False) for sc, d in core_pairs]
        out.extend(_row_to_entry(sc, d, True) for sc, d in explore_pairs)
        return out, len(explore_pairs)

    # ------------------------------------------------------------------
    # Gap 2: compact TSV summary + sliced document read

    def search_summary(self, query: str, top: int = 7, explore: int = 3) -> list[dict[str, str]]:
        """Return 4-column TSV-ready rows: item_id / title / tags / snippet_80c."""
        entries, _ = self.search_layer2(query, top_core=top, random_explore=explore)
        rows: list[dict[str, str]] = []
        for e in entries:
            iid = str(getattr(e, "prescription_id", "") or "")
            if iid.startswith("L2-"):
                iid = iid[3:]
            rows.append({
                "item_id": iid,
                "title": str(getattr(e, "title", "") or ""),
                "tags": str(getattr(e, "tags", "") or ""),
                "snippet_80c": str(getattr(e, "snippet_80c", "") or "")[:80],
            })
        return rows


    def kb_status(self) -> dict[str, Any]:
        """Report Layer 1 / Layer 2 inventory so an empty KB is visible, not silent.

        Layer 2 empty is the common real-world state: the FTS sqlite is gitignored
        and nothing ingests it unless `wqb kb sync` runs.
        """
        from wqb_harness.core.config import PACKAGE_ROOT
        knowledge_root = PACKAGE_ROOT.parent / "knowledge"
        l1_files: list[str] = []
        for sub in ("canonical", "templates"):
            d = knowledge_root / sub
            if d.is_dir():
                l1_files.extend(sorted(str(p.relative_to(knowledge_root)).replace("\\", "/")
                                       for p in d.glob("*.md")))
        l2_items = 0
        l2_error = ""
        db_path = self.fts_index_path
        try:
            with self._connect_fts() as conn:
                l2_items = int(conn.execute(
                    "SELECT COUNT(*) FROM community_items").fetchone()[0])
        except Exception as exc:
            l2_error = str(exc)
        return {
            "layer1_dir": str(knowledge_root),
            "layer1_files": l1_files,
            "layer1_count": len(l1_files),
            "layer2_db": str(db_path),
            "layer2_db_exists": Path(db_path).is_file(),
            "layer2_items": l2_items,
            "layer2_error": l2_error,
            "ready_for_search": l2_items > 0,
        }
    def upsert_community_comments(self, item_id: str, comments: list[str]) -> int:
        """Store curated comments for a forum post (补充施工 §3)."""
        rows = [(str(item_id), str(c)) for c in (comments or []) if str(c or "").strip()]
        if not rows:
            return 0
        with self._connect_fts() as conn:
            conn.executemany(
                "INSERT OR IGNORE INTO community_comments (item_id, comment_text) VALUES (?, ?)",
                rows,
            )
        return len(rows)

    def get_community_comments(self, item_id: str) -> list[str]:
        with self._connect_fts() as conn:
            rows = conn.execute(
                "SELECT comment_text FROM community_comments WHERE item_id = ? ORDER BY rowid",
                (str(item_id),),
            ).fetchall()
        return [str(r["comment_text"]) for r in rows]

    def read_community_item_slice(self, item_id: str, start: int = 1, max_lines: int = 120) -> str:
        """FIX(ced11a4-audit): slice a FTS5 community item body by item_id.

        Bridges `kb search` (which returns community_items.item_id) to `kb get`.
        """
        if start < 1 or max_lines < 1 or max_lines > 120:
            raise ValueError("lines must be 1-based and slice <=120")
        with self._connect_fts() as conn:
            row = conn.execute(
                "SELECT item_id, title, qa_summary, code_templates FROM community_items "
                "WHERE item_id = ?", (str(item_id),),
            ).fetchone()
        if row is None:
            raise ValueError(f"no community item: {item_id}")
        d = dict(row)
        qa = str(d.get("qa_summary") or "")
        # FIX: forum exports already store the title as the body's first heading,
        # so prepending it again printed every post twice. Only add a heading when
        # the body does not already start with one.
        first = qa.lstrip().splitlines()[0].lstrip("#").strip() if qa.strip() else ""
        title = str(d.get("title") or d["item_id"])
        parts: list[str] = []
        if first != title.strip():
            parts.append(f"# {title}")
        parts.append(qa)
        code = str(d.get("code_templates") or "")
        if code:
            parts.append(code)
        body = "\n".join(p for p in parts if p)
        lines = body.splitlines()
        return "\n".join(lines[start - 1:start - 1 + max_lines])

    def read_doc_slice(self, rel_path: str, start: int = 1, max_lines: int = 120) -> str:
        """Read <=max_lines from a knowledge doc under repo knowledge/ (no traversal)."""
        from wqb_harness.core.config import PACKAGE_ROOT
        root = (PACKAGE_ROOT.parent / "knowledge").resolve()
        target = (root / rel_path).resolve()
        if root not in target.parents and target != root:
            raise ValueError("path escapes knowledge/")
        if not target.is_file():
            raise ValueError(f"no such knowledge doc: {rel_path}")
        if start < 1 or max_lines < 1 or max_lines > 120:
            raise ValueError("lines must be 1-based and slice <=120")
        lines = target.read_text(encoding="utf-8").splitlines()
        return "\n".join(lines[start - 1:start - 1 + max_lines])
    # ------------------------------------------------------------------
    # Unified Dual-Layer Query Router
    # ------------------------------------------------------------------

    def retrieve_for_symptom(
        self,
        region: str,
        category: str,
        symptom: str,
        query_hint: str = "",
        *,
        rng_seed: int | None = None,
    ) -> KBQueryResult:
        """Priority 1: Layer 1 ({REGION}_{CATEGORY} -> {REGION}_general -> GLOBAL_general).
        Priority 2: Fallback to Layer 2 FTS5 if Layer 1 hits < ``layer2_fallback_min_layer1``.
        Always attaches matching Layer 1 Blockers and caps total prescriptions at ``max_total_prescriptions_in_task``.
        """
        kb_cfg = self.cfg.get("knowledge_base", {})
        l1_max = int(kb_cfg.get("layer1_max_prescriptions", 4))
        l2_fallback_min = int(kb_cfg.get("layer2_fallback_min_layer1", 2))
        max_total = int(kb_cfg.get("max_total_prescriptions_in_task", 5))

        reg_upper = region.upper()
        sym_upper = normalize_symptom_code(symptom)
        accepted_syms = SYMPTOM_COMPAT_ALIASES.get(sym_upper, (sym_upper,))
        cat_clean = (category or "general").strip()

        candidate_files: list[Path] = []
        seen_paths: set[Path] = set()
        for p in (
            self._playbook_file_for(reg_upper, cat_clean),
            self._playbook_file_for(reg_upper, "general"),
            self.decision_trees_dir / "SYMPTOM_PRESCRIPTIONS.md",
            self._playbook_file_for("GLOBAL", "general"),
        ):
            if p not in seen_paths:
                seen_paths.add(p)
                candidate_files.append(p)

        layer1_matches: list[PlaybookEntry] = []
        secondary_matches: list[PlaybookEntry] = []
        seen_ids: set[str] = set()
        for fpath in candidate_files:
            for entry in self.load_playbook_file(fpath):
                entry_sym = normalize_symptom_code(entry.symptom)
                if entry_sym != sym_upper and entry.symptom.upper() not in accepted_syms:
                    continue
                if entry.prescription_id in seen_ids:
                    continue
                seen_ids.add(entry.prescription_id)
                if entry_sym == sym_upper:
                    layer1_matches.append(entry)
                else:
                    secondary_matches.append(entry)
                if len(layer1_matches) >= l1_max:
                    break
            if len(layer1_matches) >= l1_max:
                break

        if len(layer1_matches) < l1_max and secondary_matches:
            layer1_matches.extend(secondary_matches[: l1_max - len(layer1_matches)])

        if not layer1_matches and sym_upper == "PROD_CORRELATION":
            layer1_matches.extend([
                PlaybookEntry(
                    prescription_id="DT-WQR-013",
                    symptom="PROD_CORRELATION",
                    title="同源正交剥离与高阶拥挤中性化",
                    region="GLOBAL",
                    category="ALL",
                    tactic_signature="wqr_prodcorr_vector_neut_ortho",
                    operator_pattern="quantile(vector_neut({x}, ts_mean({x}, 126)), driver='gaussian')",
                    evidence="对高生产相关性母本剥离共性趋势 exposure 并重塑高斯截面，建议配合 CROWDING 或 STATISTICAL 中性化",
                    boundary="严禁在未剔除拥挤字段前仅改窗口微调；保持 D1 非 PPA 算子下限",
                    source="layer1",
                    score=1.0,
                ),
                PlaybookEntry(
                    prescription_id="DT-WQR-014",
                    symptom="PROD_CORRELATION",
                    title="稀疏状态门控重塑持仓集合",
                    region="GLOBAL",
                    category="ALL",
                    tactic_signature="wqr_prodcorr_sparse_regime_gate",
                    operator_pattern="trade_when(abs(ts_zscore({x}, 63)) > 0.4, quantile({x}, driver='cauchy'), nan)",
                    evidence="通过改变有效持仓股票集合与尾部压缩分布，显著压低与平台生产库的重叠度",
                    boundary="若换手偏低需调低门控阈值至 0.25，避免样本覆写不足",
                    source="layer1",
                    score=1.0,
                ),
            ])
        elif not layer1_matches and sym_upper == "IS_LADDER_SHARPE":
            layer1_matches.extend([
                PlaybookEntry(
                    prescription_id="DT-WQR-015",
                    symptom="IS_LADDER_SHARPE",
                    title="单库ATOM提纯与滚动高斯分位抗阶梯衰减",
                    region="GLOBAL",
                    category="ALL",
                    tactic_signature="wqr_isladder_atom_ts_quantile_126",
                    operator_pattern="ts_quantile({x}, 126, driver=\"gaussian\")",
                    evidence="消除跨年度量纲漂移并保持单数据集ATOM身份以享受IS Ladder宽免",
                    boundary="保持单数据集；需至少半年连续历史数据支撑滚动分位",
                    source="layer1",
                    score=1.0,
                ),
                PlaybookEntry(
                    prescription_id="DT-WQR-016",
                    symptom="IS_LADDER_SHARPE",
                    title="子行业内衰减平滑稳定近2年阶梯收益",
                    region="GLOBAL",
                    category="ALL",
                    tactic_signature="wqr_isladder_group_rank_decay",
                    operator_pattern="group_rank(ts_decay_linear(ts_rank({x}, 63), 10), subindustry)",
                    evidence="通过63日时序排位叠加10日线性衰减与子行业截面归一化抑制近2年回撤",
                    boundary="若settings.neutralization已为SUBINDUSTRY可改用industry",
                    source="layer1",
                    score=1.0,
                ),
            ])

        prescriptions = list(layer1_matches)
        l2_count = 0
        l2_explore_count = 0

        if len(layer1_matches) < l2_fallback_min and len(prescriptions) < max_total:
            l2_hits, explore_cnt = self.search_layer2(
                sym_upper,
                category=cat_clean,
                query_hint=query_hint,
                rng_seed=rng_seed,
            )
            slots_left = max_total - len(prescriptions)
            selected_l2 = l2_hits[:slots_left]
            prescriptions.extend(selected_l2)
            l2_count = len(selected_l2)
            l2_explore_count = sum(1 for item in selected_l2 if item.source == "layer2_explore")

        # Hard cap on total prescriptions injected into task context
        prescriptions = prescriptions[:max_total]
        blockers = self.load_blockers(reg_upper, symptom=sym_upper, category=cat_clean)

        return KBQueryResult(
            region=reg_upper,
            category=cat_clean,
            symptom=sym_upper,
            prescriptions=prescriptions,
            blockers=blockers,
            layer1_hits=len(layer1_matches),
            layer2_hits=l2_count,
            layer2_explore_hits=l2_explore_count,
        )

    def get_stats(self, region: str | None = None) -> dict[str, int]:
        """Return counts of Layer 1 prescriptions, blockers, and Layer 2 indexed community items."""
        l1_prescriptions = 0
        for p in self.playbooks_dir.glob("*.md"):
            l1_prescriptions += len(self.load_playbook_file(p))

        l1_blockers = 0
        if region:
            l1_blockers = len(self.load_blockers(region))
        else:
            for p in self.blockers_dir.glob("*_blockers.md"):
                l1_blockers += len(parse_blocker_markdown(p.read_text(encoding="utf-8")))

        with self._connect_fts() as conn:
            l2_total = int(conn.execute("SELECT COUNT(*) FROM community_items").fetchone()[0])
            l2_cleaned = int(
                conn.execute("SELECT COUNT(*) FROM community_items WHERE is_cleaned = 1").fetchone()[0]
            )
            l2_excluded = int(
                conn.execute("SELECT COUNT(*) FROM community_items WHERE is_cleaned = -1").fetchone()[0]
            )
            l2_uncleaned = int(
                conn.execute("SELECT COUNT(*) FROM community_items WHERE is_cleaned = 0").fetchone()[0]
            )

        dt_prescriptions = 0
        dt_file = self.decision_trees_dir / "SYMPTOM_PRESCRIPTIONS.md"
        if dt_file.is_file():
            dt_prescriptions = len(self.load_playbook_file(dt_file))

        return {
            "layer1_prescriptions": l1_prescriptions,
            "decision_tree_prescriptions": dt_prescriptions,
            "memory_notes": len(self.memory_graph.list_notes()),
            "layer1_blockers": l1_blockers,
            "layer2_items": l2_total,
            "layer2_cleaned": l2_cleaned,
            "excluded_items": l2_excluded,
            "uncleaned_items": l2_uncleaned,
        }

    def build_pyramid_context(
        self,
        *,
        region: str,
        delay: int = 1,
        category: str = "general",
        slot_type: str = "PURE_ATOM",
        query_hint: str = "",
    ) -> dict[str, Any]:
        """Build AEGIS 4-level Pyramid KB context for embedded AI task envelopes."""
        from wqb_harness.core.config import get_region_config

        reg_u = region.upper()
        slot_u = str(slot_type or "PURE_ATOM").upper()
        cat_clean = (category or "general").strip() or "general"

        if slot_u == "PPA":
            slot_rule = "PPA: delay=1, unique_ops<=8, non_group_fields<=3"
        elif slot_u in {"PURE_ATOM", "PYRAMID_RA"}:
            slot_rule = f"{slot_u}: D1 requires ops>8 or fields>3 (Lesson 61); keep <=20 total ops, <=2 group_backfill"
        else:
            slot_rule = "RA: keep <=20 total ops, <=2 group_backfill, no stacked nonlinear weapons"

        level1 = {
            "slot_type": slot_u,
            "delay": int(delay),
            "slot_rule": slot_rule,
            "forbid_stacked_weapons": True,
            "forbid_bare_vector": True,
        }

        v_entries: list[PlaybookEntry] = []
        for p in (
            self._playbook_file_for(reg_u, cat_clean),
            self._playbook_file_for(reg_u, "general"),
            self._playbook_file_for("GLOBAL", "ALL"),
        ):
            if p.is_file():
                v_entries.extend(self.load_playbook_file(p))
        level2 = [
            {
                "id": e.prescription_id,
                "symptom": e.symptom,
                "title": e.title,
                "pattern": e.operator_pattern,
            }
            for e in v_entries[:4]
        ]

        reg_cfg = get_region_config(self.cfg, reg_u)
        blockers = self.load_blockers(reg_u, category=cat_clean)
        level3 = {
            "region": reg_u,
            "margin_min_bps": reg_cfg.get("margin_min_bps"),
            "max_trade": reg_cfg.get("max_trade"),
            "allowed_neutralizations": list(reg_cfg.get("allowed_neutralizations") or []),
            "blockers": [
                {
                    "symptom": b.symptom,
                    "tactic_signature": b.tactic_signature,
                    "reason": b.reason,
                }
                for b in blockers[:8]
            ],
        }

        q_res = self.retrieve_for_symptom(
            region=reg_u,
            category=cat_clean,
            symptom="WEAK_SHARPE_WITH_POTENTIAL",
            query_hint=query_hint or cat_clean,
        )
        level4 = [
            {
                "id": p.prescription_id,
                "title": p.title,
                "pattern": p.operator_pattern,
                "source": p.source,
            }
            for p in q_res.prescriptions
            if p.source != "layer1"
        ][:5]

        # kb/rules handbooks. They are prose today, but AGENTS.md makes them the
        # authoritative detail layer, so an embedded AI that never opens them works from
        # a truncated handbook. Inject them (region-scoped) into the same context the
        # task envelope already carries, so no caller has to remember to do it.
        rulebooks = self.load_rulebooks(region=reg_u)

        return {
            "level1_slot_and_syntax": level1,
            "level2_vertical_playbooks": level2,
            "level3_regional_and_blockers": level3,
            "level4_community_fts": level4,
            "rulebooks": [
                {"name": r["name"], "content": r["content"]} for r in rulebooks
            ],
        }
