"""Step 3: three-stage concurrent simulation runner (thin orchestration).

Pipeline: precheck (ast_sandbox) -> simulate (injectable adapter, dry-run by default)
-> raw results JSON on disk. stdout carries only a compact TSV; no big JSON/PnL
ever reaches the console. Live mode is a deliberate swap of ``adapter``; this
module never submits an alpha and never auto-authorizes anything.
"""
import json
import os
from pathlib import Path
from typing import Any

from wqb_harness.ast_sandbox import precheck_batch, record_fingerprint
from wqb_harness.core.batch_policy import batch_bounds, chunk_expressions
from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimSettings, SimResult
from wqb_harness.core.task_exchange import atomic_write_text
from wqb_harness.ledger_digest import refresh_index


# P1 §3.2: single-track hard budget. Stored in CURRENT.json["extra"]["budget"]
# so the snapshot SHA256 (and all existing state governance) stays authoritative.
TRACK_BUDGET_EXHAUSTED = "TRACK_BUDGET_EXHAUSTED"


def _current_path(camp: Path) -> Path:
    return camp / "CURRENT.json"


def _read_budget(camp: Path) -> dict[str, int]:
    path = _current_path(camp)
    if not path.is_file():
        return {}
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
        extra = doc.get("extra") or {}
        budget = extra.get("budget") or {}
        if isinstance(budget, dict):
            return dict(budget)
    except (OSError, ValueError):
        pass
    return {}


