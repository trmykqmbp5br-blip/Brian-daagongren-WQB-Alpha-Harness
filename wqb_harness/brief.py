"""Zero-friction briefing: one read-only command that replaces source spelunking.

Everything here is local and side-effect free. The goal is a <1s, <=25-line answer
to "where am I and what do I do next", so an operator can go from a natural-language
instruction to mining without reading the control-plane sources.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from wqb_harness.core.config import PACKAGE_ROOT

REPO_ROOT = PACKAGE_ROOT.parent


def _constitution_line() -> str:
    """Compact constitution verdict: size + skill count + wild governance files."""
    from wqb_harness import state_gov

    agents = REPO_ROOT / "AGENTS.md"
    size = agents.stat().st_size if agents.is_file() else 0
    limit = state_gov.CONSTITUTION_LIMIT_BYTES
    ok = agents.is_file() and size <= limit
    try:
        wild = len(state_gov._scan_governance_files())
    except Exception:
        wild = -1
    skills = sum(1 for n in state_gov.EXPECTED_SKILLS
                 if (REPO_ROOT / ".agents" / "skills" / n / "SKILL.md").is_file())
    flag = "OK" if (ok and wild <= 0) else "FAIL"
    return f"constitution={flag} agents={size}/{limit}B skills={skills}/9 wild={wild}"


def _kb_line() -> tuple[str, list[str]]:
    """KB inventory line plus the Layer-1 file names."""
    from wqb_harness.core.kb_store import KBStore

    try:
        st = KBStore().kb_status()
    except Exception as exc:
        return f"kb=ERROR({exc})", []
    files = list(st.get("layer1_files") or [])
    ready = bool(st.get("ready_for_search"))
    line = (f"kb layer1={st.get('layer1_count', 0)} "
            f"layer2_items={st.get('layer2_items', 0)} search_ready={ready}")
    return line, files


def _latest_campaign() -> Path | None:
    """Newest campaigns/*/CURRENT.json by mtime (None when there are none)."""
    root = REPO_ROOT / "campaigns"
    if not root.is_dir():
        return None
    cands = [(p.stat().st_mtime, p.parent) for p in root.glob("*/CURRENT.json") if p.is_file()]
    if not cands:
        return None
    return max(cands, key=lambda kv: kv[0])[1]


def _campaign_block(campaign_dir: str | Path | None) -> dict[str, Any]:
    """Verify the campaign snapshot and surface escape directives."""
    from wqb_harness import state_gov

    camp = Path(campaign_dir) if campaign_dir else _latest_campaign()
    if camp is None:
        return {"campaign": "NONE", "sha256_ok": False, "rows": 0, "directives": []}
    ver = state_gov.verify_current(camp)
    rows = 0
    directives: list[str] = []
    try:
        doc = json.loads((camp / "CURRENT.json").read_text(encoding="utf-8-sig"))
        idx = doc.get("alpha_index") or {}
        rows = int(idx.get("rows") or 0)
        directives = list((doc.get("extra") or {}).get("escape_directives") or [])
    except (OSError, ValueError):
        pass
    return {
        "campaign": camp.name,
        "sha256_ok": bool(ver.get("ok")),
        "rows": rows,
        "directives": directives,
        "reason": ver.get("reason", ""),
    }


def _memory_block(campaign_dir: str | Path | None) -> dict[str, Any]:
    """T2.1: disk-derived Shinka reuse-decay view (no stale counters)."""
    from wqb_harness.core.expr_shape import compute_memory_landscape

    camp = Path(campaign_dir) if campaign_dir else _latest_campaign()
    idx = (camp / "alpha-index.tsv") if camp else None
    rows: list[dict[str, str]] = []
    if idx and idx.is_file():
        try:
            lines = idx.read_text(encoding="utf-8-sig").splitlines()
            if lines:
                header = lines[0].split("\t")
                rows = [dict(zip(header, line.split("\t"))) for line in lines[1:]]
        except OSError:
            rows = []
    # L7: the exploration targets are CHANNEL-specific - a PPA campaign must never
    # be told to fill "4-5f/*" buckets that its own hard limit (fields <= 3) forbids.
    from wqb_harness.core.config import load_settings as _ls

    _cfg = _ls()
    _ch = str((_cfg.get("simulation") or {}).get("channel") or "RA").upper()
    _ds = str((_cfg.get("simulation") or {}).get("dataset_id") or "")
    return compute_memory_landscape(rows, channel=_ch, dataset_id=_ds)


