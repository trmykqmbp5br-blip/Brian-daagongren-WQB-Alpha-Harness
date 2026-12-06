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


def list_campaigns() -> list[Path]:
    """Every campaigns/*/CURRENT.json directory, newest first (pure read)."""
    root = REPO_ROOT / "campaigns"
    if not root.is_dir():
        return []
    cands = [(p.stat().st_mtime, p.parent) for p in root.glob("*/CURRENT.json") if p.is_file()]
    cands.sort(key=lambda kv: kv[0], reverse=True)
    return [c for _m, c in cands]


def resolve_campaign(campaign_dir: str | Path | None) -> tuple[Path | None, bool]:
    """Resolve WHICH campaign a read applies to, refusing to guess (R4).

    Returns ``(path, ambiguous)``. Exactly one campaign, or an explicit
    ``--campaign``, resolves cleanly. With several live campaigns and no explicit
    choice the answer is ``(None, True)``: silently reading the newest one graded a
    batch against ANOTHER track's history the moment two miners ran in parallel.
    """
    if campaign_dir:
        return Path(campaign_dir), False
    cands = list_campaigns()
    if not cands:
        return None, False
    if len(cands) == 1:
        return cands[0], False
    return None, True


def _latest_campaign() -> Path | None:
    """Newest campaigns/*/CURRENT.json by mtime (None when there are none).

    DEPRECATED for scoped reads: kept only for callers that explicitly want "the
    most recently touched track" and cannot be pointed at another one. Everything
    that writes state or grades a batch must use :func:`resolve_campaign`, which
    refuses to guess when several campaigns are live.
    """
    cands = list_campaigns()
    return cands[0] if cands else None


def _campaign_block(campaign_dir: str | Path | None) -> dict[str, Any]:
    """Verify the campaign snapshot and surface escape directives.

    R4: with several campaigns the briefing reports AMBIGUOUS and names the
    candidates instead of silently reading whichever was touched last. It stays a
    read-only briefing (exit 0) - a briefing that refuses to run is useless - but
    no number printed is allowed to come from a guessed track.
    """
    from wqb_harness import state_gov

    camp, ambiguous = resolve_campaign(campaign_dir)
    if camp is None:
        cands = [p.name for p in list_campaigns()]
        return {
            "campaign": "AMBIGUOUS" if ambiguous else "NONE",
            "sha256_ok": False, "rows": 0, "directives": [],
            "ambiguous": ambiguous, "candidates": cands,
        }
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

    camp, _ambiguous = resolve_campaign(campaign_dir)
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


def _stale_block() -> dict[str, Any]:
    """Zero-network freshness hint for the local caches the paper paths depend on.

    R5: the old daemon refreshed these every 30s and hid how stale they could get.
    A single read-only line in the briefing is enough: it names the age and the
    exact command to run, and it disappears as soon as the data is fresh.
    """
    from datetime import datetime, timezone

    from wqb_harness.core.config import load_settings

    cfg = load_settings()
    limit_days = int((cfg.get("datafields_cache") or {}).get("stale_days", 14))
    oldest: tuple[str, int] | None = None
    try:
        from wqb_harness.core.storage import StorageManager

        st = StorageManager(config=cfg)
        with st._connect() as conn:
            row = conn.execute(
                "SELECT MAX(updated_at) AS newest, COUNT(1) AS n FROM datafields_cache"
            ).fetchone()
        newest = str((row or {})["newest"] or "") if row is not None else ""
        count = int((row or {})["n"] or 0) if row is not None else 0
        if count == 0:
            oldest = ("datafields_cache=EMPTY", 0)
        elif newest:
            stamp = str(newest).replace(" ", "T")
            try:
                seen = datetime.fromisoformat(stamp)
                if seen.tzinfo is None:
                    seen = seen.replace(tzinfo=timezone.utc)
                age = (datetime.now(timezone.utc) - seen).days
            except ValueError:
                age = 0
            if age >= limit_days:
                oldest = (f"datafields_cache={age}d old", age)
    except Exception:  # noqa: BLE001 - a freshness hint must never break a briefing
        oldest = None
    if oldest is None:
        return {}
    return {
        "line": (
            "stale=" + oldest[0]
            + " -> uv run wqb state sync-fields --targets <REGION>/<DELAY>/<UNIVERSE>"
        ),
    }


