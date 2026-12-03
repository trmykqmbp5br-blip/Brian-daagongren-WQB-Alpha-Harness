"""Multi-slot Wave Executor with unified expression_gate and global slot cap.

Reuses `payout_common` and `core.expression_gate` (last line of defense at execution
time) plus `core.sim_slot_semaphore` for cross-process slot caps.
Never implements or calls `submit_alpha` or `mark_alpha_blue`.
"""
from __future__ import annotations

import atexit
import json
import logging
import os
import signal
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Sequence

from wqb_harness.core.config import load_settings
from wqb_harness.core.expression_gate import check_expression
from wqb_harness.core.gates import check_step1_funnel
from wqb_harness.core.quota import QuotaGuard
from wqb_harness.core.sim_slot_semaphore import SimSlotSemaphore
from wqb_harness.core.batch_policy import batch_bounds
from wqb_harness.pipelines.payout_common import (
    batch_md5s,
    load_carry_expressions,
    load_wave_batches,
    make_batch,
    make_storage_and_adapter,
    normalize_margin_bps,
    record_results,
    record_rule_outcome,
    save_carry_expressions,
    settings_from_dict,
    settings_signature,
)

logger = logging.getLogger("wqb_harness.wave_executor")

__all__ = [
    "load_wave_batches",
    "normalize_margin_bps",
    "run_wave_batches",
    "run_waves_parallel",
    "_validate_max_sims",
]

# ---------------------------------------------------------------------------
# Crash-safe slot release
# ---------------------------------------------------------------------------
class _GlobalSlotTimeout(Exception):
    """Raised when the cross-process SimSlotSemaphore could not be acquired."""

    def __init__(self, live: int, max_slots: int, timeout_s: float) -> None:
        self.live = int(live)
        self.max_slots = int(max_slots)
        self.timeout_s = float(timeout_s)
        super().__init__(f"no global sim slot within {timeout_s:.0f}s")


_HELD_TOKENS: dict[Path, "SimSlotSemaphore"] = {}
_HELD_LOCK = threading.Lock()


def _register_token_release(sem: SimSlotSemaphore, token: Path) -> None:
    """Make sure a held slot is returned even if the worker dies abruptly.

    ``finally`` covers exceptions, but not SIGTERM/SIGINT or an interpreter that
    is killed mid-batch. Without this, every killed worker leaks a slot and the
    next run pays a full semaphore timeout per batch (the 6-hour / 1600-sim run).
    """
    with _HELD_LOCK:
        _HELD_TOKENS[Path(token)] = sem
    # NOTE: signal.signal() is only legal in the MAIN thread. Worker threads used
    # to call it here and silently swallow ValueError, leaving tokens to leak on
    # Ctrl+C / SIGTERM. run_waves_parallel now installs the handlers once on the
    # main thread via _install_signal_handlers() before any worker starts.


def _unregister_token_release(token: Path) -> None:
    with _HELD_LOCK:
        _HELD_TOKENS.pop(Path(token), None)


def _release_all_held() -> None:
    with _HELD_LOCK:
        held = list(_HELD_TOKENS.items())
        _HELD_TOKENS.clear()
    for token, sem in held:
        try:
            sem.release(token)
        except Exception:  # pragma: no cover - never mask the exit path
            pass


def _on_terminate_signal(signum: int, _frame: Any) -> None:
    _release_all_held()
    raise SystemExit(128 + int(signum))


_SIGNAL_HANDLERS_INSTALLED = False


def _install_signal_handlers() -> None:
    """Install SIGTERM/SIGINT token-release handlers ONCE, from the main thread.

    Python refuses signal.signal() outside the main thread (ValueError), which is
    why calling it from each worker silently did nothing. atexit still covers a
    normal exit; this makes an abrupt Ctrl+C / SIGTERM release every held global
    slot immediately instead of waiting for sem-doctor --reap or stale expiry.
    """
    global _SIGNAL_HANDLERS_INSTALLED
    if _SIGNAL_HANDLERS_INSTALLED:
        return
    if threading.current_thread() is not threading.main_thread():
        return
    for sig in (getattr(signal, "SIGTERM", None), getattr(signal, "SIGINT", None)):
        if sig is None:
            continue
        try:
            signal.signal(sig, _on_terminate_signal)
        except (ValueError, OSError):  # pragma: no cover - unsupported platform
            pass
    _SIGNAL_HANDLERS_INSTALLED = True


