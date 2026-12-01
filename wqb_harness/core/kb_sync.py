"""Task 3: Dual-Channel External KB Sync (wqb_cli bridge + Local Corpus Import) & Zero-Key Cleaning."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, Field

from wqb_harness.core.config import PACKAGE_ROOT, load_settings
from wqb_harness.core.forum_cleaner import clean_forum_post_deterministic
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.task_exchange import TaskExchange, TaskResultValidationError

logger = logging.getLogger(__name__)


class CleanedCommunityItem(BaseModel):
    """Structured QA distilled by the host AI from a raw community post."""

    item_id: str = Field(..., min_length=1)
    symptom_tags: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    qa_summary: str = Field(..., min_length=1)
    code_templates: list[str] = Field(default_factory=list)


class CleanedCommunityBatchResponse(BaseModel):
    """Batch response schema for zero-Key ``kb-ingest-clean``."""

    items: list[CleanedCommunityItem] = Field(..., min_length=1)


class KBSyncManager:
    """Manages Layer 2 corpus ingestion from ``untuitivist/wqb_cli`` or local files + zero-Key cleaning."""

    def __init__(
        self,
        kb_store: KBStore,
        *,
        config: dict[str, Any] | None = None,
        which_fn: Callable[[str], str | None] | None = None,
        runner: Callable[..., Any] | None = None,
    ) -> None:
        self.kb_store = kb_store
        self.cfg = config if config is not None else load_settings()
        kb_cfg = self.cfg.get("knowledge_base", {})
        self.wqb_cli_command = str(kb_cfg.get("wqb_cli_command", "wqb"))
        self.external_sqlite_path = PACKAGE_ROOT / str(
            kb_cfg.get("external_sqlite_path", "kb/external/community.db")
        )
        self._which = which_fn or self._resolve_cli_binary
        self._runner = runner or subprocess.run

    @staticmethod
    def _resolve_cli_binary(cmd: str) -> str | None:
        """Locate CLI on PATH or inside the active Python interpreter's `.venv/Scripts` folder."""
        found = shutil.which(cmd)
        if found:
            return found
        py_bin_dir = Path(sys.executable).resolve().parent
        for ext in (".exe", ".cmd", ".bat", ""):
            cand = py_bin_dir / f"{cmd}{ext}"
            if cand.is_file():
                return str(cand)
        return None

    def _ensure_cli_auth(self, cli_path: str) -> dict[str, Any]:
        """Best-effort login to wqb-cli using configured credentials (never written to repo)."""
        from wqb_harness.core.auth import load_credentials
        try:
            email, password = load_credentials(self.cfg)
            env = {**os.environ, "WQB_EMAIL": email, "WQB_PASSWORD": password}
            # wqb-cli stores the secret in OS keyring / its own venv-local config.
            for args in (
                ["config", "set", "auth.email", email],
                ["config", "set-secret", "auth.password", password],
                ["auth", "login"],
            ):
                proc = self._runner(
                    [cli_path] + args, env=env, capture_output=True, text=True,
                    encoding="utf-8", check=False, timeout=120,
                )
                if getattr(proc, "returncode", 1) != 0:
                    return {"ok": False, "step": args[0], "stderr": (getattr(proc, "stderr", "") or "")[:300]}
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:300]}

    def sync(self, *, source_dir: str | Path | None = None, auto_clean: bool = False) -> dict[str, Any]:
        """Run Channel B (local import) if ``source_dir`` given, else Channel A (``wqb_cli`` bridge)."""
        if source_dir is not None:
            imported = self.import_local_directory(Path(source_dir))
            clean_stats = self.auto_clean_community_corpus() if auto_clean else None
            return {
                "mode": "local_import",
                "source_dir": str(source_dir),
                "imported_items": imported,
                "auto_clean": clean_stats,
                "kb_stats": self.kb_store.get_stats(),
            }

        cli_path = self._which(self.wqb_cli_command)
        if not cli_path:
            guide = (
                f"External CLI '{self.wqb_cli_command}' (untuitivist/wqb_cli) was not found on PATH. "
                "Install it with `pip install wqb-cli` or `uv pip install git+https://github.com/untuitivist/wqb_cli.git`, "
                "or import exported forum/doc files directly via: "
                "`python -m wqb_harness.pipelines.harness_cli kb-sync --source-dir <local_dir>`."
            )
            logger.info("[KBSync] %s", guide)
            return {
                "mode": "wqb_cli",
                "wqb_cli_found": False,
                "imported_items": 0,
                "message": guide,
                "kb_stats": self.kb_store.get_stats(),
            }

        # Ensure wqb-cli is logged in using our configured credentials.
        cli_auth = self._ensure_cli_auth(cli_path)
        # Run wqb_cli incremental sync commands gracefully (wqb 0.6+ uses `sqlitecom sync --sqlite <path>`)
        self.external_sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        cmd_results: list[dict[str, Any]] = []
        proc_sync = self._runner(
            [cli_path, "sqlitecom", "sync", "--sqlite", str(self.external_sqlite_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if getattr(proc_sync, "returncode", 1) != 0:
            proc_sync = self._runner(
                [cli_path, "sqlitecom"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
        cmd_results.append({"subcmd": "sqlitecom sync", "returncode": getattr(proc_sync, "returncode", 1)})

        proc_hc = self._runner(
            [cli_path, "help-center", "articles"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        cmd_results.append({"subcmd": "help-center articles", "returncode": getattr(proc_hc, "returncode", 1)})

        imported = 0
        if self.external_sqlite_path.is_file():
            imported = self.import_sqlite_file(self.external_sqlite_path)
        clean_stats = self.auto_clean_community_corpus() if (auto_clean and imported > 0) else None

        return {
            "mode": "wqb_cli",
            "wqb_cli_found": True,
            "cli_auth": cli_auth,
            "commands": cmd_results,
            "imported_items": imported,
            "auto_clean": clean_stats,
            "kb_stats": self.kb_store.get_stats(),
        }

    def auto_clean_community_corpus(
        self,
        *,
        min_votes_without_code: int = 3,
        compile_memory_notes: bool = True,
    ) -> dict[str, int]:
        """Run deterministic HTML stripping, water-post pruning, & tag extraction on uncleaned items."""
        cleaned_cnt = 0
        dropped_water_cnt = 0
        memory_compiled_cnt = 0

        with self.kb_store._connect_fts() as conn:
            rows = conn.execute("SELECT * FROM community_items WHERE is_cleaned = 0").fetchall()

        for row in rows:
            d = dict(row)
            iid = str(d["item_id"])
            res = clean_forum_post_deterministic(
                title=str(d.get("title") or ""),
                body=str(d.get("qa_summary") or ""),
                vote_count=int(d.get("vote_count") or 0),
                min_votes_without_code=min_votes_without_code,
            )
            if not res.keep:
                with self.kb_store._connect_fts() as conn:
                    conn.execute("DELETE FROM community_items WHERE item_id = ?", (iid,))
                    conn.execute("DELETE FROM community_fts WHERE item_id = ?", (iid,))
                dropped_water_cnt += 1
                continue

            existing_syms = [s.strip().upper() for s in str(d.get("symptom_tags") or "").split(",") if s.strip()]
            merged_syms = list(dict.fromkeys(existing_syms + res.symptom_tags + res.concept_tags))
            existing_kws = [k.strip() for k in str(d.get("keywords") or "").split(",") if k.strip()]
            merged_kws = list(dict.fromkeys(existing_kws + res.keywords))
            existing_tpls = [t.strip() for t in str(d.get("code_templates") or "").split(";") if t.strip()]
            merged_tpls = list(dict.fromkeys(existing_tpls + res.code_templates))

            self.kb_store.upsert_community_item(
                item_id=iid,
                source_type=str(d.get("source_type") or "forum"),
                title=res.clean_title,
                symptom_tags=", ".join(merged_syms),
                keywords=", ".join(merged_kws),
                qa_summary=res.clean_body,
                code_templates=" ; ".join(merged_tpls),
                vote_count=int(d.get("vote_count") or 0),
                comment_count=int(d.get("comment_count") or 0),
                post_date=str(d.get("post_date") or ""),
                raw_url=str(d.get("raw_url") or ""),
                is_cleaned=1,
            )
            cleaned_cnt += 1

            if compile_memory_notes and (merged_tpls or int(d.get("vote_count") or 0) >= 5):
                self.kb_store.memory_graph.write_forum_insight_note(
                    item_id=iid,
                    title=res.clean_title,
                    symptom_tags=merged_syms,
                    qa_summary=res.clean_body[:2000],
                    code_templates=merged_tpls,
                    vote_count=int(d.get("vote_count") or 0),
                )
                memory_compiled_cnt += 1

        return {
            "cleaned_kept": cleaned_cnt,
            "dropped_water": dropped_water_cnt,
            "memory_notes_compiled": memory_compiled_cnt,
        }

    def import_local_directory(self, directory: Path) -> int:
        """Recursively import ``.sqlite`` / ``.db`` / ``.json`` / ``.md`` files into Layer 2 FTS5."""
        if not directory.exists():
            raise FileNotFoundError(f"KB import directory not found: {directory}")

        count = 0
        for path in sorted(directory.rglob("*")):
            if not path.is_file():
                continue
            suffix = path.suffix.lower()
            if suffix in {".sqlite", ".db"} and path.resolve() != self.kb_store.fts_index_path.resolve():
                count += self.import_sqlite_file(path)
            elif suffix == ".json":
                count += self.import_json_file(path)
            elif suffix == ".md":
                count += self.import_markdown_file(path)
        return count

    def import_json_file(self, path: Path) -> int:
        raw = json.loads(path.read_text(encoding="utf-8"))
        records = raw if isinstance(raw, list) else (raw.get("items") or raw.get("posts") or [raw])
        imported = 0
        for idx, rec in enumerate(records):
            if not isinstance(rec, dict):
                continue
            title = str(rec.get("title") or rec.get("subject") or path.stem).strip()
            body = str(rec.get("qa_summary") or rec.get("body") or rec.get("content") or rec.get("text") or "").strip()
            item_id = str(
                rec.get("item_id")
                or rec.get("id")
                or hashlib.md5(f"{path.name}:{idx}:{title}".encode("utf-8")).hexdigest()[:12]
            )
            symptoms = rec.get("symptom_tags", "")
            if isinstance(symptoms, list):
                symptoms = ", ".join(str(x) for x in symptoms)
            keywords = rec.get("keywords", "")
            if isinstance(keywords, list):
                keywords = ", ".join(str(x) for x in keywords)
            code_tpl = rec.get("code_templates", "")
            if isinstance(code_tpl, list):
                code_tpl = " ; ".join(str(x) for x in code_tpl)
            self.kb_store.upsert_community_item(
                item_id=item_id,
                source_type=str(rec.get("source_type") or "json_import"),
                title=title,
                symptom_tags=str(symptoms),
                keywords=str(keywords),
                qa_summary=body,
                code_templates=str(code_tpl),
                vote_count=int(rec.get("vote_count") or rec.get("votes") or 0),
                comment_count=int(rec.get("comment_count") or 0),
                post_date=str(rec.get("post_date") or rec.get("created_at") or ""),
                raw_url=str(rec.get("raw_url") or rec.get("url") or ""),
                is_cleaned=int(rec.get("is_cleaned") or (1 if symptoms and body else 0)),
            )
            imported += 1
        return imported

    def import_markdown_file(self, path: Path) -> int:
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            return 0
        first_line = content.splitlines()[0].lstrip("#").strip() or path.stem
        item_id = hashlib.md5(f"md:{path.name}:{first_line}".encode("utf-8")).hexdigest()[:12]
        self.kb_store.upsert_community_item(
            item_id=item_id,
            source_type="markdown_doc",
            title=first_line,
            qa_summary=content[:2000],
            post_date="",
            is_cleaned=0,
        )
        return 1

    def import_sqlite_file(self, path: Path) -> int:
        """Best-effort importer for ``wqb_cli`` or arbitrary forum SQLite databases."""
        imported = 0
        batch: list[tuple[Any, ...]] = []
        with sqlite3.connect(str(path)) as conn:
            conn.row_factory = sqlite3.Row
            tables = [
                r[0]
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            ]
            for tbl in tables:
                # forum_comments are not standalone docs: they share topic_id and would
                # overwrite the topic entry. Topic content + votes carry the signal.
                if tbl in {"forum_comments"} or tbl.endswith("_fts") or "_fts_" in tbl:
                    continue
                cols = {r[1].lower() for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
                if not (cols & {"title", "subject", "body", "content", "qa_summary", "post_content", "comment_content"}):
                    continue
                # wqb-cli community DB uses post_content/comment_content, comment_num/vote_num.
                for idx, row in enumerate(conn.execute(f"SELECT * FROM {tbl}").fetchall()):
                    d = {k.lower(): row[k] for k in row.keys()}
                    title = str(d.get("title") or d.get("subject") or f"{tbl}_{idx}").strip()
                    body = str(
                        d.get("qa_summary") or d.get("body") or d.get("content")
                        or d.get("post_content") or d.get("comment_content") or ""
                    ).strip()
                    iid = str(d.get("item_id") or d.get("id") or d.get("topic_id") or f"{tbl}_{idx}")
                    vote_count = int(
                        d.get("vote_count") or d.get("votes") or d.get("vote_num") or 0
                    )
                    comment_count = int(d.get("comment_count") or d.get("comment_num") or 0 or 0)
                    batch.append((
                        iid, f"sqlite:{tbl}", title,
                        str(d.get("symptom_tags") or ""), str(d.get("keywords") or ""),
                        body, str(d.get("code_templates") or ""),
                        vote_count, comment_count,
                        str(d.get("post_date") or d.get("created_at") or ""),
                        str(d.get("raw_url") or d.get("url") or ""),
                        int(d.get("is_cleaned") or 0),
                    ))
                    imported += 1
        # Batch write with a single connection (per-row connections are very slow).
        if batch:
            with self.kb_store._connect_fts() as dest:
                dest.executemany(
                    "INSERT INTO community_items (item_id, source_type, title, symptom_tags, keywords, "
                    "qa_summary, code_templates, vote_count, comment_count, post_date, raw_url, is_cleaned, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP) "
                    "ON CONFLICT(item_id) DO UPDATE SET title=excluded.title, qa_summary=excluded.qa_summary, "
                    "code_templates=excluded.code_templates, vote_count=excluded.vote_count, "
                    "comment_count=excluded.comment_count, updated_at=CURRENT_TIMESTAMP",
                    batch,
                )
        return imported

    # ------------------------------------------------------------------
    # Zero-Key Community Post Cleaning Bridge
    # ------------------------------------------------------------------

    def prepare_clean_task(self, exchange: TaskExchange, *, limit: int = 20) -> Path | None:
        raw_items = self.kb_store.fetch_uncleaned_community_items(limit=limit)
        if not raw_items:
            logger.info("[KBSync] No uncleaned community items remaining.")
            return None

        payload_items = [
            {
                "item_id": r["item_id"],
                "title": r["title"],
                "source_type": r["source_type"],
                "vote_count": r["vote_count"],
                "post_date": r["post_date"],
                "raw_text": r["qa_summary"],
            }
            for r in raw_items
        ]
        env = exchange.create_envelope(
            task_type="kb_forum_cleaning",
            context={"item_count": len(payload_items)},
            instructions=[
                "Distill each raw community post into structured symptom_tags, keywords, concise qa_summary, and FastExpr code_templates.",
                "Use standard WQB symptom codes (e.g., LOW_SUB_UNIVERSE_SHARPE, HIGH_TURNOVER, LOW_MARGIN, LOW_2Y_SHARPE, CONCENTRATED_WEIGHT, SELF_CORRELATION).",
                "Return strict JSON matching output_schema.",
            ],
            payload={"items": payload_items},
            response_model=CleanedCommunityBatchResponse,
        )
        return exchange.write_task(env)

    def ingest_clean_result(
        self,
        exchange: TaskExchange,
        result_path: Path,
        *,
        task_path: str | Path | None = None,
    ) -> dict[str, Any]:
        resolved_task = Path(task_path) if task_path else exchange.find_matching_task_path(result_path)
        parsed = exchange.load_and_validate_result(result_path, CleanedCommunityBatchResponse)

        updated = 0
        with self.kb_store._connect_fts() as conn:
            for item in parsed.items:
                existing = conn.execute(
                    "SELECT * FROM community_items WHERE item_id = ?", (item.item_id,)
                ).fetchone()
                if existing is None:
                    raise TaskResultValidationError(
                        f"Unknown item_id '{item.item_id}' in cleaned KB batch; must match exported items."
                    )
                ex = dict(existing)
                self.kb_store.upsert_community_item(
                    item_id=item.item_id,
                    source_type=ex["source_type"],
                    title=ex["title"],
                    symptom_tags=", ".join(s.upper() for s in item.symptom_tags),
                    keywords=", ".join(item.keywords),
                    qa_summary=item.qa_summary,
                    code_templates=" ; ".join(item.code_templates),
                    vote_count=int(ex["vote_count"]),
                    comment_count=int(ex["comment_count"]),
                    post_date=str(ex["post_date"]),
                    raw_url=str(ex["raw_url"]),
                    is_cleaned=1,
                )
                updated += 1

        exchange.archive_task_pair(resolved_task, result_path)
        return {"updated_items": updated, "kb_stats": self.kb_store.get_stats()}
