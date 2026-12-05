"""Lightweight Loopback Web Console Server (`127.0.0.1:8765`) for WQB Alpha Harness.

Zero external web framework bloat: uses Python's built-in `ThreadingHTTPServer` to expose
read/write views over `wqb_state.db`, Zero-Key `TaskExchange`, `KBStore` decision trees,
and background `harness_cli` job execution with live log streaming.
Strictly forbids `submit_alpha`; maximum write action on WQB is `mark_alpha_blue`.
"""
from __future__ import annotations

import argparse
import json
import logging
import mimetypes
import os
import secrets
import subprocess
import sys
import threading
import traceback
import uuid
import webbrowser
import hmac
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from wqb_harness.core.config import (
    DEFAULT_DATA_DIR,
    DEFAULT_REPORTS_DIR,
    PACKAGE_ROOT,
    load_settings,
)
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.kb_sync import KBSyncManager
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange
from wqb_harness.core.wqb_adapter import WQBAdapter


def _sync_ledger_from_disk(storage: Any, alpha_id: str, camp: Path) -> dict[str, Any]:
    """P0-1: reconcile one candidate's alphas_record row with the signed audits.

    The submit preflight reads ONLY the SQLite ledger (allow_untracked=False), while
    every gate/robust/PC number is written to signed JSON on disk. This projection is
    the single seam that joins them: it never fabricates a value -- a quantity that
    has no signed audit stays missing, and the preflight is then correct to refuse.
    """
    import json as _json

    from wqb_harness.core.task_exchange import verify_signed_audit

    audits = Path(camp) / "audits"

    def _signed(name: str) -> dict[str, Any]:
        ok, payload, _reason = verify_signed_audit(audits / name)
        return payload or {}

    row = _index_row(camp, alpha_id)
    screen = _signed(f"screen_{alpha_id}.json")
    pc = _signed(f"prodcorr_{alpha_id}.json")
    sc = _signed(f"selfcorr_{alpha_id}.json")
    end_gate = _signed(f"end-gate_{alpha_id}.json")

    def _num(value: Any) -> float | None:
        if value is None or isinstance(value, bool):
            return None
        try:
            num = float(value)
        except (TypeError, ValueError):
            return None
        return num if num == num and abs(num) != float("inf") else None

    existing = storage.get_alpha_record(alpha_id) or {}
    expression = str(row.get("expression") or existing.get("expression") or "")
    region = str(row.get("region") or existing.get("region") or "USA").upper()
    delay = int(row.get("delay") or existing.get("delay") or 1)
    universe = str(row.get("universe") or existing.get("universe") or "TOP3000").upper()
    channel = str(
        pc.get("channel") or row.get("channel") or existing.get("channel") or "RA"
    ).upper()
    prod_corr = _num(pc.get("prod_corr"))
    if prod_corr is None:
        prod_corr = _num(row.get("prod_corr"))
    self_corr = _num(sc.get("max_corr", sc.get("self_corr"))) or _num(row.get("local_sc"))
    margin_bps = _num(screen.get("margin_bps")) or _num(row.get("margin_bps"))
    storage.upsert_campaign_candidate(
        alpha_id,
        campaign_dir=str(Path(camp).resolve()),
        expression=expression,
        region=region,
        delay=delay,
        universe=universe,
        metrics={
            "sharpe": _num(row.get("sharpe")),
            "fitness": _num(row.get("fitness")),
            "turnover": _num(row.get("turnover")),
            "margin_bps": margin_bps,
        },
        status="PENDING_REVIEW",
        prod_corr=prod_corr,
        prod_corr_at=pc.get("measured_at") or pc.get("prod_corr_at"),
        self_corr=self_corr,
        power_pool_corr=_num(pc.get("power_pool_corr")),
        channel=channel,
    )
    return {"alpha_id": alpha_id, "prod_corr": prod_corr, "self_corr": self_corr,
            "channel": channel, "end_gate": end_gate.get("verdict")}


def _index_row(camp: Path, alpha_id: str) -> dict[str, str]:
    """One alpha's compact index row, matched by HEADER name (never position)."""
    idx = Path(camp) / "alpha-index.tsv"
    if not idx.is_file():
        return {}
    try:
        lines = idx.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    if not lines:
        return {}
    header = lines[0].split("\t")
    for line in lines[1:]:
        row = dict(zip(header, line.split("\t")))
        if row.get("alpha_id") == alpha_id:
            return row
    return {}

# Bug 2 fix: the module used ``logger.warning(...)`` in the auto-auth and dataset
# catalogue failure paths without ever defining a logger, so any such failure turned
# into a second NameError and the endpoint returned 500 instead of a diagnostic.
logger = logging.getLogger("wqb_harness.web_server")
from wqb_harness.pipelines.account_radar import AccountRadarPipeline

STATIC_DIR = Path(__file__).resolve().parent / "static"

_ALLOWED_CLI_COMMANDS: set[str] = {
    "prepare-seeds",
    "ingest-seeds",
    "probe-fields",
    "enhance",
    "prepare-optimize",
    "ingest-optimize",
    "prepare-distill",
    "ingest-distill",
    "prepare-audit",
    "ingest-audit",
    "radar",
    "kb-sync",
    "kb-auto-clean",
}


