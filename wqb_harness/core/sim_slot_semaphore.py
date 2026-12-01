"""Cross-process global simulation slot semaphore.

Wave workers (4 slots) plus the 5 background processes share a bounded number
of concurrent simulation batches. This file-backed token semaphore prevents
429 storms; it is an advisory guard, not a security boundary.
Each acquire creates a unique token file; a slot is free when fewer than
``max_slots`` live tokens exist.
"""
from __future__ import annotations

import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from wqb_harness.core.config import DEFAULT_DATA_DIR

_DEFAULT_TOKEN_DIR = DEFAULT_DATA_DIR / "sim_slots"


class SimSlotSemaphore:
    def __init__(self, max_slots: int = 4, *, token_dir: Path | None = None) -> None:
        self.max_slots = max(1, int(max_slots))
        self.token_dir = Path(token_dir) if token_dir else _DEFAULT_TOKEN_DIR
        self.token_dir.mkdir(parents=True, exist_ok=True)

    def _live_tokens(self) -> list[Path]:
        return [p for p in self.token_dir.glob("slot_*.token") if p.is_file()]

    def acquire(self, *, timeout_s: float = 1800.0, poll_s: float = 1.0) -> Path | None:
        # Return a token path after acquiring a slot, or None on timeout.
        deadline = time.monotonic() + max(0.0, float(timeout_s))
        token = self.token_dir / ("slot_" + uuid.uuid4().hex + ".token")
        while True:
            if len(self._live_tokens()) < self.max_slots:
                token.write_text(str(os.getpid()), encoding="utf-8")
                return token
            if time.monotonic() >= deadline:
                return None
            time.sleep(poll_s)

    def release(self, token: Path) -> None:
        try:
            Path(token).unlink(missing_ok=True)
        except OSError:  # pragma: no cover - defensive
            pass

    @contextmanager
    def slot(self, *, timeout_s: float = 1800.0) -> Iterator[bool]:
        # Context manager: yields True if a slot was acquired, else False.
        token = self.acquire(timeout_s=timeout_s)
        try:
            yield token is not None
        finally:
            if token is not None:
                self.release(token)


__all__ = ["SimSlotSemaphore"]