def _budget_mix(campaign_dir) -> dict[str, Any]:
    """§3: 70% new seeds / 30% near-line rescue, measured from the ledger.

    Pure polishing is the failure mode this guards: a pool that spends every leg
    on repair never discovers a new family, and one that never repairs burns legs
    on seeds that were one surgery away.
    """
    from wqb_harness.brief import resolve_campaign as _rc

    camp, _ambiguous = _rc(campaign_dir)
    if camp is None:
        return {}
    idx = Path(camp) / "alpha-index.tsv"
    if not idx.is_file():
        return {}
    try:
        lines = idx.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    if not lines:
        return {}
    header = lines[0].split("\t")
    if "mode" not in header:
        return {}
    col = header.index("mode")
    explore = repair = other = 0
    for line in lines[1:]:
        cells = line.split("\t")
        if col >= len(cells):
            continue
        mode = cells[col].strip().lower()
        if mode in {"explore", "diagnose", "probe"}:
            explore += 1
        elif mode in {"repair", "upgrade_full", "robust"}:
            repair += 1
        elif mode:
            other += 1
        # Rows written before the lineage column existed have an EMPTY mode. They
        # are unattributable, not "rescue work" - counting them as rescue made a
        # fresh track look 97% over-polished.
    total = explore + repair + other
    if not total:
        return {}
    share = explore / total
    return {
        "explore_legs": explore,
        "rescue_legs": repair + other,
        "explore_share": share,
        "note": "" if 0.6 <= share <= 0.8 else "OUT_OF_BAND(70/30)",
    }


def _rotation_check(campaign_dir) -> list[str]:
    """L2: same-library rotation red line, read from the ledger only.

    Two deterministic triggers, both from Post 42525132903831:

      1. three independent representatives all above 0.75 ProdCorr;
      2. nothing at NEXT_ROUND_REPAIR or better across ENOUGH COVERAGE.

    The second one used to be a bare row count (>= 48), which is a claim about
    effort rather than about coverage. It now requires >= 20 EVIDENTIAL rows
    (TECH_FAIL and DROP_HARD excluded - neither measured a direction) AND >= 3
    operator themes AND >= 2 neutralisation axes. Short of that the briefing emits
    NOT_READY_FOR_EXHAUSTION and lists what is still untried. This only moves
    compute; it never writes a permanent death (that is L3, behind a human).
    """
    from wqb_harness.brief import resolve_campaign as _rc

    camp, _ambiguous = _rc(campaign_dir)
    if camp is None:
        return []
    idx = Path(camp) / "alpha-index.tsv"
    if not idx.is_file():
        return []
    try:
        lines = idx.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return []
    if not lines:
        return []
    header = lines[0].split("\t")
    # Without the routing column there is no verdict to read, and "no candidate
    # above repair" would be a fabricated claim about a legacy ledger.
    if "next_action" not in header:
        return []
    rows = [dict(zip(header, ln.split("\t"))) for ln in lines[1:]]

    alerts: list[str] = []
    high_pc = 0
    for row in rows:
        try:
            pc = float(row.get("prod_corr") or "")
        except (TypeError, ValueError):
            continue
        if pc > 0.75:
            high_pc += 1
    if high_pc >= 3:
        alerts.append(f"prod_corr>0.75 on {high_pc} representatives -> change library")

    # L2 (revision 3) - TWO defects in the old bare row-count trigger:
    #  1. it counted EVERY row, including TECH_FAIL (the simulator never ran) and
    #     DROP_HARD (a structural rejection: units / concentration / turnover).
    #     Those are not evidence about a direction, so a run of timeouts could
    #     "exhaust" a healthy library;
    #  2. it asked only "are there 48 rows", never "how much of the space was
    #     actually covered". 120 legs down ONE operator family is not exhaustion,
    #     it is one road with a wall at the end.
    from wqb_harness.core.dead_claim import coverage, evidential_rows, missing_dimensions
    from wqb_harness.core.dead_claim import MIN_EVIDENCE_ROWS

    evidential = evidential_rows(camp)
    cov = coverage(camp)
    productive = {"PROMOTE_FULL", "NEXT_ROUND_REPAIR"}
    nothing_useful = not any(
        str(r.get("next_action") or "") in productive for r in evidential
    )
    if nothing_useful and len(evidential) >= MIN_EVIDENCE_ROWS:
        gaps = missing_dimensions(cov)
        if not gaps:
            alerts.append(
                "FROZEN_READY {} evidential legs across {} themes / {} neutralization(s) "
                "with no repair-or-better candidate -> change library".format(
                    cov["sample_n"], cov["theme_count"], cov["neutralization_count"],
                )
            )
        else:
            # The operator asked to rotate before the space was covered. Say what is
            # still untried instead of agreeing - that IS the difference between a
            # justified rotation and giving up early.
            alerts.append(
                "NOT_READY_FOR_EXHAUSTION "
                + "; ".join(gaps)
                + " -> keep exploring (only {} evidential legs so far)".format(
                    cov["sample_n"],
                )
            )
    return alerts


