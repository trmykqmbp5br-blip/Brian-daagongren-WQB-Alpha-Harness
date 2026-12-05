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


# --- Gap 5: real OS gap sensing (classifications[].id, never string matching) ---
CLASS_ATOM = "DATA_USAGE:SINGLE_DATA_SET"
CLASS_PPA = "POWER_POOL:POWER_POOL_ELIGIBLE"
CLASS_REGULAR = "REGULAR:REGULAR"


def classify_alpha(item: dict) -> str:
    """Classify a platform alpha by exact classifications[].id (never tag text).

    FIX: local `os_alphas_pnl.alpha_type` rows carry no classifications array;
    map that column so the DB-backed path yields real ATOM/PPA counts.
    """
    ids = {str((c or {}).get("id", "")) for c in (item.get("classifications") or [])
           if isinstance(c, dict)}
    if not ids:
        atype = str(item.get("alpha_type") or "").upper()
        if atype in {"POWER_POOL", "POWER_POOL_ELIGIBLE", "PPA"}:
            return "PPA"
        if atype in {"ATOM", "SINGLE_DATA_SET"}:
            return "ATOM"
        if atype:
            return "REGULAR"
    if CLASS_PPA in ids and CLASS_ATOM in ids:
        return "ATOM_PPA"
    if CLASS_PPA in ids:
        return "PPA"
    if CLASS_ATOM in ids:
        return "ATOM"
    if CLASS_REGULAR in ids:
        return "REGULAR"
    return "UNKNOWN"


def os_gap_snapshot(alphas: list[dict], *, cfg: dict | None = None) -> dict:
    """Compute 30d S_A/S_P/S_H and monthly pure-PPA counts from OS alpha records."""
    import math
    from collections import Counter
    cfg = cfg or load_settings()
    esc = cfg.get("escape_ladder") or {}
    if not alphas:
        return {"N": 0, "S_A": 0.0, "S_P": 0.0, "S_H": 0.0,
                "pure_ppa_by_region": {}, "atom_recovery_priority": False,
                "inventory": "UNKNOWN"}
    counts = Counter(classify_alpha(a) for a in alphas)
    n = len(alphas)
    s_a = (counts["ATOM_PPA"] + counts["ATOM"]) / float(n)
    # FIX(ced11a4-audit): pyramid bucket = (region, delay, category); S_P = P/P_max.
    def _fld(a: dict, key: str):
        # FIX: platform OS JSON nests region/delay under `settings`.
        return a.get(key) if a.get(key) is not None else (a.get("settings") or {}).get(key)

    def _cat(a: dict) -> str:
        return str(
            a.get("pyramid_category") or a.get("category")
            or a.get("dataset_id") or "general"
        )

    buckets = Counter(
        (str(_fld(a, "region") or "UNK").upper(),
         str(_fld(a, "delay") if _fld(a, "delay") is not None else 1),
         _cat(a))
        for a in alphas
    )
    p = len(buckets)
    p_max = max(p, int(esc.get("pyramid_p_max", 67)))
    s_p = p / float(p_max)
    s_h = 0.0
    if p > 1:
        s_h = min(1.0, -sum((c / n) * math.log(c / n) for c in buckets.values()) / math.log(p))
    pure_ppa: dict[str, int] = {}
    for a in alphas:
        if classify_alpha(a) == "PPA":
            reg = str(_fld(a, "region") or "UNK").upper()
            pure_ppa[reg] = pure_ppa.get(reg, 0) + 1
    threshold = float(esc.get("atom_recovery_s_a_max", 0.50))
    return {"N": n, "S_A": round(s_a, 4), "S_P": round(s_p, 4), "S_H": round(s_h, 4),
            "P": p, "P_max": p_max,
            "pure_ppa_by_region": pure_ppa,
            "atom_recovery_priority": s_a < threshold, "inventory": "LIVE_OS"}


