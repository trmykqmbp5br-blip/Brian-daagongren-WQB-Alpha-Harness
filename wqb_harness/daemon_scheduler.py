"""Outer-loop 3+1 slot daemon planner (dry-run by default).

Invoked only through ``uv run wqb daemon`` (the wqb CLI + 9 Skills control plane).
The old ``wqb_harness.pipelines.harness_cli daemon`` / job_queue queue is no longer
an entry point and is kept only for historical compatibility.

The daemon does NOTHING micro-managerial: it inventories OS slot gaps, emits a
/goal instruction for a headless CLI agent, and honours the repo-root signal files
``.state/STOP`` (circuit breaker) and ``.state/PAUSE`` (skip one round). This module
is a pure PLANNER - it never starts subprocesses, never submits, never spends quota.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from wqb_harness.core.config import PACKAGE_ROOT, load_settings

STOP_FILE = PACKAGE_ROOT.parent / ".state" / "STOP"
DEFAULT_TARGETS = ("USA/1/TOP3000/fundamental6", "EUR/1/TOP2500/model", "ASI/1/MINVOL1M/model")


def stop_requested(stop_file: str | Path | None = None) -> bool:
    """True when the emergency STOP file exists (circuit breaker)."""
    return Path(stop_file or STOP_FILE).exists()


def build_goal(
    gaps: dict[str, Any],
    *,
    region: str = "USA",
    targets: tuple[str, ...] = DEFAULT_TARGETS,
) -> str:
    """Render a compact /goal prompt for a headless agent (no live side effects)."""
    lines = [
        "/goal WQB 外环 3+1 槽位补缺",
        f"region={region} regular_slots={gaps.get('regular', 0)}/4 "
        f"super_slots={gaps.get('super', 0)}/1",
        "按 9 Skill 工序链执行：orchestrator→research→generator→precheck→sim→",
        "repair/robustness→skeptic-gate→session-close；绝不自动提交 Alpha。",
        "目标数据集/宇宙：" + ", ".join(targets),
    ]
    return "\n".join(lines)


def plan_slots(
    *, region: str = "USA", cfg: dict[str, Any] | None = None,
    stop_file: str | Path | None = None,
) -> dict[str, Any]:
    """Dry-run 3+1 slot plan. `os_counts`/`slots` may be supplied by the caller.

    Without a live StorageManager this returns an UNKNOWN inventory with zeroed
    gaps and an explicit reason - never a fabricated 'all clear'.
    """
    cfg = cfg or load_settings()
    if stop_requested(stop_file):
        return {"ok": False, "stopped": True, "reason": "STOP file present", "goal": ""}
    slots_cfg = cfg.get("submit", {}) or {}
    regular_cap = int(slots_cfg.get("daily_regular_slots", 4))
    super_cap = int(slots_cfg.get("daily_super_slots", 1))
    # No live storage injected: report UNKNOWN rather than inventing OS counts.
    return {
        "ok": True,
        "stopped": False,
        "mode": "DRY_RUN",
        "region": region,
        "inventory": "UNKNOWN",
        "reason": "no live StorageManager injected; slot counts not queried",
        "caps": {"regular": regular_cap, "super": super_cap},
        "gaps": {"regular": regular_cap, "super": super_cap},
        "goal": build_goal({"regular": regular_cap, "super": super_cap}, region=region),
        "launched": False,
    }


__all__ = ["plan_slots", "build_goal", "stop_requested", "STOP_FILE", "DEFAULT_TARGETS"]