def _near_gate_repair_active(camp, cfg, batches) -> bool:
    """L2 exemption: is a legitimate near-gate repair still in progress?

    The stall counter answers "did the last N batches produce anything?", but a
    repair round is BY DESIGN a batch that mostly fails: it exists because the
    parent was already at the repair tier and is being pushed over the line. If
    the parent reached NEXT_ROUND_REPAIR and still has rounds left under
    precheck_repair_max_rounds, the axis is being worked - freezing it would
    sabotage the one seed closest to paying for itself.
    """
    from wqb_harness.ledger_digest import read_index_rows

    eg = cfg.get("expression_gate") or {}
    max_rounds = int(eg.get("precheck_repair_max_rounds", 2))
    rows = read_index_rows(camp)
    if not rows:
        return False
    # Any parent that ever reached the repair tier is a live candidate; count how
    # many repair BATCHES it has spent and compare against the cap.
    productive_parents = {
        str(r.get("alpha_id") or "")
        for r in rows
        if str(r.get("next_action") or "") in {"NEXT_ROUND_REPAIR", "PROMOTE_FULL"}
    }
    productive_parents.discard("")
    if not productive_parents:
        return False
    repair_batches = {owner: set() for owner in productive_parents}
    for row in rows:
        if str(row.get("mode") or "").strip().lower() != "repair":
            continue
        owner = str(row.get("parent_alpha_id") or row.get("alpha_id") or "")
        if owner in repair_batches:
            repair_batches[owner].add(str(row.get("batch") or "?"))
    for _parent, spent in repair_batches.items():
        if len(spent) < max_rounds:
            return True
    return False


def _freeze_current_axis(camp, batches, streak: int, pivot_n: int,
                        target_key: str | None = None) -> str:
    """Freeze the stalled axis; return its label.

    When ``target_key`` is supplied (the per-axis streak's axis), freeze exactly
    that axis. Otherwise fall back to the most common signature among the rows
    of the trailing batches (legacy callers).
    """
    from collections import Counter

    from wqb_harness.core.axis import axis_key, axis_label, axis_signature
    from wqb_harness.core.axis_freeze import freeze_axis
    from wqb_harness.ledger_digest import read_index_rows

    stalled_keys = {str(b["batch"]) for b in batches[-streak:]}
    sigs: Counter = Counter()
    labels: dict[str, str] = {}
    raw_sigs: dict[str, dict] = {}
    for row in read_index_rows(camp):
        if str(row.get("batch") or "") not in stalled_keys:
            continue
        expr = str(row.get("expression") or "")
        if not expr:
            continue
        sig = axis_signature(expr, {"neutralization": row.get("neutralization")})
        key = axis_key(sig)
        sigs[key] += 1
        labels.setdefault(key, axis_label(sig))
        raw_sigs.setdefault(key, sig)
    if not sigs:
        return ""
    if target_key is not None:
        key = target_key
        if key not in raw_sigs:
            return ""
    else:
        key, _count = sigs.most_common(1)[0]
    out = freeze_axis(
        camp,
        raw_sigs[key],
        reason="{} consecutive batches with no progress (>= {})".format(streak, pivot_n),
        batch_range="{}..{}".format(batches[-streak]["batch"], batches[-1]["batch"]),
        stall_batches=streak,
    )
    return labels[key] if out.get("ok") else ""