# Registered exactly once: registering inside the loop would queue one callback per
# batch, so a long run would hold thousands of headless atexit entries.
atexit.register(_release_all_held)


class WorkQueue:
    """File-backed claim queue shared by the wave worker processes.

    Static round-robin sharding idles workers whenever one shard holds the slow
    batches (KB 29411257264023: "一个 pool 的效率取决于最慢的那一个 task"). Each worker
    instead claims the next unclaimed index atomically, so a fast worker keeps taking
    work instead of waiting for a slow sibling.

    The batch CONTENTS are untouched - only which worker runs which batch changes, so
    Batch packing, batch_seal and per-batch settings stay identical.
    """

    def __init__(self, path: str | Path, total: int) -> None:
        self.path = Path(path)
        self.total = max(0, int(total))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # P1-2: several workers start at the same instant. "if not exists: write" is a
        # check-then-act race - worker B's truncating write can land AFTER worker A has
        # already claimed index 0, which hands out batch 0 twice. Create atomically and
        # treat FileExistsError as "someone else already initialised the queue".
        try:
            with open(self.path, "x", encoding="utf-8") as fh:
                fh.write("0\n")
        except FileExistsError:
            # Reset only when the parent provably pre-seeded it with a single "0".
            # A queue that has already advanced is left untouched so claims are safe.
            try:
                raw = self.path.read_text(encoding="utf-8").strip()
            except OSError:  # pragma: no cover - transient
                raw = ""
            if raw == "":
                self.path.write_text("0\n", encoding="utf-8")

    def claim(self) -> int | None:
        """Atomically reserve the next index, or None when the queue is drained."""
        # fcntl.flock gives an atomic read-modify-write across processes on POSIX;
        # msvcrt.locking provides the same guarantee on Windows.
        fh = self.path.open("r+", encoding="utf-8")
        try:
            _lock_exclusive(fh)
            try:
                raw = fh.read().strip() or "0"
                idx = int(raw)
                if idx >= self.total:
                    return None
                fh.seek(0)
                fh.truncate()
                fh.write(str(idx + 1) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
                return idx
            finally:
                _unlock(fh)
        finally:
            fh.close()


def _lock_exclusive(fh: Any) -> None:
    if os.name == "nt":
        import msvcrt

        fh.seek(0)
        while True:
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                time.sleep(0.05)
    else:  # pragma: no cover - POSIX path
        import fcntl

        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)


def _unlock(fh: Any) -> None:
    try:
        if os.name == "nt":
            import msvcrt

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:  # pragma: no cover - POSIX path
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:  # pragma: no cover - defensive
        pass


def _validate_max_sims(max_sims: int | None) -> int | None:
    """Any positive budget is legal now that batches are not a fixed size."""
    if max_sims is None:
        return None
    val = int(max_sims)
    if val <= 0:
        raise ValueError(f"max_sims must be positive, got {val}")
    return val