def _slot_block(region: str) -> dict[str, Any]:
    """Today remaining submit slots + ATOM recovery flag."""
    from wqb_harness.core.config import load_settings
    from wqb_harness.core.storage import StorageManager
    from wqb_harness.daemon_scheduler import plan_slots

    cfg = load_settings()
    try:
        storage = StorageManager(config=cfg)
    except Exception:
        storage = None
    try:
        plan = plan_slots(region=region, cfg=cfg, storage=storage)
    except Exception as exc:
        return {"error": str(exc), "regular": None, "super": None, "atom_recovery": False}
    gaps = plan.get("gaps") or {}
    return {
        "regular": gaps.get("regular"),
        "super": gaps.get("super"),
        "atom_recovery": bool(gaps.get("atom_recovery_priority")),
        "inventory": plan.get("inventory"),
    }


def build_brief(*, campaign_dir=None, region: str = "USA") -> dict[str, Any]:
    """Assemble the whole briefing (pure read; safe to call on every start)."""
    kb_line, kb_files = _kb_line()
    return {
        "constitution": _constitution_line(),
        "campaign": _campaign_block(campaign_dir),
        "slots": _slot_block(region),
        "kb": kb_line,
        "knowledge_files": kb_files,
        "memory": _memory_block(campaign_dir),
        "next": "按 wqb-research / wqb-generator 直接推进，无需阅读 .py 源码",
    }


def render_brief(brief: dict[str, Any], *, region: str = "USA") -> list[str]:
    """Render the briefing as <=25 compact stdout lines."""
    camp = brief["campaign"]
    slots = brief["slots"]
    lines = [
        brief["constitution"],
        "campaign=" + str(camp["campaign"]) + " sha256_ok=" + str(camp["sha256_ok"])
        + " rows=" + str(camp["rows"]),
        "slots region=" + region + " regular=" + str(slots.get("regular"))
        + " super=" + str(slots.get("super"))
        + " atom_recovery=" + str(slots.get("atom_recovery")),
        brief["kb"],
    ]
    if camp.get("directives"):
        lines.append("escape=" + ",".join(str(d) for d in camp["directives"]))
    if not camp["sha256_ok"] and camp.get("reason"):
        lines.append("campaign_check=FAIL " + str(camp["reason"]))
    files = brief.get("knowledge_files") or []
    if files:
        lines.append("knowledge=" + ", ".join(Path(f).name for f in files))
    memory = brief.get("memory") or {}
    top = memory.get("memory_top") or []
    if top:
        rendered = " ".join(
            f"{d['bucket']}:{d['alpha_id']}(w={d['weight']:.3f})" for d in top[:3]
        )
        lines.append("memory_top=" + rendered)
    gaps = memory.get("empty_buckets") or []
    if gaps:
        lines.append("explore_gaps=" + ", ".join(str(g) for g in gaps[:3]))
    cooldown = memory.get("cooldown_buckets") or []
    if cooldown:
        lines.append("cooldown_buckets=" + ", ".join(str(c) for c in cooldown))
    # L3: strongly negative alphas are leads to FLIP, never recommendations.
    flips = memory.get("flip_candidates") or []
    if flips:
        lines.append(
            "flip_candidates=" + " ".join(
                f"{f['alpha_id']}(sh={f['sharpe']})" for f in flips[:3]
            )
        )
    lines.append("next=" + brief["next"])
    return lines


__all__ = ["build_brief", "render_brief"]
