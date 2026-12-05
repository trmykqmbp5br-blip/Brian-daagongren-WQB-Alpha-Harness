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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, Field

from wqb_harness.core.config import PACKAGE_ROOT, load_settings
from wqb_harness.core.forum_cleaner import (
    clean_forum_post_deterministic, compute_content_fingerprint, truncate_at_structure_boundary,
)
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
        self.external_sqlite_path = PACKAGE_ROOT / str(kb_cfg.get("external_sqlite_path", "kb/external/community.db"))
        # v2 KB cleaning knobs (all from single source of truth settings.yaml)
        self.forum_note_max_chars = int(kb_cfg.get("forum_note_max_chars", 20000))
        self.markdown_import_max_chars = int(kb_cfg.get("markdown_import_max_chars", 20000))
        self.cleaner_min_votes_without_code = int(kb_cfg.get("cleaner_min_votes_without_code", 1))
        self.cleaner_min_body_chars = int(kb_cfg.get("cleaner_min_body_chars", 25))
        self.cleaner_long_post_keep_chars = int(kb_cfg.get("cleaner_long_post_keep_chars", 300))
        self.cleaner_max_dup_line_ratio = float(kb_cfg.get("cleaner_max_dup_line_ratio", 0.55))
        self.cleaner_dedup_enabled = bool(kb_cfg.get("cleaner_dedup_enabled", True))
        _log_cfg = str(kb_cfg.get("cleaner_exclusion_log", "kb/external/clean_excluded.jsonl"))
        _log_path = Path(_log_cfg)
        if _log_path.is_absolute():
            self.cleaner_exclusion_log = _log_path
        elif _log_cfg.replace("\\", "/").startswith("kb/external/"):
            self.cleaner_exclusion_log = self.kb_store.kb_dir / "external" / _log_path.name
        else:
            self.cleaner_exclusion_log = PACKAGE_ROOT / _log_path
        self.note_compile_min_votes = int(kb_cfg.get("note_compile_min_votes", 2))
        self.note_compile_min_body_chars = int(kb_cfg.get("note_compile_min_body_chars", 250))
        self.note_compile_long_post_chars = int(kb_cfg.get("note_compile_long_post_chars", 400))
        self.cleaner_max_code_templates = int(kb_cfg.get("cleaner_max_code_templates", 12))
        self.cleaner_max_keywords = int(kb_cfg.get("cleaner_max_keywords", 20))
        self._which = which_fn or self._resolve_cli_binary
        self._runner = runner or subprocess.run

    @staticmethod
    def _resolve_cli_binary(cmd: str) -> str | None:
        """Locate the EXTERNAL CLI, never this project's own console script.

        FIX: `wqb` is this package's own entry point (pyproject [project.scripts]).
        Resolving it here made KBSync invoke `wqb auth login`, i.e. itself, which
        hung forever. Any candidate that is our own launcher is rejected so the
        caller falls back to the documented "not found" guidance instead.
        """
        # Both this project (wqb-harness) and the external tool (wqb-cli) declare a
        # `wqb` console script, so whichever was installed last owns the shim. Never
        # trust the shim; resolve the external tool by its DISTRIBUTION instead.
        try:
            import importlib.metadata as _md

            for dist in _md.distributions():
                name = (dist.metadata["Name"] or "").lower()
                if name not in {"wqb-cli", "wqb_cli"}:
                    continue
                for ep in dist.entry_points:
                    if ep.group == "console_scripts":
                        # Run the external tool through THIS interpreter so the
                        # `wqb` shim collision cannot matter.
                        module = ep.value.split(":")[0].rsplit(".", 1)[0]
                        return [sys.executable, "-m", module]
        except Exception:
            pass

        # Fall back to a genuinely different binary named like the command.
        for cand in (shutil.which(cmd),):
            if cand and "wqb-cli" in Path(cand).name.lower():
                return cand
        return None

    def _ensure_cli_auth(self, cli_path: str) -> dict[str, Any]:
        """Best-effort login to wqb-cli using configured credentials (never written to repo)."""
        from wqb_harness.core.auth import load_credentials
        try:
            email, password = load_credentials(self.cfg)
            env = {**os.environ, "WQB_EMAIL": email, "WQB_PASSWORD": password}
            for args in (
                ["config", "set", "auth.email", email],
                ["config", "set-secret", "auth.password", password],
                ["auth", "login"],
            ):
                base = cli_path if isinstance(cli_path, list) else [cli_path]
                proc = self._runner(base + args, env=env, capture_output=True, text=True,
                                    encoding="utf-8", check=False, timeout=120)
                if getattr(proc, "returncode", 1) != 0:
                    return {"ok": False, "step": args[0], "stderr": (getattr(proc, "stderr", "") or "")[:300]}
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:300]}

    def _append_exclusion(self, item_id: str, title: str, vote_count: int, body_len: int, drop_reason: str) -> None:
        """DataTrove-style non-destructive exclusion audit log."""
        try:
            self.cleaner_exclusion_log.parent.mkdir(parents=True, exist_ok=True)
            rec = {"item_id": item_id, "title": title[:200], "vote_count": int(vote_count),
                   "body_len": int(body_len), "drop_reason": drop_reason,
                   "ts": datetime.now(timezone.utc).isoformat()}
            with self.cleaner_exclusion_log.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception as exc:  # never fail the whole clean because of logging
            logger.warning("[KBSync] exclusion log write failed: %s", exc)

    def sync(self, *, source_dir: str | Path | None = None, auto_clean: bool = False,
             force_reclean: bool = False, reset_cleaned: bool = False) -> dict[str, Any]:
        """Run Channel B (local import) if ``source_dir`` given, else Channel A (``wqb_cli`` bridge)."""
        if source_dir is not None:
            imported = self.import_local_directory(Path(source_dir), reset_cleaned=reset_cleaned)
            clean_stats = None
            if auto_clean or force_reclean:
                clean_stats = self.auto_clean_community_corpus(force_reclean=force_reclean)
            return {
                "mode": "local_import", "source_dir": str(source_dir), "imported_items": imported,
                "auto_clean": clean_stats, "kb_stats": self.kb_store.get_stats(),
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
            return {"mode": "wqb_cli", "wqb_cli_found": False, "imported_items": 0,
                    "message": guide, "kb_stats": self.kb_store.get_stats()}

        # cli_path may be a bare path or an argv list (external tool resolved by dist).
        _base = cli_path if isinstance(cli_path, list) else [cli_path]
        cli_auth = self._ensure_cli_auth(cli_path)
        self.external_sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        cmd_results: list[dict[str, Any]] = []
        # Timeout guard: the external CLI can hang on auth/network, which would
        # block the daemon round forever. Treat a timeout as a failed attempt.
        _cli_timeout = float((self.cfg.get("knowledge_base") or {}).get("sync_cli_timeout_s", 600))
        try:
            proc_sync = self._runner(
                _base + ["sqlitecom", "sync", "--sqlite", str(self.external_sqlite_path)],
                capture_output=True, text=True, encoding="utf-8", check=False,
                timeout=_cli_timeout,
            )
        except TypeError:
            # A test-supplied runner may not accept timeout=.
            proc_sync = self._runner(
                _base + ["sqlitecom", "sync", "--sqlite", str(self.external_sqlite_path)],
                capture_output=True, text=True, encoding="utf-8", check=False,
            )
        except Exception as exc:
            logger.warning("[KBSync] wqb_cli sqlitecom sync failed: %s", exc)
            proc_sync = subprocess.CompletedProcess(args=[], returncode=1)
        if getattr(proc_sync, "returncode", 1) != 0:
            proc_sync = self._runner(_base + ["sqlitecom"], capture_output=True, text=True,
                                     encoding="utf-8", check=False)
        cmd_results.append({"subcmd": "sqlitecom sync", "returncode": getattr(proc_sync, "returncode", 1)})
        try:
            proc_hc = self._runner(
                _base + ["help-center", "articles"], capture_output=True, text=True,
                encoding="utf-8", check=False, timeout=_cli_timeout,
            )
        except TypeError:
            proc_hc = self._runner(
                _base + ["help-center", "articles"], capture_output=True, text=True,
                encoding="utf-8", check=False,
            )
        except Exception as exc:
            logger.warning("[KBSync] wqb_cli help-center failed: %s", exc)
            proc_hc = subprocess.CompletedProcess(args=[], returncode=1)
        cmd_results.append({"subcmd": "help-center articles", "returncode": getattr(proc_hc, "returncode", 1)})

        imported = 0
        reset = reset_cleaned or force_reclean
        if self.external_sqlite_path.is_file():
            imported = self.import_sqlite_file(self.external_sqlite_path, reset_cleaned=reset)
        clean_stats = None
        if auto_clean or force_reclean:
            clean_stats = self.auto_clean_community_corpus(force_reclean=force_reclean)
        return {
            "mode": "wqb_cli", "wqb_cli_found": True, "cli_auth": cli_auth, "commands": cmd_results,
            "imported_items": imported, "auto_clean": clean_stats, "kb_stats": self.kb_store.get_stats(),
        }

    def auto_clean_community_corpus(
        self,
        *,
        min_votes_without_code: int | None = None,
        compile_memory_notes: bool = True,
        force_reclean: bool = False,
    ) -> dict[str, int]:
        """Run deterministic HTML stripping, water-post pruning, & tag extraction."""
        if min_votes_without_code is None:
            min_votes_without_code = self.cleaner_min_votes_without_code
        cleaned_cnt = 0
        dropped_water_cnt = 0
        dropped_duplicate_cnt = 0
        memory_compiled_cnt = 0
        removed_note_paths: set[Path] = set()

        with self.kb_store._connect_fts() as conn:
            if force_reclean:
                rows = conn.execute("SELECT * FROM community_items WHERE is_cleaned IN (0, 1, -1)").fetchall()
            else:
                rows = conn.execute("SELECT * FROM community_items WHERE is_cleaned = 0").fetchall()
        kept_fingerprints: set[str] = set()
        seen_item_ids: set[str] = set()
        if not force_reclean:
            # Incremental mode: rows only contains is_cleaned=0, so preload fingerprints
            # of historically kept posts from a separate query to dedup new items against them.
            with self.kb_store._connect_fts() as conn:
                hist_rows = conn.execute(
                    "SELECT item_id, qa_summary FROM community_items WHERE is_cleaned = 1"
                ).fetchall()
            for hr in hist_rows:
                hd = dict(hr)
                fp = compute_content_fingerprint(str(hd.get("qa_summary") or ""))
                if fp and fp not in kept_fingerprints:
                    kept_fingerprints.add(fp)
                    seen_item_ids.add(str(hd.get("item_id") or ""))
        # force_reclean=True: kept_fingerprints stays empty here; the main loop
        # populates it item-by-item (first occurrence wins).

        from wqb_harness.core.memory_graph import _slugify
        for row in rows:
            d = dict(row)
            iid = str(d["item_id"])
            # 补充施工 §3: curated comments from the full forum SQLite are now
            # actually consumed by forum_cleaner (water filter + [精选评论]).
            _comments = self.kb_store.get_community_comments(iid)
            res = clean_forum_post_deterministic(
                title=str(d.get("title") or ""),
                body=str(d.get("qa_summary") or ""),
                comments=_comments,
                vote_count=int(d.get("vote_count") or 0),
                min_votes_without_code=int(min_votes_without_code),
                min_body_chars=self.cleaner_min_body_chars,
                long_post_keep_chars=self.cleaner_long_post_keep_chars,
                max_dup_line_ratio=self.cleaner_max_dup_line_ratio,
                max_code_templates=self.cleaner_max_code_templates,
                max_keywords=self.cleaner_max_keywords,
            )
            drop_reason = res.drop_reason
            dup_hit = False
            if res.keep and self.cleaner_dedup_enabled and res.content_fingerprint:
                if res.content_fingerprint in kept_fingerprints and iid not in seen_item_ids:
                    drop_reason = "duplicate_content"
                    dup_hit = True
                else:
                    kept_fingerprints.add(res.content_fingerprint)
                    seen_item_ids.add(iid)

            if not res.keep or dup_hit:
                with self.kb_store._connect_fts() as conn:
                    conn.execute("DELETE FROM community_fts WHERE item_id = ?", (iid,))
                    conn.execute("UPDATE community_items SET is_cleaned = -1, updated_at = CURRENT_TIMESTAMP WHERE item_id = ?", (iid,))
                self._append_exclusion(iid, res.clean_title or str(d.get("title") or ""),
                                       int(d.get("vote_count") or 0), len(res.clean_body), drop_reason)
                if dup_hit:
                    dropped_duplicate_cnt += 1
                else:
                    dropped_water_cnt += 1
                _drop_title = res.clean_title or str(d.get("title") or "")
                removed_note_paths.add(
                    self.kb_store.memory_graph.forum_insights_dir /
                    (_slugify(f"forum_{iid}_{_drop_title[:32]}") + ".md")
                )
                continue

            existing_syms = [s.strip().upper() for s in str(d.get("symptom_tags") or "").split(",") if s.strip()]
            merged_syms = list(dict.fromkeys(existing_syms + res.symptom_tags + res.concept_tags))
            existing_kws = [k.strip() for k in str(d.get("keywords") or "").split(",") if k.strip()]
            merged_kws = list(dict.fromkeys(existing_kws + res.keywords))
            existing_tpls = [t.strip() for t in str(d.get("code_templates") or "").split(";") if t.strip()]
            merged_tpls = list(dict.fromkeys(existing_tpls + res.code_templates))

            self.kb_store.upsert_community_item(
                item_id=iid, source_type=str(d.get("source_type") or "forum"), title=res.clean_title,
                symptom_tags=", ".join(merged_syms), keywords=", ".join(merged_kws),
                qa_summary=res.clean_body, code_templates=" ; ".join(merged_tpls),
                vote_count=int(d.get("vote_count") or 0), comment_count=int(d.get("comment_count") or 0),
                post_date=str(d.get("post_date") or ""), raw_url=str(d.get("raw_url") or ""), is_cleaned=1,
            )
            cleaned_cnt += 1

            should_compile = compile_memory_notes and (
                bool(merged_tpls)
                or int(d.get("vote_count") or 0) >= self.note_compile_min_votes
                or (bool(merged_syms) and len(res.clean_body) >= self.note_compile_min_body_chars)
                or len(res.clean_body) >= self.note_compile_long_post_chars
            )
            if should_compile:
                note_body = truncate_at_structure_boundary(res.clean_body, self.forum_note_max_chars)
                self.kb_store.memory_graph.write_forum_insight_note(
                    item_id=iid, title=res.clean_title, symptom_tags=merged_syms,
                    qa_summary=note_body, code_templates=merged_tpls,
                    vote_count=int(d.get("vote_count") or 0),
                )
                memory_compiled_cnt += 1

        # Clean up notes whose posts are no longer kept (force_reclean only).
        if force_reclean:
            for note_path in removed_note_paths:
                if note_path.is_file():
                    note_path.unlink()

        return {
            "cleaned_kept": cleaned_cnt, "dropped_water": dropped_water_cnt,
            "dropped_duplicate": dropped_duplicate_cnt, "memory_notes_compiled": memory_compiled_cnt,
        }

    def import_local_directory(self, directory: Path, *, reset_cleaned: bool = False) -> int:
        """Recursively import ``.sqlite`` / ``.db`` / ``.json`` / ``.md`` files into Layer 2 FTS5."""
        if not directory.exists():
            raise FileNotFoundError(f"KB import directory not found: {directory}")
        count = 0
        for path in sorted(directory.rglob("*")):
            if not path.is_file():
                continue
            suffix = path.suffix.lower()
            if suffix in {".sqlite", ".db"} and path.resolve() != self.kb_store.fts_index_path.resolve():
                count += self.import_sqlite_file(path, reset_cleaned=reset_cleaned)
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
            item_id = str(rec.get("item_id") or rec.get("id") or hashlib.md5(f"{path.name}:{idx}:{title}".encode("utf-8")).hexdigest()[:12])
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
                item_id=item_id, source_type=str(rec.get("source_type") or "json_import"), title=title,
                symptom_tags=str(symptoms), keywords=str(keywords), qa_summary=body, code_templates=str(code_tpl),
                vote_count=int(rec.get("vote_count") or rec.get("votes") or 0),
                comment_count=int(rec.get("comment_count") or 0),
                post_date=str(rec.get("post_date") or rec.get("created_at") or ""),
                raw_url=str(rec.get("raw_url") or rec.get("url") or ""),
                is_cleaned=int(rec.get("is_cleaned") or (1 if symptoms and body else 0)),
            )
            imported += 1
        return imported

    _FM_RE = None

    @staticmethod
    def _split_frontmatter(content: str) -> tuple[dict[str, Any], str]:
        """Parse a leading YAML-ish frontmatter block (key: value, one per line).

        Google-Docs / forum exports carry title, item_id, votes and tags there.
        Without this the importer used the literal first line ("---") as the
        title, so every export collapsed onto the same name and real ids were lost.
        """
        if not content.startswith("---"):
            return {}, content
        lines = content.splitlines()
        end = None
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                end = i
                break
        if end is None:
            return {}, content
        meta: dict[str, Any] = {}
        for raw in lines[1:end]:
            if ":" not in raw:
                continue
            key, _, val = raw.partition(":")
            meta[key.strip().lower()] = val.strip().strip('"').strip("'")
        return meta, "\n".join(lines[end + 1:]).strip()

    def import_markdown_file(self, path: Path) -> int:
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            return 0
        meta, body = self._split_frontmatter(content)
        if meta:
            # Frontmatter export: keep the REAL item_id / votes / tags so the
            # Layer 2 row stays traceable back to the platform post.
            raw_id = str(meta.get("item_id") or "").strip()
            item_id = raw_id or hashlib.md5(
                f"md:{path.name}".encode("utf-8")).hexdigest()[:12]
            title = (meta.get("title") or path.stem).strip()
            try:
                votes = int(float(meta.get("votes") or 0))
            except (TypeError, ValueError):
                votes = 0
            tags = str(meta.get("tags") or "").strip("[]")
            self.kb_store.upsert_community_item(
                item_id=item_id, source_type="forum", title=title,
                symptom_tags=tags, keywords=tags,
                qa_summary=truncate_at_structure_boundary(
                    body, self.markdown_import_max_chars),
                vote_count=votes, post_date="", is_cleaned=0,
            )
            return 1
        first_line = content.splitlines()[0].lstrip("#").strip() or path.stem
        item_id = hashlib.md5(f"md:{path.name}:{first_line}".encode("utf-8")).hexdigest()[:12]
        self.kb_store.upsert_community_item(
            item_id=item_id, source_type="markdown_doc", title=first_line,
            qa_summary=truncate_at_structure_boundary(content, self.markdown_import_max_chars),
            post_date="", is_cleaned=0,
        )
        return 1

    def import_sqlite_file(self, path: Path, *, reset_cleaned: bool = False) -> int:
        """Best-effort importer for ``wqb_cli`` or arbitrary forum SQLite databases."""
        imported = 0
        batch: list[tuple[Any, ...]] = []
        with sqlite3.connect(str(path)) as conn:
            conn.row_factory = sqlite3.Row
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            # 补充施工 §3: aggregate forum_comments by post_id so the deterministic
            # cleaner can apply is_water_comment() + [精选评论] stitching.
            comments_by_post: dict[str, list[str]] = {}
            if "forum_comments" in tables:
                _ccols = {r[1].lower() for r in conn.execute("PRAGMA table_info(forum_comments)").fetchall()}
                _post_col = next((c for c in ("post_id", "topic_id", "item_id", "parent_id") if c in _ccols), None)
                _body_col = next((c for c in ("body", "content", "comment_content", "text") if c in _ccols), None)
                if _post_col and _body_col:
                    for crow in conn.execute(f"SELECT * FROM forum_comments").fetchall():
                        cd = {k.lower(): crow[k] for k in crow.keys()}
                        pid = str(cd.get(_post_col) or "")
                        body = str(cd.get(_body_col) or "").strip()
                        if pid and body:
                            comments_by_post.setdefault(pid, []).append(body)

            for tbl in tables:
                if tbl in {"forum_comments"} or tbl.endswith("_fts") or "_fts_" in tbl:
                    continue
                cols = {r[1].lower() for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
                if not (cols & {"title", "subject", "body", "content", "qa_summary", "post_content", "comment_content"}):
                    continue
                for idx, row in enumerate(conn.execute(f"SELECT * FROM {tbl}").fetchall()):
                    d = {k.lower(): row[k] for k in row.keys()}
                    title = str(d.get("title") or d.get("subject") or f"{tbl}_{idx}").strip()
                    body = str(d.get("qa_summary") or d.get("body") or d.get("content")
                              or d.get("post_content") or d.get("comment_content") or "").strip()
                    iid = str(d.get("item_id") or d.get("id") or d.get("topic_id") or f"{tbl}_{idx}")
                    if comments_by_post:
                        self.kb_store.upsert_community_comments(iid, comments_by_post.get(iid, []))
                    vote_count = int(d.get("vote_count") or d.get("votes") or d.get("vote_num") or 0)
                    comment_count = int(d.get("comment_count") or d.get("comment_num") or 0 or 0)
                    batch.append((
                        iid, f"sqlite:{tbl}", title, str(d.get("symptom_tags") or ""),
                        str(d.get("keywords") or ""), body, str(d.get("code_templates") or ""),
                        vote_count, comment_count, str(d.get("post_date") or d.get("created_at") or ""),
                        str(d.get("raw_url") or d.get("url") or ""), int(d.get("is_cleaned") or 0),
                    ))
                    imported += 1
        if batch:
            with self.kb_store._connect_fts() as dest:
                sql = ("INSERT INTO community_items (item_id, source_type, title, symptom_tags, keywords, "
                       "qa_summary, code_templates, vote_count, comment_count, post_date, raw_url, is_cleaned, updated_at) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP) "
                       "ON CONFLICT(item_id) DO UPDATE SET title=excluded.title, qa_summary=excluded.qa_summary, "
                       "code_templates=excluded.code_templates, vote_count=excluded.vote_count, "
                       "comment_count=excluded.comment_count, updated_at=CURRENT_TIMESTAMP")
                if reset_cleaned:
                    sql = sql + ", is_cleaned=0"
                dest.executemany(sql, batch)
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
            {"item_id": r["item_id"], "title": r["title"], "source_type": r["source_type"],
             "vote_count": r["vote_count"], "post_date": r["post_date"], "raw_text": r["qa_summary"]}
            for r in raw_items
        ]
        env = exchange.create_envelope(
            task_type="kb_forum_cleaning", context={"item_count": len(payload_items)},
            instructions=[
                "Distill each raw community post into structured symptom_tags, keywords, concise qa_summary, and FastExpr code_templates.",
                "Use standard WQB symptom codes (e.g., LOW_SUB_UNIVERSE_SHARPE, HIGH_TURNOVER, LOW_MARGIN).",
                "Return strict JSON matching output_schema.",
            ], payload={"items": payload_items}, response_model=CleanedCommunityBatchResponse,
        )
        return exchange.write_task(env)

    def ingest_clean_result(
        self, exchange: TaskExchange, result_path: Path, *, task_path: str | Path | None = None,
    ) -> dict[str, Any]:
        resolved_task = Path(task_path) if task_path else exchange.find_matching_task_path(result_path)
        parsed = exchange.load_and_validate_result(result_path, CleanedCommunityBatchResponse)
        updated = 0
        with self.kb_store._connect_fts() as conn:
            for item in parsed.items:
                existing = conn.execute("SELECT * FROM community_items WHERE item_id = ?", (item.item_id,)).fetchone()
                if existing is None:
                    raise TaskResultValidationError(f"Unknown item_id '{item.item_id}' in cleaned KB batch; must match exported items.")
                ex = dict(existing)
                self.kb_store.upsert_community_item(
                    item_id=item.item_id, source_type=ex["source_type"], title=ex["title"],
                    symptom_tags=", ".join(s.upper() for s in item.symptom_tags),
                    keywords=", ".join(item.keywords), qa_summary=item.qa_summary,
                    code_templates=" ; ".join(item.code_templates), vote_count=int(ex["vote_count"]),
                    comment_count=int(ex["comment_count"]), post_date=str(ex["post_date"]),
                    raw_url=str(ex["raw_url"]), is_cleaned=1,
                )
                updated += 1
        exchange.archive_task_pair(resolved_task, result_path)
        return {"updated_items": updated, "kb_stats": self.kb_store.get_stats()}