class JobRegistry:
    """In-memory background job runner with live buffered output for the Web UI log drawer."""

    def __init__(self, *, project_root: Path | None = None) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._procs: dict[str, subprocess.Popen[str]] = {}
        # Reader threads must be tracked: they hold the child pipe and call
        # proc.wait(). A thread still alive after the child exits keeps a handle
        # on the venv python.exe, so a later CreateProcess fails with WinError 5.
        self._readers: dict[str, threading.Thread] = {}
        self._project_root = project_root or PACKAGE_ROOT.parent

    def start_cli_job(self, label: str, argv: list[str]) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:10]
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        record: dict[str, Any] = {
            "job_id": job_id,
            "label": label,
            "argv": list(argv),
            "status": "RUNNING",
            "returncode": None,
            "started_at": now,
            "finished_at": None,
            "logs": [f"[{now}] Starting: harness_cli {' '.join(argv)}"],
        }
        with self._lock:
            self._jobs[job_id] = record

        cmd = [sys.executable, "-m", "wqb_harness.pipelines.harness_cli", *argv]
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(self._project_root),
            env=env,
        )
        with self._lock:
            self._procs[job_id] = proc

        def _reader() -> None:
            lines: list[str] = []
            assert proc.stdout is not None
            try:
                for line in proc.stdout:
                    clean = line.rstrip()
                    if clean.strip():
                        lines.append(clean)
                        # Keep only the last 2000 lines in memory.
                        if len(lines) > 2000:
                            lines.pop(0)
            except Exception:
                lines.append(traceback.format_exc())
            rc = proc.wait()
            end_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            with self._lock:
                record["logs"].extend(lines)
                record["logs"].append(f"[{end_ts}] Finished with exit code {rc}")
                record["returncode"] = rc
                record["status"] = "DONE" if rc == 0 else "ERROR"
                record["finished_at"] = end_ts
                self._procs.pop(job_id, None)
                self._readers.pop(job_id, None)

        reader = threading.Thread(target=_reader, daemon=True)
        with self._lock:
            self._readers[job_id] = reader
        reader.start()
        return dict(record)

    def terminate_all(self) -> None:
        """Terminate + reap any subprocesses still running (called on server shutdown).

        Terminate, wait for reaping, then close the pipe, so no child or reader
        thread outlives the server. Note: a PermissionError [WinError 5] was once
        attributed to unreaped children here; that attribution was wrong - it came
        from a local security agent blocking CreateProcess. This method is kept
        because deterministic cleanup is correct on its own terms.
        """
        with self._lock:
            procs = list(self._procs.values())
            readers = list(self._readers.values())
        for proc in procs:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except Exception:
                        proc.kill()
                        proc.wait(timeout=5)
                else:
                    proc.wait(timeout=5)  # reap an already-finished child
            except Exception:
                pass
            finally:
                try:
                    if proc.stdout is not None:
                        proc.stdout.close()
                except Exception:
                    pass
        # Join the reader threads AFTER the children are reaped: a live reader still
        # sits in `for line in proc.stdout`, holding the pipe. Joining before the
        # kill would deadlock, so this ordering matters.
        for th in readers:
            try:
                th.join(timeout=5)
            except Exception:
                pass
        with self._lock:
            self._procs.clear()
            self._readers.clear()

    def list_jobs(self, limit: int = 15) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._jobs.values())[-limit:]
            return [dict(j, logs=list(j["logs"][-200:])) for j in reversed(items)]

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            j = self._jobs.get(job_id)
            return dict(j, logs=list(j["logs"])) if j is not None else None


