"""Step 3: three-stage concurrent simulation runner (thin orchestration).

Pipeline: precheck (ast_sandbox) -> simulate (injectable adapter, dry-run by default)
-> raw results JSON on disk. stdout carries only a compact TSV; no big JSON/PnL
ever reaches the console. Live mode is a deliberate swap of ``adapter``; this
module never submits an alpha and never auto-authorizes anything.
"""
import json
import os
import re
import time
from contextlib import contextmanager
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
# Compatibility aliases for the runtime-guardrails contract (a9fd9ca3 patch).
DRY_RUN_BLOCKED_IN_LIVE_CAMPAIGN = "DRY_RUN_IN_LIVE_CAMPAIGN"
PROBE_BUDGET_EXHAUSTED = "PROBE_LEGS_EXHAUSTED"


@contextmanager
def _campaign_write_lock(camp: Path):
    """Millisecond-level exclusive directory lock; NEVER held during network I/O."""
    camp.mkdir(parents=True, exist_ok=True)
    fh = (camp / ".campaign_write.lock").open("a+b")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0, os.SEEK_END)
            if fh.tell() == 0:
                fh.write(b"\x00"); fh.flush()
            while True:
                try:
                    fh.seek(0); msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1); break
                except OSError:
                    time.sleep(0.05)
            try:
                yield
            finally:
                fh.seek(0); msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:  # pragma: no cover - POSIX path
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


def _locked_refresh_index(camp: Path) -> dict[str, Any]:
    with _campaign_write_lock(camp):
        return refresh_index(camp)


def _claim_batch_no(batches_dir: Path) -> int:
    """Atomically claim a unique batch number; a deleted batch is never reused."""
    batches_dir.mkdir(parents=True, exist_ok=True)
    used: list[int] = []
    for pattern in ("batch_*_results.json", "batch_*_claim.json"):
        for path in batches_dir.glob(pattern):
            m = re.match(r"batch_(\d+)_(?:results|claim)\.json$", path.name)
            if m:
                used.append(int(m.group(1)))
    n = max(used, default=0) + 1
    while True:
        claim = batches_dir / f"batch_{n:03d}_claim.json"
        try:
            fd = os.open(claim, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            n += 1
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"status": "IN_FLIGHT", "batch": n}, fh)
        return n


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

