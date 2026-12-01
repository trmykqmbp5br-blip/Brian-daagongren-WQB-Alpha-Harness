"""Multi-slot Exact-4 Wave Executor with unified expression_gate and global slot cap.

Reuses `payout_common` and `core.expression_gate` (last line of defense at execution
time) plus `core.sim_slot_semaphore` for cross-process slot caps.
Never implements or calls `submit_alpha` or `mark_alpha_blue`.
"""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Sequence

from wqb_harness.core.config import load_settings
from wqb_harness.core.expression_gate import check_expression
from wqb_harness.core.quota import QuotaGuard
from wqb_harness.core.sim_slot_semaphore import SimSlotSemaphore
from wqb_harness.pipelines.payout_common import (
    EXACT_BATCH_SIZE,
    batch_md5s,
    load_wave_batches,
    make_storage_and_adapter,
    normalize_margin_bps,
    record_results,
    settings_from_dict,
)

logger = logging.getLogger("wqb_harness.wave_executor")

__all__ = [
    "load_wave_batches",
    "normalize_margin_bps",
    "run_wave_batches",
    "run_waves_parallel",
    "_validate_max_sims",
]


def _validate_max_sims(max_sims: int | None) -> int | None:
    if max_sims is None:
        return None
    val = int(max_sims)
    if val <= 0 or val % EXACT_BATCH_SIZE != 0:
        raise ValueError(f"max_sims must be a positive multiple of {EXACT_BATCH_SIZE}, got {val}")
    return val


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
) -> dict[str, Any]:
    """Execute Exact-4 batches sequentially in one worker slot."""
    _validate_max_sims(max_sims)
    cfg = config if isinstance(config, dict) else load_settings(config)
    storage, adapter = make_storage_and_adapter(cfg, dry_run=dry_run, db_path=db_path)
    if global_slots is None and not dry_run:
        global_slots = int((cfg.get("expression_gate") or {}).get("max_global_sim_slots", 4))
    sem = SimSlotSemaphore(max_slots=int(global_slots)) if global_slots else None
    quota = QuotaGuard(storage, cfg) if not dry_run else None

    sims_done = 0
    zero_fail = 0
    skipped_dups = 0
    gate_rejected = 0
    errors: list[str] = []
    t_start = time.time()

    for idx, batch in enumerate(batches, 1):
        if max_sims is not None and sims_done + EXACT_BATCH_SIZE > max_sims:
            break
        exprs = list(batch.get("expressions") or [])
        if len(exprs) != EXACT_BATCH_SIZE:
            errors.append(f"batch #{idx}: expected {EXACT_BATCH_SIZE} expressions, got {len(exprs)}")
            continue

        settings = settings_from_dict(batch.get("settings") or {})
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

        # Unified expression_gate last line of defense before submission
        gate_ok = True
        for expr in exprs:
            gr = check_expression(
                expr,
                storage=storage,
                region=settings.region,
                delay=int(settings.delay),
                cfg=cfg,
            )
            if not gr.ok:
                gate_ok = False
                gate_rejected += 1
                errors.append(f"gate rejected ({dataset_id}): {'; '.join(gr.errors)}")
                break
        if not gate_ok:
            continue

        md5s = batch_md5s(batch, settings=settings)
        with storage._connect() as conn:
            if is_quick:
                existing = conn.execute(
                    f"SELECT COUNT(*) FROM alphas_record WHERE md5_hash IN ({','.join('?' * 4)})",
                    md5s,
                ).fetchone()[0]
            else:
                # FULL mode allows re-running QUICK_* records so they upgrade in-place
                existing = conn.execute(
                    f"SELECT COUNT(*) FROM alphas_record WHERE md5_hash IN ({','.join('?' * 4)}) "
                    "AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE')",
                    md5s,
                ).fetchone()[0]
        if existing == EXACT_BATCH_SIZE:
            skipped_dups += EXACT_BATCH_SIZE
            continue

        use_quota = (quota is not None) and (not is_quick)
        if use_quota and not quota.try_reserve(EXACT_BATCH_SIZE, kind="wave"):
            errors.append("daily quota exhausted")
            logger.warning("[%s] Daily quota exhausted; stopping wave execution", slot_name)
            break

        token = sem.acquire(timeout_s=300.0) if sem is not None else None
        try:
            results = adapter.submit_multi_simulation(
                exprs,
                settings,
                fetch_pnl=True,
                fetch_yearly_stats=True,
            )
        except Exception as exc:
            if use_quota:
                quota.release(EXACT_BATCH_SIZE)
            errors.append(f"batch #{idx} ({dataset_id}): {exc}")
            logger.error("[%s] Batch %d FAILED: %s", slot_name, idx, exc)
            continue
        finally:
            if sem is not None and token is not None:
                sem.release(token)

        if use_quota:
            quota.commit(EXACT_BATCH_SIZE)

        src_ids = batch.get("source_alpha_ids") or []
        parent_id = str(src_ids[0]) if src_ids else None
        counters = record_results(
            storage, results, dataset_id=dataset_id, cfg=cfg, parent_alpha_id=parent_id
        )
        sims_done += counters["recorded"]
        zero_fail += counters["zero_fail"]
        if counters["errors"]:
            errors.append(f"batch #{idx}: {counters['errors']} child sim error(s)")

    return {
        "slot": slot_name,
        "batches": len(batches),
        "sims": sims_done,
        "zero_fail": zero_fail,
        "skipped_dups": skipped_dups,
        "gate_rejected": gate_rejected,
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
) -> dict[str, Any]:
    """Load wave JSON file(s) and execute across 1..N worker slots."""
    _validate_max_sims(max_sims)
    batches = load_wave_batches(wave_paths)
    if max_sims is not None:
        max_batches = max_sims // EXACT_BATCH_SIZE
        batches = batches[:max_batches]

    effective_slots = max(1, min(int(slots), len(batches) if batches else 1))
    shards: list[list[dict[str, Any]]] = [[] for _ in range(effective_slots)]
    for i, batch in enumerate(batches):
        shards[i % effective_slots].append(batch)

    per_slot: dict[str, dict[str, Any]] = {}
    all_errors: list[str] = []
    t_start = time.time()

    if dry_run or effective_slots == 1:
        for s_idx, shard in enumerate(shards, 1):
            slot_id = f"slot-{s_idx}"
            res = run_wave_batches(
                shard,
                dry_run=dry_run,
                db_path=db_path,
                config=config,
                slot_name=slot_id,
                global_slots=global_slots,
                carry_path=carry_path,
                sim_mode=sim_mode,
            )
            per_slot[slot_id] = res
            all_errors.extend(res["errors"])
    else:
        procs: list[tuple[str, subprocess.Popen[str], Path]] = []
        with tempfile.TemporaryDirectory(prefix="wqb_wave_") as tmpdir:
            tmp = Path(tmpdir)
            for s_idx, shard in enumerate(shards, 1):
                if not shard:
                    continue
                slot_id = f"slot-{s_idx}"
                shard_file = tmp / f"{slot_id}.json"
                out_file = tmp / f"{slot_id}_out.json"
                shard_file.write_text(json.dumps(shard, ensure_ascii=False), encoding="utf-8")
                cmd = [
                    sys.executable,
                    "-c",
                    (
                        "import json, sys; "
                        "from wqb_harness.pipelines.wave_executor import run_wave_batches; "
                        "from wqb_harness.pipelines.payout_common import load_wave_batches; "
                        "batches = load_wave_batches([sys.argv[1]]); "
                        "res = run_wave_batches(batches, dry_run=False, db_path=sys.argv[2] or None, "
                        "config=sys.argv[6] or None, "
                        "slot_name=sys.argv[3], global_slots=int(sys.argv[4]) if sys.argv[4] else None, "
                        "sim_mode=sys.argv[7] or None); "
                        "open(sys.argv[5], 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False))"
                    ),
                    str(shard_file),
                    str(db_path or ""),
                    slot_id,
                    str(global_slots or ""),
                    str(out_file),
                    str(config) if isinstance(config, (str, Path)) else "",
                    str(sim_mode or ""),
                ]
                procs.append((slot_id, subprocess.Popen(cmd), out_file))

            for slot_id, proc, out_file in procs:
                rc = proc.wait()
                if out_file.is_file():
                    res = json.loads(out_file.read_text(encoding="utf-8"))
                    per_slot[slot_id] = res
                    all_errors.extend(res.get("errors") or [])
                else:
                    all_errors.append(f"{slot_id} exited with code {rc} and no summary")

    return {
        "slots": effective_slots,
        "total_batches": len(batches),
        "total_sims": sum(v["sims"] for v in per_slot.values()),
        "zero_fail": sum(v["zero_fail"] for v in per_slot.values()),
        "per_slot": per_slot,
        "errors": all_errors,
        "elapsed_s": round(time.time() - t_start, 2),
    }
