"""Clean BRAIN authentication extracted from the legacy D directory (T03).

Never prints credentials; the legacy directory is only a data source for
user_config.json (path configurable via auth.credentials_file).
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator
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


# --- Step 2: shared 3-hour session cache (Windows-safe file lock) ---
SESSION_TTL_SECONDS = 3 * 3600
SESSION_CACHE_ENV = "WQB_SESSION_CACHE"


def default_session_cache_path() -> Path:
    """Path to the shared session cache (.state/.brain_session.json by default)."""
    raw = os.environ.get(SESSION_CACHE_ENV, "").strip()
    if raw:
        return Path(raw)
    return Path(__file__).resolve().parents[2] / ".state" / ".brain_session.json"


@contextmanager
def _session_lock(mutex_path: Path, poll_interval: float = 0.05) -> Iterator[None]:
    """Cross-process exclusive lock. Windows uses msvcrt; POSIX uses fcntl.

    This mirrors ``wqb_adapter._os_file_lock`` without introducing any new dependency
    and is the ONLY lock primitive used by the session cache.
    """
    mutex_path.parent.mkdir(parents=True, exist_ok=True)
    fh = mutex_path.open("a+b")
    try:
        fh.seek(0, os.SEEK_END)
        if fh.tell() == 0:
            fh.write(b"\x00")
            fh.flush()
        fh.seek(0)
        if os.name == "nt":
            import msvcrt

            while True:
                try:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(poll_interval)
            try:
                yield
            finally:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:  # pragma: no cover - POSIX path
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


def _session_cache_valid(payload: dict[str, Any], now: float) -> bool:
    """True only when the cache has cookies and an unexpired expires_at."""
    if not isinstance(payload.get("cookies"), dict) or not payload["cookies"]:
        return False
    try:
        expires_at = float(payload.get("expires_at", 0))
    except (TypeError, ValueError):
        return False
    return expires_at > now


def _load_cached_cookies(cache_path: Path, now: float) -> dict[str, Any] | None:
    if not cache_path.is_file():
        return None
    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload["cookies"] if _session_cache_valid(payload, now) else None


def _write_cached_cookies(cache_path: Path, cookies: dict[str, Any], now: float) -> None:
    payload = {"cookies": cookies, "expires_at": now + SESSION_TTL_SECONDS}
    tmp = cache_path.with_name(f".{cache_path.name}.{uuid.uuid4().hex[:6]}.tmp")
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        tmp.write_text(json.dumps(payload, sort_keys=True, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, cache_path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def create_session_cached(
    cfg: dict[str, Any],
    *,
    cache_path: Path | None = None,
    on_biometric: Callable[[str], None] | None = None,
    biometric_timeout_s: float = 300,
    sleep_fn: Callable[[float], None] | None = None,
    session_factory: Callable[[], requests.Session] | None = None,
) -> requests.Session:
    """Return a session from the shared 3h cache, or log in under a file lock.

    On a 401 from a cached session, the cache is invalidated and one fresh login is
    attempted while holding the lock. A captured CAPTCHA/biometric challenge still
    aborts via the existing ``create_session`` path (never auto-solved).
    """
    path = Path(cache_path or default_session_cache_path())
    mutex = path.with_suffix(path.suffix + ".lock")
    factory = session_factory or BrainSession

    def _session_from_cookies(cookies: dict[str, Any]) -> requests.Session:
        s = factory()
        requests.cookies.cookiejar_from_dict(cookies, s.cookies)
        return s

    # First check outside the lock (fast path).
    cookies = _load_cached_cookies(path, time.time())
    if cookies is not None:
        return _session_from_cookies(cookies)

    # Cache miss/expired: serialize login. The login itself runs INSIDE the lock
    # with a second cache read, so concurrent processes that waited for the lock
    # reuse the cookie just written by the winner instead of re-authenticating
    # (which would risk 429 / biometric challenges).
    with _session_lock(mutex):
        cookies = _load_cached_cookies(path, time.time())
        if cookies is not None:
            return _session_from_cookies(cookies)
        session = create_session(
            cfg,
            on_biometric=on_biometric,
            biometric_timeout_s=biometric_timeout_s,
            sleep_fn=sleep_fn,
            session_factory=factory,
        )
        _write_cached_cookies(path, session.cookies.get_dict(), time.time())
        return session


def invalidate_session_cache(cache_path: Path | None = None) -> bool:
    """Drop the shared session cache (call on a 401 from a cached session).

    Returns True if a cache file was removed. The lock is held during removal so
    a concurrent reader cannot observe a half-deleted cache.
    """
    path = Path(cache_path or default_session_cache_path())
    mutex = path.with_suffix(path.suffix + ".lock")
    removed = False
    with _session_lock(mutex):
        if path.exists():
            try:
                path.unlink()
                removed = True
            except OSError:
                logger.warning("Could not remove session cache at %s", path)
    return removed


__all__ = [
    "load_credentials", "create_session", "create_session_cached", "BrainSession",
    "DEFAULT_API", "default_session_cache_path", "SESSION_TTL_SECONDS",
    "invalidate_session_cache",
]