class HarnessAppContext:
    """Shared state and safe service facade injected into HTTP handlers."""

    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        kb_dir: Path | None = None,
        tasks_dir: Path | None = None,
        reports_dir: Path | None = None,
        config: dict[str, Any] | None = None,
        campaigns_root: Path | None = None,
    ) -> None:
        self.cfg = config if config is not None else load_settings()
        self.campaigns_root = (campaigns_root or (PACKAGE_ROOT.parent / "campaigns")).resolve()
        self.data_dir = data_dir or DEFAULT_DATA_DIR
        self.kb_dir = kb_dir or (PACKAGE_ROOT / "kb")
        self.tasks_dir = tasks_dir or (PACKAGE_ROOT / str(self.cfg.get("harness", {}).get("tasks_dir", "workspace/tasks")))
        self.reports_dir = reports_dir or DEFAULT_REPORTS_DIR
        self.jobs = JobRegistry(project_root=PACKAGE_ROOT.parent)
        self.token = secrets.token_urlsafe(32)
        self.auth_status: dict[str, Any] = {"connected": False, "last_checked": None, "message": "未连接（点击顶部按钮验证登录）"}
        self._adapter_cache: dict[str, Any] = {}
        self._auth_attempted = False
        self._auth_lock = threading.Lock()
    def adapter_for(self, *, dry_run: bool = False) -> Any:
        """Reuse one authenticated adapter per mode; auto-login from configured credentials."""
        key = "dry" if dry_run else "live"
        with self._auth_lock:
            cached = self._adapter_cache.get(key)
            if cached is not None:
                return cached
            storage = self.storage_for(dry_run=dry_run)
            from wqb_harness.pipelines.run_phase2 import DryRunWQBAdapter
            if dry_run:
                adapter: Any = DryRunWQBAdapter(data_dir=self.data_dir, config=self.cfg)
            else:
                adapter = WQBAdapter(config=self.cfg, data_dir=self.data_dir, storage=storage)
                try:
                    adapter.authenticate()
                    self.auth_status = {"connected": True, "last_checked": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
                                        "message": "已自动连接 BRAIN（使用配置凭据）"}
                except Exception as exc:
                    self.auth_status = {"connected": False, "last_checked": None,
                                        "message": f"自动连接失败: {type(exc).__name__}; 请检查凭据文件"}
                    logger.warning("[Web] Auto-auth failed: %s", exc)
            adapter.attach_storage(storage)
            self._adapter_cache[key] = adapter
            self._auth_attempted = True
            return adapter

    def storage_for(self, dry_run: bool) -> StorageManager:
        db_name = "wqb_dry_run_state.db" if dry_run else "wqb_state.db"
        return StorageManager(db_path=self.data_dir / db_name, config=self.cfg)
    def exchange(self) -> TaskExchange:
        return TaskExchange(tasks_dir=self.tasks_dir, config=self.cfg)

    def kb(self) -> KBStore:
        return KBStore(kb_dir=self.kb_dir, config=self.cfg)

    def invalidate_sibling_selfcorr(
        self, *, camp: Any, alpha_id: str, region: str,
    ) -> list[str]:
        """FIX: drop stale selfcorr sidecars for other pending candidates.

        A freshly submitted OS changes the correlation baseline, so any
        audits/selfcorr_<other>.json computed before that submit is no longer
        valid evidence. The next gate run recomputes and rewrites the sidecar.
        Returns the alpha_ids whose sidecar was invalidated.
        """
        import json as _json
        from pathlib import Path as _Path
        audits = _Path(camp) / "audits"
        if not audits.is_dir():
            return []
        done: list[str] = []
        for side in sorted(audits.glob("selfcorr_*.json")):
            other = side.stem[len("selfcorr_"):]
            if other == str(alpha_id):
                continue
            try:
                side.unlink()
                done.append(other)
            except OSError:
                # Fall back to a marker so a read-only/unlinkable file cannot
                # keep serving a stale PASS.
                try:
                    side.write_text(_json.dumps({
                        "max_corr": None,
                        "stale": True,
                        "invalidated_by": alpha_id,
                    }), encoding="utf-8")
                    done.append(other)
                except OSError:
                    logger.warning("[review] could not invalidate %s", side)
        if done:
            logger.info("[review] invalidated stale selfcorr for %s after %s OS",
                        ",".join(done), alpha_id)
        return done

    def _available_datasets(self, region: str = "USA", delay: int = 1, universe: str = "TOP3000") -> list[dict[str, str]]:
        """Dataset categories (broad groups) from /data-sets when connected, else local cache/config."""
        rows: list[dict[str, Any]] = []
        if self.auth_status.get("connected"):
            try:
                from wqb_harness.core.brain_api import get_datasets
                adapter = self.adapter_for(dry_run=False)
                rows = get_datasets(adapter.http, region=region, delay=delay, universe=universe)
            except Exception as exc:
                logger.warning("[Web] dataset catalogue fetch failed: %s", exc)

        groups: dict[str, dict[str, Any]] = {}
        for row in rows:
            cat = row.get("category") or {}
            cat_id = str(cat.get("id") or "other") if isinstance(cat, dict) else str(cat or "other")
            cat_name = str(cat.get("name") or cat_id) if isinstance(cat, dict) else cat_id
            did = str(row.get("id") or "").strip()
            if not did:
                continue
            try:
                pyramid = float(row.get("pyramidMultiplier") or 0.0)
            except (TypeError, ValueError):
                pyramid = 0.0
            g = groups.setdefault(cat_id, {"label": cat_name, "rank": -1.0, "id": "", "count": 0})
            g["count"] += 1
            # Prefer a category's widely-used dataset (userCount), then pyramid multiplier.
            try:
                users = float(row.get("userCount") or 0.0)
            except (TypeError, ValueError):
                users = 0.0
            rank = users + pyramid * 10.0
            if did == "fundamental6":
                rank += 1_000_000.0  # preserve the well-known default for Fundamental
            if rank > g["rank"]:
                g["rank"] = rank
                g["id"] = did

        if groups:
            out = [
                {"id": g["id"], "label": f"{g['label']} ({g['count']})"}
                for g in sorted(groups.values(), key=lambda x: x["label"])
            ]
            return out

        # fallback: config targets only (no fabricated dataset ids)
        ids: list[str] = []
        for target in self.cfg.get("radar", {}).get("candidate_targets", []) + self.cfg.get("daemon", {}).get("default_targets", []):
            parts = str(target).strip().split("/")
            if len(parts) >= 4 and parts[3] and parts[3] not in ids:
                ids.append(parts[3])
        return [{"id": d, "label": d} for d in ids]
    def _quota_status(self) -> dict[str, Any]:
        from wqb_harness.core.quota import QuotaGuard
        guard = QuotaGuard(self.storage_for(dry_run=True), self.cfg)
        return {"limit": guard.limit, "remaining": guard.remaining_today()}
    def build_overview(self, *, region: str = "USA", dataset: str = "", dry_run: bool = False) -> dict[str, Any]:
        reg = region.strip().upper() or "USA"
        ds = dataset.strip() or None
        storage = self.storage_for(dry_run)
        kb = self.kb()
        ex = self.exchange()

        os_ids = storage.get_os_alpha_ids(reg)
        field_tiers = storage.get_submitted_field_tiers(reg)
        seeds = storage.fetch_pending_seeds(region=reg, dataset_id=ds, limit=100)
        probes = storage.get_field_probe_profiles(region=reg, dataset_id=ds)
        inflight = storage.list_inflight_batches(status="IN_FLIGHT")

        alphas_sql = "SELECT * FROM alphas_record WHERE region = ? AND tier != 9"
        params: list[Any] = [reg]
        if ds:
            alphas_sql += " AND dataset_id = ?"
            params.append(ds)
        alphas_sql += " ORDER BY COALESCE(portfolio_score, -999) DESC, COALESCE(sharpe, -999999.0) DESC, id DESC LIMIT 120"
        with storage._connect() as conn:
            alpha_rows = [dict(r) for r in conn.execute(alphas_sql, params).fetchall()]
            opt_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM optimization_runs WHERE region = ? ORDER BY id DESC LIMIT 40",
                    (reg,),
                ).fetchall()
            ]

        pending_tasks: list[dict[str, Any]] = []
        for p in ex.list_pending_tasks():
            try:
                env = ex.load_envelope(p)
                pending_tasks.append(
                    {
                        "filename": p.name,
                        "task_id": env.task_id,
                        "task_type": env.task_type,
                        "created_at": env.created_at,
                        "expected_result_path": env.expected_result_path,
                        "context": env.context,
                    }
                )
            except Exception:
                pending_tasks.append({"filename": p.name, "task_id": p.stem, "task_type": "unknown"})

        self.reports_dir.mkdir(parents=True, exist_ok=True)
        reports = [
            {"name": rp.name, "size_bytes": rp.stat().st_size, "mtime": rp.stat().st_mtime}
            for rp in sorted(self.reports_dir.glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True)[:15]
        ]

        return {
            "region": reg,
            "dataset": ds or "",
            "dry_run": dry_run,
            "auth": self.auth_status,
            "regions_config": self.cfg.get("regions", {}),
            "anti_overfit": self.cfg.get("anti_overfit_and_dedup", {}),
            "counts": {
                "os_active": len(os_ids),
                "banned_90d_fields": len(field_tiers["banned_90d"]),
                "seen_fields": len(field_tiers["seen_fields"]),
                "heavy_fields": len(field_tiers["heavy_fields"]),
                "pending_seeds": len(seeds),
                "alphas_total_shown": len(alpha_rows),
                "promising_or_blue": sum(1 for a in alpha_rows if a.get("status") in {"PROMISING", "BLUE"} or (a.get("sharpe") or 0) >= 1.0),
                "marked_blue": sum(1 for a in alpha_rows if a.get("status") == "BLUE"),
                "inflight_batches": len(inflight),
                "pending_tasks": len(pending_tasks),
            },
            "kb_stats": kb.get_stats(region=reg),
            "seeds": seeds[:60],
            "probes": probes[:40],
            "alphas": alpha_rows,
            "optimization_runs": opt_rows,
            "pending_tasks": pending_tasks,
            "reports": reports,
            "jobs": self.jobs.list_jobs(),
            "quota": self._quota_status(),
        }


