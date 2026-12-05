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

def _enforce_track_budget(
    camp: Path, incoming_legs: int, *, max_legs: int | None,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """FIX(V5): single budget gate — default cap, no escalation, polish cap.

    Returns either {"ok": True, "budget": ..., "max_legs": ..., "used_legs": ...}
    or {"ok": False, "stage": "budget", "code": ...}.
    """
    sim_cfg = cfg.get("simulation") or {}
    default_cap = int(sim_cfg.get("default_track_max_legs", 40))
    default_polish = int(sim_cfg.get("default_max_polish_legs_per_seed", 8))
    budget = _read_budget(camp)
    existing = int(budget.get("max_legs", 0) or 0)
    requested = int(max_legs) if max_legs is not None else default_cap
    if requested <= 0:
        requested = default_cap

    if existing > 0:
        # Only an EXPLICIT larger --max-legs is an escalation attempt; when the
        # caller omits max_legs we simply honour the already-initialized budget.
        if max_legs is not None and requested > existing:
            return {
                "ok": False, "stage": "budget", "code": "BUDGET_ESCALATION_FORBIDDEN",
                "used_legs": int(budget.get("used_legs", 0) or 0),
                "max_legs": existing, "requested_max_legs": requested,
            }
        effective = min(requested, existing)
    else:
        effective = min(requested, default_cap)
    budget["max_legs"] = effective
    budget.setdefault("max_polish_legs_per_seed", default_polish)
    budget.setdefault("used_legs", 0)
    _write_budget(camp, budget)
    used = int(budget.get("used_legs", 0) or 0)
    if used + int(incoming_legs) > effective:
        return {
            "ok": False, "stage": "budget", "code": TRACK_BUDGET_EXHAUSTED,
            "next_action": "CLOSE_TRACK_AND_REPORT",
            "used_legs": used, "max_legs": effective, "batch_legs": int(incoming_legs),
        }
    return {
        "ok": True, "budget": budget, "max_legs": effective, "used_legs": used,
    }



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
    precheck_token: str | dict[str, Any] | None = None,  # consumed just before submit
    token_channel: str = "RA",
    token_mode: str = "explore",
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
    # P1 §3.2 / V5: single fail-closed budget gate, BEFORE precheck/network.
    # In repair mode the incoming leg count must also respect the per-parent
    # polish cap; the helper enforces the track-level ceiling and no-escalation.
    _bg = _enforce_track_budget(camp, len(expressions), max_legs=max_legs, cfg=cfg)
    if not _bg["ok"]:
        return _bg
    if mode == "repair":
        _polish_cap = int(_bg["budget"].get("max_polish_legs_per_seed", 8))
        if len(expressions) > _polish_cap:
            return {
                "ok": False, "stage": "budget", "code": "POLISH_LEGS_PER_SEED_EXCEEDED",
                "used_legs": _bg["used_legs"], "max_legs": _bg["max_legs"],
                "batch_legs": len(expressions), "polish_cap": _polish_cap,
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
        strict_catalogue=bool(live), campaign_dir=camp,
    )
    if not report.ok:
        return {
            "ok": False, "stage": "precheck",
            "rejected": report.rejected, "total": report.total,
            # FIX(#1): batch-level gate errors (cooldown/hot/template) must
            # surface too — never an empty errors=[] on a precheck FAILED.
            "errors": ([e for i in report.items for e in i.errors]
                       + list(report.batch_errors)),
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

    # P1 §3.2: re-check with the EXACT accepted count after precheck/prune.
    # Read-only: one batch writes CURRENT.json exactly once (in _bg above).
    budget = _read_budget(camp)
    _max_legs = int(budget.get("max_legs", _bg["max_legs"]) or _bg["max_legs"])
    _used_legs = int(budget.get("used_legs", _bg["used_legs"]) or 0)
    if live and _max_legs > 0 and _used_legs + len(accepted) > _max_legs:
        return {
            "ok": False, "stage": "budget", "code": TRACK_BUDGET_EXHAUSTED,
            "next_action": "CLOSE_TRACK_AND_REPORT",
            "used_legs": _used_legs, "max_legs": _max_legs, "batch_legs": len(accepted),
        }

    _slot_timeout_s = float((cfg.get("expression_gate") or {}).get("sim_slot_timeout_s", 120.0))
    _slots_needed = 2 if settings.region.upper() == "GLB" else 1

    _token_consumed = False

    def _consume_token() -> None:
        """FIX(#1/#5): consume the one-time precheck token only after ALL gates
        (budget/pack/slot) have passed and the real submit is about to run.
        """
        nonlocal _token_consumed
        if precheck_token is None or not live or _token_consumed:
            return
        from wqb_harness.core.precheck_token import verify_token
        _ok, _reason = verify_token(
            precheck_token, str(draft_path), channel=token_channel,
            mode=token_mode, consume=True,
        )
        if not _ok:
            raise RuntimeError(f"precheck token rejected at submit time: {_reason}")
        _token_consumed = True

    def _submit_chunk(chunk: list[str]) -> None:
        """Submit one chunk under ``_slots_needed`` semaphore slot(s)."""
        if _sem is None:
            _consume_token()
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
            # Token is consumed INSIDE the slot context: a slot timeout/denial
            # must never burn the precheck token.
            _consume_token()
            all_results.extend(adapter.submit_multi_simulation(chunk, settings))

    all_results: list[SimResult] = []
    for chunk in chunks:
        try:
            _submit_chunk(chunk)
        except TimeoutError as exc:
            # Fail closed: no slot means no submission, never a silent queue-jump.
            return {"ok": False, "stage": "slot", "errors": [str(exc)]}
        except RuntimeError as exc:
            # Token rejected at submit time -> fail closed before any quota burn.
            return {"ok": False, "stage": "precheck_token", "errors": [str(exc)]}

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
