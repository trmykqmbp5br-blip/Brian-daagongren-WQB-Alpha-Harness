"""Task 1: Zero-Key File-Mailbox Exchange Engine (Inversion of Control for Host AI Harnesses).

Exports self-contained JSON task envelopes embedding Pydantic ``output_schema`` into
``workspace/tasks/``, validates host-written JSON results (auto-stripping markdown fences),
and archives completed task/result pairs into ``workspace/tasks/archive/``.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, Field, ValidationError

from wqb_harness.core.config import PACKAGE_ROOT, load_settings

T = TypeVar("T", bound=BaseModel)

TaskType = Literal[
    "seed_generation",
    "hypothesis_spec",
    "symptom_optimization",
    "evolve_plan",
    "knowledge_distillation",
    "final_audit",
    "kb_forum_cleaning",
]

_TASK_PREFIX_MAP: dict[str, str] = {
    "seed_generation": "seed",
    "hypothesis_spec": "hyp",
    "symptom_optimization": "opt",
    "evolve_plan": "evolve",
    "knowledge_distillation": "distill",
    "final_audit": "audit",
    "kb_forum_cleaning": "kb_clean",
}

_INGEST_CMD_MAP: dict[str, str] = {
    "seed_generation": "ingest-seeds",
    "hypothesis_spec": "ingest-hypothesis",
    "symptom_optimization": "ingest-optimize",
    "evolve_plan": "ingest-evolve",
    "knowledge_distillation": "ingest-distill",
    "final_audit": "ingest-audit",
    "kb_forum_cleaning": "kb-ingest-clean",
}


class TaskResultValidationError(ValueError):
    """Raised when a host-authored JSON result fails syntax or Pydantic schema validation."""

    def __init__(self, message: str, field_errors: list[dict[str, str]] | None = None) -> None:
        super().__init__(message)
        self.field_errors = field_errors or []


def compute_envelope_sha256(
    task_id: str,
    task_type: str,
    context: dict[str, Any],
    payload: dict[str, Any],
) -> str:
    """Compute deterministic SHA-256 provenance digest for a TaskEnvelope."""
    canonical = json.dumps(
        {
            "task_id": task_id,
            "task_type": task_type,
            "context": context,
            "payload": payload,
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class TaskEnvelope(BaseModel):
    """Self-contained zero-Key task package exchanged between Python harness and host AI."""

    task_id: str
    task_type: TaskType
    created_at: str
    envelope_sha256: str = ""
    context: dict[str, Any] = Field(default_factory=dict)
    instructions: list[str] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)
    output_schema: dict[str, Any] = Field(default_factory=dict)
    expected_result_path: str


def generate_task_id(task_type: TaskType, salt: str = "") -> str:
    """Generate ``<type>_<YYYYMMDD_HHMMSS>_<4-hex>`` unique task identifier."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    raw = f"{task_type}:{ts}:{salt}:{uuid.uuid4().hex}".encode("utf-8")
    short_hash = hashlib.md5(raw).hexdigest()[:4]
    return f"{task_type}_{ts}_{short_hash}"


def strip_markdown_json_fences(raw_text: str) -> str:
    """Strip accidental ```json ... ``` fences around a JSON document."""
    text = raw_text.strip()
    if not text:
        return text
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, flags=re.IGNORECASE)
    if fenced:
        return fenced.group(1).strip()
    return text