def _merge_carry_batches(
    batches: Sequence[dict[str, Any]],
    carry_path: str | Path | None,
    *,
    cfg: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Combine carry-forward leftovers with new batches sharing one settings_signature.

    The carry tail is packed with the SAME region batch size as fresh work, so a
    remainder of 2-3 becomes a real batch instead of waiting for a fourth expression.
    """
    if not carry_path:
        return list(batches)
    carry_items = load_carry_expressions(carry_path)
    if not carry_items:
        return list(batches)

    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in carry_items:
        s = settings_from_dict(item.get("settings") or {})
        grouped.setdefault(settings_signature(s), []).append(item)

    full_cfg = cfg if cfg is not None else load_settings()
    extra_batches: list[dict[str, Any]] = []
    remaining: list[dict[str, Any]] = []
    for _sig, items in grouped.items():
        first_settings = settings_from_dict(items[0].get("settings") or {})
        min_size, size, _max_size = batch_bounds(full_cfg, first_settings.region)
        n_packed = (len(items) // size) * size
        idx = 0
        while idx < n_packed:
            chunk = items[idx : idx + size]
            s = settings_from_dict(chunk[0].get("settings") or {})
            extra_batches.append(
                make_batch(
                    [str(it["expression"]) for it in chunk],
                    s,
                    str(chunk[0].get("dataset_id") or "carry"),
                    rule=str(chunk[0].get("rule") or "carry_forward"),
                    slot_type=str(chunk[0].get("slot_type") or "RA"),
                )
            )
            idx += size
        tail = items[n_packed:]
        if tail and len(tail) >= min_size:
            s = settings_from_dict(tail[0].get("settings") or {})
            extra_batches.append(
                make_batch(
                    [str(it["expression"]) for it in tail],
                    s,
                    str(tail[0].get("dataset_id") or "carry"),
                    rule=str(tail[0].get("rule") or "carry_forward"),
                    slot_type=str(tail[0].get("slot_type") or "RA"),
                )
            )
            tail = []
        remaining.extend(tail)

    save_carry_expressions(carry_path, remaining)
    return extra_batches + list(batches)


def run_wave_batches(
    batches: Sequence[dict[str, Any]],
    *,
    dry_run: bool = False,
    db_path: str | Path | None = None,
    config: str | Path | dict[str, Any] | None = None,
    slot_name: str = "slot-1",
    max_sims: int | None = None,
    global_slots: int | None = None,
    carry_path: str | Path | None = None,
    sim_mode: str | None = None,
    claim_queue: Any | None = None,
    adapter: Any | None = None,
    storage: Any | None = None,
) -> dict[str, Any]:
    """Execute batches in one worker slot.

    With ``claim_queue`` the worker pulls the next unclaimed index from a shared
    :class:`WorkQueue` instead of walking its own static shard, so a fast worker keeps
    taking work while a slow sibling is still busy. Batch CONTENTS are identical either
    way: packing, ``batch_seal`` and per-batch settings are untouched.

    Quota and the duplicate scan are accounted per ACTUAL batch length, so a 2-sim or
    9-sim batch is neither over- nor under-charged against the daily budget.
    """
    _validate_max_sims(max_sims)
    cfg = config if isinstance(config, dict) else load_settings(config)
    if storage is None or adapter is None:
        storage, adapter = make_storage_and_adapter(cfg, dry_run=dry_run, db_path=db_path)
    if global_slots is None and not dry_run:
        global_slots = int((cfg.get("expression_gate") or {}).get("max_global_sim_slots", 4))
    _sg = cfg.get("expression_gate") or {}
    sem = (
        SimSlotSemaphore(
            max_slots=int(global_slots),
            stale_after_s=float(_sg.get("sim_slot_stale_after_s", 900.0)),
        )
        if global_slots
        else None
    )
    quota = QuotaGuard(storage, cfg) if not dry_run else None

    effective_batches = _merge_carry_batches(batches, carry_path, cfg=cfg)

    slot_timeout_s = float(_sg.get("sim_slot_timeout_s", 120.0))
    sims_done = 0
    zero_fail = 0
    skipped_dups = 0
    gate_rejected = 0
    step1_broken_cnt = 0
    slot_timeouts = 0
    broken_seed_groups: set[str] = set()
    errors: list[str] = []
    t_start = time.time()

    _pending = list(enumerate(effective_batches, 1))
    _cursor = 0

    def _next_batch() -> tuple[int, dict[str, Any]] | None:
        """Yield the next batch: from the shared queue when present, else in order."""
        nonlocal _cursor
        if claim_queue is None:
            if _cursor >= len(_pending):
                return None
            item = _pending[_cursor]
            _cursor += 1
            return item
        claimed = claim_queue.claim()
        if claimed is None:
            return None
        return claimed + 1, effective_batches[claimed]

    while True:
        _item = _next_batch()
        if _item is None:
            break
        idx, batch = _item
        exprs = list(batch.get("expressions") or [])
        if max_sims is not None and sims_done + len(exprs) > max_sims:
            break
        seed_group = str(batch.get("seed_group") or "")
        if seed_group and seed_group in broken_seed_groups:
            step1_broken_cnt += 1
            continue

        settings = settings_from_dict(batch.get("settings") or {})
        min_size, _default_size, max_size = batch_bounds(cfg, settings.region)
        if not (min_size <= len(exprs) <= max_size):
            errors.append(
                f"batch #{idx}: expected {min_size}..{max_size} expressions for "
                f"{settings.region}, got {len(exprs)}"
            )
            continue
        batch_n = len(exprs)
        if sim_mode is not None:
            mode_u = str(sim_mode).strip().upper()
            settings = settings.model_copy(
                update={
                    "simulation_mode": mode_u,
                    "visualization": False if mode_u == "QUICK" else settings.visualization,
                }
            )
        is_quick = str(getattr(settings, "simulation_mode", "FULL")).upper() == "QUICK"
        dataset_id = str(batch.get("dataset_id") or "deu_model_wave")
        slot_type = str(batch.get("slot_type") or "RA").upper()

        # Unified expression_gate last line of defense before submission (returns AST-repaired expressions)
        gate_ok = True
        repaired_exprs: list[str] = []
        for expr in exprs:
            gr = check_expression(
                expr,
                storage=storage,
                region=settings.region,
                delay=int(settings.delay),
                universe=settings.universe,
                slot_type=batch.get("slot_type"),
                cfg=cfg,
                # QUICK is exploration: the platform decides routing at submit time, so
                # blocking the seed here only empties the funnel. FULL is the gate.
                enforce_lesson61="warn" if is_quick else "hard",
            )
            if not gr.ok:
                gate_ok = False
                gate_rejected += 1
                errors.append(f"gate rejected ({dataset_id}): {'; '.join(gr.errors)}")
                break
            repaired_exprs.append(gr.repaired_expression or expr)
        if not gate_ok:
            continue

        md5s = batch_md5s({**batch, "expressions": repaired_exprs}, settings=settings)
        placeholders = ",".join("?" * len(md5s))
        with storage._connect() as conn:
            if is_quick:
                existing = conn.execute(
                    f"SELECT COUNT(*) FROM alphas_record WHERE md5_hash IN ({placeholders})",
                    md5s,
                ).fetchone()[0]
            else:
                # FULL mode allows re-running QUICK_* records so they upgrade in-place
                existing = conn.execute(
                    f"SELECT COUNT(*) FROM alphas_record WHERE md5_hash IN ({placeholders}) "
                    "AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')",
                    md5s,
                ).fetchone()[0]
        if existing == batch_n:
            skipped_dups += batch_n
            continue

        use_quota = (quota is not None) and (not is_quick)
        if use_quota and not quota.try_reserve(batch_n, kind="wave"):
            errors.append("daily quota exhausted")
            logger.warning("[%s] Daily quota exhausted; stopping wave execution", slot_name)
            break

        # LOCK ORDER: acquire the in-process sim_pool FIRST (threads may block
        # there for many seconds while the controller ramps 3 -> 8), and only
        # THEN take the cross-process SimSlotSemaphore token. The old order took
        # the global file slot first, so idle threads waiting on sim_pool held
        # the shared budget and starved other run-wave processes / daemons.
        #
        # We enter the ordered context HERE in run_wave_batches (not inside the
        # adapter) so mocks and alternate adapters that ignore slot_context still
        # get correct behaviour. A no-op slot_context is passed to the real
        # adapter so its own `with self.sim_pool` does not re-acquire the pool.
        @contextmanager
        def _no_op_slot():
            yield

        @contextmanager
        def _ordered_slot():
            # 1) in-process gate first when the adapter exposes a sim_pool.
            # Mock/legacy adapters without one keep their original semantics.
            in_proc = getattr(adapter, "sim_pool", None)
            if in_proc is None:
                with _acquire_and_yield():
                    yield
                return
            with in_proc:
                with _acquire_and_yield():
                    yield

        @contextmanager
        def _acquire_and_yield():
            tok = sem.acquire(timeout_s=float(slot_timeout_s))  # 2) global slot
            if tok is None:
                raise _GlobalSlotTimeout(
                    len(sem._live_tokens()), sem.max_slots, slot_timeout_s,
                )
            _register_token_release(sem, tok)
            try:
                yield
            finally:
                sem.release(tok)
                _unregister_token_release(tok)

        # When there is no semaphore the adapter owns its sim_pool as before.
        ordered = _ordered_slot() if sem is not None else _no_op_slot()
        try:
            with ordered:
                results = adapter.submit_multi_simulation(
                    repaired_exprs,
                    settings,
                    fetch_pnl=True,
                    fetch_yearly_stats=True,
                    slot_context=_no_op_slot() if sem is not None else None,
                )
        except _GlobalSlotTimeout as exc:
            # FAIL CLOSED. The quota was ALREADY reserved (try_reserve), so a
            # slot timeout must return it or the daily budget silently shrinks.
            if use_quota:
                quota.release(batch_n)
            slot_timeouts += 1
            msg = (
                f"batch #{idx}: no global sim slot within {slot_timeout_s:.0f}s "
                f"(live={exc.live}/{exc.max_slots}). "
                "Stale tokens? run `harness_cli sem-doctor --reap`."
            )
            errors.append(msg)
            logger.error("[%s] %s", slot_name, msg)
            continue
        except Exception as exc:
            if use_quota:
                quota.release(batch_n)
            errors.append(f"batch #{idx} ({dataset_id}): {exc}")
            logger.error("[%s] Batch %d FAILED: %s", slot_name, idx, exc)
            continue

        if use_quota:
            quota.commit(batch_n)

        src_ids = batch.get("source_alpha_ids") or []
        parent_id = str(src_ids[0]) if src_ids else None
        per_item_pids = batch.get("parent_alpha_ids_per_item")
        rule_name = batch.get("rule")
        counters = record_results(
            storage,
            results,
            dataset_id=dataset_id,
            cfg=cfg,
            parent_alpha_id=parent_id,
            parent_alpha_ids_per_item=per_item_pids,
            optimization_meta_per_item=batch.get("optimization_meta_per_item"),
            slot_type=slot_type,
            rule_name=str(rule_name) if rule_name else None,
        )
        if rule_name:
            try:
                sharpes = [float(r.sharpe) for r in results if getattr(r, "sharpe", None) is not None]
                record_rule_outcome(
                    region=settings.region,
                    rule=str(rule_name),
                    simulated=counters["recorded"],
                    zero_fail=counters["zero_fail"],
                    quick_candidates=counters["quick_candidates"],
                    sharpes=sharpes,
                    cfg=cfg,
                )
            except Exception:
                pass

        if str(batch.get("stage") or "").lower() == "step1" and seed_group:
            if not check_step1_funnel(results, cfg):
                broken_seed_groups.add(seed_group)
                logger.info("[%s] Step-1 funnel circuit breaker tripped for seed_group=%s", slot_name, seed_group)

        sims_done += counters["recorded"]
        zero_fail += counters["zero_fail"]
        if counters["errors"]:
            errors.append(f"batch #{idx}: {counters['errors']} child sim error(s)")

    return {
        "slot": slot_name,
        "batches": len(effective_batches),
        "sims": sims_done,
        "zero_fail": zero_fail,
        "skipped_dups": skipped_dups,
        "gate_rejected": gate_rejected,
        # Non-zero means workers stalled on the global slot semaphore. It used to be
        # invisible: the batch silently ran anyway after burning the timeout.
        "slot_timeouts": slot_timeouts,
        "step1_circuit_broken": step1_broken_cnt,
        "errors": errors,
        "elapsed_s": round(time.time() - t_start, 2),
    }


def run_waves_parallel(
    wave_paths: Sequence[str | Path],
    *,
    slots: int = 4,
    dry_run: bool = False,
    db_path: str | Path | None = None,
    config: str | Path | dict[str, Any] | None = None,
    max_sims: int | None = None,
    global_slots: int | None = None,
    carry_path: str | Path | None = None,
    sim_mode: str | None = None,
    require_seal: bool = False,
) -> dict[str, Any]:
    """Load wave JSON file(s) and execute across 1..N worker slots."""
    # Install token-release signal handlers on the main thread BEFORE workers
    # start holding global slots (worker threads cannot register signals).
    _install_signal_handlers()
    _validate_max_sims(max_sims)
    cfg = config if isinstance(config, dict) else load_settings(config)
    batches = load_wave_batches(wave_paths, require_seal=require_seal, cfg=cfg)
    batches = _merge_carry_batches(batches, carry_path, cfg=cfg)
    if max_sims is not None:
        # Trim by SIMULATION count, not by "max_sims / 4": batches are no longer a
        # fixed size, so an integer batch cap would either overrun the budget or
        # silently drop a legal 2-expression batch.
        kept: list[dict[str, Any]] = []
        acc = 0
        for batch in batches:
            n = len(batch.get("expressions") or [])
            if acc + n > max_sims:
                break
            kept.append(batch)
            acc += n
        batches = kept

    effective_slots = max(1, min(int(slots), len(batches) if batches else 1))

    # A worker that cannot get a global slot idles for the whole acquire timeout. If the
    # global cap is below the worker count the extra workers are pure dead weight, so the
    # mismatch is surfaced instead of being discovered from a slow wall clock.
    _gs = global_slots
    if _gs is None:
        _gs = int((cfg.get("expression_gate") or {}).get("max_global_sim_slots", 4))
    if _gs and int(_gs) < effective_slots:
        logger.warning(
            "[run-wave] max_global_sim_slots=%d < slots=%d: %d worker(s) will idle. "
            "Raise expression_gate.max_global_sim_slots or lower --slots.",
            int(_gs), effective_slots, effective_slots - int(_gs),
        )
    # One WQBAdapter + DynamicConcurrencyController shared by all worker threads.
    # run-wave is network-I/O bound (HTTP POST + long poll), so threads are not GIL
    # bound and, crucially, share the 3->8 ramp / 429 collapse state. The previous
    # subprocess model gave each worker its own controller, so the run started at
    # 8-way fire instead of ramping from 3, and a 429 in one worker never quieted
    # the others. SimSlotSemaphore stays for CROSS-COMMAND / cross-process capping.
    batch_regions = {
        str((b.get("settings") or {}).get("region") or "").strip().upper()
        for b in batches
    }
    is_glb_wave = "GLB" in batch_regions
    if is_glb_wave:
        glb_cap = int(
            (cfg.get("simulation") or {}).get("dynamic_concurrency", {}).get(
                "glb_max_concurrent", 4
            )
        )
        effective_slots = max(1, min(effective_slots, glb_cap))

    per_slot: dict[str, dict[str, Any]] = {}
    all_errors: list[str] = []
    t_start = time.time()

    if dry_run or effective_slots == 1:
        # Single-thread path keeps the old static-shard behaviour (no shared adapter
        # needed) and preserves dry-run semantics exactly.
        shards: list[list[dict[str, Any]]] = [[] for _ in range(effective_slots)]
        for i, batch in enumerate(batches):
            shards[i % effective_slots].append(batch)
        for s_idx, shard in enumerate(shards, 1):
            slot_id = f"slot-{s_idx}"
            res = run_wave_batches(
                shard,
                dry_run=dry_run,
                db_path=db_path,
                config=config,
                slot_name=slot_id,
                global_slots=global_slots,
                carry_path=None,
                sim_mode=sim_mode,
            )
            per_slot[slot_id] = res
            all_errors.extend(res["errors"])
    else:
        # Shared storage + adapter across all threads keeps the controller and its
        # SimSlotPool authoritative. Threads that arrive while the pool is at its
        # initial limit (3) block in adapter.sim_pool until success streaks raise it.
        storage, adapter = make_storage_and_adapter(
            cfg, dry_run=False, db_path=db_path,
        )
        # Make the GLB ceiling effective on the shared adapter even before the first
        # GLB submission (controller_from_cfg already caps when region is known).
        if is_glb_wave and adapter is not None:
            glb_cap = int(
                (cfg.get("simulation") or {}).get("dynamic_concurrency", {}).get(
                    "glb_max_concurrent", 4
                )
            )
            with adapter.concurrency._lock:
                adapter.concurrency.max_concurrent = glb_cap
                if adapter.concurrency.current_concurrent > glb_cap:
                    adapter.concurrency.current_concurrent = glb_cap
            adapter._sync_pool_limit()

        # Thread-safe in-memory claim queue. run_wave_batches already supports the
        # `claim_queue` protocol (claim() -> index or None), so each worker pulls ONE
        # batch at a time and a fast worker keeps taking work while a slow sibling is
        # still busy (KB 29411257264023). This preserves the old dynamic sharding
        # that draining the cursor upfront would have broken.
        class _ThreadClaimQueue:
            def __init__(self, total: int) -> None:
                self.total = max(0, int(total))
                self.lock = threading.Lock()
                self.cursor = 0

            def claim(self) -> int | None:
                with self.lock:
                    i = self.cursor
                    if i >= self.total:
                        return None
                    self.cursor = i + 1
                    return i

        claim_queue = _ThreadClaimQueue(len(batches))

        def _worker(s_idx: int) -> tuple[str, dict[str, Any]]:
            slot_id = f"slot-{s_idx}"
            res = run_wave_batches(
                batches,
                dry_run=False,
                db_path=db_path,
                config=cfg,
                slot_name=slot_id,
                global_slots=global_slots,
                carry_path=None,
                sim_mode=sim_mode,
                adapter=adapter,
                storage=storage,
                claim_queue=claim_queue,
            )
            return slot_id, res

        with ThreadPoolExecutor(max_workers=effective_slots) as pool:
            futures = [pool.submit(_worker, i) for i in range(1, effective_slots + 1)]
            for fut in as_completed(futures):
                slot_id, res = fut.result()
                per_slot[slot_id] = res
                all_errors.extend(res.get("errors") or [])
    return {
        "slots": effective_slots,
        "total_batches": len(batches),
        "total_sims": sum(v["sims"] for v in per_slot.values()),
        "zero_fail": sum(v["zero_fail"] for v in per_slot.values()),
        "per_slot": per_slot,
        "errors": all_errors,
        "elapsed_s": round(time.time() - t_start, 2),
    }
