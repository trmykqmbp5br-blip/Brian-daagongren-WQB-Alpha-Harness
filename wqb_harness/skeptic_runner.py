"""R3: black-box Zero-IS skeptic runner (Python process, no host-agent context).

The adversarial review used to be a *file contract*: the main agent wrote the
pack, wrote a verdict JSON and the CLI merely validated it. That made "physical
context isolation" and "the producer cannot sign its own verdict" both untrue -
the producer could author anything, and an unsigned file could look like a verdict.

This module closes that hole by moving the whole review INSIDE one Python call:

    pack_from_disk()            -> reviewer payload (Zero-IS, <= 8KB)
    create_llm_client(cfg)      -> fresh client, NO producer history
    generate_structured(...)    -> bounded by a hard timeout
    validate_verdict(...)       -> deterministic vetoes still apply
    save_verdict(...)           -> HMAC-signed by THIS process

Nothing here is reachable from the agent's own file writes: the signature is the
receipt, and a missing/unusable backend fails CLOSED with a distinct exit code
instead of quietly approving.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable

EXIT_OK = 0
EXIT_REJECT = 1
EXIT_BACKEND_UNAVAILABLE = 3
EXIT_PACK_FAILED = 4

BACKEND_UNAVAILABLE = "SKEPTIC_BACKEND_UNAVAILABLE"

SYSTEM_PROMPT = (
    "You are an independent quantitative research reviewer. You have NO access to "
    "the producer's reasoning, and no in-sample performance numbers are shown to "
    "you BY DESIGN. Judge the MECHANISM only: economic direction, unit / "
    "dimensional consistency, operator necessity, neutralization axes and the "
    "plausibility of the field semantics you are given. Produce at least two "
    "falsifiable risks, each naming a CONCRETE identifier that appears in the "
    "formula (field, operator, setting). Answer with JSON only."
)

USER_TEMPLATE = (
    "Alpha under review:\n{payload}\n\n"
    "Return JSON with exactly these keys:\n"
    "  verdict: PROCEED | TEST_FIRST | HOLD\n"
    "  economic_direction: one sentence, non-empty\n"
    "  risks: list of >=2 strings, each naming a concrete field/operator/setting\n"
    "  dimensional_consistency: {{\"ok\": bool, \"notes\": string}}\n"
    "  redundant_branches: list of strings (empty when none)\n"
    "  pack_sha256: {pack_sha256}\n"
)


def _skeptic_cfg(cfg: dict[str, Any] | None) -> dict[str, Any]:
    full = cfg if cfg is not None else {}
    if not full:
        from wqb_harness.core.config import load_settings

        full = load_settings()
    raw = full.get("skeptic_llm") or {}
    llm = full.get("llm") or {}
    return {
        "profile": str(raw.get("profile") or "").strip(),
        "timeout_s": float(raw.get("timeout_s", 60)),
        "max_retries": int(raw.get("max_retries", 2)),
        "require_signature": bool(raw.get("require_signature", True)),
        "mock_env": str(raw.get("allow_offline_mock_env") or "WQB_ALLOW_OFFLINE_SKEPTIC_MOCK"),
        "provider": str(llm.get("provider", "openai_compatible")),
        "cfg": full,
    }


def _client(cfg_section: dict[str, Any], *, override: Any | None = None) -> Any:
    """Build a FRESH client. ``override`` exists only for tests / mock runs."""
    if override is not None:
        # A MockLLMClient replays a canned answer, so the reviewer echo of the pack
        # hash must be stamped by the RUNNER: the point of R3 is that the verdict is
        # produced by this process against THIS pack, not typed by a human.
        try:
            override._skeptic_echo_pack_hash = True
        except Exception:  # noqa: BLE001 - override may be any duck-typed client
            pass
        return override
    from wqb_harness.core.llm_client import LLMConfigError, create_llm_client

    full = dict(cfg_section.get("cfg") or {})
    llm_block = dict(full.get("llm") or {})
    # The reviewer must never inherit the producer settings beyond the transport:
    # a hard timeout and the retry count are overridden from skeptic_llm.
    llm_block["timeout_seconds"] = float(cfg_section.get("timeout_s", 60))
    llm_block["max_retries"] = int(cfg_section.get("max_retries", 2))
    full["llm"] = llm_block
    try:
        return create_llm_client(full)
    except LLMConfigError as exc:
        raise RuntimeError(f"{BACKEND_UNAVAILABLE}: {exc}") from exc


def run_skeptic(
    alpha_id: str,
    campaign_dir: str | Path,
    *,
    mode: str = "readiness",
    cfg: dict[str, Any] | None = None,
    client: Any | None = None,
    save: bool = True,
    reviewer_mode: str = "auto",
) -> dict[str, Any]:
    """Run one black-box review and persist the signed verdict.

    Returns a compact dict suitable for a single stdout line:
    ``{"ok", "verdict", "reasons", "saved", "pack_bytes", "code"}``.
    """
    from wqb_harness.skeptic_gate import (
        PACK_LIMIT_BYTES,
        pack_from_disk,
        save_verdict,
        validate_verdict,
    )

    section = _skeptic_cfg(cfg)
    camp = Path(campaign_dir)
    try:
        pack = pack_from_disk(alpha_id, camp)
    except (OSError, ValueError) as exc:
        return {
            "ok": False, "verdict": "REJECT", "code": "PACK_FAILED",
            "reasons": [f"pack_from_disk failed: {exc}"], "saved": None,
            "pack_bytes": 0,
        }
    pack_bytes = len(json.dumps(pack).encode("utf-8"))
    if pack_bytes > PACK_LIMIT_BYTES:  # defensive: pack_skeptic already enforces it
        return {
            "ok": False, "verdict": "REJECT", "code": "PACK_TOO_LARGE",
            "reasons": [f"reviewer pack is {pack_bytes}B > {PACK_LIMIT_BYTES}B"],
            "saved": None, "pack_bytes": pack_bytes,
        }
    payload = json.dumps(pack, ensure_ascii=False, sort_keys=True, indent=2)
    user_prompt = USER_TEMPLATE.format(
        payload=payload, pack_sha256=str(pack.get("pack_sha256") or ""),
    )
    try:
        llm = _client(section, override=client)
        llm.llm_cfg["timeout_seconds"] = float(section.get("timeout_s", 60))
        raw = llm.generate_structured(
            section.get("profile") or "review_reasoning",
            SYSTEM_PROMPT,
            user_prompt,
            _VerdictModel,
        )
        verdict_doc = raw.model_dump()
    except Exception as exc:  # noqa: BLE001 - every backend failure fails CLOSED
        return {
            "ok": False, "verdict": "REJECT", "code": BACKEND_UNAVAILABLE,
            "reasons": [f"{BACKEND_UNAVAILABLE}: {exc}"], "saved": None,
            "pack_bytes": pack_bytes,
        }
    # The reviewer must echo the pack hash. In auto mode (fresh LLM inside this
    # process) the RUNNER stamps it: a canned answer cannot know THIS pack's hash,
    # so the stamp proves the review ran here. In subagent mode the reviewer is a
    # separate process that received the Zero-IS pack via --pack-only and MUST echo
    # pack_sha256 verbatim; stamping it here would let a stale/fabricated JSON pass.
    verdict_doc = dict(verdict_doc or {})
    _subagent = str(reviewer_mode or "auto").strip().lower() == "subagent"
    if not _subagent:
        verdict_doc["pack_sha256"] = pack.get("pack_sha256")
    result = validate_verdict(
        verdict_doc, pack=pack, mode=mode, campaign_dir=camp,
    )
    result["pack_sha256"] = pack.get("pack_sha256")
    if _subagent:
        # Ledger trail only: which transport delivered the reviewer's verdict.
        # The signature is still minted here by validate_verdict + save_verdict.
        result["review_transport"] = "harness_subagent"
    saved: str | None = None
    # In subagent mode a rejected verdict (wrong pack hash / vague risks) must
    # never be minted into a signed file: no HMAC receipt for a failed review.
    _should_save = save and (not _subagent or str(result.get("verdict", "")).upper() == "PASS")
    if _should_save:
        saved = str(save_verdict(alpha_id, result, campaign_dir=camp))
    return {
        "ok": str(result.get("verdict", "")).upper() == "PASS",
        "verdict": str(result.get("verdict", "")),
        "code": "ok" if str(result.get("verdict", "")).upper() == "PASS" else "REJECT",
        "reasons": list(result.get("reasons") or []),
        "saved": saved,
        "pack_bytes": pack_bytes,
    }


def _load_verdict_injection(
    verdict_file: str | Path, cfg_section: dict[str, Any],
) -> dict[str, Any]:
    """Offline injection path - ALLOWED ONLY under the explicit test switch."""
    env_key = str(cfg_section.get("mock_env") or "WQB_ALLOW_OFFLINE_SKEPTIC_MOCK")
    if os.environ.get(env_key, "").strip() != "1":
        raise RuntimeError(
            f"{BACKEND_UNAVAILABLE}: --verdict-file injection is disabled "
            f"(set {env_key}=1 for tests only)"
        )
    return json.loads(Path(verdict_file).read_text(encoding="utf-8-sig"))


def _build_verdict_model() -> Any:
    """Late import so this module stays importable without pydantic at hand."""
    from pydantic import BaseModel, Field

    class VerdictModel(BaseModel):
        verdict: str = "HOLD"
        economic_direction: str = ""
        risks: list[str] = Field(default_factory=list)
        dimensional_consistency: dict[str, Any] = Field(default_factory=dict)
        redundant_branches: list[str] = Field(default_factory=list)
        pack_sha256: str = ""

    return VerdictModel


_VerdictModel = _build_verdict_model()


__all__ = [
    "run_skeptic", "BACKEND_UNAVAILABLE",
    "EXIT_OK", "EXIT_REJECT", "EXIT_BACKEND_UNAVAILABLE", "EXIT_PACK_FAILED",
]