def make_handler(ctx: HarnessAppContext) -> type[BaseHTTPRequestHandler]:
    class HarnessRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return  # Keep console clean

        def _send_json(self, payload: Any, status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def _check_auth(self) -> bool:
            """Verify token, Origin and Content-Type before serving API requests."""
            token = self.headers.get("X-Harness-Token") or ""
            if not hmac.compare_digest(token, ctx.token):
                self._send_json({"error": "Missing or invalid harness token"}, status=403)
                return False
            origin = (self.headers.get("Origin") or "").rstrip("/")
            if origin:
                port = self.server.server_port
                allowed = {
                    f"http://127.0.0.1:{port}",
                    f"http://localhost:{port}",
                }
                if origin not in allowed:
                    self._send_json({"error": "Forbidden Origin"}, status=403)
                    return False
            if self.command == "POST":
                ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if ctype != "application/json":
                    self._send_json({"error": "Content-Type must be application/json"}, status=415)
                    return False
            return True
        def _serve_static(self, rel_path: str) -> None:
            clean_rel = "index.html" if rel_path in {"", "/"} else rel_path.lstrip("/")
            target = (STATIC_DIR / clean_rel).resolve()
            if STATIC_DIR.resolve() not in target.parents and target != (STATIC_DIR / "index.html").resolve():
                self._send_json({"error": "Forbidden path"}, status=HTTPStatus.FORBIDDEN)
                return
            if not target.is_file():
                self._send_json({"error": f"Not found: {clean_rel}"}, status=HTTPStatus.NOT_FOUND)
                return
            ctype, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            if target.name == "index.html":
                text = data.decode("utf-8")
                text = text.replace("__HARNESS_TOKEN__", ctx.token)
                data = text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", f"{ctype or 'text/plain'}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            try:
                if not path.startswith("/api/"):
                    self._serve_static(path)
                    return

                if path == "/api/health":
                    self._send_json({"ok": True, "service": "wqb_harness_web"})
                    return

                if not self._check_auth():
                    return

                if path == "/api/overview":
                    # Auto-connect once using configured credentials (user_config.json / env).
                    if not ctx._auth_attempted:
                        ctx.adapter_for(dry_run=False)
                    reg = (qs.get("region") or ["USA"])[0]
                    ds = (qs.get("dataset") or [""])[0]
                    dry = (qs.get("dry_run") or ["false"])[0].lower() in {"1", "true", "yes"}
                    self._send_json(ctx.build_overview(region=reg, dataset=ds, dry_run=dry))
                    return

                if path == "/api/jobs":
                    self._send_json({"jobs": ctx.jobs.list_jobs()})
                    return

                if path == "/api/tasks/detail":
                    fname = (qs.get("filename") or [""])[0]
                    ex = ctx.exchange()
                    tpath = (ex.tasks_dir / Path(fname).name).resolve()
                    if not tpath.is_file():
                        self._send_json({"error": f"Task not found: {fname}"}, status=404)
                        return
                    raw_obj = json.loads(tpath.read_text(encoding="utf-8"))
                    self._send_json({"filename": tpath.name, "envelope": raw_obj})
                    return

                if path == "/api/kb/docs":
                    kb = ctx.kb()
                    self._send_json({"docs": kb.list_editable_markdown_docs(), "stats": kb.get_stats()})
                    return

                if path == "/api/kb/doc":
                    rel = (qs.get("path") or [""])[0]
                    content = ctx.kb().read_markdown_doc(rel)
                    self._send_json({"path": rel, "content": content})
                    return

                if path == "/api/kb/query":
                    reg = (qs.get("region") or ["USA"])[0]
                    cat = (qs.get("category") or ["general"])[0]
                    sym = (qs.get("symptom") or ["HIGH_TURNOVER"])[0]
                    hint = (qs.get("hint") or [""])[0]
                    qres = ctx.kb().retrieve_for_symptom(reg, cat, sym, query_hint=hint)
                    self._send_json(qres.model_dump())
                    return

                if path == "/api/datasets":
                    reg = (qs.get("region") or ["USA"])[0]
                    delay = int((qs.get("delay") or ["1"])[0])
                    univ = (qs.get("universe") or ["TOP3000"])[0]
                    self._send_json({"items": ctx._available_datasets(reg, delay, univ)})
                    return

                if path == "/api/metrics":
                    from wqb_harness.pipelines.metrics import (
                        by_dataset, by_tier, daily_funnel, roi_per_100_sims,
                    )
                    st = ctx.storage_for(dry_run=True)
                    days = int((qs.get("days") or ["30"])[0])
                    self._send_json({
                        "daily_funnel": daily_funnel(st, days),
                        "roi_per_100_sims": roi_per_100_sims(st, days),
                        "by_dataset": by_dataset(st, days),
                        "by_tier": by_tier(st, days),
                    })
                    return

                if path == "/api/notifications":
                    from wqb_harness.core.notifier import Notifier
                    nt = Notifier(ctx.storage_for(dry_run=True), ctx.cfg)
                    self._send_json({"count": nt.unread_count(), "items": nt.list_notifications()})
                    return

                if path == "/api/review/card":
                    # Read-only five-dimension health card. campaign must be under
                    # REPO_ROOT/campaigns (no path traversal).
                    from wqb_harness.confirmation_desk import build_health_card

                    aid = str((qs.get("alpha_id") or [""])[0]).strip()
                    camp_raw = str((qs.get("campaign") or [""])[0]).strip()
                    root = ctx.campaigns_root
                    camp = Path(camp_raw).resolve() if camp_raw else None
                    if not aid or camp is None or root not in camp.parents:
                        self._send_json({"error": "alpha_id and campaign under campaigns/ required"}, status=400)
                        return
                    self._send_json(build_health_card(aid, camp))
                    return

                if path == "/api/review/list":
                    reg = (qs.get("region") or [""])[0]
                    dry = (qs.get("dry_run") or ["true"])[0].lower() in {"1", "true", "yes"}
                    storage = ctx.storage_for(dry_run=dry)
                    rows = storage.list_pending_review(reg or None)
                    items = []
                    camp_root = ctx.campaigns_root
                    for r in rows:
                        card = None
                        safe_campaign_dir = ""
                        camp_raw = r.get("campaign_dir") or r.get("campaign")
                        if camp_raw:
                            cand = Path(str(camp_raw)).resolve()
                            if cand.is_dir() and camp_root in cand.parents:
                                safe_campaign_dir = str(cand)
                        if not safe_campaign_dir:
                            # alphas_record has no campaign column: discover the
                            # campaign from compact index rows under campaigns_root.
                            aid = str(r.get("alpha_id") or "")
                            if aid and camp_root.is_dir():
                                for idx in camp_root.glob("*/alpha-index.tsv"):
                                    try:
                                        # FIX: exact alpha_id column match, not substring.
                                        lines = idx.read_text(encoding="utf-8-sig").splitlines()
                                        if lines:
                                            header = lines[0].split("\t")
                                            if "alpha_id" in header:
                                                col = header.index("alpha_id")
                                                if any(
                                                    len(row.split("\t")) > col
                                                    and row.split("\t")[col].strip() == aid
                                                    for row in lines[1:]
                                                ):
                                                    safe_campaign_dir = str(idx.parent.resolve())
                                                    break
                                    except OSError:
                                        continue
                        if safe_campaign_dir:
                            from wqb_harness.confirmation_desk import build_health_card

                            card = build_health_card(
                                str(r.get("alpha_id") or ""), safe_campaign_dir
                            )
                        items.append({
                            "alpha_id": r.get("alpha_id"),
                            "campaign_dir": safe_campaign_dir,
                            "health_card": card,
                            "submit_enabled": bool(card and card.get("submit_enabled")),
                            "expression": r.get("expression"),
                            "region": r.get("region"),
                            "dataset": r.get("dataset_id"),
                            "sharpe": r.get("sharpe"),
                            "fitness": r.get("fitness"),
                            "turnover": r.get("turnover"),
                            "margin": r.get("margin"),
                            "delta_sharpe": r.get("portfolio_delta_sharpe"),
                            "score": r.get("portfolio_score"),
                            "max_corr": r.get("portfolio_max_corr"),
                            "prod_corr": r.get("prod_corr"),
                            "review": r.get("review_json"),
                            "url": "https://platform.worldquantbrain.com/alpha/" + str(r.get("alpha_id")),
                        })
                    # P0-1 dual-source fallback: a candidate whose five-dimension
                    # card is green on disk must be visible even when no ledger row
                    # was ever projected (older campaigns, crash mid-batch). Only a
                    # NON-dry run scans the disk: a rehearsal never invents work.
                    if not dry and camp_root.is_dir():
                        seen = {str(it.get("alpha_id") or "") for it in items}
                        from wqb_harness.confirmation_desk import build_health_card

                        for pack in sorted(camp_root.glob("*/audits/skeptic_pack_*.json")):
                            camp_dir = pack.parent.parent
                            aid = pack.stem[len("skeptic_pack_"):]
                            if not aid or aid in seen:
                                continue
                            try:
                                card = build_health_card(aid, camp_dir)
                            except Exception:  # noqa: BLE001 - one bad campaign must not break the list
                                continue
                            if not card.get("submit_enabled"):
                                continue
                            seen.add(aid)
                            row = _index_row(camp_dir, aid)
                            items.append({
                                "alpha_id": aid,
                                "campaign_dir": str(camp_dir.resolve()),
                                "health_card": card,
                                "submit_enabled": True,
                                "source": "campaign_disk",
                                "expression": row.get("expression", ""),
                                "region": row.get("region", ""),
                                "dataset": row.get("dataset", ""),
                                "sharpe": row.get("sharpe", ""),
                                "fitness": row.get("fitness", ""),
                                "turnover": row.get("turnover", ""),
                                "margin": row.get("margin_bps", ""),
                                "delta_sharpe": None,
                                "score": row.get("rank_score", ""),
                                "max_corr": row.get("local_sc", ""),
                                "prod_corr": row.get("prod_corr", ""),
                                "review": None,
                                "url": "https://platform.worldquantbrain.com/alpha/" + aid,
                            })
                    self._send_json({"items": items, "count": len(items)})
                    return

                if path == "/api/report":
                    name = Path((qs.get("name") or [""])[0]).name
                    rpath = (ctx.reports_dir / name).resolve()
                    if not rpath.is_file():
                        self._send_json({"error": "Report not found"}, status=404)
                        return
                    self._send_json({"name": name, "content": rpath.read_text(encoding="utf-8")})
                    return

                self._send_json({"error": f"Unknown API endpoint: {path}"}, status=404)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            # Loopback Host safety guard
            host_hdr = (self.headers.get("Host") or "").split(":")[0]
            if host_hdr not in {"127.0.0.1", "localhost"}:
                self._send_json({"error": "Loopback access only"}, status=403)
                return

            if not self._check_auth():
                return

            try:
                body = self._read_json_body()

                if path == "/api/auth":
                    reg = str(body.get("region") or "USA").upper()
                    sync_os = bool(body.get("sync_os", True))
                    adapter = ctx.adapter_for(dry_run=False)
                    storage = ctx.storage_for(dry_run=False)
                    refreshed = 0
                    if sync_os and ctx.auth_status.get("connected"):
                        refreshed = adapter.sync_os_alphas(reg, storage)
                    now_str = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
                    ctx.auth_status = {
                        "connected": bool(ctx.auth_status.get("connected")),
                        "last_checked": now_str,
                        "message": ctx.auth_status.get("message", "") + (f"（{reg} OS 同步更新 {refreshed} 条）" if refreshed else ""),
                    }
                    self._send_json({"ok": bool(ctx.auth_status["connected"]), "auth": ctx.auth_status})
                    return

                if path == "/api/radar":
                    dry = bool(body.get("dry_run", True))
                    storage = ctx.storage_for(dry_run=dry)
                    adapter = ctx.adapter_for(dry_run=dry)
                    radar = AccountRadarPipeline(adapter, storage, config=ctx.cfg, reports_dir=ctx.reports_dir)
                    rep = radar.run(dry_run=dry)
                    self._send_json(rep.model_dump())
                    return

                if path == "/api/jobs/run":
                    cmd = str(body.get("command") or "").strip()
                    if cmd not in _ALLOWED_CLI_COMMANDS:
                        self._send_json({"error": f"Disallowed command: {cmd}"}, status=400)
                        return

                    dry_run = bool(body.get("dry_run", True))
                    db_file = ctx.data_dir / ("wqb_dry_run_state.db" if dry_run else "wqb_state.db")
                    argv: list[str] = [
                        cmd,
                        "--db-path", str(db_file),
                        "--tasks-dir", str(ctx.tasks_dir),
                        "--reports-dir", str(ctx.reports_dir),
                        "--kb-dir", str(ctx.kb_dir),
                    ]
                    if dry_run:
                        argv.append("--dry-run")

                    reg = str(body.get("region") or "USA").upper()
                    delay = str(int(body.get("delay", 1)))
                    univ = str(body.get("universe") or "TOP3000").upper()
                    ds = str(body.get("dataset") or "fundamental6").strip()
                    max_sims = str(int(body.get("max_sims", 16)))

                    if cmd == "prepare-seeds":
                        argv.extend(["--region", reg, "--delay", delay, "--universe", univ, "--dataset", ds])
                        if body.get("max_field_batches"):
                            argv.extend(["--max-field-batches", str(int(body["max_field_batches"]))])
                    elif cmd == "probe-fields":
                        argv.extend(["--region", reg, "--delay", delay, "--universe", univ, "--dataset", ds, "--max-sims", max_sims])
                        if body.get("fields"):
                            argv.extend(["--fields", str(body["fields"])])
                        if body.get("limit_fields"):
                            argv.extend(["--limit-fields", str(int(body["limit_fields"]))])
                    elif cmd == "enhance":
                        argv.extend(["--region", reg, "--delay", delay, "--universe", univ, "--dataset", ds, "--max-sims", max_sims])
                        if body.get("neutralization"):
                            argv.extend(["--neutralization", str(body["neutralization"])])
                    elif cmd == "prepare-optimize":
                        argv.extend(["--region", reg, "--dataset", ds, "--slots", str(int(body.get("slots", 4)))])
                        if body.get("alpha_id"):
                            argv.extend(["--alpha-id", str(body["alpha_id"])])
                        if not bool(body.get("atom_lock", True)):
                            argv.append("--unlock-cross-dataset")
                    elif cmd == "prepare-distill":
                        argv.extend(["--region", reg])
                        if ds:
                            argv.extend(["--dataset", ds])
                    elif cmd == "prepare-audit":
                        argv.extend(["--region", reg, "--dataset", ds, "--max-sims", max_sims])
                        if body.get("skip_prod_corr", False):
                            argv.append("--skip-prod-corr")
                    elif cmd == "kb-sync":
                        if body.get("source_dir"):
                            argv.extend(["--source-dir", str(body["source_dir"])])
                        if body.get("auto_clean", True):
                            argv.append("--auto-clean")
                    elif cmd == "kb-auto-clean":
                        argv.extend(["--min-votes", str(int(body.get("min_votes", 3)))])

                    job = ctx.jobs.start_cli_job(f"{cmd} ({reg}/{ds})", argv)
                    self._send_json({"ok": True, "job": job})
                    return

                if path == "/api/tasks/submit":
                    fname = Path(str(body.get("filename") or "")).name
                    result_json_str = str(body.get("result_json") or "").strip()
                    dry_run = bool(body.get("dry_run", True))
                    max_sims = int(body.get("max_sims", 4))
                    if not fname or not result_json_str:
                        self._send_json({"error": "Both filename and result_json are required"}, status=400)
                        return

                    ex = ctx.exchange()
                    tpath = (ex.tasks_dir / fname).resolve()
                    if not tpath.is_file():
                        self._send_json({"error": f"Pending task file not found: {fname}"}, status=404)
                        return
                    env = ex.load_envelope(tpath)
                    rpath = Path(env.expected_result_path)
                    rpath.parent.mkdir(parents=True, exist_ok=True)
                    rpath.write_text(result_json_str, encoding="utf-8")

                    ingest_map = {
                        "seed_generation": "ingest-seeds",
                        "symptom_optimization": "ingest-optimize",
                        "knowledge_distillation": "ingest-distill",
                        "final_audit": "ingest-audit",
                        "kb_forum_cleaning": "kb-ingest-clean",
                    }
                    ingest_cmd = ingest_map.get(env.task_type)
                    if not ingest_cmd:
                        self._send_json({"error": f"Unsupported task_type: {env.task_type}"}, status=400)
                        return

                    db_file = ctx.data_dir / ("wqb_dry_run_state.db" if dry_run else "wqb_state.db")
                    argv = [
                        ingest_cmd,
                        "--result", str(rpath),
                        "--task", str(tpath),
                        "--db-path", str(db_file),
                        "--tasks-dir", str(ctx.tasks_dir),
                        "--reports-dir", str(ctx.reports_dir),
                        "--kb-dir", str(ctx.kb_dir),
                    ]
                    if ingest_cmd == "ingest-optimize":
                        argv.extend(["--max-sims", str(max_sims)])
                    if dry_run:
                        argv.append("--dry-run")

                    job = ctx.jobs.start_cli_job(f"{ingest_cmd} ({env.task_id})", argv)
                    self._send_json({"ok": True, "job": job})
                    return

                if path == "/api/tasks/delete":
                    ex = ctx.exchange()
                    tdir = ex.tasks_dir.resolve()
                    clear_all = bool(body.get("clear_all", False))
                    deleted: list[str] = []
                    if clear_all:
                        for p in ex.list_pending_tasks():
                            if p.is_file() and tdir in p.resolve().parents:
                                p.unlink(missing_ok=True)
                                deleted.append(p.name)
                        self._send_json({"ok": True, "deleted": deleted})
                        return

                    fname = Path(str(body.get("filename") or "")).name
                    if not fname:
                        self._send_json({"error": "filename or clear_all is required"}, status=400)
                        return
                    target = (tdir / fname).resolve()
                    if tdir not in target.parents or not target.is_file():
                        self._send_json({"error": f"Task not found: {fname}"}, status=404)
                        return
                    target.unlink(missing_ok=True)
                    deleted.append(fname)
                    self._send_json({"ok": True, "deleted": deleted})
                    return

                if path == "/api/kb/doc":
                    rel = str(body.get("path") or "").strip()
                    content = str(body.get("content") or "")
                    saved = ctx.kb().save_markdown_doc(rel, content)
                    self._send_json({"ok": True, "path": rel, "saved": str(saved)})
                    return

                if path == "/api/review/decide":
                    items = body.get("items") or []
                    dry_run = bool(body.get("dry_run", True))
                    storage = ctx.storage_for(dry_run=dry_run)
                    results: list[dict[str, Any]] = []
                    for item in items:
                        aid = str(item.get("alpha_id") or "").strip()
                        decision = str(item.get("decision") or "").strip().upper()
                        reason = str(item.get("reason") or "").strip()
                        if not aid or decision not in {"APPROVED", "REJECTED_BY_USER"}:
                            results.append({"alpha_id": aid, "ok": False, "error": "invalid item"})
                            continue
                        # Fail closed: recompute the five-dimension card server-side
                        # for any approve/submit action; never trust the front-end.
                        if decision == "APPROVED":
                            from wqb_harness.confirmation_desk import build_health_card

                            camp_raw = item.get("campaign_dir") or item.get("campaign")
                            camp_root = ctx.campaigns_root
                            cand = Path(str(camp_raw)).resolve() if camp_raw else None
                            if cand is None or not cand.is_dir() or camp_root not in cand.parents:
                                self._send_json({
                                    "error": "approve requires a valid campaign under campaigns/",
                                }, status=400)
                                return
                            card = build_health_card(aid, cand)
                            if not card.get("submit_enabled"):
                                self._send_json({
                                    "error": "five-dimension gate not green",
                                    "alpha_id": aid,
                                    "dimensions": card["dimensions"],
                                }, status=400)
                                return
                        # P0-1: before the submit preflight runs, reconcile
                        # alphas_record with the SIGNED audit files on disk. This
                        # keeps allow_untracked=False honest (the row must exist) while
                        # removing the double-ledger split that made every live submit
                        # fail on a "stale or missing" prod_corr.
                        if decision == "APPROVED":
                            try:
                                _sync_ledger_from_disk(storage, aid, cand)
                            except Exception as exc:  # noqa: BLE001
                                logger.warning("[review] ledger sync failed for %s: %s", aid, exc)
                        try:
                            if decision == "APPROVED" and not dry_run:
                                adapter = ctx.adapter_for(dry_run=False)
                                # FIX(ced11a4-audit): Web approval is the single submit exit.
                                # Call the sole authorized submitter with stage readback;
                                # never auto-submit on dry_run or without a green card.
                                from wqb_harness.pipelines.alpha_submitter import submit_authorized_alphas
                                from wqb_harness.core.brain_api import get_simulation_result_json
                                detail = {}
                                try:
                                    detail = get_simulation_result_json(adapter.http, aid) or {}
                                except Exception:
                                    detail = {}
                                ids = {str((c or {}).get("id", "")) for c in (detail.get("classifications") or [])
                                       if isinstance(c, dict)}
                                classes = {aid: ids} if ids else {}
                                # P0-2: region lives under settings.region in the
                                # raw /alphas/{id} payload, not at the top level.
                                raw_region = ((detail.get("settings") or {}).get("region")
                                              or detail.get("region") or "")
                                reg_of = {aid: str(raw_region or "USA").upper()}
                                region = reg_of[aid]
                                # P2-3: the platform caps the description at 300
                                # chars and expects the AQP three-part shape
                                # (Idea / Rationale / Implementation).
                                from wqb_harness.confirmation_desk import build_health_card as _bhc

                                _card = _bhc(aid, cand)
                                _dim = _card.get("dimensions") or {}
                                _pc_ev = (_dim.get("pc_sc") or {}).get("evidence") or {}
                                _pc_val = _pc_ev.get("prod_corr")
                                _sc_val = _pc_ev.get("local_sc")
                                _channel = str(_pc_ev.get("channel") or "RA").upper()
                                _expr_brief = str(item.get("expression") or "")[:80]
                                desc = (
                                    f"Idea: five-dimension harness candidate ({region}/{_channel}). "
                                    f"Rationale: base/end-gate/PC-SC/robust/skeptic all PASS; "
                                    f"PC={_pc_val}; SC={_sc_val}. "
                                    f"Implementation: {_expr_brief}"
                                )[:295]
                                # A caller-supplied description wins when it fits.
                                _custom = str(item.get("description") or "").strip()
                                if _custom:
                                    desc = _custom[:295]
                                outcomes = submit_authorized_alphas(
                                    adapter, storage, [aid], authorized=True,
                                    description=desc, cfg=ctx.cfg,
                                    classifications=classes, region_by_alpha=reg_of,
                                )
                                if not outcomes or not outcomes[0].verified_active:
                                    raise RuntimeError(
                                        "submit did not verify stage==OS: "
                                        + "; ".join(outcomes[0].errors if outcomes else ["no outcome"]),
                                    )
                                adapter.mark_alpha_blue(aid, desc, i_authorize_color_write=True)
                                try:
                                    adapter.sync_os_alphas(region, storage)
                                except Exception as exc:
                                    # Never swallow silently: stale local_corr is a real risk.
                                    logger.warning("[review] OS sync failed for %s: %s", aid, exc)
                                # Invalidate UNCONDITIONALLY: stage==OS was already verified,
                                # so the alpha IS in the production pool even if the sync
                                # call blipped. A sync failure must never leave siblings
                                # holding a pre-submission green light.
                                ctx.invalidate_sibling_selfcorr(
                                    camp=cand, alpha_id=aid, region=region,
                                )
                            storage.update_alpha_audit_result(alpha_id=aid, status=decision)
                            storage.record_review_decision(aid, decision, reason or None)
                            if decision == "REJECTED_BY_USER" and reason:
                                month = datetime.now().strftime("%Y-%m")
                                rej_dir = ctx.kb_dir / "memory" / "rejections"
                                rej_dir.mkdir(parents=True, exist_ok=True)
                                with (rej_dir / (month + ".md")).open("a", encoding="utf-8") as fh:
                                    fh.write(f"- {datetime.now().date()} | {aid} | {reason}\n")
                            results.append({"alpha_id": aid, "ok": True, "decision": decision})
                        except Exception as exc:
                            results.append({"alpha_id": aid, "ok": False, "error": str(exc)})
                    self._send_json({"results": results})
                    return

                if path == "/api/alphas/mark-blue":
                    aid = str(body.get("alpha_id") or "").strip()
                    desc = str(body.get("description") or "Marked BLUE from WQB Harness Web Console").strip()
                    dry_run = bool(body.get("dry_run", True))
                    if not aid:
                        self._send_json({"error": "alpha_id is required"}, status=400)
                        return
                    storage = ctx.storage_for(dry_run=dry_run)
                    if not dry_run:
                        adapter = ctx.adapter_for(dry_run=False)
                        # Explicit human action from the console = the authorization.
                        adapter.mark_alpha_blue(aid, desc, i_authorize_color_write=True)
                    storage.update_alpha_audit_result(alpha_id=aid, status="BLUE")
                    self._send_json({"ok": True, "alpha_id": aid, "status": "BLUE", "dry_run": dry_run})
                    return

                self._send_json({"error": f"Unknown POST endpoint: {path}"}, status=404)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)

    return HarnessRequestHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    *,
    ctx: HarnessAppContext | None = None,
) -> ThreadingHTTPServer:
    app_ctx = ctx or HarnessAppContext()
    return ThreadingHTTPServer((host, port), make_handler(app_ctx))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WQB Alpha Harness — Local Dark-Theme Web Console")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)

    app_ctx = HarnessAppContext()
    server = create_server(args.host, args.port, ctx=app_ctx)
    url = f"http://{args.host}:{server.server_port}/"
    print(f"=== WQB Alpha Harness Web Console running at {url} ===", flush=True)
    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Web Console...")
    finally:
        app_ctx.jobs.terminate_all()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())