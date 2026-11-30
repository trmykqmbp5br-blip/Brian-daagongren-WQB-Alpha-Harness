"""T19: canonical location for the offline dry-run adapter.

run_phase2.py re-exports DryRunWQBAdapter from here for backward compatibility.
"""
from __future__ import annotations

from wqb_harness.pipelines.run_phase2 import DryRunWQBAdapter

__all__ = ["DryRunWQBAdapter"]
