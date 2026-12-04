"""Gap 3: one-time signed precheck_ok tokens (deterministic, offline).

The token binds: draft bytes SHA256, canonical precheck report verdict, channel,
fingerprint db path, mode and an expiry. It is consumed exactly once by
`wqb sim`. No network, no heavy dependencies; HMAC key comes from
`.state/precheck_secret` (created lazily with restrictive perms).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any

from wqb_harness.core.config import PACKAGE_ROOT

_STATE = PACKAGE_ROOT.parent / ".state"
_SECRET_PATH = _STATE / "precheck_secret"
_TOKENS = _STATE / "precheck_tokens"


def _secret() -> bytes:
    """Load (or lazily create) the local HMAC secret; never committed."""
    _STATE.mkdir(parents=True, exist_ok=True)
    if not _SECRET_PATH.exists():
        _SECRET_PATH.write_text(secrets.token_hex(32), encoding="utf-8")
        try:
            os.chmod(_SECRET_PATH, 0o600)
        except OSError:
            pass
    return _SECRET_PATH.read_text(encoding="utf-8").strip().encode("utf-8")


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sign(payload: dict[str, Any]) -> str:
    return hmac.new(_secret(), _canonical(payload), hashlib.sha256).hexdigest()


def issue_token(
    draft_path: str | Path,
    *,
    channel: str,
    verdict: dict[str, Any],
    ttl_s: int = 900,
    fingerprint_db: str | Path | None = None,
    mode: str = "explore",
) -> dict[str, Any]:
    """Sign a one-time precheck_ok token and persist it for later verification."""
    raw = Path(draft_path).read_bytes()
    payload = {
        "draft_sha256": hashlib.sha256(raw).hexdigest(),
        "channel": str(channel).upper(),
        "total": int(verdict.get("total", 0)),
        "passed": int(verdict.get("passed", 0)),
        "rejected": int(verdict.get("rejected", 0)),
        "ok": bool(verdict.get("ok", False)),
        "fingerprint_db": str(fingerprint_db or ""),
        "mode": str(mode),
        "nonce": secrets.token_hex(16),
        "expires_at": time.time() + float(ttl_s),
    }
    payload["sig"] = _sign(payload)
    _TOKENS.mkdir(parents=True, exist_ok=True)
    (_TOKENS / (payload["nonce"] + ".json")).write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )
    return payload


def _load_token(token: str | dict[str, Any]) -> dict[str, Any] | None:
    """Resolve token to the LIVE on-disk record.

    FIX(ced11a4-audit): a JSON/dict token must also reference a nonce file that
    still exists; otherwise the same signed payload can be replayed forever.
    The canonical payload is always loaded from _TOKENS/<nonce>.json.
    """
    data = token if isinstance(token, dict) else None
    if data is None:
        try:
            parsed = json.loads(str(token))
            data = parsed if isinstance(parsed, dict) else None
        except (TypeError, ValueError):
            # FIX: wqb precheck prints a bare 32-hex nonce; restore that path.
            raw = str(token)
            if raw and all(c in "0123456789abcdef" for c in raw):
                p = _TOKENS / (raw + ".json")
                if p.is_file():
                    try:
                        return json.loads(p.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        return None
            return None
    if data is None:
        return None
    nonce = str(data.get("nonce", ""))
    if not nonce or any(c not in "0123456789abcdef" for c in nonce):
        return None
    p = _TOKENS / (nonce + ".json")
    if not p.is_file():
        return None  # consumed or never issued -> no replay
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def verify_token(
    token: str | dict[str, Any],
    draft_path: str | Path,
    *,
    channel: str,
    mode: str = "explore",
    consume: bool = True,
) -> tuple[bool, str]:
    """Verify signature, expiry, draft identity, channel/mode; optionally consume."""
    payload = _load_token(token)
    if not payload:
        return False, "missing token"
    sig = payload.pop("sig", None)
    if not sig or not hmac.compare_digest(str(sig), _sign(payload)):
        return False, "bad signature"
    if float(payload.get("expires_at", 0)) < time.time():
        return False, "expired token"
    draft_sha = hashlib.sha256(Path(draft_path).read_bytes()).hexdigest()
    if payload.get("draft_sha256") != draft_sha:
        return False, "draft changed since precheck"
    if str(payload.get("channel", "")).upper() != str(channel).upper():
        return False, "channel mismatch"
    if str(payload.get("mode", "explore")) != str(mode):
        return False, "mode mismatch"
    if not bool(payload.get("ok")):
        return False, "precheck token is not ok"
    nonce = str(payload.get("nonce", ""))
    token_file = _TOKENS / (nonce + ".json")
    # FIX(ced11a4-audit): never pass without a live token record; consume means
    # delete it so a second verification (JSON or nonce form) fails closed.
    if not token_file.exists():
        return False, "token already consumed"
    if consume:
        token_file.unlink()
    return True, "ok"


__all__ = ["issue_token", "verify_token"]
