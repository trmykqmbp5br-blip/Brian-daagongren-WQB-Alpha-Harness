"""Cross-process global simulation slot semaphore.

Bounds how many simulation BATCHES may be in flight at once across all
``run-wave`` worker processes. It is an advisory guard against 429/concurrency
storms, not a security boundary.

A slot is held by a token file named ``slot_<index>.token``. Two properties
matter for correctness:

  * **liveness** - a crashed / SIGKILLed worker must not leak its slot forever.
    Tokens therefore carry the owning PID and are reaped when that PID is gone
    or when the token's heartbeat (mtime) has gone stale.
  * **atomicity** - "count the files, then write one" is a TOCTOU race: two
    workers can both observe a free slot and both take it. Each slot has a FIXED
    name and is claimed with ``O_CREAT | O_EXCL``, so capacity is enforced by the
    filesystem and exactly one claimant wins each index.

Historically only ``wave_executor`` uses this; the background daemons submit
simulations through their own per-process ``SimSlotPool``.
"""
from __future__ import annotations

import json
import logging
import os
import random
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from wqb_harness.core.config import DEFAULT_DATA_DIR

logger = logging.getLogger("wqb_harness.sim_slot")

_DEFAULT_TOKEN_DIR = DEFAULT_DATA_DIR / "sim_slots"

# A held token is refreshed by a heartbeat thread every _HEARTBEAT_S seconds.
# If the owner dies the heartbeat stops, so the token goes stale after
# _STALE_AFTER_S and is reaped. This is the backstop for PID REUSE: a recycled
# PID would make _pid_alive() say "alive" forever.
_HEARTBEAT_S = 60.0
_STALE_AFTER_S = 900.0


def _pid_alive(pid: int) -> bool:
    """Best-effort liveness probe. Unknown outcomes answer True (never reap a live owner)."""
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            ERROR_ACCESS_DENIED = 5
            STILL_ACTIVE = 259
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not handle:
                # Access denied still proves the process exists.
                return ctypes.get_last_error() == ERROR_ACCESS_DENIED
            try:
                code = wintypes.DWORD()
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return int(code.value) == STILL_ACTIVE
                return True
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return _pid_alive_tasklist(pid)
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return True


def _pid_alive_tasklist(pid: int) -> bool:
    """Fallback probe used when the ctypes path is unavailable."""
    try:
        import subprocess

        out = subprocess.run(
            ["tasklist", "/FI", "PID eq %d" % int(pid), "/NH", "/FO", "CSV"],
            capture_output=True, text=True, timeout=15,
            encoding="utf-8", errors="replace",
        ).stdout or ""
    except Exception:
        return True
    # CSV rows look like: "python.exe","15800","Console","1","45,678 K"
    for line in out.splitlines():
        fields = [f.strip().strip('"') for f in line.split(",")]
        if len(fields) >= 2 and fields[1] == str(int(pid)):
            return True
    return False