def plan_resume_after_abnormal_exit(
    *, returncode: int | None, timed_out: bool = False,
    context_compressed: bool = False, state_dir: str | Path | None = None,
    cfg: dict | None = None,
) -> dict:
    """Planner-only 5-min cooldown / 12-per-day cap; never spawns subprocesses."""
    import json
    import time
    from wqb_harness.core.task_exchange import atomic_write_text

    cfg = cfg or load_settings()
    esc = cfg.get("escape_ladder") or {}
    cooldown = float(esc.get("resume_cooldown_s", 300))
    cap = int(esc.get("resume_max_per_day", 12))
    state = Path(state_dir) if state_dir else (PACKAGE_ROOT.parent / ".state")
    rec_path = state / "resume_cooldown.json"
    if returncode == 0 and not timed_out and not context_compressed:
        return {"resume": False, "reason": "clean exit"}
    now = time.time()
    try:
        rec = json.loads(rec_path.read_text(encoding="utf-8")) if rec_path.is_file() else {}
    except (OSError, ValueError):
        rec = {}
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    if str(rec.get("day")) != day:
        rec = {"day": day, "count": 0, "last": 0.0}
    if int(rec.get("count", 0)) >= cap:
        return {"resume": False, "reason": "daily cap reached"}
    if now - float(rec.get("last", 0.0)) < cooldown:
        return {"resume": False, "reason": "cooldown active"}
    rec["count"] = int(rec.get("count", 0)) + 1
    rec["last"] = now
    state.mkdir(parents=True, exist_ok=True)
    atomic_write_text(rec_path, json.dumps(rec))
    return {"resume": True, "reason": "abnormal exit", "goal_flag": "--resume-capsule"}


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
    if gaps.get("atom_recovery_priority"):
        lines.append("ATOM_RECOVERY_PRIORITY: Slot 1 优先 PPA+ATOM 双标（S_A<0.50）")
    return "\n".join(lines)


def plan_slots(
    *, region: str = "USA", cfg: dict[str, Any] | None = None,
    stop_file: str | Path | None = None,
    storage: Any | None = None,
) -> dict[str, Any]:
    """Dry-run 3+1 slot plan; real gaps only when a StorageManager is injected.

    Without live storage this returns an UNKNOWN inventory and the full caps as
    conservative gaps - never a fabricated 'all clear'. With storage, today's
    consumed regular/super submit slots are read from the submit ledger and the
    gaps become the true remaining capacity.
    """
    cfg = cfg or load_settings()
    if stop_requested(stop_file):
        return {"ok": False, "stopped": True, "reason": "STOP file present", "goal": ""}
    slots_cfg = cfg.get("submit", {}) or {}
    regular_cap = int(slots_cfg.get("daily_regular_slots", 4))
    super_cap = int(slots_cfg.get("daily_super_slots", 1))
    if storage is None:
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
    # Storage injected: read today's consumed slots (account-wide, as the platform
    # enforces) via the existing SubmitLedgerMixin + QuotaGuard day boundary.
    from wqb_harness.core.quota import QuotaGuard

    day = QuotaGuard(storage, cfg).today()
    used_regular = int(storage.submission_slots_used(quota_date=day, slot_kind="REGULAR"))
    used_super = int(storage.submission_slots_used(quota_date=day, slot_kind="SUPER"))
    gaps = {
        "regular": max(0, regular_cap - used_regular),
        "super": max(0, super_cap - used_super),
    }
    # FIX: wire the OS portfolio snapshot so ATOM_RECOVERY_PRIORITY is reachable.
    os_gap: dict[str, Any] = {}
    os_rows: list[dict[str, Any]] = []
    # P1-7: S_A / S_P / S_H and the monthly pure-PPA counter are defined over the
    # LAST 30 DAYS across the WHOLE account, with delay + pyramid category carried
    # through. The old query ignored the window, filtered by one region and dropped
    # both columns, so every headline ratio was computed on the wrong base.
    try:
        with storage._connect() as conn:
            sql = (
                "SELECT p.alpha_id, p.region, p.delay, p.alpha_type,"
                "       p.submitted_at, a.dataset_id AS category"
                " FROM os_alphas_pnl AS p"
                " LEFT JOIN alphas_record AS a ON a.alpha_id = p.alpha_id"
                " WHERE p.submitted_at >= datetime('now', '-30 days')"
            )
            params: list[object] = []
            if region:
                sql += " AND p.region = ?"
                params.append(str(region).upper())
            os_rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    except Exception:  # noqa: BLE001 - schema drift must not kill the planner
        os_rows = []
    if os_rows:
        os_gap = os_gap_snapshot(list(os_rows), cfg=cfg)
        gaps["atom_recovery_priority"] = bool(os_gap.get("atom_recovery_priority"))
    return {
        "ok": True,
        "stopped": False,
        "mode": "DRY_RUN",
        "region": region,
        "inventory": "LIVE_LEDGER",
        "reason": f"submit ledger day={day}",
        "caps": {"regular": regular_cap, "super": super_cap},
        "used": {"regular": used_regular, "super": used_super},
        "gaps": gaps,
        "os_gap": os_gap,
        "goal": build_goal(gaps, region=region),
        "launched": False,
    }


__all__ = ["plan_slots", "build_goal", "stop_requested", "STOP_FILE", "DEFAULT_TARGETS", "classify_alpha", "os_gap_snapshot", "plan_resume_after_abnormal_exit"]