def _write_budget(camp: Path, budget: dict[str, int]) -> None:
    """Write budget into CURRENT.json body then recompute SHA256 (fail-closed)."""
    import hashlib

    from wqb_harness.core.task_exchange import atomic_write_text

    path = _current_path(camp)
    doc = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    extra = doc.get("extra") or {}
    extra["budget"] = budget
    doc["extra"] = extra
    doc.pop("sha256", None)
    doc["campaign"] = camp.name
    doc.setdefault("alpha_index", {})
    doc.setdefault("do_not_reload", ["batches/", "pnl_store/"])
    body = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)
    if len(body.encode("utf-8")) > 20 * 1024:
        raise ValueError("CURRENT.json body exceeds 20KB after budget update")
    doc["sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    atomic_write_text(path, json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2))


def _draft_expressions(draft: dict[str, Any]) -> list[str]:
    raw = draft.get("expressions")
    if raw is None:
        raw = [
            item.get("expression", "") if isinstance(item, dict) else str(item)
            for item in (draft.get("batch") or [])
        ]
    return [str(e) for e in raw]


def _settings_from_draft(draft: dict[str, Any], cfg: dict[str, Any]) -> SimSettings:
    sim = dict(cfg.get("simulation") or {})
    sim.update(draft.get("settings") or {})
    # BUGFIX: `simulation_mode` used to be dropped here. A draft that asked for
    # QUICK was silently simulated as FULL, burning ~10x the quota for the same
    # candidate set. Only SimSettings' explicit kwargs survive, so read it from the
    # merged mapping (cfg `simulation.default_mode` is the documented default) and
    # pass it through. MD5 fingerprints intentionally exclude it (schema.py), so
    # dedup behaviour is unchanged.
    mode = str(
        sim.get("simulation_mode")
        or sim.get("default_mode")
        or "QUICK"
    ).strip().upper()
    return SimSettings(
        region=str(sim.get("region", "USA")),
        universe=str(sim.get("universe", "TOP3000")),
        delay=int(sim.get("delay", 1)),
        neutralization=str(sim.get("neutralization", "SUBINDUSTRY")),
        decay=int(sim.get("decay", 0)),
        truncation=float(sim.get("truncation", 0.08)),
        max_trade=str(sim.get("max_trade", "OFF")),
        simulation_mode=mode,
        visualization=bool(sim.get("visualization", mode != "QUICK")),
    )


def run_sim(
    campaign_dir: str | Path,
    draft_path: str | Path,
    *,
    channel: str = "RA",
    cfg: dict[str, Any] | None = None,
    adapter: Any | None = None,
    history_storage: Any | None = None,
    fingerprint_db: str | Path | None = None,
    allow_ppa_dual: bool = False,
    live: bool = False,
    db: str | Path | None = None,
    mode: str = "probe",  # FIX(ced11a4-audit): forward precheck mode
    slot_token_dir: Path | None = None,  # live-only: override the shared slot dir
    sim_mode: str | None = None,  # explicit QUICK|FULL override for this batch
    max_legs: int | None = None,  # P1 §3.2: first write/update budget.max_legs
) -> dict[str, Any]:
    """Run one campaign batch end-to-end and return a compact summary.

    ``adapter`` must expose ``submit_multi_simulation(expressions, settings)``.
    When omitted, DryRunWQBAdapter is used (0 API / 0 quota).
    """
    cfg = cfg if cfg is not None else load_settings()
    camp = Path(campaign_dir)
    if live and history_storage is None:
        # BUGFIX: storage used to be created ONLY when --db was passed, so a default
        # live run had no inflight-batches row and no MD5 history. A EUR batch that
        # timed out at progress 0.35 could therefore never be resumed: the parent was
        # cancelled and its completed children were lost. StorageManager already
        # defaults to the standard state DB, so always wire it in live mode.
        from wqb_harness.core.storage import StorageManager

        history_storage = StorageManager(db_path=db, config=cfg)
    batches_dir = camp / "batches"
    batches_dir.mkdir(parents=True, exist_ok=True)
    draft = json.loads(Path(draft_path).read_text(encoding="utf-8-sig"))
    expressions = _draft_expressions(draft)
    # P1 §3.2: early fail-closed budget check, BEFORE precheck/network.
    # len(expressions) is a safe upper bound; the post-precheck check uses the
    # exact accepted count if the draft size changes under repair.
    budget = _read_budget(camp)
    if max_legs is not None:
        budget["max_legs"] = int(max_legs)
        budget.setdefault("max_polish_legs_per_seed", 8)
        budget.setdefault("used_legs", 0)
        _write_budget(camp, budget)
    _max_legs = int(budget.get("max_legs", 0) or 0)
    _used_legs = int(budget.get("used_legs", 0) or 0)
    if live and _max_legs > 0 and _used_legs + len(expressions) > _max_legs:
        return {
            "ok": False, "stage": "budget", "code": TRACK_BUDGET_EXHAUSTED,
            "next_action": "CLOSE_TRACK_AND_REPORT",
            "used_legs": _used_legs, "max_legs": _max_legs, "batch_legs": len(expressions),
        }
    settings = _settings_from_draft(draft, cfg)
    if sim_mode is not None:
        # The batch mode decides which checks the platform even reports, so this
        # must be settled BEFORE the MD5/skeleton scope is computed below.
        _m = str(sim_mode).strip().upper()
        settings = settings.model_copy(
            update={"simulation_mode": _m, "visualization": _m != "QUICK"}
        )

    # Stage 1: deterministic precheck (fail-closed).
    report = precheck_batch(
        draft, channel=channel, cfg=cfg, allow_ppa_dual=allow_ppa_dual,
        fingerprint_db=fingerprint_db, history_storage=history_storage, mode=mode,
    )
    if not report.ok:
        return {
            "ok": False, "stage": "precheck",
            "rejected": report.rejected, "total": report.total,
            "errors": [e for i in report.items for e in i.errors],
        }

    accepted = [i.repaired_expression or i.expression for i in report.items]
    # Stage 2: pack into legal batch windows and simulate.
    if adapter is None:
        if live:
            # Explicit opt-in only: real network + quota. Keyword args required.
            from wqb_harness.core.auth import create_session_cached, invalidate_session_cache
            from wqb_harness.core.wqb_adapter import WQBAdapter

            session = create_session_cached(cfg)
            adapter = WQBAdapter(config=cfg, storage=history_storage, session=session)

            # 401 -> drop the shared session cache and re-login exactly once.
            def _reauth_once() -> None:
                invalidate_session_cache()
                with adapter._session_lock:
                    adapter.session = None
                    adapter.session = create_session_cached(cfg)

            adapter._force_reauthenticate = _reauth_once
        else:
            from wqb_harness.core.dry_run_adapter import DryRunWQBAdapter

            adapter = DryRunWQBAdapter(data_dir=camp, config=cfg)
    _min, _default, max_size = batch_bounds(cfg, settings.region)
    chunks, _remainder = chunk_expressions(accepted, max_size, min_size=_min)
    if _remainder:
        return {
            "ok": False, "stage": "pack",
            "errors": [f"sub-minimum remainder cannot be simulated: {_remainder}"],
        }
    # Live submissions take a cross-process slot first (GLB multi-sim counts as
    # 2 slots, everything else 1). DryRun never touches the token dir.
    _sem = None
    if live:
        from wqb_harness.core.sim_slot_semaphore import SimSlotSemaphore

        _eg = cfg.get("expression_gate") or {}
        _sem = SimSlotSemaphore(
            max_slots=int(_eg.get("max_global_sim_slots", 8)),
            stale_after_s=float(_eg.get("sim_slot_stale_after_s", 900.0)),
            token_dir=slot_token_dir,
        )

    # P1 §3.2: fail-closed budget check BEFORE any network request.
    # FIX(68ee2fa): the max_legs normalization + _write_budget already ran at the
    # top of run_sim; re-reading here only refreshes in-memory state. Do NOT write
    # CURRENT.json again (one batch must produce a single budget write).
    budget = _read_budget(camp)
    _max_legs = int(budget.get("max_legs", 0) or 0)
    _used_legs = int(budget.get("used_legs", 0) or 0)
    if live and _max_legs > 0 and _used_legs + len(accepted) > _max_legs:
        return {
            "ok": False, "stage": "budget", "code": TRACK_BUDGET_EXHAUSTED,
            "next_action": "CLOSE_TRACK_AND_REPORT",
            "used_legs": _used_legs, "max_legs": _max_legs, "batch_legs": len(accepted),
        }

    _slot_timeout_s = float((cfg.get("expression_gate") or {}).get("sim_slot_timeout_s", 120.0))
    _slots_needed = 2 if settings.region.upper() == "GLB" else 1

    def _submit_chunk(chunk: list[str]) -> None:
        """Submit one chunk under ``_slots_needed`` semaphore slot(s)."""
        if _sem is None:
            all_results.extend(adapter.submit_multi_simulation(chunk, settings))
            return
        # BUG-A: acquire all required slots atomically. Nested slot() contexts
        # deadlocked when two GLB workers each held 1 of 2 global slots.
        with _sem.slots(_slots_needed, timeout_s=_slot_timeout_s) as got:
            if len(got) < _slots_needed:
                raise TimeoutError(
                    f"only {len(got)} of {_slots_needed} global sim slots free "
                    f"within {_slot_timeout_s}s"
                )
            all_results.extend(adapter.submit_multi_simulation(chunk, settings))

    all_results: list[SimResult] = []
    for chunk in chunks:
        try:
            _submit_chunk(chunk)
        except TimeoutError as exc:
            # Fail closed: no slot means no submission, never a silent queue-jump.
            return {"ok": False, "stage": "slot", "errors": [str(exc)]}

    # Stage 3: persist facts on disk (raw JSON), compact summary to caller.
    batch_no = len(list(batches_dir.glob("batch_*_results.json"))) + 1
    raw_path = batches_dir / f"batch_{batch_no:03d}_results.json"
    payload = {
        "batch": batch_no,
        "channel": channel,
        "mode": type(adapter).__name__,
        "settings": settings.model_dump(mode="json"),
        "results": [r.model_dump(mode="json") for r in all_results],
    }
    atomic_write_text(raw_path, json.dumps(payload, ensure_ascii=False, indent=2))

    # Post-sim: refresh alpha-index.tsv at once, so the caller never has to pick
    # between `wqb digest` and opening the (large) batch JSON just to read
    # Sharpe/Fitness. Pure file -> file; no PnL enters the conversation.
    index = refresh_index(camp)

    # Post-sim: persist fingerprints so later stages never re-burn quota.
    # FIX: only a REAL simulation may pollute the global fingerprint store.
    # DryRun is a free offline rehearsal - persisting it would make the very next
    # `sim --live` on the same draft fail as "duplicate MD5/skeleton".
    if live:
        for item in report.items:
            record_fingerprint(
                item.md5, item.repaired_expression or item.expression,
                fingerprint_db=fingerprint_db, settings=settings,
            )
        # P1 §3.2: account for every submitted leg and refresh CURRENT.json.
        budget = _read_budget(camp)
        if budget:
            budget["used_legs"] = int(budget.get("used_legs", 0) or 0) + len(all_results)
            _write_budget(camp, budget)

    return {
        "ok": True,
        "batch": batch_no,
        "simulated": len(all_results),
        "results_file": str(raw_path.relative_to(camp)),
        "index_file": index["index_file"],
        "index_rows": index["rows"],
        "channel": channel,
        "mode": type(adapter).__name__,
    }


__all__ = ["run_sim"]
