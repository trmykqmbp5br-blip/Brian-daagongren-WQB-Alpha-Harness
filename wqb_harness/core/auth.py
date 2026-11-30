"""Clean BRAIN authentication extracted from the legacy D directory (T03).

Never prints credentials; the legacy directory is only a data source for
user_config.json (path configurable via auth.credentials_file).
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urljoin, urlsplit

import requests

from wqb_harness.core.http_client import WQBAuthError

logger = logging.getLogger(__name__)
DEFAULT_API = "https://api.worldquantbrain.com"


def _credentials_from_document(document: Any) -> tuple[str, str]:
    if not isinstance(document, dict):
        raise ValueError("BRAIN configuration must be an object")
    data = document.get("credentials", document)
    if not isinstance(data, dict):
        raise ValueError("Invalid BRAIN credentials structure")
    email = data.get("email") or data.get("username") or data.get("brain_email") or data.get("brainEmail")
    password = data.get("password") or data.get("brain_password") or data.get("brainPassword")
    if not isinstance(email, str) or not email.strip() or not isinstance(password, str) or not password:
        raise ValueError("Missing BRAIN email/password in existing configuration")
    return email.strip(), password


def load_credentials(cfg: dict[str, Any]) -> tuple[str, str]:
    """Load (email, password) from env vars first, then auth.credentials_file."""
    email = os.environ.get("WQB_EMAIL") or os.environ.get("BRAIN_EMAIL")
    password = os.environ.get("WQB_PASSWORD") or os.environ.get("BRAIN_PASSWORD")
    if email and password:
        return email.strip(), password
    raw_path = str(cfg.get("auth", {}).get("credentials_file", "")).strip()
    if not raw_path:
        raise WQBAuthError("No credentials configured (set WQB_EMAIL/WQB_PASSWORD or auth.credentials_file)")
    path = Path(raw_path)
    try:
        document = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise WQBAuthError("Cannot read configured BRAIN credentials file") from exc
    try:
        return _credentials_from_document(document)
    except ValueError as exc:
        raise WQBAuthError("Invalid BRAIN credentials structure") from exc


class BrainSession(requests.Session):
    """Session with WQB-safe defaults (no redirects, 30s timeout)."""

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        kwargs.setdefault("timeout", 30)
        kwargs.setdefault("allow_redirects", False)
        return super().request(method, url, **kwargs)


def _official_url(location: str) -> str:
    candidate = urljoin(DEFAULT_API + "/authentication", location)
    parsed, expected = urlsplit(candidate), urlsplit(DEFAULT_API)
    if (parsed.scheme != "https" or parsed.hostname != expected.hostname or parsed.port is not None
            or parsed.username or parsed.password or parsed.fragment):
        raise WQBAuthError("BRAIN authentication returned a non-official destination")
    return candidate


def create_session(
    cfg: dict[str, Any],
    *,
    on_biometric: Callable[[str], None] | None = None,
    biometric_timeout_s: float = 300,
    sleep_fn: Callable[[float], None] | None = None,
    session_factory: Callable[[], requests.Session] | None = None,
) -> requests.Session:
    """POST /authentication (basic auth); handle Persona biometric if required."""
    creds = load_credentials(cfg)
    session = (session_factory or BrainSession)()
    session.auth = creds
    sleep = sleep_fn or time.sleep
    try:
        resp = session.post(DEFAULT_API + "/authentication", timeout=30, allow_redirects=False)
    except requests.RequestException as exc:
        session.close()
        raise WQBAuthError("BRAIN authentication connection failed") from exc

    status = int(getattr(resp, "status_code", 0) or 0)
    pending = status == 401 and str(getattr(resp, "headers", {}).get("WWW-Authenticate", "")).lower() == "persona"
    if status not in (200, 201) and not pending:
        session.close()
        raise WQBAuthError(f"WQB authentication failed with HTTP {status}")

    if pending:
        location = getattr(resp, "headers", {}).get("Location")
        if not isinstance(location, str) or not location.strip():
            session.close()
            raise WQBAuthError("BRAIN requested biometric authentication without a location")
        biometric_url = _official_url(location)
        if on_biometric is not None:
            on_biometric(biometric_url)
        else:
            logger.warning("BRAIN Persona biometric authentication required: %s", biometric_url)
        deadline = time.monotonic() + max(0.0, float(biometric_timeout_s))
        while True:
            sleep(2.0)
            check = session.post(biometric_url, timeout=30, allow_redirects=False)
            if int(getattr(check, "status_code", 0) or 0) == 201:
                break
            if time.monotonic() >= deadline:
                session.close()
                raise WQBAuthError(
                    f"BRAIN Persona biometric authentication timed out after {biometric_timeout_s:.0f}s"
                )
    return session


__all__ = ["load_credentials", "create_session", "BrainSession", "DEFAULT_API"]