def _stall_brake(campaign_dir) -> list[str]:
    """V2 §2.2: the AI anti-spin brake, replacing a low hard cap with two counters.

    Raising the track budget from 100 to 400 is only safe if something ELSE stops
    a track that is going in circles. Two deterministic triggers, both read from the
    ledger's batch column - no token judges this:

      * STALL_WARN  - N batches in a row produced nothing at NEXT_ROUND_REPAIR or
                      better. Warning only: keep exploring, but stop nudging
                      windows/decay parameters, which is what "polishing" looks
                      like when a family has no signal.
      * FORCE_PIVOT - M batches (M > N) with no progress, or the documented
                      same-library red line. The field family / operator skeleton
                      MUST change before another leg is spent.

    Batch boundaries come from the batch column; legs cannot express "3 batches",
    which is exactly why the old escape ladder fired on the wrong quantity.
    """
    from wqb_harness.brief import resolve_campaign as _rc
    from wqb_harness.core.config import load_settings
    from wqb_harness.ledger_digest import batch_progress

    camp, _ambiguous = _rc(campaign_dir)
    if camp is None:
        return []
    batches = batch_progress(camp)
    if not batches:
        return []
    # Every reason to stop must be measured, not assumed. A ledger whose rows carry
    # no routing verdict yet (the index was never refreshed) looks like an endless
    # dry spell, so refusing to judge is the only honest answer here.
    if not any(item["actions"] for item in batches):
        return []
    cfg = load_settings()
    esc = cfg.get("escape_ladder") or {}
    warn_n = int(esc.get("stall_warn_batches", 3))
    pivot_n = int(esc.get("stall_pivot_batches", 5))
    # L2 (per-axis): the counter is PER AXIS, not campaign-global. A miner that
    # honestly pivots from a frozen axis A to a fresh axis B must get a fresh
    # 5-batch allowance on B -- otherwise the global streak (6) keeps firing and
    # freezes B on its very first bad batch, emptying the campaign before the
    # L3 coverage gate (3 themes + 2 neutralisations) can ever be met.
    # Walk trailing batches counting only those sharing the SAME not-yet-frozen
    # axis as the newest batch; a productive batch or an axis change resets it.
    from collections import Counter

    from wqb_harness.core.axis import axis_key, axis_signature
    from wqb_harness.core.axis_freeze import read_frozen
    from wqb_harness.ledger_digest import read_index_rows

    all_rows = read_index_rows(camp)
    by_batch: dict[str, list[dict[str, str]]] = {}
    for row in all_rows:
        bk = str(row.get("batch") or "").strip() or "legacy:" + (
            str(row.get("mode") or "").strip().lower() or "?")
        by_batch.setdefault(bk, []).append(row)
    frozen_keys = {str(a.get("key") or "") for a in read_frozen(camp)}

    def _batch_axis_counts(item: dict[str, Any]) -> Counter:
        """Per-axis row counts in one batch (not a set - majority matters)."""
        counts: Counter = Counter()
        for row in by_batch.get(str(item["batch"]), []):
            expr = str(row.get("expression") or "")
            if not expr:
                continue
            sig = axis_signature(expr, {"neutralization": row.get("neutralization")})
            counts[axis_key(sig)] += 1
        return counts

    def _batch_keys(item: dict[str, Any]) -> set[str]:
        return set(_batch_axis_counts(item))

    newest = batches[-1]
    streak = 0
    target_key: str | None = None
    if not newest["productive"]:
        # Pick the MAJORITY axis of the newest batch, excluding already-frozen
        # ones. Alphabetical order used to select a minority/legacy axis when a
        # batch mixed axes or carried one stale frozen leg.
        newest_counts = _batch_axis_counts(newest)
        live = [(axis, n) for axis, n in newest_counts.items() if axis not in frozen_keys]
        target_key = max(live, key=lambda pair: pair[1])[0] if live else None
        if target_key is not None:
            for item in reversed(batches):
                if item["productive"]:
                    break
                if target_key not in _batch_keys(item):
                    break  # pivot to another axis -> fresh allowance
                streak += 1
    # L2: a near-gate repair in progress is NOT a stall. If the trailing batches
    # spent their legs on a parent that already produced NEXT_ROUND_REPAIR and
    # still has rounds left, the axis is being worked, not abandoned - counting
    # those as "no progress" would freeze the one axis that is closest to paying.
    if _near_gate_repair_active(camp, cfg, batches):
        return []

    alerts: list[str] = []
    if streak >= pivot_n:
        # Write the freeze while we are here: the briefing is where the counter
        # fires, so leaving the ledger to some later command would mean the hard
        # gate in precheck almost never had anything to read.
        _frozen = _freeze_current_axis(camp, batches, streak, pivot_n, target_key)
        alerts.append(
            f"FORCE_PIVOT {streak} batches with no NEXT_ROUND_REPAIR or better "
            f"(>= {pivot_n}); change field family / operator skeleton before "
            "spending another leg"
            + (f" [axis FROZEN: {_frozen}]" if _frozen else "")
        )
    elif streak >= warn_n:
        alerts.append(
            f"STALL_WARN {streak} batches with no progress (>= {warn_n}); stop "
            "tuning windows and decay, change the axis"
        )
    return alerts