class SimSlotSemaphore:
    def __init__(
        self,
        max_slots: int = 4,
        *,
        token_dir: Path | None = None,
        stale_after_s: float = _STALE_AFTER_S,
        heartbeat_s: float = _HEARTBEAT_S,
    ) -> None:
        self.max_slots = max(1, int(max_slots))
        self.token_dir = Path(token_dir) if token_dir else _DEFAULT_TOKEN_DIR
        self.token_dir.mkdir(parents=True, exist_ok=True)
        # Never allow a staleness window shorter than the heartbeat cadence: with
        # stale_after < heartbeat a LIVE owner looks stale between beats and the
        # reaper would steal its slot, breaking the mutual exclusion it exists for.
        self.heartbeat_s = max(0.0, float(heartbeat_s))
        self.stale_after_s = max(float(stale_after_s), self.heartbeat_s * 2.0, 1.0)
        self._hb: dict[Path, tuple[threading.Event, threading.Thread]] = {}
        self._hb_lock = threading.Lock()

    # -- token introspection ------------------------------------------------
    def _live_tokens(self) -> list[Path]:
        try:
            return [p for p in self.token_dir.glob("slot_*.token") if p.is_file()]
        except OSError:  # directory removed under us
            return []

    def _ensure_dir(self) -> None:
        """Re-create the token dir if it was deleted while we were running."""
        try:
            self.token_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    def _read_owner(self, path: Path) -> tuple[int, float]:
        """Return (pid, freshness_ts). Tolerates the legacy bare-PID file format.

        Freshness is ``max(json ts, mtime)`` because the heartbeat now only touches the
        mtime (os.utime) and never rewrites the JSON body. Reading just the JSON ts would
        make a perfectly live slot look stale.
        """
        try:
            mtime = float(path.stat().st_mtime)
        except OSError:
            return 0, 0.0
        try:
            raw = path.read_text(encoding="utf-8").strip()
        except OSError:
            return 0, mtime
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return int(data.get("pid") or 0), max(float(data.get("ts") or 0.0), mtime)
        except (ValueError, TypeError):
            pass
        try:
            return int(raw or 0), mtime
        except (ValueError, TypeError):
            return 0, mtime

    def describe(self) -> list[dict[str, object]]:
        """Diagnostics for ``sem-doctor``: one row per token on disk."""
        now = time.time()
        rows: list[dict[str, object]] = []
        for p in self._live_tokens():
            pid, ts = self._read_owner(p)
            try:
                age = now - float(p.stat().st_mtime)
            except OSError:
                age = float("inf")
            rows.append(
                {
                    "token": p.name,
                    "pid": pid,
                    "alive": _pid_alive(pid),
                    "age_s": round(age, 1),
                    "stale": (not _pid_alive(pid)) or age > self.stale_after_s,
                }
            )
        return rows

    # -- stale reaping ------------------------------------------------------
    def reap_stale(self) -> int:
        """Delete tokens whose owner is gone or whose heartbeat has lapsed."""
        reaped = 0
        for p in self._live_tokens():
            with self._hb_lock:
                if p in self._hb:      # we own it; never reap ourselves
                    continue
            pid, _ts = self._read_owner(p)
            try:
                age = time.time() - float(p.stat().st_mtime)
            except OSError:
                continue
            if _pid_alive(pid) and age <= self.stale_after_s:
                continue
            try:
                p.unlink()
                reaped += 1
                logger.warning(
                    "[sim_slot] reaped stale token %s (pid=%s alive=%s age=%.0fs)",
                    p.name, pid, _pid_alive(pid), age,
                )
            except OSError:
                pass
        return reaped

    # -- heartbeat ----------------------------------------------------------
    def _start_heartbeat(self, token: Path) -> None:
        if self.heartbeat_s <= 0:
            return
        stop = threading.Event()

        def _beat() -> None:
            while not stop.wait(self.heartbeat_s):
                # Refresh only the MTIME. `write_text` would open(path, "w"), and if the
                # main thread had just released the slot, that would RECREATE the token -
                # or worse, clobber a slot another worker had already claimed with
                # O_EXCL. os.utime on a deleted path raises FileNotFoundError and the
                # thread exits, which is exactly the behaviour we want.
                try:
                    os.utime(token, None)
                except OSError:
                    return

        thread = threading.Thread(target=_beat, name="sim-slot-heartbeat", daemon=True)
        with self._hb_lock:
            self._hb[token] = (stop, thread)
        thread.start()

    def _stop_heartbeat(self, token: Path) -> None:
        with self._hb_lock:
            entry = self._hb.pop(token, None)
        if entry is None:
            return
        stop, thread = entry
        stop.set()
        # Join BEFORE release() unlinks, so no beat can race the deletion.
        try:
            thread.join(timeout=1.0)
        except RuntimeError:  # pragma: no cover - joining self is not possible
            pass

    # -- acquisition --------------------------------------------------------
    def _try_take(self, index: int) -> Path | None:
        """Atomically claim slot ``index``. Returns None when it is already held."""
        token = self.token_dir / ("slot_%d.token" % int(index))
        try:
            fd = os.open(token, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            return None
        except OSError:
            return None
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"pid": os.getpid(), "ts": time.time()}))
        except OSError:
            try:
                token.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return token

    def acquire(self, *, timeout_s: float = 1800.0, poll_s: float = 1.0) -> Path | None:
        """Take one slot, or return None if ``timeout_s`` elapses first.

        Capacity is enforced by the FILESYSTEM, not by a pre-count: each slot has a
        fixed name ``slot_<index>.token`` and is claimed with ``O_CREAT|O_EXCL``,
        so two workers racing for the last slot can never both win. Counting files
        first and then creating one - the old behaviour - was a TOCTOU race that let
        ``max_slots`` be exceeded under load.
        """
        deadline = time.monotonic() + max(0.0, float(timeout_s))
        poll = max(0.01, float(poll_s))
        while True:
            self._ensure_dir()
            for index in range(self.max_slots):
                token = self._try_take(index)
                if token is not None:
                    self._start_heartbeat(token)
                    return token
            # Every slot looks taken. Clear out owners that are provably gone, then
            # retry immediately: a crashed worker must not block us for the full timeout.
            if self.reap_stale() > 0:
                continue
            if time.monotonic() >= deadline:
                return None
            time.sleep(min(poll, max(0.0, deadline - time.monotonic())))

    def release(self, token: Path) -> None:
        self._stop_heartbeat(Path(token))
        try:
            Path(token).unlink(missing_ok=True)
        except OSError:  # pragma: no cover - defensive
            pass

    @contextmanager
    def slots(self, count: int, *, timeout_s: float = 1800.0) -> Iterator[list[Path]]:
        """Atomically acquire ``count`` slots or none (BUG-A / GLB deadlock fix).

        The old GLB path nested two ``slot()`` contexts: with 2 global slots left
        and two GLB workers each holding 1, both waited 120s for the second and
        timed out together. Here we grab distinct indices in ONE pass; if the
        second is unavailable we release the first immediately and back off, so
        no worker parks while holding a slot another worker needs.
        """
        want = max(1, int(count))
        deadline = time.monotonic() + max(0.0, float(timeout_s))
        while True:
            self._ensure_dir()
            held: list[Path] = []
            for index in range(self.max_slots):
                if len(held) >= want:
                    break
                token = self._try_take(index)
                if token is not None:
                    self._start_heartbeat(token)
                    held.append(token)
            if len(held) == want:
                try:
                    yield held
                finally:
                    for tok in held:
                        self.release(tok)
                return
            # Not enough slots: release immediately (no deadlock hold) and retry.
            for tok in held:
                self.release(tok)
            if self.reap_stale() > 0:
                continue
            if time.monotonic() >= deadline:
                yield []
                return
            # Randomized backoff breaks the symmetric retry loop: without jitter
            # two GLB workers release/retry in lockstep forever.
            backoff = random.uniform(0.01, 0.25)
            time.sleep(min(backoff, max(0.0, deadline - time.monotonic())))

    @contextmanager
    def slot(self, *, timeout_s: float = 1800.0) -> Iterator[bool]:
        """Context manager: yields True when a slot was acquired, else False."""
        token = self.acquire(timeout_s=timeout_s)
        try:
            yield token is not None
        finally:
            if token is not None:
                self.release(token)


__all__ = ["SimSlotSemaphore"]