def _campaign_has_real_records(camp: Path) -> tuple[bool, str]:
    """True when the campaign already holds real (non-DRY) sim evidence.

    Keeps synthetic DryRun results out of a live campaign: a DRY* row in
    alpha-index.tsv would poison ranking and CURRENT.json leg budgets.
    """
    idx = Path(camp) / "alpha-index.tsv"
    if idx.is_file():
        try:
            for line in idx.read_text(encoding="utf-8-sig").splitlines()[1:]:
                cells = line.split("\t")
                aid = cells[0].strip() if cells else ""
                if aid and not aid.upper().startswith("DRY"):
                    return True, "alpha-index.tsv"
        except OSError:
            pass
    batches = Path(camp) / "batches"
    if batches.is_dir():
        for bp in batches.glob("batch_*_results.json"):
            try:
                doc = json.loads(bp.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                continue
            _mode = str(doc.get("mode") or "")
            if _mode == "WQBAdapter" or _mode == "DryRunWQBAdapter":
                pass  # WQBAdapter = real batch; DryRunWQBAdapter falls through to alpha-id check
            elif _mode.startswith("DryRun"):
                continue
            if _mode == "WQBAdapter":
                return True, bp.name
            for res in doc.get("results") or []:
                aid = str(res.get("alpha_id") or "") if isinstance(res, dict) else ""
                if aid and not aid.upper().startswith("DRY"):
                    return True, bp.name
    return False, ""


def _enforce_track_budget(
    camp: Path, incoming_legs: int, *, max_legs: int | None,
    cfg: dict[str, Any], dry_run: bool = False, pool: str = "discovery",
) -> dict[str, Any]:
    """Track budget gate with TWO independent pools (L7).

    ``pool="discovery"`` (default) is spent by explore / diagnose / repair.
    ``pool="audit"`` is the Audit Reserve and is only reachable from the promotion
    path (``--upgrade-full``) and ``--mode robust``. Sharing one pool meant a
    productive exploration phase could starve the very FULL run that would have
    certified a good candidate (exit 42 on the last leg).

    Returns {"ok": True, "budget", "max_legs", "used_legs", "pool"} or
    {"ok": False, "stage": "budget", "code": ...}.
    """
    sim_cfg = cfg.get("simulation") or {}
    default_cap = int(sim_cfg.get("default_track_max_legs", 100))
    reserve_cap = int(sim_cfg.get("audit_reserve_legs", 30))
    default_polish = int(sim_cfg.get("default_max_polish_legs_per_seed", 8))
    default_probe_cap = int(sim_cfg.get("default_max_probe_legs", 2))
    use_audit = str(pool).strip().lower() == "audit"
    cap_key = "audit_max_legs" if use_audit else "max_legs"
    used_key = "audit_used_legs" if use_audit else "used_legs"
    default_for_pool = reserve_cap if use_audit else default_cap

    budget = _read_budget(camp)
    existing = int(budget.get(cap_key, 0) or 0)
    requested = int(max_legs) if max_legs is not None else default_for_pool
    if requested <= 0:
        requested = default_for_pool

    if existing > 0:
        # Only an EXPLICIT larger --max-legs is an escalation attempt; when the
        # caller omits max_legs we simply honour the already-initialized cap.
        if max_legs is not None and requested > existing:
            return {
                "ok": False, "stage": "budget", "code": "BUDGET_ESCALATION_FORBIDDEN",
                "used_legs": int(budget.get(used_key, 0) or 0),
                "max_legs": existing, "requested_max_legs": requested,
                "pool": "audit" if use_audit else "discovery",
            }
        # BUG: this used to be ``effective = min(requested, existing)`` and then
        # WRITE ``effective`` back into CURRENT.json. Passing --max-legs 8 once -
        # a per-batch guard rail, not a track decision - permanently shrank the
        # track cap from 100 to 8, and every later attempt to restore it hit
        # BUDGET_ESCALATION_FORBIDDEN, i.e. the track locked itself out. An
        # already-initialised cap is now the ONLY authority; --max-legs below it
        # is treated purely as this batch's ceiling and never persisted.
        effective = existing
    else:
        effective = min(requested, default_for_pool)
    budget[cap_key] = effective
    # ``max_legs`` stays the canonical discovery key for older readers.
    if not use_audit:
        budget["max_legs"] = effective
    budget.setdefault("max_polish_legs_per_seed", default_polish)
    budget.setdefault("used_legs", 0)
    budget.setdefault("audit_used_legs", 0)
    budget.setdefault("audit_max_legs", reserve_cap)
    budget.setdefault("probe_legs", 0)
    budget.setdefault("max_probe_legs", default_probe_cap)
    # P1-3: a DryRun rehearsal must never mutate the track state.
    if not dry_run:
        _write_budget(camp, budget)
    used = int(budget.get(used_key, 0) or 0)
    # The per-batch guard rail: --max-legs still caps THIS BATCH (incoming legs),
    # even though it never rewrites the track cap. Comparing it against the
    # cumulative ``used`` instead would make any track already past that number
    # permanently unusable, which is the bug this guard exists to avoid.
    batch_ceiling = min(effective, requested)
    if int(incoming_legs) > batch_ceiling:
        return {
            "ok": False, "stage": "budget", "code": "BATCH_CEILING_EXCEEDED",
            "used_legs": used, "max_legs": effective, "batch_legs": int(incoming_legs),
            "batch_ceiling": batch_ceiling,
            "next_action": f"split the batch to <= {batch_ceiling} legs",
            "pool": "audit" if use_audit else "discovery",
        }
    if used + int(incoming_legs) > effective:
        return {
            "ok": False, "stage": "budget", "code": TRACK_BUDGET_EXHAUSTED,
            "next_action": "CLOSE_TRACK_AND_REPORT",
            "used_legs": used, "max_legs": effective, "batch_legs": int(incoming_legs),
            "pool": "audit" if use_audit else "discovery",
        }
    return {
        "ok": True, "budget": budget, "max_legs": effective, "used_legs": used,
        "pool": "audit" if use_audit else "discovery",
    }



def _project_live_results(
    storage: Any,
    results: list[SimResult],
    *,
    camp: Path,
    channel: str,
    dataset_id: str | None = None,
) -> int:
    """P0-1: idempotently project live SimResults into alphas_record.

    One writer, one ledger: the campaign keeps the raw JSON, the SQLite ledger keeps
    the queryable row the Web desk and the submit preflight read. A failure here is
    logged, never raised -- the on-disk facts are already authoritative.
    """
    written = 0
    for res in results:
        if not res.alpha_id:
            continue
        try:
            storage.upsert_campaign_candidate(
                str(res.alpha_id),
                campaign_dir=str(camp),
                expression=str(res.expression or ""),
                region=str(res.settings.region),
                delay=int(res.settings.delay),
                universe=str(res.settings.universe),
                metrics={
                    "sharpe": res.sharpe, "fitness": res.fitness,
                    "turnover": res.turnover, "margin_bps": res.margin_bps,
                    "long_count": res.long_count, "short_count": res.short_count,
                },
                status="SIMULATED",
                self_corr=res.self_corr,
                prod_corr=res.prod_corr,
                channel=str(channel or "RA"),
                dataset_id=dataset_id,
                # R1: the projection must carry WHICH mode produced it. Writing
                # every row as an unqualified fact is what made a QUICK record
                # look like a finished FULL run and dead-locked the promotion.
                simulation_mode=str(
                    getattr(res.settings, "simulation_mode", "") or "FULL"
                ),
            )
            written += 1
        except Exception as exc:  # noqa: BLE001 - ledger projection must not kill a batch
            import logging

            logging.getLogger("wqb_harness.sim_runner").warning(
                "[sim] alphas_record projection failed for %s: %s", res.alpha_id, exc
            )
    return written


def _draft_expressions(draft: dict[str, Any]) -> list[str]:
    raw = draft.get("expressions")
    if raw is None:
        raw = [
            item.get("expression", "") if isinstance(item, dict) else str(item)
            for item in (draft.get("batch") or [])
        ]
    return [str(e) for e in raw]


def _settings_from_draft(
    draft: dict[str, Any], cfg: dict[str, Any], *, channel: str = "RA",
) -> SimSettings:
    draft_sim = draft.get("settings") or {}
    sim = dict(cfg.get("simulation") or {})
    sim.update(draft_sim)
    reg_u = str(sim.get("region", "USA")).strip().upper()
    ch_u = str(channel or "RA").strip().upper()
    # GLB and PPA lack critical checks in QUICK mode -> default directly to FULL
    # unless the draft explicitly requested a simulation_mode.
    explicit_mode = draft_sim.get("simulation_mode")
    if explicit_mode:
        mode = str(explicit_mode).strip().upper()
    elif reg_u == "GLB" or ch_u == "PPA":
        mode = "FULL"
    else:
        mode = str(sim.get("simulation_mode") or sim.get("default_mode") or "QUICK").strip().upper()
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


def _run_chunks_parallel(
    *,
    chunks: list[list[str]],
    submit: Any,
    persist: Any,
    all_results: list[SimResult],
    camp: Path,
    raw_path: Path,
    batches_dir: Path,
    batch_no: int,
    channel: str,
    mode: str,
    adapter: Any,
    parallelism: int,
    pool: str = "discovery",
) -> dict[str, Any]:
    """S3: run independent chunks in a bounded pool, persisting as they land.

    The bound is the ACCOUNT ceiling, not the pool size: every task still takes its
    slot(s) from the cross-process ``SimSlotSemaphore``, so a pool of 4 cannot
    exceed 8 account slots and a GLB task still consumes 2. Persistence is
    serialised under a lock, which keeps the batch file / fingerprints / legs
    monotonic instead of interleaved.
    """
    import threading

    from concurrent.futures import ThreadPoolExecutor, as_completed

    lock = threading.Lock()
    failures: list[str] = []
    completed = 0

    def _one(chunk: list[str]) -> list[SimResult]:
        return submit(chunk)

    # NOTE: this context variable must NOT be called ``pool``. The function already
    # has a ``pool`` parameter (the ACCOUNT being charged: discovery|audit), and the
    # old ``as pool`` shadowed it for the whole block - so the returned "pool" field
    # was a ThreadPoolExecutor repr instead of the account name.
    with ThreadPoolExecutor(max_workers=max(1, int(parallelism))) as executor:
        futures = {executor.submit(_one, chunk): i for i, chunk in enumerate(chunks)}
        for fut in as_completed(futures):
            try:
                produced = fut.result()
            except Exception as exc:  # noqa: BLE001 - one chunk must not kill the rest
                failures.append(str(exc))
                continue
            with lock:
                all_results.extend(produced)
                completed += 1
                persist(produced, partial=completed < len(chunks))
    if failures and not all_results:
        return {"ok": False, "stage": "slot", "errors": failures}
    with lock:
        persist([], partial=False)
    index = _locked_refresh_index(camp)
    return {
        "ok": True,
        # The pool is decided by the caller and forwarded so a parallel AUDIT run
        # still reports (and charges) the right account.
        "pool": str(pool or "discovery").strip().lower(),
        "batch": batch_no,
        "simulated": len(all_results),
        "results_file": str(Path(raw_path).relative_to(camp)),
        "index_file": index["index_file"],
        "index_rows": index["rows"],
        "channel": channel,
        "mode": type(adapter).__name__,
        "parallel_chunks": int(parallelism),
        "chunk_errors": failures,
    }


MODES_REQUIRING_HISTORY = frozenset({"explore", "repair", "diagnose"})


def build_precheck_kwargs(
    draft: dict[str, Any],
    *,
    db: str | Path | None = None,
    cfg: dict[str, Any] | None = None,
    history_storage: Any | None = None,
    live: bool = False,
    mode: str | None = None,
    sim_mode_override: str | None = None,
    skip_history: bool = False,
) -> dict[str, Any]:
    """The ONE set of facts a precheck runs under (section 6.3).

    wqb precheck and wqb sim each built their own argument list, and they
    disagreed on the two facts that decide a duplicate: whether the historical
    store participates, and which simulation_mode the draft will actually run
    under. The same draft could pass the manual check and then be rejected as a
    duplicate inside sim - or the reverse. Both callers build from here, and
    the POLICY lives here rather than at each call site, because a caller-side
    default is exactly how the two drifted apart in the first place.

    ``mode``              - precheck mode; explore/repair/diagnose force the store on.
    ``sim_mode_override`` - the --sim-mode flag, which outranks the draft. The
                            caller applies it to its own SimSettings, so dedup
                            must see the same mode or it keys the wrong scope.
    """
    cfg = cfg if cfg is not None else load_settings()
    # sim_mode: an explicit CLI override wins, then the draft, then the default.
    settings = _settings_from_draft(draft, cfg)
    wanted_mode = settings.simulation_mode
    _override = str(sim_mode_override or "").strip().upper()
    if _override in {"QUICK", "FULL"}:
        wanted_mode = _override
    # A mode whose whole question is "has this already been simulated?" cannot
    # leave the historical store optional: without it the duplicate check is
    # structurally blind. probe/robust/upgrade_full stay opt-in because a canary
    # or a torture variant is EXPECTED to reproduce known work.
    # skip_history is the ONLY escape hatch, and it is explicit on purpose: a gate
    # that can be bypassed by forgetting a flag is not a gate. It exists for
    # deliberately independent runs (a fresh-machine rehearsal, a counterfactual),
    # not for getting past a duplicate complaint.
    # Expressed as a single expression so there is no ordering bug: an earlier
    # version computed the mode/live terms first and then tried to zero it out,
    # which is the kind of two-step the compiler is happy to get wrong silently.
    wants_history = not skip_history and (
        live or bool(db)
        or str(mode or "").strip().lower() in MODES_REQUIRING_HISTORY
    )
    if history_storage is None and wants_history:
        from wqb_harness.core.storage import StorageManager

        history_storage = StorageManager(db_path=db, config=cfg)
    return {
        "history_storage": history_storage,
        "sim_mode": wanted_mode,
    }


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
    # Isolation: DryRun emits synthetic DRY* alpha_ids. Never let them land in a
    # campaign that already holds real sim evidence (alpha-index.tsv / batches):
    # a single DRY* row would poison ranking and CURRENT.json leg budgets.
    if not live:
        _has_real, _where = _campaign_has_real_records(camp)
        if _has_real:
            return {
                "ok": False, "stage": "dry_run_guard", "code": DRY_RUN_BLOCKED_IN_LIVE_CAMPAIGN,
                "errors": [
                    "DryRun sim refused: campaign already has real records in " + _where
                    + "; DRY* rows would poison alpha-index.tsv / CURRENT.json. "
                    "Use a fresh empty --campaign for pytest dry runs, or --live."
                ],
            }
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
    # L7: FULL promotion and the deterministic robustness audit draw on the Audit
    # Reserve; everything else (explore / diagnose / repair / probe) draws on the
    # discovery pool. Both are independent accounts in CURRENT.json["extra"]["budget"].
    # upgrade_full is written into the draft by the CLI promotion path, so the
    # budget gate can tell a promotion run from an ordinary polish.
    _is_upgrade = bool(draft.get("upgrade_full")) or str(mode) == "upgrade_full"
    _pool = "audit" if (str(mode) == "robust" or _is_upgrade) else "discovery"
    _bg = _enforce_track_budget(
        camp, len(expressions), max_legs=max_legs, cfg=cfg, dry_run=not live,
        pool=_pool,
    )
    if not _bg["ok"]:
        return _bg
    # R1: the promotion batch declares a parent (the alpha under audit) but is NOT
    # a polish round; charging it against max_polish_legs_per_seed would let an
    # earlier repair phase silently block the FULL measurement.
    # §2.1: repair and diagnose draw on SEPARATE per-seed accounts.
    # default_max_polish_legs_per_seed (16 = 2 rounds x 8) and
    # default_max_diagnose_legs_per_seed (8 = one full sweep) are documented as
    # independent, but only the repair half was ever enforced: a wide diagnostic
    # sweep could therefore eat the two surgeries the seed was saved for without
    # tripping anything. Both halves are checked here, by the shared rule below.
    _parent_id = str(draft.get("parent_alpha_id") or "")
    # Each entry is (ledger key, CURRENT.json cap key, settings.yaml cap key,
    # rejection code). The two cap keys are NOT interchangeable: the budget holds
    # the resolved value under `max_*`, while settings ships it under `default_max_*`.
    # Reading one as the other silently froze the cap at the hardcoded fallback.
    _multi_round = {
        "repair": (
            "polish_legs_by_parent", "max_polish_legs_per_seed",
            "default_max_polish_legs_per_seed", "POLISH_LEGS_PER_SEED_EXCEEDED",
        ),
        "diagnose": (
            "diagnose_legs_by_parent", "max_diagnose_legs_per_seed",
            "default_max_diagnose_legs_per_seed", "DIAGNOSE_LEGS_PER_SEED_EXCEEDED",
        ),
    }
    _rule = _multi_round.get(str(mode))
    if _rule is not None:
        _key, _cap_budget_key, _cap_settings_key, _code = _rule
        # The caps are per SEED and cross-batch. Checking only len(expressions)
        # let a parent be polished 8 legs at a time forever.
        _sim_cfg = cfg.get("simulation") or {}
        _cap = int(
            _bg["budget"].get(_cap_budget_key)
            or _sim_cfg.get(_cap_settings_key)
            or _sim_cfg.get(_cap_budget_key)
            or 8
        )
        _prior = 0
        if _parent_id:
            _budget_doc = _read_budget(camp)
            _by_parent = _budget_doc.get(_key) or {}
            _prior = int(_by_parent.get(_parent_id, 0) or 0)
        if _prior + len(expressions) > _cap:
            _reject = {
                "ok": False, "stage": "budget", "code": _code,
                "used_legs": _bg["used_legs"], "max_legs": _bg["max_legs"],
                "batch_legs": len(expressions), "cap": _cap,
                "parent_alpha_id": _parent_id, "prior_legs": _prior,
                "account": _key,
            }
            # The original repair keys are kept: callers and tests read them, and a
            # renamed field in a budget rejection is a silent behaviour change.
            _reject["polish_cap"] = _cap
            _reject["prior_polish_legs"] = _prior
            return _reject

    # Exclusive probe hard limit: --mode probe is a one-time canary only.
    # Cumulative across batches in the same campaign; over cap -> reject and
    # force a real mode (explore for diverse skeletons, diagnose for contrasts).
    if str(mode).strip().lower() == "probe" and not str(draft.get("parent_alpha_id") or ""):
        _pb = _read_budget(camp)
        _probe_used = int(_pb.get("probe_legs", 0) or 0)
        _probe_cap = int(
            _pb.get("max_probe_legs")
            or (cfg.get("simulation") or {}).get("default_max_probe_legs")
            or 2
        )
        if _probe_used + len(expressions) > _probe_cap:
            return {
                "ok": False, "stage": "budget", "code": "PROBE_LEGS_EXHAUSTED",
                "used_legs": _bg["used_legs"], "max_legs": _bg["max_legs"],
                "batch_legs": len(expressions),
                "probe_legs": _probe_used, "probe_cap": _probe_cap,
                "next_action": (
                    "switch to --mode explore (diversify skeletons) or "
                    "--mode diagnose --parent-alpha-id <id> (controlled contrast); "
                    "probe is a one-time canary only"
                ),
            }

    # Requirement 3: for a LIVE backtest the operator whitelist must reflect the
    # CURRENT account BEFORE precheck validates any expression. WQBAdapter
    # re-fetches GET /operators when the registry is older than 7 days and
    # writes it atomically; `wqb state sync-operators` forces it sooner.
    # Fail-closed: a refresh error must not let a stale whitelist through.
    # Only build a real adapter when one was not injected.
    if live and adapter is None:
        try:
            from wqb_harness.core.auth import create_session_cached
            from wqb_harness.core.wqb_adapter import WQBAdapter

            _reg_adapter = WQBAdapter(
                config=cfg, storage=history_storage,
                session=create_session_cached(cfg),
            )
            _refresh = getattr(_reg_adapter, "get_operators", None)
            if callable(_refresh):
                _refresh()
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False, "stage": "operators_sync",
                "errors": [
                    "live backtest requires a current operator whitelist; "
                    "run 'wqb state sync-operators' and retry: " + str(exc)
                ],
            }

    settings = _settings_from_draft(draft, cfg, channel=channel)
    if sim_mode is not None:
        # The batch mode decides which checks the platform even reports, so this
        # must be settled BEFORE the MD5/skeleton scope is computed below.
        _m = str(sim_mode).strip().upper()
        settings = settings.model_copy(
            update={"simulation_mode": _m, "visualization": _m != "QUICK"}
        )

    # Stage 1: deterministic precheck (fail-closed).
    # §6.3: the facts come from the shared builder so a manual precheck and this
    # run can never disagree about duplicates again.
    _pc = build_precheck_kwargs(
        draft, db=db, cfg=cfg, history_storage=history_storage, live=live,
        # §6.3: the mode and the --sim-mode override travel WITH the facts. Passing
        # only `live` let `wqb sim --sim-mode FULL` run its precheck under the
        # draft's QUICK mode, so a FULL rerun was judged against the wrong dedup key.
        mode=mode, sim_mode_override=sim_mode,
    )
    report = precheck_batch(
        draft, channel=channel, cfg=cfg, allow_ppa_dual=allow_ppa_dual,
        fingerprint_db=fingerprint_db, history_storage=_pc["history_storage"],
        mode=mode, strict_catalogue=bool(live), campaign_dir=camp,
        # L2: the SAME setting decides which mode the platform report will carry,
        # so dedup must judge the record against it.
        sim_mode=_pc["sim_mode"],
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
            # §2.2: a robust decay sweep submits one point per task, because the
            # platform shares one settings block per multi-sim and decay lives in
            # settings. The flag is scoped to this construction - no other caller
            # gets a single-expression window.
            adapter = WQBAdapter(
                config=cfg, storage=history_storage, session=session,
                allow_single_sim=(str(mode) == "robust"),
            )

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
    if str(mode) == "robust" and len(accepted) < _min:
        # §2.2: a robust decay sweep varies settings.decay one point at a time, so a
        # single-point batch is the NORMAL shape here, not a violation. The platform
        # shares one settings block per multi-sim task, which is exactly why decay
        # points cannot be packed together - refusing <2 would make the whole grid
        # unreachable. The adapter accepts a one-expression task for this mode only;
        # a single-sim is still refused everywhere else (see chunk_expressions).
        chunks = [[e] for e in accepted]
        _remainder: list[str] = []
    else:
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
    _cap_key = "audit_max_legs" if _pool == "audit" else "max_legs"
    _used_key = "audit_used_legs" if _pool == "audit" else "used_legs"
    _max_legs = int(budget.get(_cap_key, _bg["max_legs"]) or _bg["max_legs"])
    _used_legs = int(budget.get(_used_key, _bg["used_legs"]) or 0)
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

    def _submit_chunk(chunk: list[str]) -> list[SimResult]:
        """Submit one chunk under ``_slots_needed`` semaphore slot(s).

        Returns the results instead of mutating the shared list, so the SAME
        function can drive a serial loop and a bounded parallel pool.
        """
        if _sem is None:
            _consume_token()
            return list(adapter.submit_multi_simulation(chunk, settings))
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
            return list(adapter.submit_multi_simulation(chunk, settings))

    # P0-5: one batch file, written INCREMENTALLY after each chunk. Budget was
    # already spent by the time a later chunk can time out, so refusing to persist
    # the finished work threw away paid-for results (and their fingerprints/legs).
    all_results: list[SimResult] = []
    batch_no = _claim_batch_no(batches_dir)  # atomic O_EXCL placeholder
    raw_path = batches_dir / f"batch_{batch_no:03d}_results.json"
    _dataset_id = str((draft.get("settings") or {}).get("dataset_id") or "") or None
    _parent_alpha_id = str(draft.get("parent_alpha_id") or "")

    def _persist_chunk(chunk_results: list[SimResult], *, partial: bool) -> None:
        """Atomically rewrite the batch file with everything completed so far."""
        # P1-4: lineage rides WITH the record so refresh_index can write it into
        # alpha-index.tsv; the repair round cap / polish budget are counted from there.
        _parent = str(draft.get("parent_alpha_id") or "")
        _records: list[dict[str, Any]] = []
        for res in all_results:
            rec = res.model_dump(mode="json")
            if _parent:
                rec["parent_alpha_id"] = _parent
            rec["mode"] = str(mode)
            rec["channel"] = str(channel).upper()
            _records.append(rec)
        payload = {
            "batch": batch_no,
            "channel": channel,
            "mode": type(adapter).__name__,
            "precheck_mode": str(mode),
            # WHICH draft produced this batch. Without it a written-but-never-run
            # batch_draft_*.json is indistinguishable from a consumed one, so the
            # briefing either nagged about a finished draft or stayed silent about
            # an orphan that had already been paid for.
            "draft_file": Path(draft_path).name,
            "parent_alpha_id": _parent or None,
            "settings": settings.model_dump(mode="json"),
            "partial": partial,
            "results": _records,
        }
        atomic_write_text(raw_path, json.dumps(payload, ensure_ascii=False, indent=2))
        if not live:
            return
        # Fingerprints and the leg budget are advanced per chunk for the same
        # reason: a crash after chunk 2 must not let the same MD5 be re-submitted
        # (which would double-burn quota on an already-simulated expression).
        for res in chunk_results:
            for item in report.items:
                if (item.repaired_expression or item.expression) == res.expression:
                    try:
                        # L2: store WHICH mode produced this fingerprint, so a
                        # later FULL upgrade of the same MD5 is legal exactly once.
                        record_fingerprint(
                            item.md5, item.repaired_expression or item.expression,
                            fingerprint_db=fingerprint_db, settings=settings,
                            sim_mode=settings.simulation_mode,
                        )
                    except Exception:  # noqa: BLE001 - fingerprint store is advisory
                        pass
                    break
        if history_storage is not None:
            _project_live_results(
                history_storage, chunk_results, camp=camp, channel=channel,
                dataset_id=_dataset_id,
            )
        with _campaign_write_lock(camp):
            budget_now = _read_budget(camp)
        if budget_now:
            # L7: charge the pool this run is ACTUALLY drawing on.
            _used_key = "audit_used_legs" if _pool == "audit" else "used_legs"
            budget_now[_used_key] = (
                int(budget_now.get(_used_key, 0) or 0) + len(chunk_results)
            )
            # Exclusive probe ledger: cumulative across the whole campaign, so
            # a one-time canary cannot be repeated under a different batch.
            if str(mode).strip().lower() == "probe" and not str(draft.get("parent_alpha_id") or ""):
                budget_now["probe_legs"] = (
                    int(budget_now.get("probe_legs", 0) or 0) + len(chunk_results)
                )
            # P1-4 / §2.1: accumulate the per-SEED burden in the account the mode
            # actually draws on, so each cap is truly cross-batch rather than
            # per-call. diagnose keeps its OWN ledger, otherwise a sweep would
            # silently consume the two surgeries the seed was saved for.
            _account_key = {
                "repair": "polish_legs_by_parent",
                "diagnose": "diagnose_legs_by_parent",
            }.get(str(mode))
            if _account_key and _parent_alpha_id:
                _by_parent = dict(budget_now.get(_account_key) or {})
                _by_parent[_parent_alpha_id] = (
                    int(_by_parent.get(_parent_alpha_id, 0) or 0) + len(chunk_results)
                )
                budget_now[_account_key] = _by_parent
            with _campaign_write_lock(camp):
                _write_budget(camp, budget_now)
        try:
            with _campaign_write_lock(camp):
                refresh_index(camp)
        except Exception:  # noqa: BLE001 - a stale index must not lose the batch
            pass

    # S3: a single track used to run one chunk at a time, leaving 6-7 of the
    # account's 8 concurrency slots idle while the operator waited. Chunks are
    # independent POSTs, so they run in a bounded pool - bounded by the SAME global
    # SimSlotSemaphore, which is what actually enforces the account ceiling
    # (GLB takes 2 slots per task, everything else 1).
    _parallelism = max(1, int((cfg.get("simulation") or {}).get("chunk_parallelism", 1)))
    if settings.region.upper() == "GLB":
        _parallelism = min(_parallelism, 4)
    if live and _parallelism > 1 and len(chunks) > 1:
        return _run_chunks_parallel(
            chunks=chunks, submit=_submit_chunk, persist=_persist_chunk,
            all_results=all_results, camp=camp, raw_path=raw_path,
            batches_dir=batches_dir, batch_no=batch_no, channel=channel,
            mode=mode, adapter=adapter, parallelism=_parallelism, pool=_pool,
        )

    for _idx, chunk in enumerate(chunks):
        _before = len(all_results)
        try:
            all_results.extend(_submit_chunk(chunk))
        except TimeoutError as exc:
            # Fail closed: no slot means no submission, never a silent queue-jump.
            if all_results:
                _persist_chunk([], partial=True)
                _done = _locked_refresh_index(camp)
                return {
                    "ok": False, "stage": "slot", "partial_saved": True,
                    "completed_chunks": _idx, "saved_count": len(all_results),
                    "batch_file": str(raw_path.relative_to(camp)),
                    "index_file": _done["index_file"], "index_rows": _done["rows"],
                    "errors": [str(exc)],
                }
            return {"ok": False, "stage": "slot", "errors": [str(exc)]}
        except RuntimeError as exc:
            # Token rejected at submit time -> fail closed before any quota burn.
            if all_results:
                _persist_chunk([], partial=True)
                _done = _locked_refresh_index(camp)
                return {
                    "ok": False, "stage": "precheck_token", "partial_saved": True,
                    "completed_chunks": _idx, "saved_count": len(all_results),
                    "batch_file": str(raw_path.relative_to(camp)),
                    "index_file": _done["index_file"], "index_rows": _done["rows"],
                    "errors": [str(exc)],
                }
            return {"ok": False, "stage": "precheck_token", "errors": [str(exc)]}
        # Slice by POSITION, not by chunk length: an adapter may return fewer (or
        # more) results than it was handed, and mis-slicing would double-count legs.
        _persist_chunk(all_results[_before:], partial=_idx < len(chunks) - 1)

    _persist_chunk([], partial=False)

    # Post-sim: refresh alpha-index.tsv at once, so the caller never has to pick
    # between `wqb digest` and opening the (large) batch JSON just to read
    # Sharpe/Fitness. Pure file -> file; no PnL enters the conversation.
    # (P0-5: fingerprints / used_legs / alphas_record are already advanced per
    # chunk inside _persist_chunk, so nothing is repeated here.)
    index = _locked_refresh_index(camp)

    return {
        "ok": True,
        "pool": _pool,
        "batch": batch_no,
        "simulated": len(all_results),
        "results_file": str(raw_path.relative_to(camp)),
        "index_file": index["index_file"],
        "index_rows": index["rows"],
        "channel": channel,
        "mode": type(adapter).__name__,
    }


__all__ = ["run_sim"]