def _next_action_tally(campaign_dir) -> dict[str, int]:
    """Count the 5-tier routing verdicts already recorded in alpha-index.tsv."""
    from wqb_harness.brief import resolve_campaign as _rc

    camp, _ambiguous = _rc(campaign_dir)
    if camp is None:
        return {}
    idx = Path(camp) / "alpha-index.tsv"
    if not idx.is_file():
        return {}
    try:
        lines = idx.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    if not lines:
        return {}
    header = lines[0].split("\t")
    if "next_action" not in header:
        return {}
    col = header.index("next_action")
    tally: dict[str, int] = {}
    for line in lines[1:]:
        cells = line.split("\t")
        if col >= len(cells):
            continue
        val = cells[col].strip()
        if not val:
            continue
        tally[val] = tally.get(val, 0) + 1
    return tally


def _pending_drafts(campaign_dir) -> list[str]:
    """Drafts sitting in the campaign that no batch ever ran.

    A written `batch_draft_b7.json` that was never simulated used to be invisible:
    the next session read CURRENT.json, saw a spent budget, and concluded the batch
    had run - or simply never noticed it. Listing them here costs one glob and
    turns a silent orphan into an explicit next command.
    """
    from wqb_harness.brief import resolve_campaign as _rc  # self-import safe: read-only

    camp, _ambiguous = _rc(campaign_dir)
    if camp is None or not Path(camp).is_dir():
        return []
    drafts = sorted(Path(camp).glob("batch_draft_*.json"))
    if not drafts:
        return []
    # A draft counts as consumed only when some batch record NAMES it. Falling
    # back to matching the file name pattern is wrong: batches are numbered
    # globally (batch_007_results.json), so "draft b7" and "batch 7" are unrelated.
    consumed: set[str] = set()
    batch_exprs: list[set[str]] = []
    for res_file in Path(camp).glob("batches/batch_*_results.json"):
        try:
            payload = json.loads(res_file.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if not isinstance(payload, dict):
            continue
        name = str(payload.get("draft_file") or "")
        if name:
            consumed.add(name)
        batch_exprs.append({
            str(r.get("expression") or "") for r in (payload.get("results") or [])
            if isinstance(r, dict)
        })
    pending: list[str] = []
    for draft in drafts:
        if draft.name in consumed:
            continue
        # Legacy batches wrote no draft_file. For those, a draft is consumed when
        # every expression it declares already appears in one batch record.
        try:
            doc = json.loads(draft.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            pending.append(draft.name)
            continue
        exprs = [
            str(it.get("expression") if isinstance(it, dict) else it or "")
            for it in (doc.get("batch") or doc.get("expressions") or [])
        ]
        live = {e for e in exprs if e and not e.startswith("#")}
        if live and any(live <= s for s in batch_exprs):
            continue
        pending.append(draft.name)
    return pending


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


def _action_queue_block(campaign_dir) -> dict[str, Any]:
    if not campaign_dir:
        return {}
    try:
        from wqb_harness.core.action_queue import build_action_queue
        return build_action_queue(campaign_dir)
    except Exception:
        return {}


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
        "stale": _stale_block(),
        "pending_drafts": _pending_drafts(campaign_dir),
        "next_actions": _next_action_tally(campaign_dir),
        "budget_mix": _budget_mix(campaign_dir),
        "rotation": _rotation_check(campaign_dir),
        # V2 §2.2: the anti-spin brake that makes a 400-leg budget safe.
        "stall": _stall_brake(campaign_dir),
        "action_queue": _action_queue_block(campaign_dir),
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
    # R5: zero-network staleness hint (local cache + KB), printed only when it is
    # actually stale so the normal briefing stays a 6-line answer.
    stale = brief.get("stale") or {}
    if stale.get("line"):
        lines.append(stale["line"])
    if camp.get("ambiguous"):
        lines.append(
            "campaign_ambiguous=1 candidates="
            + ",".join(str(c) for c in (camp.get("candidates") or [])[:4])
            + " -> pass --campaign <dir>"
        )
    if camp.get("directives"):
        lines.append("escape=" + ",".join(str(d) for d in camp["directives"]))
    pending = brief.get("pending_drafts") or []
    if pending:
        lines.append(
            "pending_drafts=" + ",".join(pending[:3])
            + " -> uv run wqb sim --campaign <dir> --draft campaigns/<dir>/"
            + pending[0]
        )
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
    # V2: the routing tally. Without it the operator sees raw Sharpes and has to
    # re-derive which of the five tiers each candidate belongs to - which is exactly
    # how four modules ended up disagreeing about the same seed.
    gate_tally = brief.get("next_actions") or {}
    if gate_tally:
        lines.append(
            "next_actions="
            + " ".join(k + ":" + str(v) for k, v in sorted(gate_tally.items()))
        )
    mix = brief.get("budget_mix") or {}
    if mix:
        lines.append(
            "budget_mix explore={}/{} ({:.0%}) rescue={}{}".format(
                mix.get("explore_legs", 0),
                int(mix.get("explore_legs", 0)) + int(mix.get("rescue_legs", 0)),
                float(mix.get("explore_share") or 0.0),
                mix.get("rescue_legs", 0),
                (" " + str(mix["note"])) if mix.get("note") else "",
            )
        )
    for alert in (brief.get("rotation") or []):
        lines.append("rotate_library=" + str(alert))
    # V2 §2.2: STALL_WARN / FORCE_PIVOT. Printed next to the rotation red line
    # because it answers the same operator question - "is this track still alive?"
    for alert in (brief.get("stall") or []):
        lines.append("stall=" + str(alert))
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
    aq = brief.get("action_queue") or {}
    if aq:
        from wqb_harness.core.action_queue import render_action_queue_lines
        lines.extend(render_action_queue_lines(aq))
    lines.append("next=" + brief["next"])
    return lines


__all__ = ["build_brief", "render_brief"]
