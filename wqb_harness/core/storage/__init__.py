"""T21: SQLite storage package. Import paths unchanged."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.backup import backup_sqlite

from .schema import DuplicateBatchError, compute_alpha_md5
from .base import StorageMixinBase
from .alphas import AlphasMixin
from .fields import FieldsMixin
from .os_pnl import OsPnlMixin
from .official import OfficialLimitsMixin
from .review import ReviewMixin
from .seeds import SeedsMixin
from .optimization import OptimizationMixin
from .cache import CacheMixin
from .jobs import JobsMixin
from .probe import ProbeMixin
from .submit import SubmitLedgerMixin


class StorageManager(AlphasMixin, FieldsMixin, OsPnlMixin, OfficialLimitsMixin, ReviewMixin, SeedsMixin, OptimizationMixin, CacheMixin, JobsMixin, ProbeMixin, SubmitLedgerMixin, StorageMixinBase):
    """SQLite persistence layer."""


__all__ = ["StorageManager", "DuplicateBatchError", "compute_alpha_md5"]