def atomic_write_text(target_path: Path, content: str) -> None:
    """Atomically write UTF-8 text via sibling temporary file + ``os.replace``."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_name(f".{target_path.name}.{uuid.uuid4().hex[:6]}.tmp")
    try:
        # P2-5: newline="" keeps the payload byte-exact. Python's text mode rewrites
        # "\n" -> "\r\n" on Windows, which silently turned every generated .md
        # (and every signed audit body) into a CRLF file.
        tmp_path.write_text(content, encoding="utf-8", newline="")
        os.replace(tmp_path, target_path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def write_signed_audit(path: Path, payload: dict[str, Any]) -> Path:
    """T2.3: write canonical JSON audit with a local HMAC signature.

    Reuses the same .state/precheck_secret as precheck_token (readonly secret).
    The caller passes the full payload; _hmac is appended last. No network, no
    new dependency; tampering with any byte of the canonical body invalidates it.
    """
    import hashlib
    import hmac as _hmac_mod

    from wqb_harness.core.precheck_token import _secret

    body = dict(payload)
    body.pop("_hmac", None)
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    sig = _hmac_mod.new(_secret(), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    signed = dict(body)
    signed["_hmac"] = sig
    atomic_write_text(path, json.dumps(signed, ensure_ascii=False, indent=2))
    return path


def verify_signed_audit(path: Path) -> tuple[bool, dict[str, Any] | None, str]:
    """Verify an audit written by write_signed_audit.

    Returns (ok, payload_without_hmac, reason). Any parse error, missing signature
    or mismatch => (False, None, "audit_hmac_mismatch").
    """
    import hashlib
    import hmac as _hmac_mod

    from wqb_harness.core.precheck_token import _secret

    if not path.is_file():
        return False, None, "audit_hmac_mismatch"
    try:
        signed = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False, None, "audit_hmac_mismatch"
    if not isinstance(signed, dict):
        return False, None, "audit_hmac_mismatch"
    sig = signed.pop("_hmac", None)
    if not isinstance(sig, str):
        return False, None, "audit_hmac_mismatch"
    canonical = json.dumps(signed, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    expect = _hmac_mod.new(_secret(), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac_compare(sig, expect):
        return False, None, "audit_hmac_mismatch"
    return True, signed, "ok"


def hmac_compare(a: str, b: str) -> bool:
    """Constant-time compare, safe for HMAC digests."""
    import hmac as _hmac_mod
    return _hmac_mod.compare_digest(str(a), str(b))


class TaskExchange:
    """File-based task mailbox coordinating zero-Key handoffs with any host coding agent."""

    def __init__(
        self,
        tasks_dir: str | Path | None = None,
        *,
        config: dict[str, Any] | None = None,
        archive_completed: bool | None = None,
    ) -> None:
        self.cfg = config if config is not None else load_settings()
        harness_cfg = self.cfg.get("harness", {})
        if tasks_dir is not None:
            self.tasks_dir = Path(tasks_dir)
        else:
            rel = str(harness_cfg.get("tasks_dir", "workspace/tasks"))
            self.tasks_dir = PACKAGE_ROOT / rel
        self.archive_dir = self.tasks_dir / "archive"
        self.archive_completed = (
            bool(archive_completed)
            if archive_completed is not None
            else bool(harness_cfg.get("archive_completed_tasks", True))
        )
        self.tasks_dir.mkdir(parents=True, exist_ok=True)
        self.archive_dir.mkdir(parents=True, exist_ok=True)

    def _task_filename(self, envelope: TaskEnvelope) -> str:
        prefix = _TASK_PREFIX_MAP.get(envelope.task_type, envelope.task_type)
        return f"{prefix}_task_{envelope.task_id}.json"

    def _result_filename(self, task_type: TaskType, task_id: str) -> str:
        prefix = _TASK_PREFIX_MAP.get(task_type, task_type)
        return f"{prefix}_result_{task_id}.json"

    def create_envelope(
        self,
        *,
        task_type: TaskType,
        context: dict[str, Any],
        instructions: list[str],
        payload: dict[str, Any],
        response_model: type[BaseModel],
        task_id: str | None = None,
    ) -> TaskEnvelope:
        """Build a ``TaskEnvelope`` with embedded JSON Schema, SHA-256 digest, and expected result path."""
        tid = task_id or generate_task_id(task_type, salt=json.dumps(context, sort_keys=True, default=str))
        result_path = self.tasks_dir / self._result_filename(task_type, tid)
        env_sha = compute_envelope_sha256(tid, task_type, context, payload)
        return TaskEnvelope(
            task_id=tid,
            task_type=task_type,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            envelope_sha256=env_sha,
            context=context,
            instructions=instructions,
            payload=payload,
            output_schema=response_model.model_json_schema(),
            expected_result_path=str(result_path),
        )

    def write_task(
        self,
        envelope: TaskEnvelope,
        *,
        quiet: bool = False,
        extra_ingest_flags: str = "",
    ) -> Path:
        """Persist ``envelope`` to ``workspace/tasks/`` and print host Harness handoff instructions."""
        task_path = self.tasks_dir / self._task_filename(envelope)
        atomic_write_text(task_path, envelope.model_dump_json(indent=2))

        if not quiet:
            ingest_cmd = _INGEST_CMD_MAP.get(envelope.task_type, "ingest")
            flags = f" {extra_ingest_flags.strip()}" if extra_ingest_flags.strip() else ""
            print(
                f"\n[TASK READY] task_id={envelope.task_id} ({envelope.task_type})\n"
                f"  1. Read task file : {task_path}\n"
                f"  2. Write JSON to  : {envelope.expected_result_path}\n"
                f"  3. Run next cmd   : python -m wqb_harness.pipelines.harness_cli "
                f"{ingest_cmd} --result \"{envelope.expected_result_path}\"{flags}\n"
            )
        return task_path

    def find_matching_task_path(self, result_path: str | Path) -> Path | None:
        """Infer the corresponding ``*_task_*.json`` file for a given ``*_result_*.json`` path."""
        res = Path(result_path)
        if "_result_" in res.name:
            candidate = res.with_name(res.name.replace("_result_", "_task_", 1))
            if candidate.is_file():
                return candidate
        return None

    def verify_envelope_integrity(self, envelope: TaskEnvelope) -> None:
        """Verify SHA-256 provenance digest when ``envelope_sha256`` is present."""
        if not envelope.envelope_sha256:
            return
        expected = compute_envelope_sha256(
            envelope.task_id,
            envelope.task_type,
            envelope.context,
            envelope.payload,
        )
        if envelope.envelope_sha256 != expected:
            raise TaskResultValidationError(
                "TaskEnvelope integrity check failed: envelope_sha256 mismatch (stale or tampered task file)."
            )

    def load_envelope(self, task_path: str | Path) -> TaskEnvelope:
        """Load and integrity-check a previously written ``TaskEnvelope`` from disk."""
        path = Path(task_path)
        raw = path.read_text(encoding="utf-8")
        env = TaskEnvelope.model_validate_json(raw)
        self.verify_envelope_integrity(env)
        return env

    def load_and_validate_result(
        self,
        result_path: str | Path,
        response_model: type[T],
    ) -> T:
        """Read host-written JSON result, strip accidental fences, and strictly validate with Pydantic."""
        path = Path(result_path)
        if not path.is_file():
            raise TaskResultValidationError(
                f"Result file not found: {path}. Write the JSON response matching output_schema first."
            )

        raw_text = path.read_text(encoding="utf-8")
        cleaned = strip_markdown_json_fences(raw_text)
        if not cleaned:
            raise TaskResultValidationError(
                f"Result file is empty: {path}. Populate JSON conforming to {response_model.__name__}."
            )

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise TaskResultValidationError(
                f"Invalid JSON syntax in {path} at line {exc.lineno}, col {exc.colno}: {exc.msg}. "
                "Fix JSON syntax (ensure double quotes, no trailing commas) and re-run ingest.",
                field_errors=[{"path": f"line:{exc.lineno}:col:{exc.colno}", "error": exc.msg}],
            ) from exc

        try:
            return response_model.model_validate(data)
        except ValidationError as exc:
            field_errors: list[dict[str, str]] = []
            lines: list[str] = [
                f"Schema validation failed for {response_model.__name__} in {path}:"
            ]
            for err in exc.errors():
                loc = ".".join(str(part) for part in err.get("loc", ())) or "<root>"
                msg = str(err.get("msg", "validation error"))
                err_type = str(err.get("type", ""))
                field_errors.append({"path": loc, "error": msg, "type": err_type})
                lines.append(f"  - Field `{loc}`: {msg} (type={err_type})")
            lines.append("Fix the listed field(s) in the result JSON according to output_schema and re-run ingest.")
            raise TaskResultValidationError("\n".join(lines), field_errors=field_errors) from exc

    def archive_task_pair(
        self,
        task_path: str | Path | None,
        result_path: str | Path | None,
    ) -> tuple[Path | None, Path | None]:
        """Move completed task & result JSON files into ``workspace/tasks/archive/``."""
        if not self.archive_completed:
            return (Path(task_path) if task_path else None, Path(result_path) if result_path else None)

        self.archive_dir.mkdir(parents=True, exist_ok=True)
        archived_task: Path | None = None
        archived_result: Path | None = None

        for idx, raw_p in enumerate((task_path, result_path)):
            if raw_p is None:
                continue
            src = Path(raw_p)
            if not src.is_file():
                continue
            dst = self.archive_dir / src.name
            if dst.exists():
                dst = self.archive_dir / f"{src.stem}_{uuid.uuid4().hex[:4]}{src.suffix}"
            shutil.move(str(src), str(dst))
            if idx == 0:
                archived_task = dst
            else:
                archived_result = dst

        return archived_task, archived_result

    def list_pending_tasks(self) -> list[Path]:
        """Return sorted list of pending ``*_task_*.json`` files in ``workspace/tasks/``."""
        if not self.tasks_dir.exists():
            return []
        return sorted(self.tasks_dir.glob("*_task_*.json"))

    def describe_waiting_state(self, task_paths: list[Path] | None = None) -> dict[str, Any]:
        """Return structured WAITING_FOR_AI summary for pending TaskEnvelope files."""
        paths = list(task_paths) if task_paths is not None else self.list_pending_tasks()
        items: list[dict[str, Any]] = []
        for p in paths:
            try:
                env = self.load_envelope(p)
                ingest_cmd = _INGEST_CMD_MAP.get(env.task_type, "ingest")
                items.append(
                    {
                        "task_id": env.task_id,
                        "task_type": env.task_type,
                        "envelope_sha256": env.envelope_sha256,
                        "task_path": str(p),
                        "expected_result_path": env.expected_result_path,
                        "ingest_command": (
                            f"python -m wqb_harness.pipelines.harness_cli {ingest_cmd} "
                            f'--result "{env.expected_result_path}"'
                        ),
                    }
                )
            except Exception as exc:
                items.append({"task_path": str(p), "error": str(exc)})
        return {
            "status": "WAITING_FOR_AI",
            "pending_count": len(items),
            "tasks": items,
        }
